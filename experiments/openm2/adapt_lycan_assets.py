"""Add the documented classic Lycan source identity to the existing asset importer.

No gameplay/class-stat/protocol changes. This is asset discovery and identity only.
"""
from pathlib import Path
import sys
root = Path(sys.argv[1])
def patch(path, old, new):
    p = root / path
    text = p.read_text()
    assert text.count(old) == 1, (path, old)
    p.write_text(text.replace(old, new, 1))
patch("crates/m2-assets/src/actor.rs",
      '        7 => b"shaman_m.msm",\n        _ => return None,',
      '        7 => b"shaman_m.msm",\n        8 => b"wolfman_m.msm", // documented classic Lycan asset identity\n        _ => return None,')
patch("crates/m2-cli/src/assets.rs",
      'let players: Vec<(u16, Vec<u8>)> = (0..8)',
      'let players: Vec<(u16, Vec<u8>)> = (0..=8)')
# The historical test of the original eight identities is preserved.
patch("crates/m2-assets/tests/actor.rs",
      '    assert_eq!(player_script(8), None);',
      '    assert_eq!(player_script(8), Some(b"wolfman_m.msm".as_slice()));\n    assert_eq!(player_script(9), None);')
