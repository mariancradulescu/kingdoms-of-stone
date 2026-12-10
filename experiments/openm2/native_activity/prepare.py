"""Reuse exact licensed OpenM2 Surface and synthetic model fixture in scratch tree."""
import shutil
import sys
from pathlib import Path

root, src = Path(sys.argv[1]), Path(sys.argv[2])
dst = root / "crates/kos-native-probe"
shutil.copytree(src, dst, ignore=shutil.ignore_patterns("prepare.py", "AndroidManifest.xml"))
window = (root / "crates/m2-cli/src/window.rs").read_text()
start = window.index("/// A window and what draws into it.")
end = window.index("/// What exists once the model window is open.", start)
surface = window[start:end]
old = '''let instance =
            wgpu::Instance::new(wgpu::InstanceDescriptor::new_with_display_handle_from_env(
                Box::new(event_loop.owned_display_handle()),
            ));'''
new = '''let mut descriptor = wgpu::InstanceDescriptor::new_with_display_handle_from_env(
                Box::new(event_loop.owned_display_handle()),
            );
        descriptor.backends = wgpu::Backends::GL;
        let instance = wgpu::Instance::new(descriptor);'''
assert surface.count(old) == 1
surface = surface.replace(old, new)
header = '''// Adapted from OpenM2, revision 6f6e5710d56439c2212725105d856aef410d007b.
// MIT OR Apache-2.0. See upstream LICENSE-MIT and LICENSE-APACHE.
use std::sync::Arc;
use anyhow::{Result, anyhow};
use m2_render::{Gpu, GpuOptions, Renderer, WindowSurface};
use m2_render::renderer::Attachments;
use winit::{dpi::{LogicalSize, PhysicalSize}, event_loop::ActiveEventLoop, window::Window};

'''
(dst / "src/surface.rs").write_text(header + surface)
shutil.copyfile(root / "crates/m2-render/tests/common/mod.rs", dst / "src/common.rs")
