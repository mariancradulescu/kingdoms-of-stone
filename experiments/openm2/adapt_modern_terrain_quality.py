#!/usr/bin/env python3
"""Add bounded high-resolution terrain profiles to the actual shared renderer."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{path}: unexpected boundary {old[:100]}")
    p.write_text(s.replace(old,new,1))

p="crates/m2-render/src/terrain.rs"
patch(p,"/// The side every layer of a set is drawn at:",'''/// Portable quality policy for GPU terrain arrays. Budgets cover the
/// complete RGBA8 mip chain of a single set, including unused layer slots.
/// They do not represent total process or GPU memory.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum TerrainQuality {
    /// Low-memory devices.
    Economy,
    /// Default on every platform until physical-device measurements exist.
    #[default]
    Balanced,
    /// High-resolution source preservation on sufficiently capable devices.
    High,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct TerrainAllocation {
    pub side: u32,
    pub layers: u32,
    pub mip_levels: u32,
    pub bytes: u64,
}

impl TerrainQuality {
    pub fn limits(self) -> (u32, u64) {
        match self {
            Self::Economy => (512, 32 * 1024 * 1024),
            Self::Balanced => (2048, 96 * 1024 * 1024),
            Self::High => (2048, 192 * 1024 * 1024),
        }
    }

    /// The common square size follows original dimensions, not a fixed
    /// upscaling target. Reduce only as required by the device and budget.
    pub fn allocation(self, layers: &[Option<TerrainLayer>], device_side: u32)
        -> Result<TerrainAllocation, RenderError>
    {
        if device_side == 0 || layers.len() > 256 {
            return Err(RenderError::Texture("invalid terrain device or layer count".into()));
        }
        let (cap, budget) = self.limits();
        let limit = cap.min(device_side);
        let source = layers.iter().flatten()
            .map(|l| l.image.width().max(l.image.height())).max().unwrap_or(1).max(1);
        let wanted = source.checked_next_power_of_two().unwrap_or(cap);
        let mut side = 1u32 << (31 - limit.leading_zeros());
        side = side.min(wanted);
        let count = layers.len().max(1) as u32;
        loop {
            let mip_levels = side.ilog2() + 1;
            let bytes = (0..mip_levels).map(|level| {
                let s = u64::from(side >> level);
                s * s * 4 * u64::from(count)
            }).sum::<u64>();
            if bytes <= budget {
                return Ok(TerrainAllocation { side, layers: count, mip_levels, bytes });
            }
            if side == 1 {
                return Err(RenderError::Texture("terrain allocation exceeds budget".into()));
            }
            side /= 2;
        }
    }
}

/// The side every layer of a set is drawn at:''')
p="crates/m2-render/src/renderer.rs"
patch(p,"use crate::terrain::{AreaMesh, TerrainLayer, TerrainVertex, layer_side, mip_chain, resample};",
"use crate::terrain::{AreaMesh, TerrainAllocation, TerrainQuality, TerrainLayer, TerrainVertex, mip_chain, resample};")
patch(p,"pub struct Renderer {\n    format:","pub struct Renderer {\n    terrain_quality: TerrainQuality,\n    format:")
patch(p,"pub struct GpuTerrainSet {\n    group: wgpu::BindGroup,\n}",'''pub struct GpuTerrainSet {
    group: wgpu::BindGroup,
    allocation: TerrainAllocation,
}
impl GpuTerrainSet {
    /// Actual selected dimensions and logical mip allocation, excluding driver overhead.
    pub fn allocation(&self) -> TerrainAllocation { self.allocation }
}''')
patch(p,"    pub fn new(gpu: &Gpu, format: wgpu::TextureFormat, samples: u32) -> Result<Self, RenderError> {",
'''    pub fn new(gpu: &Gpu, format: wgpu::TextureFormat, samples: u32) -> Result<Self, RenderError> {
        Self::new_with_terrain_quality(gpu, format, samples, TerrainQuality::default())
    }

    pub fn new_with_terrain_quality(gpu: &Gpu, format: wgpu::TextureFormat, samples: u32,
        terrain_quality: TerrainQuality) -> Result<Self, RenderError> {''')
patch(p,"        Ok(Self {\n            format,\n            samples,\n            pipeline,","        Ok(Self {\n            terrain_quality,\n            format,\n            samples,\n            pipeline,")
patch(p,"    /// ([`layer_side`]). `span` is the centimetres one repeat covers at","    /// (the selected terrain quality and device limits). `span` is the centimetres one repeat covers at")
patch(p,"        let side = layer_side(layers);\n        let count = layers.len().max(1) as u32;",
'''        let allocation = self.terrain_quality.allocation(layers,
            gpu.device.limits().max_texture_dimension_2d)?;
        let side = allocation.side;
        let count = allocation.layers;''')
patch(p,"        let level_count = mip_chain(grey.clone())?.len() as u32;","        let level_count = allocation.mip_levels;")
patch(p,"        Ok(GpuTerrainSet { group })","        Ok(GpuTerrainSet { group, allocation })")
patch("crates/m2-render/src/lib.rs","pub use terrain::{AreaInput, AreaMesh, MapScale, TerrainLayer};","pub use terrain::{AreaInput, AreaMesh, MapScale, TerrainAllocation, TerrainLayer, TerrainQuality};")
p=root/"crates/m2-render/tests/terrain.rs"
with p.open("a") as f:
    f.write('''

#[test]
fn kos_terrain_quality_budget_and_device_caps() {
    use m2_render::TerrainQuality;
    let original = Some(TerrainLayer {
        image: RgbaImage::filled(2048, 1024, [42, 75, 96, 255]).unwrap(),
        scale: [1.0; 2],
    });
    let mut layers = vec![original];
    layers.resize_with(8, || None);
    let high = TerrainQuality::High.allocation(&layers, 8192).unwrap();
    let balanced = TerrainQuality::Balanced.allocation(&layers, 8192).unwrap();
    let economy = TerrainQuality::Economy.allocation(&layers, 8192).unwrap();
    assert_eq!(high.side, 2048);
    assert_eq!(balanced.side, 1024);
    assert_eq!(economy.side, 512);
    assert_eq!(high.bytes, 178956960);
    for (profile, alloc) in [(TerrainQuality::High,high),(TerrainQuality::Balanced,balanced),(TerrainQuality::Economy,economy)] {
        assert!(alloc.bytes <= profile.limits().1);
        assert_eq!(alloc.mip_levels, alloc.side.ilog2()+1);
    }
    assert_eq!(TerrainQuality::High.allocation(&layers, 1500).unwrap().side, 1024);
    layers.resize_with(256, || None);
    assert!(TerrainQuality::High.allocation(&layers, 8192).unwrap().bytes <= TerrainQuality::High.limits().1);
    assert!(TerrainQuality::High.allocation(&layers, 0).is_err());
    layers.push(None);
    assert!(TerrainQuality::High.allocation(&layers, 8192).is_err());
    assert_eq!(TerrainQuality::High.allocation(&[], 8192).unwrap().side, 1);
    println!("KOS_TERRAIN_QUALITY_BUDGET_PASS");
}

#[test]
fn kos_high_resolution_terrain_real_gpu_upload_and_draw() {
    use m2_render::TerrainQuality;
    let gpu = gpu();
    let renderer = Renderer::new_with_terrain_quality(&gpu, OFFSCREEN_FORMAT,
        gpu.sample_count(OFFSCREEN_FORMAT), TerrainQuality::High).unwrap();
    let source = [Some(TerrainLayer {
        image: RgbaImage::filled(1024, 1024, [40, 100, 160, 255]).unwrap(),
        scale: [1.0; 2],
    })];
    let set = renderer.upload_layers(&gpu, &source, 3200.0).unwrap();
    assert_eq!(set.allocation().side, 1024);
    assert_eq!(set.allocation().mip_levels, 11);
    let mesh = area(0, 0, &HeightMap::flat(0));
    let area = renderer.upload_area(&gpu, &mesh).unwrap();
    let target = Offscreen::new(&gpu, &renderer, 64, 64).unwrap();
    let image = target.render_world(&gpu, &renderer, &top_down(), &World {
        terrain: Some(&set), areas: &[&area], ..World::default()
    }).unwrap();
    assert!(near(image.pixel(32,32).unwrap(), [40,100,160,255], 3));
    println!("KOS_HIGH_RES_TERRAIN_GPU_PASS side=1024");
}
''')


# Keep legacy effect and shadow sampling untouched; use anisotropic
# terrain sampling only on backends that advertise the capability.
patch("crates/m2-render/src/terrain.rs","impl TerrainQuality {\n    pub fn limits",
'''impl TerrainQuality {
    pub fn terrain_anisotropy(self, supported: bool) -> u16 {
        if !supported { return 1; }
        match self { Self::Economy => 1, Self::Balanced => 4, Self::High => 8 }
    }
    pub fn limits''')
patch("crates/m2-render/src/renderer.rs",
"        let terrain = TerrainPipelines::new(gpu, &frame_layout, format, multisample);",
'''        let terrain_anisotropy = terrain_quality.terrain_anisotropy(
            gpu.adapter.get_downlevel_capabilities().flags.contains(wgpu::DownlevelFlags::ANISOTROPIC_FILTERING));
        let terrain = TerrainPipelines::new(gpu, &frame_layout, format, multisample, terrain_anisotropy);''')
patch("crates/m2-render/src/renderer.rs",
'''        multisample: wgpu::MultisampleState,
    ) -> Self {
        let device = &gpu.device;
        let set_layout''',
'''        multisample: wgpu::MultisampleState,
        terrain_anisotropy: u16,
    ) -> Self {
        let device = &gpu.device;
        let set_layout''')
patch("crates/m2-render/src/renderer.rs","        let sampler = |label, address_mode| {",
"        let sampler = |label, address_mode, anisotropy_clamp| {")
patch("crates/m2-render/src/renderer.rs",
'''                mipmap_filter: wgpu::MipmapFilterMode::Linear,
                ..Default::default()
            })
        };''',
'''                mipmap_filter: wgpu::MipmapFilterMode::Linear,
                anisotropy_clamp,
                ..Default::default()
            })
        };''')
patch("crates/m2-render/src/renderer.rs",
'''            layer_sampler: sampler("terrain textures", wgpu::AddressMode::Repeat),
            shadow_sampler: sampler("shadows", wgpu::AddressMode::ClampToEdge),''',
'''            layer_sampler: sampler("terrain textures", wgpu::AddressMode::Repeat, terrain_anisotropy),
            shadow_sampler: sampler("shadows", wgpu::AddressMode::ClampToEdge, 1),''')
patch("crates/m2-render/src/renderer.rs",
'''        gpu.check("uploading terrain textures")?;
        Ok(GpuTerrainSet { group, allocation })''',
'''        gpu.check("uploading terrain textures")?;
        eprintln!("KOS_TERRAIN_ALLOCATION profile={:?} side={} layers={} mips={} logical_bytes={}",
            self.terrain_quality, allocation.side, allocation.layers, allocation.mip_levels, allocation.bytes);
        Ok(GpuTerrainSet { group, allocation })''')
patch("crates/m2-render/tests/terrain.rs",
'''    println!("KOS_TERRAIN_QUALITY_BUDGET_PASS");''',
'''    assert_eq!(TerrainQuality::High.terrain_anisotropy(false), 1);
    assert_eq!(TerrainQuality::High.terrain_anisotropy(true), 8);
    assert_eq!(TerrainQuality::Balanced.terrain_anisotropy(true), 4);
    assert_eq!(TerrainQuality::Economy.terrain_anisotropy(true), 1);
    println!("KOS_TERRAIN_QUALITY_BUDGET_PASS");''')


# Source-bound offscreen captures can select a profile without changing
# the map, camera, textures, or normal interactive window defaults.
p="crates/m2-cli/src/mapview.rs"
patch(p,"    Sky, TerrainLayer, TextureData, World,",
"    Sky, TerrainLayer, TerrainQuality, TextureData, World,")
patch(p,"    /// Size of the picture, WIDTHxHEIGHT",
'''    /// Texture quality for reproducible offscreen comparison.
    #[arg(long, requires = "screenshot", value_parser = parse_terrain_quality)]
    terrain_quality: Option<TerrainQuality>,
    /// Size of the picture, WIDTHxHEIGHT''')
patch(p,"fn parse_point(text: &str)",
'''fn parse_terrain_quality(text: &str) -> Result<TerrainQuality, String> {
    match text {
        "economy" => Ok(TerrainQuality::Economy),
        "balanced" => Ok(TerrainQuality::Balanced),
        "high" => Ok(TerrainQuality::High),
        _ => Err("expected economy, balanced or high".into()),
    }
}

fn parse_point(text: &str)''')
patch(p,"                Renderer::new(&gpu, OFFSCREEN_FORMAT, gpu.sample_count(OFFSCREEN_FORMAT))?;",
'''                Renderer::new_with_terrain_quality(&gpu, OFFSCREEN_FORMAT,
                    gpu.sample_count(OFFSCREEN_FORMAT), args.terrain_quality.unwrap_or_default())?;''')
