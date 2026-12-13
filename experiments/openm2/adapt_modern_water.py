#!/usr/bin/env python3
"""Improve existing Metin2 water surfaces without altering source geometry."""
from pathlib import Path
import sys
root=Path(sys.argv[1])

def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{path}: unexpected boundary {old[:100]}")
    p.write_text(s.replace(old,new,1))

# fog.zw are reserved in all current shared Frame shader definitions.
# Keep the layout, legacy fog parameters, model/effect uniforms, geometry,
# walkability, and server state unchanged. A 24-second phase bounds
# precision and loops continuously; Economy retains the original shader.
patch("crates/m2-render/src/renderer.rs",
'''        let frame = FrameUniform {
            view_proj: view_proj.to_cols_array_2d(),''',
'''        let mut fog = fog;
        fog[2] = if world.seconds.is_finite() {
            world.seconds.rem_euclid(24.0) * (std::f32::consts::TAU / 24.0)
        } else { 0.0 };
        fog[3] = if self.terrain_quality == TerrainQuality::Economy { 0.0 } else { 1.0 };
        let frame = FrameUniform {
            view_proj: view_proj.to_cols_array_2d(),''')
p="crates/m2-render/src/shaders/terrain.wgsl"
patch(p,"// baked shadow map. Water is a flat, see-through colour.",
"// baked shadow map. Water keeps its original geometry and uses animated surface normals in modern profiles.")
patch(p,"    // x: fog start, y: fog end (no fog when y <= x), in centimetres.",
"    // x/y: fog start/end (disabled when y <= x), cm. z: water phase; w: modern water flag.")
patch(p,'''@fragment
fn fs_water(in: WaterOut) -> @location(0) vec4<f32> {
    let colour = vec3<f32>(0.18, 0.32, 0.45) * min(frame.ambient.rgb + frame.diffuse.rgb, vec3<f32>(1.0));
    return vec4<f32>(fogged(colour, in.world), 0.6);
}''',
'''// Fade unresolved wave detail instead of shimmering in distant views.
// Both components are evaluated continuously in world space so area
// boundaries never reset the pattern.
fn wave_detail(phase: f32) -> f32 {
    return cos(phase) * (1.0 - smoothstep(0.65, 2.8, fwidth(phase)));
}

@fragment
fn fs_water(in: WaterOut) -> @location(0) vec4<f32> {
    let lighting = min(frame.ambient.rgb + frame.diffuse.rgb, vec3<f32>(1.0));
    let base = vec3<f32>(0.18, 0.32, 0.45);
    if frame.fog.w < 0.5 {
        return vec4<f32>(fogged(base * lighting, in.world), 0.6);
    }
    // Analytic normal detail, not displaced geometry. No external
    // normal-map assets, screen-space reflection or refraction claims.
    let p = in.world.xy * 0.001;
    let a = dot(p, vec2<f32>(1.7, 0.6)) + frame.fog.z * 2.0;
    let b = dot(p, vec2<f32>(-0.8, 2.1)) - frame.fog.z * 3.0;
    let c = dot(p, vec2<f32>(4.2, -3.1)) + frame.fog.z * 5.0;
    let slope = vec2<f32>(1.7, 0.6) * wave_detail(a) * 0.12
        + vec2<f32>(-0.8, 2.1) * wave_detail(b) * 0.08
        + vec2<f32>(4.2, -3.1) * wave_detail(c) * 0.018;
    let normal = normalize(vec3<f32>(-slope, 1.0));
    let delta = frame.eye.xyz - in.world;
    let view = delta * inverseSqrt(max(dot(delta, delta), 1e-6));
    let half_vector = frame.light.xyz + view;
    let half_dir = half_vector * inverseSqrt(max(dot(half_vector, half_vector), 1e-6));
    let ndv = clamp(dot(normal, view), 0.0, 1.0);
    let fresnel = 0.02 + 0.98 * pow(1.0 - ndv, 5.0);
    let specular = pow(clamp(dot(normal, half_dir), 0.0, 1.0), 40.0)
        * max(dot(normal, frame.light.xyz), 0.0);
    let sky_tint = vec3<f32>(0.42, 0.56, 0.67) * lighting;
    let colour = clamp(mix(base * lighting, sky_tint, fresnel)
        + frame.diffuse.rgb * specular * 0.35, vec3<f32>(0.0), vec3<f32>(1.0));
    let alpha = mix(0.55, 0.82, fresnel);
    return vec4<f32>(fogged(colour, in.world), alpha);
}''')
p=root/"crates/m2-render/tests/terrain.rs"
with p.open("a") as f:
    f.write('''

#[test]
fn kos_modern_water_animates_only_existing_wet_cells() {
    use m2_render::TerrainQuality;
    let gpu = gpu();
    let mut layers = Grid::filled(128, 128, NO_WATER);
    for y in 64..128 {
        for x in 64..128 {
            layers.set(x, y, 0);
        }
    }
    let mesh = AreaMesh::new(&AreaInput {
        x: 0,
        y: 0,
        heights: &HeightMap::flat(0),
        tiles: &TileMap::filled(1),
        shadows: None,
        water: Some(&WaterMap { layers, heights: vec![200] }),
        scale: SCALE,
    }).unwrap();
    // Lit from above to exercise the animated specular response, with the
    // same original terrain geometry and camera on both profiles.
    let mut scene = top_down();
    scene.ambient = [0.55; 3];
    scene.diffuse = [0.45; 3];
    scene.light = Some(Vec3::Z);
    let mut modern_wet = None;
    for quality in [TerrainQuality::Economy, TerrainQuality::Balanced] {
        let renderer = Renderer::new_with_terrain_quality(&gpu, OFFSCREEN_FORMAT,
            gpu.sample_count(OFFSCREEN_FORMAT), quality).unwrap();
        let set = renderer.upload_layers(&gpu, &[solid([255; 4])], 3200.0).unwrap();
        let area = renderer.upload_area(&gpu, &mesh).unwrap();
        let target = Offscreen::new(&gpu, &renderer, 128, 128).unwrap();
        let render = |seconds| target.render_world(&gpu, &renderer, &scene, &World {
            terrain: Some(&set), areas: &[&area], seconds, ..World::default()
        }).unwrap();
        let a = render(0.0);
        let b = render(4.0);
        let looped = render(24.0);
        assert_eq!(a.pixels(), looped.pixels());
        let mut wet_changes = 0;
        for y in 8..120 {
            for x in 8..120 {
                let first = a.pixel(x,y).unwrap();
                let second = b.pixel(x,y).unwrap();
                if x < 60 || y < 60 {
                    assert_eq!(first, second, "dry pixels must remain unchanged");
                }
                if x > 68 && y > 68 && first != second { wet_changes += 1; }
            }
        }
        let wet = a.pixel(96,96).unwrap();
        assert!(wet[2] > wet[0] && wet[0] < 240);
        if quality == TerrainQuality::Economy {
            assert_eq!(wet_changes, 0);
            modern_wet = Some(wet);
        } else {
            assert!(wet_changes > 100, "water animation did not affect the rendered surface");
            assert_ne!(modern_wet, Some(wet));
        }
    }
    println!("KOS_MODERN_WATER_GPU_ANIMATION_PASS");
}
''')
