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
    // The local installer holds this lock from before activation until
    // destination readback. A retained lock signals uncertain recovery.
    // Fail closed on any existing entry (including a dangling symlink)
    // or an unexpected metadata error; never clean up from the runtime.
    match std::fs::symlink_metadata(root.join("kos-install-lock")) {
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => {}
        Ok(_) => {
            eprintln!("KOS_REFERENCE_INSTALL_RECOVERY_REQUIRED");
            anyhow::bail!("local content installation or recovery in progress");
        }
        Err(error) => {
            eprintln!("KOS_REFERENCE_INSTALL_RECOVERY_REQUIRED");
            return Err(error).context("cannot verify local installation gate");
        }
    }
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
    if !args.iter().any(|a| a == "--settings" || a.starts_with("--settings=")) {
        argv.push("--settings".to_owned());
        argv.push(root.join("settings.toml").to_string_lossy().into_owned());
    }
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
    s=one(s,"        cursor: None,\n        pressed_at: None,","        cursor: None,\n        #[cfg(target_os = \"android\")]\n        touch_id: None,\n        #[cfg(target_os = \"android\")]\n        touch_primary: None,\n        #[cfg(target_os = \"android\")]\n        touch_secondary: None,\n        #[cfg(target_os = \"android\")]\n        touch_orbit: false,\n        #[cfg(target_os = \"android\")]\n        touch_pinch: false,\n        pressed_at: None,")
    s=one(s,"    cursor: Option<PhysicalPosition<f64>>,\n    /// Where the left button","    cursor: Option<PhysicalPosition<f64>>,\n    #[cfg(target_os = \"android\")]\n    touch_id: Option<u64>,\n    #[cfg(target_os = \"android\")]\n    touch_primary: Option<PhysicalPosition<f64>>,\n    #[cfg(target_os = \"android\")]\n    touch_secondary: Option<(u64, PhysicalPosition<f64>)>,\n    #[cfg(target_os = \"android\")]\n    touch_orbit: bool,\n    #[cfg(target_os = \"android\")]\n    touch_pinch: bool,\n    /// Where the left button")
    s=one(s,'            self.title = title;\n        }','''            #[cfg(target_os = "android")]
            {
                eprintln!("KOS_REFERENCE_SCREEN: {}", self.client.title);
                if self.in_game() {
                    let ui=&self.client.interface.ui;
                    for id in ["auto.open","auto.hunt","auto.loot","auto.mode","auto.browse",
                        "auto.row0","auto.done","auto.stop","auto.close"] {
                        if let Some(r)=ui.rect(id) {
                            eprintln!("KOS_AUTO_UI_RECT {id} {} {} {} {}",r.x,r.y,r.w,r.h);
                        }
                    }
                }
            }
            self.title = title;
        }''')
    s=one(s,"    fn window_event(&mut self, event_loop: &ActiveEventLoop, _id: WindowId, event: WindowEvent) {",'''    #[cfg(target_os = "android")]
    fn suspended(&mut self, _: &ActiveEventLoop) {
        self.touch_id = None;
        self.touch_primary = None;
        self.touch_secondary = None;
        self.touch_orbit = false;
        self.touch_pinch = false;
        self.pressed_at = None;
        self.turning = false;
        self.cursor = None;
        self.client.interface.ui.pointer_left();
        self.client.interface.ui.release();
        if self.client.game.auto_farm.active() {
            self.client.game.cancel_auto_farm();
            if let Some(connection) = &self.client.connection { connection.remote.send(Command::Stop); }
        }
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
                // Primary pointer retains the normal UI, item drag and target
                // path. Only an unclaimed world-ground drag becomes an orbit.
                // A second world finger rotates the camera independently;
                // two fingers on the ground additionally pinch to zoom.
                let scale=f64::from(self.client.interface.ui.scale()).max(0.5);
                match t.phase {
                    TouchPhase::Started if self.touch_id.is_none() => {
                        self.touch_id = Some(t.id);
                        self.touch_primary=Some(t.location);
                        self.touch_orbit=false;
                        self.touch_pinch=false;
                        self.window_event(event_loop, _id, WindowEvent::CursorMoved {
                            device_id: t.device_id, position: t.location,
                        });
                        self.window_event(event_loop, _id, WindowEvent::MouseInput {
                            device_id: t.device_id, state: ElementState::Pressed, button: MouseButton::Left,
                        });
                        eprintln!("KOS_REFERENCE_TOUCH");
                    }
                    TouchPhase::Started if self.touch_secondary.is_none()
                        && self.in_game() && !self.client.interface.ui.is_over(t.location.x as f32,t.location.y as f32) => {
                        self.touch_secondary=Some((t.id,t.location));
                        if self.pressed_at.is_some() || self.touch_orbit {
                            self.touch_pinch=true;
                            self.touch_orbit=true;
                            self.pressed_at=None;
                        }
                    }
                    TouchPhase::Moved if self.touch_id == Some(t.id) => {
                        let old=self.touch_primary.replace(t.location);
                        let mut delta=None;
                        if let Some(old)=old {
                            if self.touch_pinch && let Some((_,b))=self.touch_secondary {
                                delta=Some(kos_camera_pinch(old,b,t.location,b,scale));
                            } else if self.in_game() && (self.touch_orbit ||
                                self.pressed_at.is_some_and(|down|
                                    (down.x-t.location.x).hypot(down.y-t.location.y)>CLICK_SLOP*scale)) {
                                // Once a drag is recognized, release cannot walk.
                                let from=if self.touch_orbit { old } else { self.pressed_at.unwrap_or(old) };
                                self.pressed_at=None;
                                if !self.touch_orbit {
                                    let camera=&self.client.game.camera;
                                    eprintln!("KOS_ANDROID_CAMERA_ORBIT_BEGIN yaw={} pitch={}",camera.yaw,camera.pitch);
                                }
                                self.touch_orbit=true;
                                let (yaw,pitch)=kos_camera_drag(from,t.location,scale);
                                delta=Some((yaw,pitch,1.0));
                            }
                        }
                        if let Some((yaw,pitch,zoom))=delta {
                            let camera=&mut self.client.game.camera;
                            camera.yaw+=yaw;
                            camera.pitch=(camera.pitch+pitch).clamp(0.05,1.5);
                            camera.distance=(camera.distance*zoom).clamp(300.0,10_000.0);
                        }
                        self.window_event(event_loop, _id, WindowEvent::CursorMoved {
                            device_id: t.device_id, position: t.location,
                        });
                    }
                    TouchPhase::Moved if self.touch_secondary.is_some_and(|(id,_)|id==t.id) => {
                        if let Some((_,old))=self.touch_secondary.replace((t.id,t.location)) {
                            let (yaw,pitch,zoom)=if self.touch_pinch
                                && let Some(a)=self.touch_primary {
                                kos_camera_pinch(a,old,a,t.location,scale)
                            } else {
                                let (yaw,pitch)=kos_camera_drag(old,t.location,scale);
                                (yaw,pitch,1.0)
                            };
                            let camera=&mut self.client.game.camera;
                            camera.yaw+=yaw;
                            camera.pitch=(camera.pitch+pitch).clamp(0.05,1.5);
                            camera.distance=(camera.distance*zoom).clamp(300.0,10_000.0);
                        }
                    }
                    TouchPhase::Ended if self.touch_id == Some(t.id) => {
                        self.touch_id = None;
                        self.touch_primary=None;
                        self.touch_secondary=None;
                        self.touch_pinch=false;
                        if self.touch_orbit {
                            let camera=&self.client.game.camera;
                            eprintln!("KOS_ANDROID_CAMERA_ORBIT_RELEASE yaw={} pitch={}",camera.yaw,camera.pitch);
                            self.touch_orbit=false;
                            self.pressed_at=None;
                            self.cursor=None;
                            self.client.interface.ui.pointer_left();
                            self.client.interface.ui.release();
                            self.client.game.fighter.button_up();
                        } else {
                            self.window_event(event_loop, _id, WindowEvent::CursorMoved {
                                device_id: t.device_id, position: t.location,
                            });
                            self.window_event(event_loop, _id, WindowEvent::MouseInput {
                                device_id: t.device_id, state: ElementState::Released, button: MouseButton::Left,
                            });
                        }
                    }
                    TouchPhase::Cancelled if self.touch_id == Some(t.id) => {
                        self.touch_id = None;
                        self.touch_primary=None;
                        self.touch_secondary=None;
                        self.touch_pinch=false;
                        self.touch_orbit=false;
                        self.pressed_at = None;
                        self.cursor=None;
                        self.client.interface.ui.pointer_left();
                        self.client.interface.ui.release();
                        self.client.game.fighter.button_up();
                    }
                    TouchPhase::Ended | TouchPhase::Cancelled if self.touch_secondary.is_some_and(|(id,_)|id==t.id) => {
                        self.touch_secondary=None;
                        self.touch_pinch=false;
                    }
                    _ => {}
                }
            }
            WindowEvent::CloseRequested => event_loop.exit(),''')
    s=one(s,"                self.held = ModifiersState::empty();",'''                #[cfg(target_os = "android")]
                {
                    self.touch_id=None;
                    self.touch_primary=None;
                    self.touch_secondary=None;
                    self.touch_orbit=false;
                    self.touch_pinch=false;
                    self.pressed_at=None;
                    self.cursor=None;
                    self.client.interface.ui.pointer_left();
                    self.client.interface.ui.release();
                }
                self.held = ModifiersState::empty();''')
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
    "        let renderer = Renderer::new_with_terrain_quality(&gpu, format, gpu.sample_count(format), terrain_quality)?;",
    """        #[cfg(not(target_os = "android"))]
        let samples = gpu.sample_count(format);
        #[cfg(target_os = "android")]
        let samples = 1;
        let renderer = Renderer::new_with_terrain_quality(&gpu, format, samples, terrain_quality)?;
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

