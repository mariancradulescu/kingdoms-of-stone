"""Adapt gamma-space surface selection to actual GPU capabilities.

Applied only in a scratch checkout of exact licensed upstream source. No game
files bundled. Missing locally authorized reference assets must fail closed.
"""
from pathlib import Path
import sys

root=Path(sys.argv[1])
cli=root/"crates/m2-cli"

def one(s,a,b):
    if s.count(a)!=1: raise RuntimeError(f"source boundary changed: {a[:160]}")
    return s.replace(a,b,1)

def patch(path,fn):
    p=root/path
    p.write_text(fn(p.read_text()))

# Vulkan run 48760935285 reached Surface::configure but did not support
# SURFACE_VIEW_FORMATS. Preserve the renderer's original gamma-space UNORM
# path without requesting an unsupported alternate view.
patch("crates/m2-render/src/surface.rs",lambda s:one(s,
'''        let format = config.format.remove_srgb_suffix();
        if format != config.format {
            config.view_formats = vec![format];
        }''',
'''        let caps = surface.get_capabilities(&gpu.adapter);
        let alternate = gpu.adapter.get_downlevel_capabilities().flags
            .contains(wgpu::DownlevelFlags::SURFACE_VIEW_FORMATS);
        let (surface_format, format) = choose_gamma_surface(config.format, &caps.formats, alternate)
            .ok_or_else(|| RenderError::Surface(format!(
                "no gamma-space UNORM surface on {}; formats {:?}; alternate views {alternate}",
                gpu.adapter_name(), caps.formats
            )))?;
        config.format = surface_format;
        config.view_formats.clear();
        if format != surface_format {
            config.view_formats.push(format);
        }
        #[cfg(target_os = "android")]
        eprintln!("KOS_ANDROID_SURFACE_FORMAT surface={surface_format:?} view={format:?} alternate_views={alternate}");'''))
patch("crates/m2-render/src/surface.rs",lambda s:one(s,
'''        surface.configure(&gpu.device, &config);
        Ok(Self {''',
'''        surface.configure(&gpu.device, &config);
        gpu.check("configuring the window surface")?;
        Ok(Self {'''))
patch("crates/m2-render/src/surface.rs",lambda s:one(s,
'''/// A configured window surface.''',
'''/// Keep the same gamma-space shader and texture semantics. On devices
/// without alternate views, use an advertised UNORM surface directly.
fn choose_gamma_surface(
    preferred: wgpu::TextureFormat,
    formats: &[wgpu::TextureFormat],
    alternate: bool,
) -> Option<(wgpu::TextureFormat, wgpu::TextureFormat)> {
    use wgpu::TextureFormat::{Bgra8Unorm, Rgba8Unorm};
    let linear = preferred.remove_srgb_suffix();
    if linear == preferred || alternate {
        return Some((preferred, linear));
    }
    if formats.contains(&linear) {
        return Some((linear, linear));
    }
    [Bgra8Unorm, Rgba8Unorm].into_iter()
        .find(|f| formats.contains(f)).map(|f| (f, f))
}

/// A configured window surface.'''))
path=root/"crates/m2-render/src/surface.rs"
path.write_text(path.read_text()+'''
#[cfg(test)]
mod kos_surface_tests {
    use super::*;
    use wgpu::TextureFormat::*;
    #[test]
    fn gamma_surface_respects_downlevel_capabilities() {
        let formats=[Bgra8UnormSrgb,Bgra8Unorm,Rgba8Unorm];
        assert_eq!(choose_gamma_surface(Bgra8UnormSrgb,&formats,true),
            Some((Bgra8UnormSrgb,Bgra8Unorm)));
        assert_eq!(choose_gamma_surface(Bgra8UnormSrgb,&formats,false),
            Some((Bgra8Unorm,Bgra8Unorm)));
        assert_eq!(choose_gamma_surface(Bgra8UnormSrgb,&[Bgra8UnormSrgb,Rgba8Unorm],false),
            Some((Rgba8Unorm,Rgba8Unorm)));
        assert_eq!(choose_gamma_surface(Rgba8Unorm,&[Rgba8Unorm],false),
            Some((Rgba8Unorm,Rgba8Unorm)));
        assert_eq!(choose_gamma_surface(Bgra8UnormSrgb,&[Bgra8UnormSrgb],false),None);
        println!("KOS_GAMMA_SURFACE_CAPABILITY_PASS");
    }
}
''')
