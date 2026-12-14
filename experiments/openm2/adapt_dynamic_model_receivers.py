#!/usr/bin/env python3
"""Extend the accepted directional shadow pass to visible skinned receivers."""
from pathlib import Path
import sys
root=Path(sys.argv[1])

def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{path}: unexpected boundary {old[:100]}")
    p.write_text(s.replace(old,new,1))

p="crates/m2-render/src/renderer.rs"
# Construct the existing shadow layouts before creating the model pipeline.
# Reuse one depth texture and one caster pass, not an additional shadow map.
patch(p,"        let dynamic_shadow = DynamicShadow::new(gpu, terrain_quality, &palette_layout, &texture_layout);\n","")
patch(p,'''        let layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
            label: Some("model"),''',
'''        let dynamic_shadow = DynamicShadow::new(gpu, terrain_quality, &palette_layout, &texture_layout);
        let layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
            label: Some("model"),''')
patch(p,'''                Some(&palette_layout),
                Some(&texture_layout),
            ],
            immediate_size: 0,''',
'''                Some(&palette_layout),
                Some(&texture_layout),
                Some(&dynamic_shadow.receiver_layout),
            ],
            immediate_size: 0,''')
# Model-only scenes now participate too. Disabled profiles still never run
# the pass; no changes to source transforms or game geometry.
patch(p,'''            self.terrain_quality == TerrainQuality::High && world.terrain.is_some()
                && !world.areas.is_empty() && !world.parts.is_empty());''',
'''            self.terrain_quality == TerrainQuality::High && !world.parts.is_empty());''')
patch(p,'''            pass.set_pipeline(&self.pipeline);
            pass.set_bind_group(0, &self.frame_group, &[]);
            for part in world.parts {''',
'''            pass.set_pipeline(&self.pipeline);
            pass.set_bind_group(0, &self.frame_group, &[]);
            pass.set_bind_group(3, &self.dynamic_shadow.receiver_group, &[]);
            for part in world.parts {''')
patch(p,"// the active depth attachment. Only the terrain receiver reads it.",
"// the active depth attachment. Terrain and model receivers read it.")

# Reuse the qualified projection and filter, with a tighter slope-aware
# bias for skinned receivers. The terrain path stays byte-identical.
terrain=(root/"crates/m2-render/src/shaders/terrain.wgsl").read_text()
start=terrain.index("struct ShadowFrame {")
end=terrain.index("\nstruct VertexIn {",start)
receiver=terrain[start:end]
assert receiver.count("fn dynamic_visibility(world: vec3<f32>)")==1
receiver=receiver.replace("fn dynamic_visibility(world: vec3<f32>)",
    "fn model_visibility(world: vec3<f32>, n_dot_l: f32)")
old="    var visibility = 0.0;"
assert receiver.count(old)==1
receiver=receiver.replace(old,'''    // Scale receiver bias with map resolution and incidence. Mitigates
    // self-shadow acne without reusing the larger terrain-only bias.
    let cosine = clamp(n_dot_l, 0.0, 1.0);
    let tangent = sqrt(max(1.0 - cosine * cosine, 0.0)) / max(cosine, 0.1);
    let bias = max(0.00006, dynamic_shadow.params.z *
        (0.25 + 0.85 * min(tangent, 3.0)));
    var visibility = 0.0;''')
assert receiver.count("projected.z - dynamic_shadow.params.w")==1
receiver=receiver.replace("projected.z - dynamic_shadow.params.w","projected.z - bias")
receiver=receiver.replace("// Only direct light is attenuated; original baked shadows remain separate.",
"// Only direct light is attenuated; alpha coverage and item shine are unchanged.")
model="crates/m2-render/src/shaders/model.wgsl"
patch(model,"struct VertexIn {",receiver+"\nstruct VertexIn {")
patch(model,'''    let light = frame.ambient.rgb + frame.diffuse.rgb * max(dot(n, frame.light.xyz), 0.0);
    var lit = diffuse_lighting(colour.rgb, light);''',
'''    let ndl = max(dot(n, frame.light.xyz), 0.0);
    let visibility = model_visibility(in.world, ndl);
    let light = frame.ambient.rgb + frame.diffuse.rgb * ndl * visibility;
    var lit = diffuse_lighting(colour.rgb, light);''')

# Independent GPU readback of a receiver model, not terrain. Both geometry
# and palette are the same inputs used by the real renderer.
p=root/"crates/m2-render/tests/terrain.rs"
with p.open("a") as f:
    f.write('''

#[test]
fn kos_dynamic_shadows_reach_models_without_self_darkening() {
    use m2_render::{Part, Vertex, TextureData, TerrainQuality};
    use m2_render::model::Draw;
    let gpu = gpu();
    let mut scene = top_down();
    scene.ambient = [0.2; 3];
    scene.diffuse = [0.8; 3];
    scene.light = Some(Vec3::new(1.0,0.0,1.0));
    let rect = |x0:f32,x1:f32,y0:f32,y1:f32,z:f32| {
        let v = |x,y| Vertex { position:[x,y,z],normal:[0.0,0.0,1.0],
            uv:[0.5,0.5],joints:[0;4],weights:[1.0,0.0,0.0,0.0] };
        Part { vertices:vec![v(x0,y0),v(x1,y0),v(x1,y1),v(x0,y1)],
            indices:vec![0,1,2,0,2,3],draws:vec![Draw{first:0,count:6,texture:Some(0)}],
            textures:vec![m2_formats::model::Texture::default()],..Part::default() }
    };
    let caster=rect(12000.0,14000.0,-12000.0,-14000.0,3000.0);
    let receiver=rect(7000.0,17000.0,-10000.0,-16000.0,100.0);
    for quality in [TerrainQuality::Economy,TerrainQuality::Balanced,TerrainQuality::High] {
        let renderer=Renderer::new_with_terrain_quality(&gpu,OFFSCREEN_FORMAT,
            gpu.sample_count(OFFSCREEN_FORMAT),quality).unwrap();
        let texture=|rgba| Some(TextureData::new(vec![RgbaImage::filled(2,2,rgba).unwrap()]).unwrap());
        let target=Offscreen::new(&gpu,&renderer,128,128).unwrap();
        let receiver=renderer.upload(&gpu,&receiver,&[texture([160,160,160,255])]).unwrap();
        let opaque=renderer.upload(&gpu,&caster,&[texture([255,255,255,255])]).unwrap();
        let clear=renderer.upload(&gpu,&caster,&[texture([255,255,255,0])]).unwrap();
        let render=|parts:&[&m2_render::GpuPart]| target.render_world(&gpu,&renderer,&scene,
            &World {parts,..World::default()}).unwrap();
        let plain=render(&[&receiver]);
        let lit=plain.pixel(50,65).unwrap();
        let direct=0.2+0.8*std::f64::consts::FRAC_1_SQRT_2;
        let expected=if quality==TerrainQuality::High {
            let linear=((160.0/255.0+0.055_f64)/1.055).powf(2.4)*direct;
            ((1.055*linear.powf(1.0/2.4)-0.055)*255.0).round() as u8
        } else { (160.0*direct).round() as u8 };
        assert!(near(lit,[expected,expected,expected,255],3), "unoccluded receiver: {lit:?}");
        let shaded=render(&[&receiver,&opaque]);
        let transparent=render(&[&receiver,&clear]);
        assert!(near(transparent.pixel(50,65).unwrap(),lit,2));
        if quality==TerrainQuality::High {
            let shade=shaded.pixel(50,65).unwrap();
            assert!(shade[0]+20<lit[0], "model shadow absent: {shade:?} {lit:?}");
            renderer.set_palette(&gpu,&opaque,&[Mat4::from_translation(Vec3::new(4000.0,0.0,0.0))]);
            let moved=render(&[&receiver,&opaque]);
            assert!(near(moved.pixel(50,65).unwrap(),lit,2));
            assert!(moved.pixel(70,65).unwrap()[0]+20<plain.pixel(70,65).unwrap()[0]);
            let removed=render(&[&receiver]);
            assert!(near(removed.pixel(70,65).unwrap(),plain.pixel(70,65).unwrap(),2));
        } else {
            assert!(near(shaded.pixel(50,65).unwrap(),lit,2));
        }
    }
    println!("KOS_DYNAMIC_MODEL_RECEIVER_GPU_PASS");
}
''')
