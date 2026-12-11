"""Extend pinned upstream effect tests with the KOS original-format qualification."""
from pathlib import Path
import sys
root, script = map(Path, sys.argv[1:])
target = root / 'crates/m2-cli/tests/effects.rs'
original = target.read_text()
assert 'fn view_effect_draws_the_particles_and_the_mesh()' in original
assert 'fn kos_native_external_effect_textures_match_decoded_png()' not in original
target.write_text(original + '\n' + script.read_text())
