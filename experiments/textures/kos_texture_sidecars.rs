//! Restore original texture containers for the existing native model loader.
//! Standard GLB PNGs remain portable; declared native source containers retain
//! the exact DDS mip chain and the decoder's original alpha interpretation.
use std::collections::BTreeMap;
use anyhow::{Context, Result, ensure};
use m2_formats::{RawStr, RgbaImage};
use m2_formats::dds::{Dds, DdsFormat};
use m2_formats::tga::Tga;
use m2_formats::jpeg::Jpeg;
use m2_formats::gltf::Gltf;
use m2_formats::model::{Alpha, Model};
use m2_update::Sha256;
use serde::{Deserialize, Serialize};
use serde_json::Value;

#[derive(Deserialize)]
struct Sources { schema: u32, images: Vec<Source> }
#[derive(Deserialize)]
struct Source { name: String, source_texture_id: usize, file: String, original_path: String, sha256: String, width: u32, height: u32, levels: usize }
#[derive(Serialize)]
pub struct Readback { name: String, pub original_path: String, source_sha256: String, stored_levels: usize, pub coverage: bool }

/// Existing native texture decoding, for an embedded original source or a PNG.
pub fn decode_embedded(name: &str, bytes: &[u8]) -> Result<m2_render::TextureData> {
    let lower=name.to_ascii_lowercase();
    if lower.ends_with(".dds") {
        Ok(m2_render::TextureData::from_dds(&Dds::parse(bytes)?)?)
    } else if lower.ends_with(".tga") {
        Ok(m2_render::TextureData::from_tga(&Tga::parse(bytes)?)?)
    } else if lower.ends_with(".jpg") || lower.ends_with(".jpeg") {
        // The original JPEG decoder returns opaque RGBA. Reuse the renderer's
        // existing PNG-to-mip path without JPEG re-encoding or alpha coverage.
        let image=Jpeg::parse(bytes)?.decode()?;
        Ok(m2_render::TextureData::from_png(&m2_render::png::encode(&image)?)?
            .with_alpha(Alpha::Opaque))
    } else { Ok(m2_render::TextureData::from_png(bytes)?) }
}

pub fn restore(bytes: &[u8], gltf: &Gltf<'_>, model: &mut Model,
    read: impl Fn(&str)->Result<Vec<u8>>) -> Result<(Vec<Readback>,BTreeMap<usize,Vec<u8>>)> {
    // Gltf::parse already validates the container. Read only the metadata that
    // this pinned OpenM2 JSON model does not retain, with checked bounds.
    let length=u32::from_le_bytes(bytes.get(12..16).context("JSON length")?.try_into()?) as usize;
    let document: Value=serde_json::from_slice(bytes.get(20..20usize.checked_add(length)
        .context("JSON length overflow")?).context("JSON bounds")?)?;
    let Some(value)=document.pointer("/extras/kosOriginalTextures") else { return Ok((Vec::new(),BTreeMap::new())) };
    let sources: Sources=serde_json::from_value(value.clone())?;
    ensure!(sources.schema==1 && sources.images.len()<=4096,"unknown/oversized native texture manifest");
    let mut by_name=BTreeMap::new();
    for source in sources.images {
        ensure!(!source.file.is_empty() && !source.file.contains(['/', '\\', ':']) &&
            !source.file.starts_with('.'),"native texture must be a local simple filename");
        m2_assets::folder::check_path(&source.file).map_err(anyhow::Error::msg)?;
        let graph_texture=document.pointer("/extras/kosGr2MaterialGraph/textures")
            .and_then(Value::as_array).and_then(|t|t.get(source.source_texture_id))
            .context("native source absent from GR2 graph")?;
        ensure!(graph_texture["id"].as_u64()==Some(source.source_texture_id as u64) &&
            graph_texture["path"].as_str()==Some(source.original_path.as_str()) &&
            source.name==format!("kos-gr2-texture-{}",source.source_texture_id),
            "native source identity disagrees with GR2 graph");
        ensure!(by_name.insert(source.name.clone(),source).is_none(),"duplicate native image identity");
    }
    let mut receipts=Vec::new();
    let mut payloads=BTreeMap::new();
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
        } else if source.file.ends_with(".tga") {
            let tga=Tga::parse(&payload)?;
            let coverage=tga.depth==32 || (tga.depth==16 && tga.alpha_bits>0);
            (tga.decode()?,1,coverage)
        } else if source.file.ends_with(".jpg") || source.file.ends_with(".jpeg") {
            (Jpeg::parse(&payload)?.decode()?,1,false)
        } else {
            anyhow::bail!("unsupported native texture container");
        };
        ensure!(levels==source.levels && (first.width(),first.height())==(source.width,source.height),
            "native texture dimensions or mip count changed");
        let fallback=m2_render::png::decode(gltf.embedded_image(index)?)?;
        ensure!(first==fallback,"native source and embedded PNG pixels differ");
        // Keep the original identity for the existing SourceSkin and --texture
        // matching. The physical sidecar filename is transport, not identity.
        let original_lower=source.original_path.to_ascii_lowercase();
        ensure!(!source.original_path.is_empty() &&
            ((source.file.ends_with(".dds") && original_lower.ends_with(".dds")) ||
             (source.file.ends_with(".tga") && original_lower.ends_with(".tga")) ||
             (source.file.ends_with(".jpg") && original_lower.ends_with(".jpg")) ||
             (source.file.ends_with(".jpeg") && original_lower.ends_with(".jpeg"))),"source identity/container mismatch");
        texture.file=RawStr::from(source.original_path.as_str());
        texture.alpha=Alpha::AsFile;
        payloads.insert(index,payload);
        receipts.push(Readback {name:name.to_owned(),original_path:source.original_path,
            source_sha256:source.sha256,stored_levels:levels,coverage});
    }
    ensure!(by_name.is_empty(),"unmatched native texture manifest entry");
    Ok((receipts,payloads))
}
