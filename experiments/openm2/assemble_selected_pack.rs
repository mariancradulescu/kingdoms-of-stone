//! Local compatibility pack assembly; reuse existing native writer and reader.
//! No game assets shipped, no access-control changes, no runtime certification.
use std::collections::BTreeSet;
use std::fs::{self, OpenOptions};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

use anyhow::{Context, Result, bail, ensure};
use m2_assets::Archive;
use m2_formats::{ArchiveWriter, EntryKind, Keys, normalize_name};
use serde::Deserialize;

const MAX_BYTES: u64 = 64 * 1024 * 1024;
const MAX_ROWS: usize = 4096;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Row {
    name: String,
    path: PathBuf,
    bytes: u64,
}

fn read_local(row: &Row) -> Result<Vec<u8>> {
    let info=fs::symlink_metadata(&row.path)?;
    ensure!(info.is_file() && !info.file_type().is_symlink() &&
            info.len()==row.bytes && row.bytes<=MAX_BYTES,"invalid local source file");
    let mut data=Vec::new();
    fs::File::open(&row.path)?.take(row.bytes+1).read_to_end(&mut data)?;
    ensure!(data.len() as u64==row.bytes,"source size changed");
    Ok(data)
}

fn valid_name(name: &str) -> bool {
    if name.is_empty() || name.len()>160 || !name.is_ascii()
        || normalize_name(name.as_bytes())!=name.as_bytes() { return false; }
    let rest=name.strip_prefix("d:/").unwrap_or(name);
    !rest.is_empty() && rest.split('/').all(|part|
        !part.is_empty() && part!="." && part!=".." &&
        part.bytes().all(|b| (32..=126).contains(&b) &&
            !b":*?\"<>|\\\\".contains(&b)))
}

fn write_new(path: &Path, data: &[u8]) -> Result<()> {
    let mut file=OpenOptions::new().write(true).create_new(true).open(path)?;
    file.write_all(data)?;
    file.sync_all()?;
    Ok(())
}

fn main() -> Result<()> {
    let mut args=std::env::args_os().skip(1);
    let plan=PathBuf::from(args.next().context("missing plan")?);
    let stem=PathBuf::from(args.next().context("missing output stem")?);
    ensure!(args.next().is_none(),"unexpected arguments");
    ensure!(fs::metadata(&plan)?.len()<=8*1024*1024,"plan size exceeds limit");
    let rows: Vec<Row>=serde_json::from_slice(&fs::read(plan)?)?;
    ensure!(!rows.is_empty() && rows.len()<=MAX_ROWS,"invalid batch count");
    let mut seen=BTreeSet::new();
    let mut total=0u64;
    let mut writer=ArchiveWriter::new();
    let keys=Keys::none();
    for row in &rows {
        ensure!(valid_name(&row.name) && seen.insert(row.name.clone()),"invalid or duplicate game identity");
        total=total.checked_add(row.bytes).context("batch overflow")?;
        ensure!(total<=MAX_BYTES,"batch exceeds memory limit");
        writer.add(row.name.as_bytes(),&read_local(row)?,EntryKind::Stored,&keys)?;
    }
    let (index,data)=writer.finish(None)?;
    let eix=stem.with_extension("eix");
    let epk=stem.with_extension("epk");
    ensure!(!eix.exists() && !epk.exists(),"output already exists");
    write_new(&eix,&index)?;
    write_new(&epk,&data)?;
    drop(index);
    drop(data);
    let archive=Archive::open(&eix,&keys)?;
    ensure!(archive.entries().len()==rows.len(),"archive count mismatch");
    for row in &rows {
        let restored=archive.read_name(row.name.as_bytes())?;
        if restored!=read_local(row)? {
            bail!("native archive readback mismatch for {}",row.name);
        }
    }
    println!("KOS_NATIVE_PACK_READBACK_PASS {}",rows.len());
    Ok(())
}
