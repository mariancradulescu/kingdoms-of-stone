"""Scoped, reversible platform adaptation of pinned OpenM2 (MIT/Apache-2.0).

Retain desktop behavior. Reuse clipawl's Android ClipboardManager implementation,
not a simulated clipboard. Applied only to CI scratch source, never upstream.
"""
import json
from pathlib import Path
import sys


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"source boundary changed: {old}")
    return text.replace(old, new, 1)


def adapt(root, backend):
    manifest = root / "crates/m2-cli/Cargo.toml"
    source = root / "crates/m2-cli/src/clipboard.rs"
    m = replace_once(manifest.read_text(), "arboard.workspace = true\n", "")
    target = (
        '[target.\'cfg(not(target_os = "android"))\'.dependencies]\n'
        'arboard.workspace = true\n\n'
        '[target.\'cfg(target_os = "android")\'.dependencies]\n'
        f'clipawl = {{ path = {json.dumps(str(backend))}, default-features = false, features = ["tokio"] }}\n\n'
    )
    m = replace_once(m, "[dev-dependencies]", target + "[dev-dependencies]")
    s = source.read_text()
    s = replace_once(
        s, "#[derive(Default)]\npub(crate) struct Clipboard(Option<arboard::Clipboard>);",
        '#[cfg(not(target_os = "android"))]\n#[derive(Default)]\npub(crate) struct Clipboard(Option<arboard::Clipboard>);',
    )
    s = replace_once(s, "impl Clipboard {", '#[cfg(not(target_os = "android"))]\nimpl Clipboard {')
    android = '''
// Android uses clipawl 0.4.1 (MIT OR Apache-2.0), pinned in the qualification workflow.
// Call only for an explicit clipboard shortcut in the focused field.
// Never log clipboard contents; Android's focus/privacy restriction remains intact.
#[cfg(target_os = "android")]
#[derive(Default)]
pub(crate) struct Clipboard;

#[cfg(target_os = "android")]
impl Clipboard {
    pub(crate) fn apply(&mut self, shortcut: Shortcut, ui: &mut Ui) -> Option<String> {
        match shortcut {
            Shortcut::Paste => match clipawl::blocking::read() {
                Ok(text) => {
                    if !text.is_empty() {
                        ui.paste(&text);
                    }
                    None
                }
                Err(_) => Some("Android clipboard read failed".to_owned()),
            },
            Shortcut::Copy => {
                let text = ui.copy().filter(|text| !text.is_empty())?;
                clipawl::blocking::write(&text)
                    .err()
                    .map(|_| "Android clipboard write failed".to_owned())
            }
        }
    }
}

'''
    s = replace_once(s, "#[cfg(test)]\nmod tests", android + "#[cfg(test)]\nmod tests")
    manifest.write_text(m)
    source.write_text(s)


if __name__ == "__main__":
    adapt(Path(sys.argv[1]), Path(sys.argv[2]).resolve())
