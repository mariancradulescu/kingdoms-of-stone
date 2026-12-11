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
    let args: Vec<String> = serde_json::from_slice(&raw)?;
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
        { descriptor.backends = wgpu::Backends::GL; }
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
