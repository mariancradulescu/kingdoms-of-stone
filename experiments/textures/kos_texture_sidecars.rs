//! Restore original texture containers for the existing native model loader.
//! Standard GLB PNGs remain portable; declared native source containers retain
//! the exact DDS mip chain and the decoder's original alpha interpretation.
use std::collections::BTreeMap;
use anyhow::{Context, Result, ensure};
use m2_formats::{RawStr, RgbaImage};
use m2_formats::dds::{Dds, DdsFormat};
use m2_formats::tga::Tga;
use m2_formats::gltf::Gltf;
use m2_formats::model::{Alpha, Model};
use m2_update::Sha256;
use serde::{Deserialize, Serialize};
use serde_json::Value;

#[derive(Deserialize)]
struct Sources { schema: u32, images: Vec<Source> }
#[derive(Deserialize)]
struct Source { name: String, file: String, sha256: String, width: u32, height: u32, levels: usize }
#[derive(Serialize)]
pub struct Readback { name: String, source_sha256: String, stored_levels: usize, coverage: bool }

pub fn restore(bytes: &[u8], gltf: &Gltf<'_>, model: &mut Model,
    read: impl Fn(&str)->Result<Vec<u8>>) -> Result<Vec<Readback>> {
    // Gltf::parse already validates the container. Read only the metadata that
    // this pinned OpenM2 JSON model does not retain, with checked bounds.
    let length=u32::from_le_bytes(bytes.get(12..16).context("JSON length")?.try_into()?) as usize;
    let document: Value=serde_json::from_slice(bytes.get(20..20usize.checked_add(length)
        .context("JSON length overflow")?).context("JSON bounds")?)?;
    let Some(value)=document.pointer("/extras/kosOriginalTextures") else { return Ok(Vec::new()) };
    let sources: Sources=serde_json::from_value(value.clone())?;
    ensure!(sources.schema==1 && sources.images.len()<=4096,"unknown/oversized native texture manifest");
    let mut by_name=BTreeMap::new();
    for source in sources.images {
        ensure!(!source.file.is_empty() && !source.file.contains(['/', '\\', ':']) &&
            !source.file.starts_with('.'),"native texture must be a local simple filename");
        m2_assets::folder::check_path(&source.file).map_err(anyhow::Error::msg)?;
        ensure!(by_name.insert(source.name.clone(),source).is_none(),"duplicate native image identity");
    }
    let mut receipts=Vec::new();
    for texture in &mut model.textures {
        let index=texture.embedded.context("native manifest requires embedded fallback images")?;
        let name=gltf.document.images.get(index).and_then(|i|i.name.as_deref()).context("native image name")?;
        let source=by_name.remove(name).context("missing native image mapping")?;
        let payload=read(&source.file)?;
        ensure!(Sha256::of(&payload).to_string()==source.sha256,"native texture SHA256 mismatch");
        let (first,levels,coverage): (RgbaImage,usize,bool)=if source.file.ends_with(".dds") {
            let dds=Dds::parse(&payload)?;
            ensure!(dds.trailing==0 && dds.levels().len()==dds.declared_levels as usize,"incomplete native mip chain");
            let coverage=match dds.format { DdsFormat::Bc1=>true,
                DdsFormat::Masked(m)=>m.a.count_ones()==1, DdsFormat::Bc2|DdsFormat::Bc3=>false };
            (dds.decode(0)?,dds.levels().len(),coverage)
        } else {
            ensure!(source.file.ends_with(".tga"),"unsupported native texture container");
            let tga=Tga::parse(&payload)?;
            let coverage=tga.depth==32 || (tga.depth==16 && tga.alpha_bits>0);
            (tga.decode()?,1,coverage)
        };
        ensure!(levels==source.levels && (first.width(),first.height())==(source.width,source.height),
            "native texture dimensions or mip count changed");
        let fallback=m2_render::png::decode(gltf.embedded_image(index)?)?;
        ensure!(first==fallback,"native source and embedded PNG pixels differ");
        texture.file=RawStr::from(source.file.as_str());
        texture.embedded=None;
        texture.alpha=Alpha::AsFile;
        receipts.push(Readback {name:name.to_owned(),source_sha256:source.sha256,stored_levels:levels,coverage});
    }
    ensure!(by_name.is_empty(),"unmatched native texture manifest entry");
    Ok(receipts)
}
