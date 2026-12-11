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
        let (source_textures, source_images) = crate::kos_texture_sidecars::restore(&bytes, &gltf, &mut model, |relative| {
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
s = p.read_text()
old = '        let mut images = BTreeMap::new();'
assert s.count(old) == 1
s = s.replace(old, '        let mut images = source_images;', 1)
old = '        for image in model.textures.iter().filter_map(|t: &Texture| t.embedded) {'
assert s.count(old) == 1
s = s.replace(old, old + '\n            if images.contains_key(&image) { continue; }', 1)
old = '''            if let (Some(bytes), None) = (stored, replacement) {
                match TextureData::from_png(bytes) {'''
assert s.count(old) == 1
s = s.replace(old, '''            if let Some(bytes) = stored
                && replacement.is_none_or(|replacement| !files.exists(replacement)) {
                if let Some(replacement) = replacement {
                    notes.push(format!("texture not found: {replacement} (instead of {shown}); using embedded source"));
                }
                match crate::kos_texture_sidecars::decode_embedded(&shown, bytes) {''', 1)
old = '    } else if lower.ends_with(".png") {\n        Ok(TextureData::from_png(&bytes)?)'
assert s.count(old) == 1
s = s.replace(old, '    } else if lower.ends_with(".jpg") || lower.ends_with(".jpeg") {\n        crate::kos_texture_sidecars::decode_embedded(&lower, &bytes)\n' + old, 1)
p.write_text(s)
shutil.copyfile(scripts / "kos_texture_sidecars.rs", root / "crates/m2-cli/src/kos_texture_sidecars.rs")
examples = root / "crates/m2-cli/examples"
examples.mkdir(exist_ok=True)
shutil.copyfile(scripts / "texture_bridge.rs", examples / "kos_texture_bridge.rs")

# The world and effect viewer share EffectLibrary. Keep embedded GLB PNG
# handling unchanged; use the qualified original-container decoder only
# for explicitly referenced external asset files.
p = root / "crates/m2-cli/src/effects.rs"
s = p.read_text()
old = '''            .and_then(|png| Ok(TextureData::from_png(&png)?));'''
assert s.count(old) == 1
s = s.replace(old, '''            .and_then(|bytes| crate::kos_texture_sidecars::decode_embedded(path, &bytes));''', 1)
p.write_text(s)
