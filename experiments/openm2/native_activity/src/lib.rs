//! NativeActivity qualification adapter. Uses upstream OpenM2 renderer, surface and
//! synthetic model fixture. No gameplay or production content is implemented here.
mod surface;
mod common;

use anyhow::Result;
use glam::Vec3;
use m2_formats::RgbaImage;
use m2_render::{Camera, GpuOptions, GpuPart, Part, Scene, TextureData};
use surface::Surface;
use winit::{
    application::ApplicationHandler,
    event::{TouchPhase, WindowEvent},
    event_loop::{ActiveEventLoop, EventLoop},
    platform::android::{activity::AndroidApp, EventLoopBuilderExtAndroid},
    window::WindowId,
};

#[derive(Default)]
struct Probe {
    state: Option<(Surface, GpuPart)>,
    touched: bool,
}

impl Probe {
    fn open(event_loop: &ActiveEventLoop) -> Result<(Surface, GpuPart)> {
        let surface = Surface::open(event_loop, "Kingdoms of Stone - native probe", (960,540), GpuOptions::default())?;
        let part = Part::from_model(&common::quad())?;
        let texture = TextureData::new(vec![RgbaImage::filled(2, 2, [200,100,50,255])?])?;
        let part = surface.renderer.upload(&surface.gpu, &part, &[Some(texture)])?;
        Ok((surface, part))
    }

    fn draw(&mut self) -> Result<()> {
        let Some((surface, part)) = &mut self.state else { return Ok(()) };
        let mut scene = Scene::new(Camera {
            target: Vec3::new(0.0,0.0,50.0),
            yaw: 0.0, pitch: 0.0,
            distance: 50.0 / (Camera::FOV_Y * 0.5).tan() * 2.0,
            fov_y: Camera::FOV_Y,
        });
        scene.background = if self.touched {[0.0,1.0,0.0,1.0]} else {[0.0,0.0,1.0,1.0]};
        scene.ambient = [1.0;3];
        scene.diffuse = [0.0;3];
        if let Some((frame, view)) = surface.frame()? {
            surface.renderer.draw(&surface.gpu, &surface.attachments, &view, &scene, &[part])?;
            surface.present(frame);
        }
        Ok(())
    }
}

impl ApplicationHandler for Probe {
    fn resumed(&mut self, event_loop: &ActiveEventLoop) {
        if self.state.is_some() { return; }
        match Self::open(event_loop) {
            Ok(state) => {
                self.state = Some(state);
                eprintln!("KOS_NATIVE_RESUMED");
                if let Err(e) = self.draw() { eprintln!("KOS_NATIVE_ERROR: {e}"); event_loop.exit(); }
                if let Some((surface,_)) = &self.state { surface.window.request_redraw(); }
            }
            Err(e) => { eprintln!("KOS_NATIVE_ERROR: {e}"); event_loop.exit(); }
        }
    }

    fn suspended(&mut self, _: &ActiveEventLoop) {
        // Android invalidates the native surface; drop GPU/window resources first.
        self.state = None;
        eprintln!("KOS_NATIVE_SUSPENDED");
    }

    fn window_event(&mut self, event_loop: &ActiveEventLoop, _: WindowId, event: WindowEvent) {
        match event {
            WindowEvent::CloseRequested => event_loop.exit(),
            WindowEvent::Resized(size) => {
                if let Some((surface,_)) = &mut self.state {
                    surface.resize(size);
                    surface.window.request_redraw();
                }
            }
            WindowEvent::Touch(t) if t.phase == TouchPhase::Started => {
                self.touched = !self.touched;
                eprintln!("KOS_NATIVE_TOUCH");
                if let Some((surface,_)) = &self.state { surface.window.request_redraw(); }
            }
            WindowEvent::RedrawRequested => {
                if let Err(e) = self.draw() { eprintln!("KOS_NATIVE_ERROR: {e}"); event_loop.exit(); }
            }
            _ => {}
        }
    }
}

#[unsafe(no_mangle)]
fn android_main(app: AndroidApp) {
    let result = EventLoop::builder().with_android_app(app).build()
        .and_then(|event_loop| event_loop.run_app(&mut Probe::default()));
    if let Err(e) = result { eprintln!("KOS_NATIVE_ERROR: {e}"); }
}
