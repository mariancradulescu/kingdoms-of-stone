#!/usr/bin/env python3
"""High-profile linear-light shading, selectable on the real game client."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{path}: unexpected boundary {old[:100]}")
    p.write_text(s.replace(old,new,1))

# Distinguish the three profiles in the existing Frame flag without changing
# uniform layout. Modern water tests >= 0.5; High alone tests >= 1.5.
patch("crates/m2-render/src/renderer.rs",
'''        fog[3] = if self.terrain_quality == TerrainQuality::Economy { 0.0 } else { 1.0 };''',
'''        fog[3] = match self.terrain_quality {
            TerrainQuality::Economy => 0.0,
            TerrainQuality::Balanced => 1.0,
            TerrainQuality::High => 2.0,
        };''')

# The current surface, legacy textures and UI remain gamma-space UNORM.
# Linearize only the selected High-profile lighting calculation; no double
# encoding, no invented material maps or changes to original texture bytes.
helper='''
// Standard IEC sRGB transfer functions, only for the High lighting path.
fn srgb_decode(c: vec3<f32>) -> vec3<f32> {
    let v = clamp(c, vec3<f32>(0.0), vec3<f32>(1.0));
    return select(v / 12.92, pow((v + 0.055) / 1.055, vec3<f32>(2.4)),
        v > vec3<f32>(0.04045));
}

fn srgb_encode(c: vec3<f32>) -> vec3<f32> {
    let v = clamp(c, vec3<f32>(0.0), vec3<f32>(1.0));
    return select(v * 12.92, 1.055 * pow(v, vec3<f32>(1.0 / 2.4)) - 0.055,
        v > vec3<f32>(0.0031308));
}

fn diffuse_lighting(albedo: vec3<f32>, irradiance: vec3<f32>) -> vec3<f32> {
    let light = clamp(irradiance, vec3<f32>(0.0), vec3<f32>(1.0));
    if frame.fog.w >= 1.5 {
        return srgb_encode(srgb_decode(albedo) * light);
    }
    return albedo * min(irradiance, vec3<f32>(1.0));
}
'''
terrain="crates/m2-render/src/shaders/terrain.wgsl"
model="crates/m2-render/src/shaders/model.wgsl"
patch(terrain,"// x/y: fog start/end (disabled when y <= x), cm. z: water phase; w: modern water flag.",
"// x/y: fog range; z: water phase; w: 0 Economy, 1 Balanced, 2 High.")
patch(terrain,"@fragment\nfn fs_terrain",helper+"\n@fragment\nfn fs_terrain")
patch(terrain,"    let lit = colour * min(light, vec3<f32>(1.0)) * shadow;",
"    let lit = diffuse_lighting(colour, light) * shadow;")
# Preserve legacy terrain shadow map, alpha coverage, item glow and fog
# semantics. This is not a full linear HDR/PBR compositing pipeline.
patch(model,"@fragment\nfn fs_main",helper+"\n@fragment\nfn fs_main")
patch(model,"    var lit = colour.rgb * min(light, vec3<f32>(1.0));",
"    var lit = diffuse_lighting(colour.rgb, light);")

# Use exactly one common parser for capture and interactive game arguments.
patch("crates/m2-cli/src/mapview.rs","fn parse_terrain_quality(text: &str)",
"pub(crate) fn parse_terrain_quality(text: &str)")
p="crates/m2-cli/src/play.rs"
patch(p,"pub struct PlayArgs {\n    #[command(flatten)]",
'''pub struct PlayArgs {
    /// Select native graphics profile at launch.
    #[arg(long, default_value = "balanced", value_parser = crate::mapview::parse_terrain_quality)]
    terrain_quality: m2_render::TerrainQuality,
    #[command(flatten)]''')
patch(p,"    let renderer = Renderer::new(&gpu, OFFSCREEN_FORMAT, gpu.sample_count(OFFSCREEN_FORMAT))?;",
'''    let renderer = Renderer::new_with_terrain_quality(&gpu, OFFSCREEN_FORMAT,
        gpu.sample_count(OFFSCREEN_FORMAT), args.terrain_quality)?;''')
patch(p,'''            Surface::open(event_loop, "openm2", self.size, self.options).and_then(|surface| {''',
'''            Surface::open_with_quality(event_loop, "openm2", self.size, self.options,
                self.client.args.terrain_quality).and_then(|surface| {''')
p="crates/m2-cli/src/window.rs"
patch(p,'''    ) -> Result<Self> {
        let attributes = Window::default_attributes()''',
'''    ) -> Result<Self> {
        Self::open_with_quality(event_loop, title, size, options, m2_render::TerrainQuality::default())
    }

    pub fn open_with_quality(
        event_loop: &ActiveEventLoop,
        title: &str,
        size: (u32, u32),
        options: GpuOptions,
        terrain_quality: m2_render::TerrainQuality,
    ) -> Result<Self> {
        let attributes = Window::default_attributes()''')
patch(p,"        let renderer = Renderer::new(&gpu, format, gpu.sample_count(format))?;",
'''        let renderer = Renderer::new_with_terrain_quality(&gpu, format, gpu.sample_count(format), terrain_quality)?;
        eprintln!("KOS_GAME_GRAPHICS_PROFILE={terrain_quality:?}");''')
# The Android-specific adapter runs afterward and keeps its existing
# single-sample policy; its replacement anchor is updated independently.

# Compare actual GPU pixels with independent CPU IEC transfer functions,
# keeping identical material, map geometry and camera across profiles.
p=root/"crates/m2-render/tests/terrain.rs"
with p.open("a") as f:
    f.write('''

#[test]
fn kos_high_linear_light_matches_reference_pixels() {
    use m2_render::TerrainQuality;
    let gpu = gpu();
    let mut scene = top_down();
    scene.ambient = [0.25; 3];
    scene.diffuse = [0.0; 3];
    let encoded = 128.0f64 / 255.0;
    let linear = ((encoded + 0.055) / 1.055).powf(2.4) * 0.25;
    let expected = ((1.055 * linear.powf(1.0 / 2.4) - 0.055) * 255.0).round() as u8;
    for quality in [TerrainQuality::Economy, TerrainQuality::Balanced, TerrainQuality::High] {
        let renderer = Renderer::new_with_terrain_quality(&gpu, OFFSCREEN_FORMAT,
            gpu.sample_count(OFFSCREEN_FORMAT), quality).unwrap();
        let set = renderer.upload_layers(&gpu, &[solid([128,128,128,255])], 3200.0).unwrap();
        let mesh = area(0,0,&HeightMap::flat(0));
        let area = renderer.upload_area(&gpu,&mesh).unwrap();
        let target = Offscreen::new(&gpu,&renderer,64,64).unwrap();
        let image = target.render_world(&gpu,&renderer,&scene,&World {
            terrain: Some(&set), areas: &[&area], ..World::default()
        }).unwrap();
        let want = if quality == TerrainQuality::High { expected } else { 32 };
        assert!(near(image.pixel(32,32).unwrap(), [want,want,want,255], 2));
    }
    println!("KOS_HIGH_LINEAR_LIGHT_GPU_PASS reference={expected}");
}
''')


# High-profile terrain colour mips: filter encoded diffuse colours in
# linear light, then encode for the existing UNORM + shader decode path.
# Keep the original largest level, alpha averaging, and all legacy profiles.
# Do not apply to gloss, normal maps, shadow masks, UI or effects.
terrain_rs=root/"crates/m2-render/src/terrain.rs"
with terrain_rs.open("a") as f:
    f.write('''

/// Build the mip chain for square power-of-two terrain diffuse textures.
/// RGB is sRGB encoded; alpha remains a linear scalar. The original top
/// level is retained byte-for-byte, and no new source detail is invented.
pub fn diffuse_mip_chain(image: RgbaImage) -> Result<Vec<RgbaImage>, RenderError> {
    let side = image.width();
    if side != image.height() || !side.is_power_of_two() {
        return Err(RenderError::Texture("expected square power-of-two terrain layer".into()));
    }
    let decode: [f64;256] = std::array::from_fn(|i| {
        let c = i as f64 / 255.0;
        if c <= 0.04045 { c / 12.92 } else { ((c + 0.055)/1.055).powf(2.4) }
    });
    let encode = |v: f64| {
        let c = if v <= 0.0031308 { v * 12.92 } else { 1.055 * v.powf(1.0/2.4) - 0.055 };
        (c * 255.0).round().clamp(0.0,255.0) as u8
    };
    let mut levels = vec![image];
    while let Some(last) = levels.last() {
        let w = last.width();
        if w == 1 { break; }
        let n = w/2;
        let mut next = RgbaImage::new(n,n)?;
        for y in 0..n {
            for x in 0..n {
                let mut rgb = [0.0;3];
                let mut alpha = 0u32;
                for (dx,dy) in [(0,0),(1,0),(0,1),(1,1)] {
                    let p = last.pixel(2*x+dx,2*y+dy).unwrap_or_default();
                    for c in 0..3 { rgb[c] += decode[usize::from(p[c])]; }
                    alpha += u32::from(p[3]);
                }
                next.set_pixel(x,y,[encode(rgb[0]*0.25),encode(rgb[1]*0.25),
                    encode(rgb[2]*0.25),((alpha+2)/4) as u8]);
            }
        }
        levels.push(next);
    }
    Ok(levels)
}
''')
patch("crates/m2-render/src/renderer.rs",
'''            for (level, image) in (0..).zip(mip_chain(image)?) {''',
'''            let levels = if self.terrain_quality == TerrainQuality::High {
                crate::terrain::diffuse_mip_chain(image)?
            } else {
                mip_chain(image)?
            };
            for (level, image) in (0..).zip(levels) {''')
p=root/"crates/m2-render/tests/terrain.rs"
with p.open("a") as f:
    f.write('''

#[test]
fn kos_high_terrain_diffuse_mips_preserve_linear_light() {
    use m2_render::terrain::diffuse_mip_chain;
    let mut source=RgbaImage::filled(2,2,[0,0,0,0]).unwrap();
    source.set_pixel(0,0,[255,255,255,255]);
    source.set_pixel(1,1,[255,255,255,255]);
    let high=diffuse_mip_chain(source.clone()).unwrap();
    let legacy=mip_chain(source.clone()).unwrap();
    assert_eq!(high.len(),2);
    assert_eq!(high[0].pixels(),source.pixels());
    assert_eq!(high[1].pixel(0,0).unwrap(),[188,188,188,128]);
    assert_eq!(legacy[1].pixel(0,0).unwrap(),[128,128,128,128]);
    let constant=RgbaImage::filled(16,16,[42,75,96,123]).unwrap();
    for level in diffuse_mip_chain(constant).unwrap() {
        assert_eq!(level.pixel(0,0).unwrap(),[42,75,96,123]);
    }
    assert!(diffuse_mip_chain(RgbaImage::filled(3,3,[0;4]).unwrap()).is_err());
    assert!(diffuse_mip_chain(RgbaImage::filled(2,4,[0;4]).unwrap()).is_err());
    println!("KOS_HIGH_TERRAIN_LINEAR_MIPS_PASS");
}
''')
