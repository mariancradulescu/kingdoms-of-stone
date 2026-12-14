#!/usr/bin/env python3
"""High-profile directional shadows from actual skinned models onto terrain."""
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
patch(p,"use glam::{Mat4, Vec3};","use glam::{Mat4, Vec3, Vec4};")
patch(p,"const TERRAIN_SHADER: &str = include_str!(\"shaders/terrain.wgsl\");",
'''const TERRAIN_SHADER: &str = include_str!("shaders/terrain.wgsl");
const SHADOW_SHADER: &str = include_str!("shaders/model_shadow.wgsl");''')
patch(p,"/// The terrain and water pipelines and their layouts.",
'''// A separate caster group avoids binding the depth texture while it is
// the active depth attachment. Only the terrain receiver reads it.
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct ShadowUniform {
    light_view_proj: [[f32; 4]; 4],
    // x alpha cutoff; y enabled; z inverse size; w receiver depth bias.
    params: [f32; 4],
}

struct DynamicShadow {
    side: u32,
    depth: wgpu::TextureView,
    uniform: wgpu::Buffer,
    caster_group: wgpu::BindGroup,
    receiver_layout: wgpu::BindGroupLayout,
    receiver_group: wgpu::BindGroup,
    pipeline: wgpu::RenderPipeline,
}

impl DynamicShadow {
    fn new(gpu: &Gpu, quality: TerrainQuality, palette_layout: &wgpu::BindGroupLayout,
        texture_layout: &wgpu::BindGroupLayout) -> Self {
        let device = &gpu.device;
        let side = if quality == TerrainQuality::High {
            2048.min(device.limits().max_texture_dimension_2d)
        } else { 1 };
        let depth = device.create_texture(&wgpu::TextureDescriptor {
            label: Some("dynamic model shadow depth"),
            size: wgpu::Extent3d { width: side, height: side, depth_or_array_layers: 1 },
            mip_level_count: 1,
            sample_count: 1,
            dimension: wgpu::TextureDimension::D2,
            format: DEPTH_FORMAT,
            usage: wgpu::TextureUsages::RENDER_ATTACHMENT | wgpu::TextureUsages::TEXTURE_BINDING,
            view_formats: &[],
        }).create_view(&wgpu::TextureViewDescriptor::default());
        let uniform = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("dynamic shadow frame"),
            size: size_of::<ShadowUniform>() as u64,
            usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let caster_layout = device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
            label: Some("shadow caster frame"),
            entries: &[uniform_entry(0, wgpu::ShaderStages::VERTEX_FRAGMENT)],
        });
        let caster_group = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: Some("shadow caster frame"),
            layout: &caster_layout,
            entries: &[wgpu::BindGroupEntry { binding: 0, resource: uniform.as_entire_binding() }],
        });
        let receiver_layout = device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
            label: Some("terrain dynamic shadow"),
            entries: &[
                uniform_entry(0, wgpu::ShaderStages::FRAGMENT),
                texture_entry(1, wgpu::TextureSampleType::Depth, wgpu::TextureViewDimension::D2),
                wgpu::BindGroupLayoutEntry {
                    binding: 2, visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Sampler(wgpu::SamplerBindingType::Comparison),
                    count: None,
                },
            ],
        });
        let sampler = device.create_sampler(&wgpu::SamplerDescriptor {
            label: Some("shadow depth comparison"),
            compare: Some(wgpu::CompareFunction::LessEqual),
            ..Default::default()
        });
        let receiver_group = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: Some("terrain dynamic shadow"),
            layout: &receiver_layout,
            entries: &[
                wgpu::BindGroupEntry { binding: 0, resource: uniform.as_entire_binding() },
                wgpu::BindGroupEntry { binding: 1, resource: wgpu::BindingResource::TextureView(&depth) },
                wgpu::BindGroupEntry { binding: 2, resource: wgpu::BindingResource::Sampler(&sampler) },
            ],
        });
        let layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
            label: Some("model shadow caster"),
            bind_group_layouts: &[Some(&caster_layout), Some(palette_layout), Some(texture_layout)],
            immediate_size: 0,
        });
        let shader = device.create_shader_module(wgpu::ShaderModuleDescriptor {
            label: Some("model shadow caster"),
            source: wgpu::ShaderSource::Wgsl(Cow::Borrowed(SHADOW_SHADER)),
        });
        let attributes = wgpu::vertex_attr_array![
            0 => Float32x3, 1 => Float32x3, 2 => Float32x2, 3 => Uint16x4, 4 => Float32x4,
        ];
        let pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label: Some("model shadow caster"),
            layout: Some(&layout),
            vertex: wgpu::VertexState {
                module: &shader,
                entry_point: Some("vs_shadow"),
                compilation_options: Default::default(),
                buffers: &[Some(wgpu::VertexBufferLayout {
                    array_stride: size_of::<Vertex>() as u64,
                    step_mode: wgpu::VertexStepMode::Vertex,
                    attributes: &attributes,
                })],
            },
            primitive: wgpu::PrimitiveState {
                topology: wgpu::PrimitiveTopology::TriangleList,
                cull_mode: None,
                ..Default::default()
            },
            depth_stencil: Some(depth_state(true)),
            multisample: wgpu::MultisampleState::default(),
            fragment: Some(wgpu::FragmentState {
                module: &shader,
                entry_point: Some("fs_shadow"),
                compilation_options: Default::default(),
                targets: &[],
            }),
            multiview_mask: None,
            cache: None,
        });
        Self { side, depth, uniform, caster_group, receiver_layout, receiver_group, pipeline }
    }

    fn prepare(&self, gpu: &Gpu, scene: &Scene, light: Vec3, enabled: bool) -> bool {
        let radius = (scene.camera.distance * 0.65).clamp(3000.0, 12000.0);
        let centre = scene.camera.target;
        let active = enabled && self.side > 1 && radius.is_finite()
            && centre.is_finite() && light.is_finite()
            && scene.diffuse.iter().any(|v| *v > 0.0);
        let matrix = if active {
            // Light-space orthographic box, wgpu depth 0..1. Snap centre
            // in the two transverse axes to shadow texel increments.
            let reference = if light.z.abs() > 0.95 { Vec3::Y } else { Vec3::Z };
            let right = reference.cross(light).normalize_or(Vec3::X);
            let up = light.cross(right).normalize_or(Vec3::Y);
            let step = 2.0 * radius / self.side as f32;
            let x = right / radius;
            let y = up / radius;
            let z = -light / (4.0 * radius);
            let cx = (right.dot(centre) / step).round() * step;
            let cy = (up.dot(centre) / step).round() * step;
            Mat4::from_cols(
                Vec4::new(x.x, y.x, z.x, 0.0),
                Vec4::new(x.y, y.y, z.y, 0.0),
                Vec4::new(x.z, y.z, z.z, 0.0),
                Vec4::new(-cx / radius, -cy / radius, 0.5 - z.dot(centre), 1.0),
            )
        } else { Mat4::IDENTITY };
        let data = ShadowUniform {
            light_view_proj: matrix.to_cols_array_2d(),
            params: [scene.alpha_cutoff, if active { 1.0 } else { 0.0 },
                1.0 / self.side as f32, 0.0007],
        };
        gpu.queue.write_buffer(&self.uniform, 0, bytemuck::bytes_of(&data));
        active
    }

    fn draw(&self, encoder: &mut wgpu::CommandEncoder, parts: &[&GpuPart], white: &wgpu::BindGroup) {
        let mut pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
            label: Some("dynamic model shadow"),
            color_attachments: &[],
            depth_stencil_attachment: Some(wgpu::RenderPassDepthStencilAttachment {
                view: &self.depth,
                depth_ops: Some(wgpu::Operations {
                    load: wgpu::LoadOp::Clear(1.0),
                    store: wgpu::StoreOp::Store,
                }),
                stencil_ops: None,
            }),
            timestamp_writes: None,
            occlusion_query_set: None,
            multiview_mask: None,
        });
        pass.set_pipeline(&self.pipeline);
        pass.set_bind_group(0, &self.caster_group, &[]);
        for part in parts {
            pass.set_bind_group(1, &part.palette_group, &[]);
            pass.set_vertex_buffer(0, part.vertices.slice(..));
            pass.set_index_buffer(part.indices.slice(..), wgpu::IndexFormat::Uint32);
            for &(first, count, texture) in &part.draws {
                let group = texture.and_then(|t| part.textures.get(t)).unwrap_or(white);
                pass.set_bind_group(2, group, &[]);
                pass.draw_indexed(first..first + count, 0, 0..1);
            }
        }
    }
}

/// The terrain and water pipelines and their layouts.''')
patch(p,"    terrain: TerrainPipelines,\n    effects: EffectPipelines,",
"    terrain: TerrainPipelines,\n    dynamic_shadow: DynamicShadow,\n    effects: EffectPipelines,")
patch(p,"        let terrain = TerrainPipelines::new(gpu, &frame_layout, format, multisample, terrain_anisotropy);",
'''        let dynamic_shadow = DynamicShadow::new(gpu, terrain_quality, &palette_layout, &texture_layout);
        let terrain = TerrainPipelines::new(gpu, &frame_layout, format, multisample,
            terrain_anisotropy, &dynamic_shadow.receiver_layout);''')
patch(p,"            terrain,\n            effects,\n            sky,","            terrain,\n            dynamic_shadow,\n            effects,\n            sky,")
patch(p,'''        terrain_anisotropy: u16,
    ) -> Self {
        let device = &gpu.device;
        let set_layout''',
'''        terrain_anisotropy: u16,
        shadow_layout: &wgpu::BindGroupLayout,
    ) -> Self {
        let device = &gpu.device;
        let set_layout''')
patch(p,"            bind_group_layouts: &[Some(frame_layout), Some(&set_layout), Some(&area_layout)],",
"            bind_group_layouts: &[Some(frame_layout), Some(&set_layout), Some(&area_layout), Some(shadow_layout)],")
patch(p,'''                label: Some("frame"),
            });
        {
            let (view, resolve_target)''',
'''                label: Some("frame"),
            });
        let shadow_active = self.dynamic_shadow.prepare(gpu, scene, light,
            self.terrain_quality == TerrainQuality::High && world.terrain.is_some()
                && !world.areas.is_empty() && !world.parts.is_empty());
        if shadow_active {
            self.dynamic_shadow.draw(&mut encoder, world.parts, &self.white);
        }
        {
            let (view, resolve_target)''')
patch(p,'''                pass.set_bind_group(1, &set.group, &[]);
                for area in world.areas {''',
'''                pass.set_bind_group(1, &set.group, &[]);
                pass.set_bind_group(3, &self.dynamic_shadow.receiver_group, &[]);
                for area in world.areas {''')

p=root/"crates/m2-render/src/shaders/model_shadow.wgsl"
p.write_text('''// Directional caster: same skinning palette and coverage as visible models.
struct ShadowFrame {
    light_view_proj: mat4x4<f32>,
    params: vec4<f32>,
};
struct Palette { joints: array<mat4x4<f32>, 256>, };
struct TextureLook { look: vec4<f32>, };
@group(0) @binding(0) var<uniform> shadow: ShadowFrame;
@group(1) @binding(0) var<uniform> palette: Palette;
@group(2) @binding(0) var colour_texture: texture_2d<f32>;
@group(2) @binding(1) var colour_sampler: sampler;
@group(2) @binding(2) var<uniform> texture_look: TextureLook;
struct VertexIn {
    @location(0) position: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) joints: vec4<u32>,
    @location(4) weights: vec4<f32>,
};
struct VertexOut {
    @builtin(position) clip: vec4<f32>,
    @location(0) uv: vec2<f32>,
};
@vertex
fn vs_shadow(v: VertexIn) -> VertexOut {
    let skin = palette.joints[v.joints.x] * v.weights.x
        + palette.joints[v.joints.y] * v.weights.y
        + palette.joints[v.joints.z] * v.weights.z
        + palette.joints[v.joints.w] * v.weights.w;
    var out: VertexOut;
    out.clip = shadow.light_view_proj * skin * vec4<f32>(v.position, 1.0);
    out.uv = v.uv;
    return out;
}
@fragment
fn fs_shadow(in: VertexOut) {
    let alpha = textureSample(colour_texture, colour_sampler, in.uv).a;
    if texture_look.look.x > 0.5 && alpha < shadow.params.x { discard; }
}
''')
p="crates/m2-render/src/shaders/terrain.wgsl"
patch(p,"@group(2) @binding(3) var<uniform> area: Area;",
'''@group(2) @binding(3) var<uniform> area: Area;
struct ShadowFrame {
    light_view_proj: mat4x4<f32>,
    params: vec4<f32>,
};
@group(3) @binding(0) var<uniform> dynamic_shadow: ShadowFrame;
@group(3) @binding(1) var shadow_depth: texture_depth_2d;
@group(3) @binding(2) var shadow_compare: sampler_comparison;

// Nine nearest depth comparisons, with a fade at the bounded volume's edge.
// Only direct light is attenuated; original baked shadows remain separate.
fn dynamic_visibility(world: vec3<f32>) -> f32 {
    if dynamic_shadow.params.y < 0.5 { return 1.0; }
    let projected = dynamic_shadow.light_view_proj * vec4<f32>(world, 1.0);
    let uv = projected.xy * vec2<f32>(0.5, -0.5) + vec2<f32>(0.5);
    let edge = min(min(uv.x, uv.y), min(1.0 - uv.x, 1.0 - uv.y));
    if edge <= 0.0 || projected.z <= 0.0 || projected.z >= 1.0 { return 1.0; }
    var visibility = 0.0;
    for (var y = -1; y <= 1; y++) {
        for (var x = -1; x <= 1; x++) {
            let at = uv + vec2<f32>(f32(x), f32(y)) * dynamic_shadow.params.z;
            visibility += textureSampleCompareLevel(shadow_depth, shadow_compare, at,
                projected.z - dynamic_shadow.params.w);
        }
    }
    return mix(1.0, visibility / 9.0, smoothstep(0.0, 0.05, edge));
}''')
patch(p,"    let light = frame.ambient.rgb + frame.diffuse.rgb * max(dot(n, frame.light.xyz), 0.0);",
'''    let visibility = dynamic_visibility(in.world);
    let light = frame.ambient.rgb + frame.diffuse.rgb * max(dot(n, frame.light.xyz), 0.0) * visibility;''')
p=root/"crates/m2-render/tests/terrain.rs"
with p.open("a") as f:
    f.write('''

#[test]
fn kos_dynamic_model_shadows_follow_palette_and_alpha() {
    use m2_render::{Part, Vertex, TextureData, TerrainQuality};
    use m2_render::model::Draw;
    let gpu = gpu();
    let mut scene = top_down();
    scene.ambient = [0.2; 3];
    scene.diffuse = [0.8; 3];
    scene.light = Some(Vec3::new(1.0,0.0,1.0));
    // A horizontal skinned caster: its ground projection is 3000 cm west
    // of its visible footprint, so readback measures terrain, not the model.
    let vertex = |x,y| Vertex {
        position:[x,y,3000.0], normal:[0.0,0.0,1.0], uv:[0.5,0.5],
        joints:[0;4], weights:[1.0,0.0,0.0,0.0],
    };
    let part = Part {
        vertices:vec![vertex(12000.0,-12000.0),vertex(14000.0,-12000.0),
            vertex(14000.0,-14000.0),vertex(12000.0,-14000.0)],
        indices:vec![0,1,2,0,2,3],
        draws:vec![Draw{first:0,count:6,texture:Some(0)}],
        textures:vec![m2_formats::model::Texture::default()],
        ..Part::default()
    };
    for quality in [TerrainQuality::Balanced,TerrainQuality::High] {
        let renderer = Renderer::new_with_terrain_quality(&gpu, OFFSCREEN_FORMAT,
            gpu.sample_count(OFFSCREEN_FORMAT), quality).unwrap();
        let set = renderer.upload_layers(&gpu,&[solid([160,160,160,255])],3200.0).unwrap();
        let mesh = area(0,0,&HeightMap::flat(0));
        let ground = renderer.upload_area(&gpu,&mesh).unwrap();
        let target = Offscreen::new(&gpu,&renderer,128,128).unwrap();
        let opaque = renderer.upload(&gpu,&part,&[Some(TextureData::new(
            vec![RgbaImage::filled(2,2,[255,255,255,255]).unwrap()]).unwrap())]).unwrap();
        let transparent = renderer.upload(&gpu,&part,&[Some(TextureData::new(
            vec![RgbaImage::filled(2,2,[255,255,255,0]).unwrap()]).unwrap())]).unwrap();
        let render = |parts:&[&m2_render::GpuPart]| target.render_world(&gpu,&renderer,&scene,&World {
            terrain:Some(&set), areas:&[&ground], parts, ..World::default()
        }).unwrap();
        let plain = render(&[]);
        let shaded = render(&[&opaque]);
        let invisible = render(&[&transparent]);
        let original = plain.pixel(50,65).unwrap();
        let shadow = shaded.pixel(50,65).unwrap();
        assert!(near(invisible.pixel(50,65).unwrap(),original,2));
        assert!(near(shaded.pixel(20,65).unwrap(),plain.pixel(20,65).unwrap(),2));
        if quality == TerrainQuality::High {
            assert!(shadow[0]+20<original[0], "expected darker terrain: {shadow:?} {original:?}");
            renderer.set_palette(&gpu,&opaque,&[Mat4::from_translation(Vec3::new(4000.0,0.0,0.0))]);
            let moved = render(&[&opaque]);
            assert!(near(moved.pixel(50,65).unwrap(),original,2));
            assert!(moved.pixel(70,65).unwrap()[0]+20<plain.pixel(70,65).unwrap()[0]);
        } else {
            assert!(near(shadow,original,2));
        }
    }
    println!("KOS_DYNAMIC_MODEL_SHADOW_GPU_PASS");
}
''')
