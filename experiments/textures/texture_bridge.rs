//! Qualification adapter using original OpenM2 writers, lookup, decoders and hashes.
//! The generated pictures are internal binary test data, never product artwork.
use std::fs;
use std::path::Path;
use anyhow::{Context, Result, bail, ensure};
use m2_assets::{Vfs, find_texture, safe_relative_path};
use m2_formats::{RawStr, RgbaImage};
use m2_formats::dds::{self, Dds, DdsFormat};
use m2_formats::tga::{self, Tga};
use m2_formats::jpeg::{self, Jpeg};
use m2_formats::gr2::model::{Gr2File, Material, Texture};
use m2_formats::gltf::Gltf;
use m2_update::Sha256;
use serde::Deserialize;
use serde_json::{Value, json};

#[path = "../src/kos_texture_sidecars.rs"]
mod kos_texture_sidecars;

#[derive(Deserialize)]
struct Map { usage: String, material: Option<usize> }
#[derive(Deserialize)]
struct SourceMaterial { id: usize, name: String, texture: Option<usize>, maps: Vec<Map> }
#[derive(Deserialize)]
struct SourceTexture { id: usize, path: String, width: u32, height: u32 }
#[derive(Deserialize)]
struct Graph { schema: u32, materials: Vec<SourceMaterial>, textures: Vec<SourceTexture> }

fn digest(bytes: &[u8]) -> String { Sha256::of(bytes).to_string() }

fn fixture(root: &Path) -> Result<()> {
    let mut levels = Vec::new();
    let (mut width, mut height) = (32u32, 16u32);
    for level in 0..6 {
        // DXT3 blocks: alpha nibbles exercise every value; each stored mip has
        // a different colour, so regenerated mips cannot pass exact readback.
        let colour: u16 = [0xf800,0x07e0,0x001f,0xffe0,0xf81f,0x07ff][level];
        let mut block = vec![0x10,0x32,0x54,0x76,0x98,0xba,0xdc,0xfe];
        block.extend(colour.to_le_bytes());
        block.extend(0x0000u16.to_le_bytes());
        block.extend([0xe4;4]);
        levels.push(block.repeat((width.div_ceil(4)*height.div_ceil(4)) as usize));
        width=(width/2).max(1); height=(height/2).max(1);
    }
    let refs: Vec<&[u8]>=levels.iter().map(Vec::as_slice).collect();
    let dds=dds::write(32,16,&DdsFormat::Bc2,&refs)?;
    let pixels=(0..32).flat_map(|y| (0..16).flat_map(move |x| {
        [((x*13+17)%256) as u8,((y*7+31)%256) as u8,203,
         if (x+y)%3==0 {0} else if (x+y)%3==1 {127} else {255}]
    })).collect();
    let image=RgbaImage::from_pixels(16,32,pixels).context("fixture size")?;
    let tga=tga::encode(&image,tga::Encoding {depth:32,rle:true,top_down:false})?;
    for (name,data) in [("D:/ymir work/test/a.dds",dds),("D:/ymir work/test/b.tga",tga)] {
        let path=root.join(safe_relative_path(name.as_bytes()).map_err(anyhow::Error::msg)?);
        fs::create_dir_all(path.parent().context("fixture parent")?)?;
        fs::write(path,data)?;
    }
    // Grayscale block-aligned inputs avoid independent JPEG IDCT/chroma rounding
    // ambiguity. Both source encodings are authored by the pinned original API.
    let pixels=(0..32).flat_map(|y| (0..16).flat_map(move |x| {
        let v=(32+((y/8)*2+x/8)*24) as u8;
        [v,v,v,255]
    })).collect();
    let gray=RgbaImage::from_pixels(16,32,pixels).context("JPEG fixture size")?;
    for (name,data) in [("b.jpg",jpeg::encode(&gray,&[(1,1)],8,0)?),
                        ("b.jpeg",jpeg::encode_progressive(&gray,&[(1,1)],8)?)] {
        fs::write(root.join("ymir work/test").join(name),data)?;
    }
    Ok(())
}

fn decode(gltf_path: &Path, root: &Path, out: &Path) -> Result<()> {
    let document: Value=serde_json::from_slice(&fs::read(gltf_path)?)?;
    let graph: Graph=serde_json::from_value(document.pointer("/extras/kosGr2MaterialGraph")
        .context("missing source material graph")?.clone())?;
    ensure!(graph.schema==1,"unknown graph schema");
    ensure!(graph.textures.len()<=4096 && graph.materials.len()<=4096,"graph too large");
    ensure!(graph.textures.iter().enumerate().all(|(i,t)|i==t.id),"texture IDs");
    ensure!(graph.materials.iter().enumerate().all(|(i,m)|i==m.id),"material IDs");
    ensure!(graph.materials.iter().all(|m| m.texture.is_none_or(|i|i<graph.textures.len()) &&
        m.maps.iter().all(|p|p.material.is_none_or(|i|i<graph.materials.len()))),"dangling source reference");
    let file=Gr2File {
        textures:graph.textures.iter().map(|t|Texture {file_name:RawStr::from(t.path.as_str())}).collect(),
        materials:graph.materials.iter().map(|m|Material {name:RawStr::from(m.name.as_str()),texture:m.texture,
            maps:m.maps.iter().map(|p|(RawStr::from(p.usage.as_str()),p.material)).collect()}).collect(),
        ..Gr2File::default()
    };
    // Reuse the qualified candidate's exact selection policy; this is NOT a
    // claim that its fallback or shader matches the current original game.
    let mut mappings=Vec::new();
    for material in document["materials"].as_array().context("glTF materials")? {
        let id=material.pointer("/extras/kosGr2MaterialId").and_then(Value::as_u64)
            .context("source material ID")? as usize;
        let chosen=file.material_texture(id).context("no supported source texture")?;
        let texture=file.textures.iter().position(|t|std::ptr::eq(t,chosen)).context("source texture identity")?;
        mappings.push(json!({"material_id":id,"texture_id":texture}));
    }
    let mut vfs=Vfs::new(); vfs.add_loose_dir(root);
    let mut receipts=Vec::new();
    fs::create_dir(out).context("output must be a new directory")?;
    for texture in &graph.textures {
        let found=find_texture(&vfs,b"d:/ymir work/test/material-file.gr2",texture.path.as_bytes())
            .with_context(||format!("missing source texture {}",texture.id))?;
        let bytes=vfs.read(&found)?;
        let lower=found.to_ascii_lowercase();
        let (images,alpha,extension)=if lower.ends_with(b".dds") {
            let dds=Dds::parse(&bytes)?;
            let alpha=match dds.format {
                DdsFormat::Bc1=>"MASK",
                DdsFormat::Masked(m) if m.a.count_ones()==1=>"MASK",
                _=>"OPAQUE"
            };
            ensure!(dds.trailing==0 && dds.levels().len()==dds.declared_levels as usize,"incomplete DDS mip chain");
            ((0..dds.levels().len()).map(|i|dds.decode(i)).collect::<Result<Vec<_>,_>>()?,alpha,"dds")
        } else if lower.ends_with(b".tga") {
            let tga=Tga::parse(&bytes)?;
            let alpha=if tga.depth==32 || (tga.depth==16 && tga.alpha_bits>0) {"MASK"} else {"OPAQUE"};
            (vec![tga.decode()?],alpha,"tga")
        } else if lower.ends_with(b".jpg") || lower.ends_with(b".jpeg") {
            let extension=if lower.ends_with(b".jpeg") {"jpeg"} else {"jpg"};
            (vec![Jpeg::parse(&bytes)?.decode()?],"OPAQUE",extension)
        } else { bail!("unsupported source image, no substitution") };
        let first=images.first().context("no source image")?;
        ensure!((first.width(),first.height())==(texture.width,texture.height),"GR2/image dimensions differ");
        let source_file=format!("source-{}.{}",texture.id,extension);
        fs::write(out.join(&source_file),&bytes)?;
        let mut mips=Vec::new();
        for (level,image) in images.iter().enumerate() {
            let png=format!("texture-{}-mip-{level}.png",texture.id);
            let rgba=format!("texture-{}-mip-{level}.rgba",texture.id);
            fs::write(out.join(&png),m2_render::png::encode(image)?)?;
            fs::write(out.join(&rgba),image.pixels())?;
            mips.push(json!({"level":level,"width":image.width(),"height":image.height(),
                "png":png,"rgba":rgba,"rgba_sha256":digest(image.pixels())}));
        }
        receipts.push(json!({"id":texture.id,"source_path":texture.path,
            "resolved_path":String::from_utf8(found)?,"source_file":source_file,
            "source_sha256":digest(&bytes),"image_name":format!("kos-gr2-texture-{}",texture.id),
            "alpha_mode":alpha,"width":first.width(),"height":first.height(),"mips":mips}));
    }
    fs::write(out.join("textures.json"),serde_json::to_vec_pretty(&json!({"schema":1,
        "policy":"OpenM2 6f6e571 material_texture; native original source payload; not reference shader approval",
        "textures":receipts,"materials":mappings}))?)?;
    println!("KOS_TEXTURES_DECODED all stored source mips and RGBA channels retained");
    Ok(())
}

fn inspect(path: &Path) -> Result<()> {
    let bytes=fs::read(path)?;
    let gltf=Gltf::parse(&bytes)?;
    let mut model=gltf.model(0)?;
    let (receipts,payloads)=kos_texture_sidecars::restore(&bytes,&gltf,&mut model,|name| {
        Ok(fs::read(path.parent().context("model parent")?.join(name))?)
    })?;
    ensure!(!receipts.is_empty(),"no native source textures restored");
    let part=m2_render::Part::from_model(&model)?;
    ensure!(part.textures.len()==receipts.len(),"native part lost a source texture");
    for texture in &part.textures {
        let payload=payloads.get(&texture.embedded.context("native source image")?).context("native source payload")?;
        let data=kos_texture_sidecars::decode_embedded(&texture.file.to_string(),payload)?;
        // RawStr Display escapes backslashes and non-ASCII bytes for terminals.
        // Identity comparisons must use original bytes, not escaped diagnostics.
        let receipt=receipts.iter().find(|r|r.original_path.as_bytes()==texture.file.as_bytes()).context("native receipt")?;
        ensure!(data.coverage()==receipt.coverage,"GPU texture coverage policy differs");
        ensure!(!data.levels().is_empty(),"no renderer texture levels");
    }
    println!("{}",serde_json::to_string(&json!({"native_model_textures":part.textures.len(),"sources":receipts}))?);
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_>=std::env::args().collect();
    match args.get(1).map(String::as_str) {
        Some("fixture") if args.len()==3=>fixture(Path::new(&args[2])),
        Some("decode") if args.len()==5=>decode(Path::new(&args[2]),Path::new(&args[3]),Path::new(&args[4])),
        Some("inspect") if args.len()==3=>inspect(Path::new(&args[2])),
        _=>bail!("fixture ROOT | decode GLTF ROOT NEW_OUTPUT | inspect GLB")
    }
}
