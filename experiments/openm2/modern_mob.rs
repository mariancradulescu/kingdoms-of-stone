//! Explicit 26.2.9 modern mob record reader. Retain all record bytes.
//! Known offsets qualified in PR65 using independently compiled headers.
//! No claim of 26.2.10 equivalence; no legacy gameplay projection.
use std::collections::BTreeSet;
use crate::{container, FormatError, KeyName, Keys, RawStr};
use crate::reader::Reader;

pub const MOB_STRIDE: usize = 292;
const MAX_INPUT: usize = 64 * 1024 * 1024;
const WHAT: &str = "modern mob_proto 26.2.9";

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ModernMobRecord {
    raw: [u8; MOB_STRIDE],
    pub vnum: u32,
    pub locale_name: RawStr,
    pub level: u8,
    pub scale: u8,
}

impl ModernMobRecord {
    pub fn raw(&self) -> &[u8; MOB_STRIDE] { &self.raw }
    fn parse(raw: [u8; MOB_STRIDE]) -> Result<Self, FormatError> {
        let mut r = Reader::new(WHAT, &raw);
        let vnum = r.u32()?;
        r.skip(25)?;
        let locale_name = r.str(25)?;
        r.skip(3)?;
        let level = r.u8()?;
        let scale = r.u8()?;
        Ok(Self { raw, vnum, locale_name, level, scale })
    }
}

/// Read the exact, explicitly selected modern layout, from a clear local
/// envelope. Encrypted records remain unsupported on this path.
pub fn read_modern_mobs(bytes: &[u8]) -> Result<Vec<ModernMobRecord>, FormatError> {
    let bad = |detail: &str| FormatError::Damaged { what: WHAT, detail: detail.to_owned() };
    if bytes.len() > MAX_INPUT {
        return Err(FormatError::TooLarge { what: WHAT, size: bytes.len() as u64, limit: MAX_INPUT as u64 });
    }
    let mut r = Reader::new(WHAT, bytes);
    r.magic(*b"MMPT", "MMPT")?;
    let count = r.u32()? as usize;
    let size = r.u32()? as usize;
    if size != r.remaining() { return Err(bad("outer table length mismatch")); }
    let expected = count.checked_mul(MOB_STRIDE).filter(|n| *n <= MAX_INPUT && *n > 0)
        .ok_or_else(|| bad("invalid modern record count"))?;
    let payload = r.take(size)?;
    let header = container::read_header(WHAT, payload)?;
    if header.encrypted_size != 0 {
        return Err(FormatError::Unsupported { what: WHAT, detail: "protected modern mob table is not qualified".to_owned() });
    }
    if header.real_size as usize != expected || header.total_len() != size as u64 {
        return Err(bad("record stride or container length mismatch"));
    }
    let clear = container::decode(WHAT, payload, &Keys::none(), KeyName::MobProto)?;
    if clear.len() != expected { return Err(bad("decoded length mismatch")); }
    let mut seen = BTreeSet::new();
    let mut records = Vec::with_capacity(count);
    let mut r = Reader::new(WHAT, &clear);
    for _ in 0..count {
        let record = ModernMobRecord::parse(r.array()?)?;
        if record.vnum == 0 || !seen.insert(record.vnum) {
            return Err(bad("zero or duplicate modern monster identity"));
        }
        records.push(record);
    }
    Ok(records)
}
