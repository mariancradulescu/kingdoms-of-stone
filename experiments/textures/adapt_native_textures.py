"""Attach source-container restoration to the existing native model load seam."""
from pathlib import Path
import shutil
import sys

root, scripts = map(Path, sys.argv[1:])
p = root / "crates/m2-cli/src/main.rs"
s = p.read_text()
assert s.count("mod view;") == 1
p.write_text(s.replace("mod view;", "mod view;\nmod kos_texture_sidecars;", 1))
p = root / "crates/m2-cli/src/view.rs"
s = p.read_text()
old = '        let model = gltf.model(0).with_context(|| format!("reading {path}"))?;'
assert s.count(old) == 1
new = '''        let mut model = gltf.model(0).with_context(|| format!("reading {path}"))?;
        let source_textures = crate::kos_texture_sidecars::restore(&bytes, &gltf, &mut model, |relative| {
            let candidate = files.texture_candidates(path, relative.as_bytes()).into_iter()
                .next().context("native source texture path")?;
            if matches!(files, Files::Disk) {
                let metadata = std::fs::symlink_metadata(&candidate)?;
                anyhow::ensure!(!metadata.file_type().is_symlink(), "native source texture is a symlink");
            }
            files.read(&candidate)
        })?;
        if !source_textures.is_empty() {
            eprintln!("KOS_NATIVE_SOURCE_TEXTURES={}", serde_json::to_string(&source_textures)?);
        }'''
p.write_text(s.replace(old, new, 1))
shutil.copyfile(scripts / "kos_texture_sidecars.rs", root / "crates/m2-cli/src/kos_texture_sidecars.rs")
examples = root / "crates/m2-cli/examples"
examples.mkdir(exist_ok=True)
shutil.copyfile(scripts / "texture_bridge.rs", examples / "kos_texture_bridge.rs")
