//! Explicit clear 26.2.9 item schema, verified against original headers in PR65.
//! Full bytes retained. Only qualified visual metadata is consumed here.
use std::collections::BTreeSet;
use crate::{container, FormatError, KeyName, Keys, RawStr};
use crate::reader::Reader;

pub const ITEM_STRIDE: usize = 211;
const MAX_INPUT: usize = 64 * 1024 * 1024;
const WHAT: &str = "modern item_proto 26.2.9";

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ModernItemRecord {
    raw: [u8; ITEM_STRIDE],
    pub vnum: u32,
    pub vnum_range: u32,
    pub locale_name: RawStr,
    pub kind: u8,
    pub subtype: u8,
    pub size: u8,
}
impl ModernItemRecord {
    pub fn raw(&self) -> &[u8; ITEM_STRIDE] { &self.raw }
    fn parse(raw: [u8; ITEM_STRIDE]) -> Result<Self, FormatError> {
        let mut r = Reader::new(WHAT, &raw);
        let vnum = r.u32()?;
        let vnum_range = r.u32()?;
        r.skip(25)?;
        let locale_name = r.str(25)?;
        let kind = r.u8()?;
        let subtype = r.u8()?;
        r.skip(1)?;
        let size = r.u8()?;
        Ok(Self { raw, vnum, vnum_range, locale_name, kind, subtype, size })
    }
}

/// No inference from matching record length. Caller explicitly selects schema.
pub fn read_modern_items(bytes: &[u8]) -> Result<Vec<ModernItemRecord>, FormatError> {
    let bad = |detail: &str| FormatError::Damaged { what: WHAT, detail: detail.to_owned() };
    if bytes.len() > MAX_INPUT {
        return Err(FormatError::TooLarge { what: WHAT, size: bytes.len() as u64, limit: MAX_INPUT as u64 });
    }
    let mut r = Reader::new(WHAT, bytes);
    r.magic(*b"MIPX", "MIPX")?;
    if r.u32()? != 1 || r.u32()? as usize != ITEM_STRIDE {
        return Err(bad("unsupported explicit modern item layout"));
    }
    let count = r.u32()? as usize;
    let size = r.u32()? as usize;
    if size != r.remaining() { return Err(bad("outer table length mismatch")); }
    let expected = count.checked_mul(ITEM_STRIDE).filter(|n| *n <= MAX_INPUT && *n > 0)
        .ok_or_else(|| bad("invalid modern record count"))?;
    let payload = r.take(size)?;
    let header = container::read_header(WHAT, payload)?;
    if header.encrypted_size != 0 {
        return Err(FormatError::Unsupported { what: WHAT, detail: "protected modern item table is not qualified".to_owned() });
    }
    if header.real_size as usize != expected || header.total_len() != size as u64 {
        return Err(bad("record stride or container length mismatch"));
    }
    let clear = container::decode(WHAT, payload, &Keys::none(), KeyName::ItemProto)?;
    if clear.len() != expected { return Err(bad("decoded length mismatch")); }
    let mut seen = BTreeSet::new();
    let mut records = Vec::with_capacity(count);
    let mut r = Reader::new(WHAT, &clear);
    for _ in 0..count {
        let record = ModernItemRecord::parse(r.array()?)?;
        if record.vnum == 0 || !seen.insert(record.vnum) {
            return Err(bad("zero or duplicate modern item identity"));
        }
        if record.vnum.checked_add(record.vnum_range).is_none() {
            return Err(bad("modern item identity range overflow"));
        }
        records.push(record);
    }
    Ok(records)
}
