//! Bridge eligible clear EterPack inputs into the existing multi-source assembler.
//! Use the pinned native reader. Keep drive-prefixed names distinct from relative names.
//! No keys, protected access, execution, downloads, or publication.
use std::collections::BTreeSet;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

use anyhow::{Context, Result, ensure};
use m2_assets::{Archive, Vfs};
use m2_formats::{Entry, EntryKind, Keys, normalize_name};
use serde_json::json;

const MAX_FILE: u64 = 64 * 1024 * 1024;
const MAX_TOTAL: u64 = 12 * 1024 * 1024 * 1024;
const MAX_ENTRIES: usize = 300_000;

fn input_file(path: &Path) -> Result<()> {
    let m=fs::symlink_metadata(path)?;
    ensure!(m.is_file() && !m.file_type().is_symlink(),"regular input file required");
    Ok(())
}

fn destination(name: &[u8]) -> Result<(String, PathBuf)> {
    ensure!(!name.is_empty() && name.len()<=160 && name.is_ascii(),"unsupported name");
    let canonical=normalize_name(name);
    let canonical=std::str::from_utf8(&canonical)?;
    let (mount,rest)=match canonical.strip_prefix("d:/") {
        Some(rest)=>("drive_d",rest),
        None=>("relative",canonical),
    };
    ensure!(!rest.is_empty() && rest.split('/').all(|part|
        !part.is_empty() && part!="." && part!=".." &&
        part.bytes().all(|b| (32..=126).contains(&b) &&
        !b":*?\"<>|\\".contains(&b))),"unsafe or unsupported game path");
    let mut path=PathBuf::from(mount);
    for part in rest.split('/') { path.push(part); }
    Ok((canonical.to_owned(),path))
}

fn export_entries<'a>(entries: Vec<(&'a Archive, &'a Entry)>, out: &Path,
                      shadowed: serde_json::Value, mode: &str) -> Result<()> {
    ensure!(!out.exists() && fs::symlink_metadata(out).is_err(),"new output required");
    ensure!(entries.len()<=MAX_ENTRIES,"entry count limit exceeded");
    let keys=Keys::none();
    let mut seen=BTreeSet::new();
    let mut paths=Vec::new();
    for (_,entry) in &entries {
        let (name,path)=destination(entry.name.as_bytes())?;
        ensure!(seen.insert(name.clone()),"duplicate canonical game name");
        paths.push((name,path));
    }
    fs::create_dir(out)?;
    fs::create_dir(out.join("relative"))?;
    fs::create_dir(out.join("drive_d"))?;
    let mut rows=Vec::new();
    let mut total=0u64;
    let mut written=0usize;
    let entry_count=entries.len();
    for ((archive,entry),(name,path)) in entries.into_iter().zip(paths) {
        let source_archive=archive.path().file_name().context("missing archive filename")?.to_str().context("non-UTF8 archive filename")?;
        let kind=entry.kind;
        if !matches!(kind,EntryKind::Stored|EntryKind::Lzo) {
            rows.push(json!({"game_path":name,"source_archive":source_archive,"kind":kind.name(),"status":"unsupported_or_protected"}));
            continue;
        }
        let stored=archive.read_stored(entry)?;
        if kind==EntryKind::Lzo {
            let header=m2_formats::container::read_header("source export",&stored)?;
            if header.encrypted_size!=0 {
                rows.push(json!({"game_path":name,"source_archive":source_archive,"kind":kind.name(),"status":"protected_container"}));
                continue;
            }
            ensure!(u64::from(header.real_size)<=MAX_FILE,"decoded file limit exceeded");
        } else {
            ensure!(stored.len() as u64<=MAX_FILE,"file limit exceeded");
        }
        let decoded=entry.decode(&stored,&keys)?;
        let size=decoded.len() as u64;
        total=total.checked_add(size).context("size overflow")?;
        ensure!(size<=MAX_FILE && total<=MAX_TOTAL,"export limit exceeded");
        let target=out.join(&path);
        fs::create_dir_all(target.parent().context("missing parent")?)?;
        let mut f=OpenOptions::new().write(true).create_new(true).open(target)?;
        f.write_all(&decoded)?;
        written+=1;
        rows.push(json!({"game_path":name,"source_archive":source_archive,"kind":kind.name(),"status":"written","bytes":size,
            "relative_path":path.to_str().context("non-UTF8 output path")?}));
    }
    let report=json!({"schema":1,"mode":mode,"shadowed":shadowed,"entries":rows,"written":written,
        "skipped":entry_count-written,"bytes":total,
        "source_rights_verified":false,"runtime_verified":false});
    let mut file=OpenOptions::new().write(true).create_new(true).open(out.join("pack-export.json"))?;
    serde_json::to_writer_pretty(&mut file,&report)?;
    writeln!(file)?;
    println!("KOS_CLEAR_PACK_SOURCE_EXPORT_PASS files={written} skipped={}",entry_count-written);
    Ok(())
}

fn export(index: &Path, out: &Path) -> Result<()> {
    input_file(index)?;
    ensure!(index.extension().is_some_and(|x|x=="eix"),"expected .eix input");
    input_file(&index.with_extension("epk"))?;
    let archive=Archive::open(index,&Keys::none())?;
    ensure!(archive.duplicate_names()==0,"ambiguous duplicate archive names");
    export_entries(archive.entries().iter().map(|entry|(&archive,entry)).collect(),out,json!([]),"single_pack")
}

fn export_client(client: &Path, out: &Path) -> Result<()> {
    let pack=client.join("pack");
    ensure!(client.is_dir() && !fs::symlink_metadata(client)?.file_type().is_symlink(),"regular client root required");
    ensure!(pack.is_dir() && !fs::symlink_metadata(&pack)?.file_type().is_symlink(),"regular pack directory required");
    let mut indexes=BTreeSet::new();
    let mut data=BTreeSet::new();
    for member in fs::read_dir(&pack)? {
        let path=member?.path();
        if path.file_name().is_some_and(|x|x=="Index") {
            input_file(&path)?;
        }
        let Some(ext)=path.extension().and_then(|x|x.to_str()) else {continue};
        if ext.eq_ignore_ascii_case("eix") || ext.eq_ignore_ascii_case("epk") {
            input_file(&path)?;
            ensure!(ext=="eix" || ext=="epk","stage archive extensions to lowercase first");
            let stem=path.file_stem().context("missing archive stem")?.to_str().context("non-UTF8 archive stem")?;
            ensure!(stem==stem.to_ascii_lowercase(),"stage archive names to lowercase first");
            let names=if ext=="eix" { &mut indexes } else { &mut data };
            ensure!(names.insert(stem.to_owned()),"duplicate archive stem");
        }
    }
    ensure!(!indexes.is_empty() && indexes==data,"incomplete client pack pairs");
    let vfs=Vfs::open_client(client,&Keys::none())?;
    for a in vfs.archives() {
        ensure!(a.duplicate_names()==0,"ambiguous duplicate archive names");
    }
    let shadowed=vfs.shadowed().iter().map(|row|json!({
        "game_path_hex":row.name.as_bytes().iter().map(|b|format!("{b:02x}")).collect::<Vec<_>>().join(""),
        "used":row.used.file_name().map(|s|s.to_string_lossy()),
        "ignored":row.ignored.file_name().map(|s|s.to_string_lossy())
    })).collect::<Vec<_>>();
    let entries=vfs.files().map(|(_,a,e)|(a,e)).collect();
    export_entries(entries,out,json!(shadowed),"client_native_vfs")
}

fn main() -> Result<()> {
    let mut args=std::env::args_os().skip(1);
    let first=args.next().context("missing index or --client")?;
    if first=="--client" {
        let client=PathBuf::from(args.next().context("missing client")?);
        let out=PathBuf::from(args.next().context("missing output")?);
        ensure!(args.next().is_none(),"unexpected arguments");
        return export_client(&client,&out);
    }
    let index=PathBuf::from(first);
    let out=PathBuf::from(args.next().context("missing output")?);
    ensure!(args.next().is_none(),"unexpected arguments");
    export(&index,&out)
}
