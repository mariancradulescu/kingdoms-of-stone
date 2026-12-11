//! Native Metin2 terrain readback with the same HeightMap parser and PNG codec
//! used by the existing asset importer. No correction of original heights.
use anyhow::{Context, Result, ensure};
use m2_formats::map::{grid::HeightMap, setting::MapSetting};
use m2_render::png::{encode_grey16, decode_grey16};
use std::fs::{self, OpenOptions};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

fn read(path:&Path, max:u64)->Result<Vec<u8>> {
    let m=fs::symlink_metadata(path)?;
    ensure!(m.is_file() && !m.file_type().is_symlink() && m.len()<=max,
        "not a bounded regular local source");
    let mut bytes=Vec::new();
    fs::File::open(path)?.take(max+1).read_to_end(&mut bytes)?;
    ensure!(bytes.len() as u64==m.len(),"source length changed");
    Ok(bytes)
}
fn main()->Result<()> {
    let mut args=std::env::args_os().skip(1);
    let root=PathBuf::from(args.next().context("missing map directory")?);
    let out=PathBuf::from(args.next().context("missing output directory")?);
    ensure!(args.next().is_none(),"unexpected arguments");
    ensure!(root.is_dir()&&!fs::symlink_metadata(&root)?.file_type().is_symlink(),"invalid map directory");
    let setting=MapSetting::parse(&read(&root.join("setting.txt"),64*1024)?)?;
    let [nx,ny]=setting.size;
    ensure!(nx>0&&ny>0&&nx<=32&&ny<=32&&nx*ny<=128,"map exceeds bounded audit scope");
    ensure!(setting.height_scale.is_finite()&&setting.height_scale>0.0&&setting.cell_scale>0,
        "invalid map scales");
    ensure!(!out.exists(),"output already exists");
    let parent=out.parent().context("output parent")?.canonicalize()?;
    ensure!(!parent.starts_with(root.canonicalize()?),"output must be outside source");
    fs::create_dir(&out)?;
    for y in 0..ny {
        for x in 0..nx {
            let name=format!("{x:03}{y:03}");
            let tile=root.join(&name);
            ensure!(tile.is_dir()&&!fs::symlink_metadata(&tile)?.file_type().is_symlink(),"missing/unsafe tile {name}");
            let raw=read(&tile.join("height.raw"),131*131*2)?;
            let map=HeightMap::parse(&raw)?;
            let png=encode_grey16(map.grid.width(),map.grid.height(),map.grid.values(),None)?;
            let (w,h,values)=decode_grey16(&png)?;
            ensure!((w,h)==(131,131)&&values==map.grid.values(),"native PNG height readback mismatch");
            let mut file=OpenOptions::new().create_new(true).write(true)
                .open(out.join(format!("{name}.r16")))?;
            for row in 0..129 {
                for col in 0..129 {
                    let sample=map.vertex(col,row).context("missing native vertex")?;
                    ensure!(sample==values[((row+1)*131+col+1) as usize],"native vertex mismatch");
                    file.write_all(&sample.to_le_bytes())?;
                }
            }
        }
    }
    println!("{}",serde_json::json!({"map_size":[nx,ny],"height_scale":setting.height_scale,
        "cell_scale":setting.cell_scale,"native_png_readback":true}));
    Ok(())
}
