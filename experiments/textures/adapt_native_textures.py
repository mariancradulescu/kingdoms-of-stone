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

# Opt-in source preservation for the effect importer only. Other asset
# classes and the existing default PNG import remain unchanged.
p = root / "crates/m2-cli/src/assets.rs"
s = p.read_text()
def replace_once(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)
replace_once('    effects: Vec<String>,\n', '''    effects: Vec<String>,
    /// Retain the selected original effect texture files (native client mode).
    #[arg(long)]
    preserve_effect_sources: bool,
''')
replace_once("    vfs: &'a Vfs,\n    out: PathBuf,", "    vfs: &'a Vfs,\n    preserve_effect_sources: bool,\n    out: PathBuf,")
replace_once("        vfs: &vfs,\n        out: args.out.clone(),", "        vfs: &vfs,\n        preserve_effect_sources: args.preserve_effect_sources,\n        out: args.out.clone(),")
replace_once('            .or_else(|| first(&[b".jpg"]))', '            .or_else(|| first(&[b".jpg", b".jpeg"]))')
replace_once('        let file = EffectFile::from_effect(&data, sounds.as_ref(), &mut refs);', '''        let file = EffectFile::from_effect(&data, sounds.as_ref(), &mut EffectRefs(refs));''')
replace_once('            let Some(png) = self.target(&source) else {\n                self.fail(&source, "not a safe path");\n                textures.push(None);', '''            if self.preserve_effect_sources {
                let native = self.native_effect_texture(&source);
                textures.push(native.map(|file| RawStr::from_bytes(relative(&path, &file).as_bytes())));
                continue;
            }
            let Some(png) = self.target(&source) else {
                self.fail(&source, "not a safe path");
                textures.push(None);''')
replace_once('    /// An effect script and its sound script: an effect file, kept for the', '''    /// Copy the exact selected client file, validating it through the same
    /// decoder the native effect renderer uses. Never substitute by basename.
    fn native_effect_texture(&mut self, source: &[u8]) -> Option<String> {
        let game = normalize_name(source);
        let result = (|| -> Result<String> {
            let path = converted(&game, None).context("not a safe original effect texture path")?;
            anyhow::ensure!(self.claimed.get(&path).is_none_or(|owner| *owner == game),
                "native effect texture path collision");
            let bytes = self.vfs.read(&game)?;
            crate::kos_texture_sidecars::decode_embedded(&path, &bytes)?;
            if self.written.contains(&path) {
                anyhow::ensure!(std::fs::read(self.out.join(&path))? == bytes,
                    "existing native effect texture differs from selected source");
            } else {
                self.write(&path, &bytes)?;
            }
            self.claimed.insert(path.clone(), game.clone());
            Ok(path)
        })();
        match result {
            Ok(path) => Some(path),
            Err(error) => {
                self.fail(&game, format!("{error:#}"));
                None
            }
        }
    }

    /// An effect script and its sound script: an effect file, kept for the''')
replace_once('fn import(args: &ImportArgs) -> Result<ExitCode> {', '''// Only references produced by the effect converter use original textures.
struct EffectRefs<'i, 'a>(Refs<'i, 'a>);
impl References for EffectRefs<'_, '_> {
    fn refer(&mut self, game_path: &[u8]) -> String {
        if self.0.import.preserve_effect_sources && is_native_effect_texture(game_path) {
            return self.0.import.native_effect_texture(game_path)
                .map(|path| reference(&self.0.from, &path)).unwrap_or_default();
        }
        self.0.refer(game_path)
    }
    fn texture_name(&mut self, game_path: &[u8]) -> String {
        self.0.texture_name(game_path)
    }
}

fn is_native_effect_texture(path: &[u8]) -> bool {
    let lower = path.to_ascii_lowercase();
    [b".dds".as_slice(), b".tga", b".jpg", b".jpeg"].iter()
        .any(|ext| lower.ends_with(ext))
}

fn import(args: &ImportArgs) -> Result<ExitCode> {''')
# The default importer also needs to recognize the newly admitted .jpeg
# suffix; other extension and conversion policies are unchanged.
replace_once('ends(b".jpg") || ends(b".psd")', 'ends(b".jpg") || ends(b".jpeg") || ends(b".psd")')
replace_once('    } else if lower.ends_with(b".jpg") {\n        (Jpeg::parse', '    } else if lower.ends_with(b".jpg") || lower.ends_with(b".jpeg") {\n        (Jpeg::parse')
replace_once('        } else if lower.ends_with(".png") {\n            "PNG images"', '        } else if is_native_effect_texture(lower.as_bytes()) {\n            "original texture images"\n        } else if lower.ends_with(".png") {\n            "PNG images"')
replace_once('        "PNG images" => {\n', '''        "original texture images" => {
            crate::kos_texture_sidecars::decode_embedded(path, &folder.read(path)?)?;
        }
        "PNG images" => {
''')
# Check mesh effect external references, not only their frame structure.
replace_once('''                    if let Err(error) = read {
                        checked.problem(path, format!("its mesh effect {glb}: {error:#}"));
                    }''', '''                    match read {
                        Ok(mesh) => {
                            for texture in mesh.textures.iter().flatten().filter(|t| t.embedded.is_none()) {
                                checked.reference(folder, &glb, "mesh effect texture", &texture.file.to_text());
                            }
                        }
                        Err(error) => checked.problem(path, format!("its mesh effect {glb}: {error:#}")),
                    }''')
p.write_text(s)
