//! Export explicitly qualified, unencrypted modern proto payloads without
//! losing any fields. Not a game schema activation or permission verifier.
use std::fs::{self, OpenOptions};
use std::io::{Read, Write};
use std::path::PathBuf;
use anyhow::{Context, Result, ensure, bail};
use m2_formats::{container, reader::Reader, Keys, KeyName};

const MAX_INPUT: u64=64*1024*1024;
fn main()->Result<()> {
    let mut args=std::env::args_os().skip(1);
    let kind=args.next().context("missing table kind item|mob")?;
    let input=PathBuf::from(args.next().context("missing input")?);
    let output=PathBuf::from(args.next().context("missing output")?);
    ensure!(args.next().is_none(),"unexpected arguments");
    let info=fs::symlink_metadata(&input)?;
    ensure!(info.is_file() && !info.file_type().is_symlink() &&
            info.len()<=MAX_INPUT,"input must be a regular bounded local file");
    let mut bytes=Vec::new();
    fs::File::open(&input)?.take(MAX_INPUT+1).read_to_end(&mut bytes)?;
    ensure!(bytes.len() as u64==info.len(),"input size changed");
    let mut r=Reader::new("modern proto",&bytes);
    let (stride,key,count,size)=if kind=="item" {
        r.magic(*b"MIPX","MIPX")?;
        ensure!(r.u32()?==1 && r.u32()?==211,"unsupported item layout");
        (211u64,KeyName::ItemProto,r.u32()?,r.u32()?)
    } else if kind=="mob" {
        r.magic(*b"MMPT","MMPT")?;
        (292u64,KeyName::MobProto,r.u32()?,r.u32()?)
    } else {
        bail!("unknown table kind");
    };
    ensure!(count>0 && u64::from(count)*stride<=MAX_INPUT,"invalid record count");
    ensure!(r.remaining()==size as usize,"outer proto length mismatch");
    let raw=r.take(size as usize)?;
    let header=container::read_header("modern proto",raw)?;
    ensure!(header.encrypted_size==0,"protected payload is not supported");
    ensure!(u64::from(header.real_size)==u64::from(count)*stride,"record stride mismatch");
    ensure!(header.total_len()==u64::from(size),"container length mismatch");
    let data=container::decode("modern proto",raw,&Keys::none(),key)?;
    ensure!(data.len() as u64==u64::from(count)*stride,"decoded record count mismatch");
    let mut f=OpenOptions::new().write(true).create_new(true).open(&output)?;
    f.write_all(&data)?;
    f.sync_all()?;
    println!("KOS_MODERN_PROTO_CLEAR_PAYLOAD_PASS {count}");
    Ok(())
}
