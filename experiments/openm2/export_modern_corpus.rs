//! Export explicitly qualified modern records from the same native VFS as
//! the graphical importer. No new keys or protected proto support.
use anyhow::{Context, Result, ensure};
use m2_assets::{Vfs, load_keys, items::read_locale};
use m2_formats::{Keys, modern_item::read_modern_items, modern_mob::read_modern_mobs};
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::PathBuf;

fn main() -> Result<()> {
    let mut args=std::env::args_os().skip(1);
    let client=PathBuf::from(args.next().context("missing client")?).canonicalize()?;
    let out=PathBuf::from(args.next().context("missing output")?);
    ensure!(args.next().is_none(),"unexpected arguments");
    ensure!(!out.exists(),"output already exists");
    let parent=out.parent().context("output parent")?.canonicalize()?;
    ensure!(!parent.starts_with(&client),"output must be outside source");
    let keys=match std::env::var_os("OPENM2_KEYS") {
        Some(path)=>load_keys(&PathBuf::from(path))?,
        None=>Keys::none(),
    };
    let locale=read_locale(&client)?;
    let vfs=Vfs::open_client(&client,&keys)?;
    let item_path=format!("locale/{}/item_proto",locale.name);
    let mob_path=format!("locale/{}/mob_proto",locale.name);
    let items=read_modern_items(&vfs.read(item_path.as_bytes())?)?;
    let mobs=read_modern_mobs(&vfs.read(mob_path.as_bytes())?)?;
    // Preflight both inputs before any writes. Export in source record order.
    fs::create_dir(&out)?;
    let mut i=OpenOptions::new().create_new(true).write(true).open(out.join("item.clear"))?;
    for row in &items { i.write_all(row.raw())?; }
    i.sync_all()?;
    let mut m=OpenOptions::new().create_new(true).write(true).open(out.join("mob.clear"))?;
    for row in &mobs { m.write_all(row.raw())?; }
    m.sync_all()?;
    println!("{}",serde_json::json!({"layout":"26.2.9","item_path":item_path,
        "mob_path":mob_path,"items":items.len(),"mobs":mobs.len(),
        "modern_gameplay_verified":false}));
    Ok(())
}
