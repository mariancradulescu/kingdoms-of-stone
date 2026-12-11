"""Adapt the existing OpenM2 graphical play path, not game mechanics or art.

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

patch("crates/m2-cli/Cargo.toml",lambda s:one(s,"[dependencies]",'''[lib]
name = "m2_cli"
path = "src/android_lib.rs"
crate-type = ["rlib"]

[dependencies]'''))

main=(cli/"src/main.rs").read_text()
shared='''
#[cfg(target_os = "android")]
thread_local! {
    static ANDROID_APP: std::cell::RefCell<Option<winit::platform::android::activity::AndroidApp>> =
        const { std::cell::RefCell::new(None) };
    static ANDROID_BACKEND: std::cell::Cell<wgpu::Backends> =
        const { std::cell::Cell::new(wgpu::Backends::VULKAN) };
}

#[cfg(target_os = "android")]
pub(crate) fn android_backends() -> wgpu::Backends {
    ANDROID_BACKEND.with(|slot| slot.get())
}

#[cfg(target_os = "android")]
pub(crate) fn take_android_app() -> Option<winit::platform::android::activity::AndroidApp> {
    ANDROID_APP.with(|slot| slot.borrow_mut().take())
}
'''
(cli/"src/main.rs").write_text(main+shared)
entry='''
/// Safe native Activity entry, called by the separate platform export crate.
pub fn android_entry(app: winit::platform::android::activity::AndroidApp) {
    eprintln!("KOS_REFERENCE_NATIVE_ENTRY");
    if let Err(error) = android_play(app) {
        eprintln!("KOS_REFERENCE_NATIVE_ERROR: {error:#}");
    }
}

fn android_play(app: winit::platform::android::activity::AndroidApp) -> Result<()> {
    use anyhow::Context as _;
    let root = app.internal_data_path().context("missing app-private directory")?;
    let assets = root.join("assets");
    // This checks availability, not commercial rights or proven fidelity.
    // No embedded or substitute art and no implicit connection to an external server.
    if !assets.join("assets.toml").is_file() {
        eprintln!("KOS_REFERENCE_CONTENT_REQUIRED");
        anyhow::bail!("authorized local reference asset folder required");
    }
    let raw = std::fs::read(root.join("launch.json")).context("local launch configuration required")?;
    let mut args: Vec<String> = serde_json::from_slice(&raw)?;
    // Native Vulkan is the default. GLES remains an explicit alternative
    // for devices lacking a compatible Vulkan implementation.
    if let Some(at) = args.iter().position(|a| a == "--android-backend") {
        if at + 1 >= args.len() { anyhow::bail!("missing Android backend"); }
        let backend = match args[at+1].as_str() {
            "vulkan" => wgpu::Backends::VULKAN,
            "gles" => wgpu::Backends::GL,
            _ => anyhow::bail!("Android backend must be vulkan or gles"),
        };
        args.drain(at..at+2);
        ANDROID_BACKEND.with(|slot| slot.set(backend));
    }
    let mut argv = vec!["openm2".to_owned(), "play".to_owned(), "--assets".to_owned(),
                        assets.to_string_lossy().into_owned()];
    argv.extend(args);
    let parsed = Cli::try_parse_from(argv)?;
    match &parsed.command {
        Command::Play(_) => {}
        _ => anyhow::bail!("only graphical play is allowed"),
    }
    ANDROID_APP.with(|slot| *slot.borrow_mut() = Some(app));
    init_logging();
    if run(parsed)? != ExitCode::SUCCESS { anyhow::bail!("play failed"); }
    Ok(())
}
'''
# Preserve module scope and all original CLI/game functions. The binary path is
# still present for desktop; library target is Android-only.
(cli/"src/android_lib.rs").write_text('#![cfg(target_os = "android")]\n'+main+shared+entry)

# Isolate the mandatory external symbol from the game crate, preserving its
# workspace forbid(unsafe_code). Only this platform shim allows the symbol
# attribute mandated by android-activity. No unsafe blocks or unsafe functions.
wrapper=root/"crates/kos-reference-native"
(wrapper/"src").mkdir(parents=True)
(wrapper/"Cargo.toml").write_text('''[package]
name = "kos-reference-native"
version = "0.0.1"
edition.workspace = true
license = "MIT OR Apache-2.0"
publish = false

[lib]
name = "kos_reference_client"
crate-type = ["cdylib"]

[dependencies]
m2-cli = { path = "../m2-cli" }
winit = { workspace = true, features = ["android-native-activity"] }

[lints.rust]
unsafe_code = "deny"
''')
(wrapper/"src/lib.rs").write_text('''#![cfg(target_os = "android")]
use winit::platform::android::activity::AndroidApp;

// SAFETY: exactly one android_main symbol in this cdylib; the documented
// android-activity ABI invokes this Rust function with its own AndroidApp.
// The game crate still forbids unsafe code; no raw pointers or unsafe calls.
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: AndroidApp) {
    m2_cli::android_entry(app);
}
''')

def play(s):
    s=one(s,'    let event_loop = EventLoop::new().context("opening a window")?;','''    #[cfg(not(target_os = "android"))]
    let event_loop = EventLoop::new().context("opening a window")?;
    #[cfg(target_os = "android")]
    let event_loop = {
        use winit::platform::android::EventLoopBuilderExtAndroid;
        let app = crate::take_android_app().context("Android Activity required for graphical play")?;
        EventLoop::builder().with_android_app(app).build().context("opening Android window")?
    };''')
    s=one(s,"        cursor: None,\n        pressed_at: None,","        cursor: None,\n        #[cfg(target_os = \"android\")]\n        touch_id: None,\n        pressed_at: None,")
    s=one(s,"    cursor: Option<PhysicalPosition<f64>>,\n    /// Where the left button","    cursor: Option<PhysicalPosition<f64>>,\n    #[cfg(target_os = \"android\")]\n    touch_id: Option<u64>,\n    /// Where the left button")
    s=one(s,'            self.title = title;\n        }','''            #[cfg(target_os = "android")]
            eprintln!("KOS_REFERENCE_SCREEN: {}", self.client.title);
            self.title = title;
        }''')
    s=one(s,"    fn window_event(&mut self, event_loop: &ActiveEventLoop, _id: WindowId, event: WindowEvent) {",'''    #[cfg(target_os = "android")]
    fn suspended(&mut self, _: &ActiveEventLoop) {
        self.touch_id = None;
        self.pressed_at = None;
        self.turning = false;
        self.client.interface.ui.release();
        self.client.game.fighter.key_up();
        self.client.game.fighter.button_up();
        self.client.game.steering.release_all();
        self.client.drawn = Drawn::default();
        self.client.showcase = Showcase::default();
        self.client.game.map = None;
        self.client.loading_drawn = false;
        self.client.interface.detach_gpu();
        self.surface = None;
        self.last_frame = None;
        self.title.clear();
        eprintln!("KOS_REFERENCE_SUSPENDED");
    }

    fn window_event(&mut self, event_loop: &ActiveEventLoop, _id: WindowId, event: WindowEvent) {''')
    s=one(s,"        match event {\n            WindowEvent::CloseRequested => event_loop.exit(),",'''        match event {
            #[cfg(target_os = "android")]
            WindowEvent::Touch(t) => {
                use winit::event::TouchPhase;
                // Single-finger tap/drag uses the existing UI and world hit
                // testing. Multitouch camera/joystick/IME are separate gates.
                match t.phase {
                    TouchPhase::Started if self.touch_id.is_none() => {
                        self.touch_id = Some(t.id);
                        self.window_event(event_loop, _id, WindowEvent::CursorMoved {
                            device_id: t.device_id, position: t.location,
                        });
                        self.window_event(event_loop, _id, WindowEvent::MouseInput {
                            device_id: t.device_id, state: ElementState::Pressed, button: MouseButton::Left,
                        });
                        eprintln!("KOS_REFERENCE_TOUCH");
                    }
                    TouchPhase::Moved if self.touch_id == Some(t.id) => {
                        self.window_event(event_loop, _id, WindowEvent::CursorMoved {
                            device_id: t.device_id, position: t.location,
                        });
                    }
                    TouchPhase::Ended if self.touch_id == Some(t.id) => {
                        self.touch_id = None;
                        self.window_event(event_loop, _id, WindowEvent::CursorMoved {
                            device_id: t.device_id, position: t.location,
                        });
                        self.window_event(event_loop, _id, WindowEvent::MouseInput {
                            device_id: t.device_id, state: ElementState::Released, button: MouseButton::Left,
                        });
                    }
                    TouchPhase::Cancelled if self.touch_id == Some(t.id) => {
                        self.touch_id = None;
                        self.pressed_at = None;
                        self.client.interface.ui.release();
                        self.client.game.fighter.button_up();
                    }
                    _ => {}
                }
            }
            WindowEvent::CloseRequested => event_loop.exit(),''')
    return s
patch("crates/m2-cli/src/play.rs",play)
patch("crates/m2-cli/src/screens.rs",lambda s:one(s,"    /// Shows `logo`, the game's own",'''    #[cfg(target_os = "android")]
    pub fn detach_gpu(&mut self) {
        self.gpu = None;
    }

    /// Shows `logo`, the game's own'''))
patch("crates/m2-cli/src/window.rs",lambda s:one(s,'''        let instance =
            wgpu::Instance::new(wgpu::InstanceDescriptor::new_with_display_handle_from_env(
                Box::new(event_loop.owned_display_handle()),
            ));''','''        let mut descriptor = wgpu::InstanceDescriptor::new_with_display_handle_from_env(
            Box::new(event_loop.owned_display_handle()),
        );
        #[cfg(target_os = "android")]
        {
            descriptor.backends = crate::android_backends();
            // The Android emulator SwiftShader SPIR-V parser predates
            // SourceLanguage WGSL (10). wgpu-hal 30.0.1 emits Naga DEBUG
            // metadata when InstanceFlags::DEBUG is set. Remove only
            // non-semantic shader debug info for native Vulkan.
            if descriptor.backends == wgpu::Backends::VULKAN {
                descriptor.flags.remove(wgpu::InstanceFlags::DEBUG);
                eprintln!("KOS_ANDROID_VULKAN_SHADER_DEBUG_METADATA_OFF");
            }
        }
        let instance = wgpu::Instance::new(descriptor);'''))

# Android GLES emulator advertised a multisample configuration that produced
# incomplete depth framebuffer attachments (GL 0x506 in run 48753243264).
# Use the conservative single-sample surface path on Android only; do not
# change shaders, textures, depth format or desktop rendering. Requalify.
patch("crates/m2-cli/src/window.rs",lambda s:one(s,
    "        let renderer = Renderer::new(&gpu, format, gpu.sample_count(format))?;",
    """        #[cfg(not(target_os = "android"))]
        let samples = gpu.sample_count(format);
        #[cfg(target_os = "android")]
        let samples = 1;
        let renderer = Renderer::new(&gpu, format, samples)?;
        #[cfg(target_os = "android")]
        eprintln!("KOS_ANDROID_SURFACE_SAMPLES={samples}");"""))

# Native app must not try to foreground itself on a desktop-style sign-in
# callback. Android's system controls task foreground and resume.
patch("crates/m2-cli/src/play.rs",lambda s:one(s,
    "        if std::mem::take(&mut self.client.come_back) {",
    """        let come_back = std::mem::take(&mut self.client.come_back);
        #[cfg(not(target_os = "android"))]
        if come_back {
            // Desktop-only focus request is preserved below."""))
# Record successful present once per newly attached surface, not once per title
# or log line. This distinguishes surface recovery from server-only readiness.
patch("crates/m2-cli/src/play.rs",lambda s:one(s,
    "        surface.present(frame);\n        let come_back",
    """        surface.present(frame);
        #[cfg(target_os = "android")]
        if self.title.is_empty() {
            eprintln!("KOS_ANDROID_FIRST_PRESENT");
        }
        let come_back"""))
# The desktop focus flag is intentionally discarded on Android.
patch("crates/m2-cli/src/play.rs",lambda s:one(s,
    "        let come_back = std::mem::take(&mut self.client.come_back);",
    "        let _come_back = std::mem::take(&mut self.client.come_back);"))
patch("crates/m2-cli/src/play.rs",lambda s:one(s,
    "        if come_back {",
    "        if _come_back {"))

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
