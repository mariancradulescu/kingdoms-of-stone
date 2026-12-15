"""Enable the observed 32-bit little-endian static GR2 format-7 subset.

The original file remains intact. Share the existing Oodle1, relocations,
reflection, model and texture readers; no new renderer or decompressor.
Format-7 animation layouts and other compression types remain unqualified.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{path}: unexpected boundary {old[:100]}")
    p.write_text(s.replace(old,new,1))

p="crates/m2-formats/src/gr2/mod.rs"
patch(p,"//! pointers, file format 6. Mixed-marshalling tables (byte-swapping hints for",
        "//! pointers, format 6 and the observed static format-7 subset.\n//! Mixed-marshalling tables (byte-swapping hints for")
patch(p,"/// and later). Two costume models in the TMP4 client use it; not read yet.",
        "/// and later). The verified 72-byte information layout is accepted.")
patch(p,"/// The file format version we read.", "/// The file format version emitted by the existing writer (format 6).")
patch(p,'''        if magic == MAGIC_FORMAT_7 {
            return Err(FormatError::Unsupported {
                what: "GR2 header",
                detail: "file format 7 (Granny 2.7 or later) is not supported yet".to_string(),
            });
        }
        if magic != MAGIC {''','''        let format7 = magic == MAGIC_FORMAT_7;
        if magic != MAGIC && !format7 {''')
patch(p,"        let _header_size = r.u32()?;","        let header_size = r.u32()?;")
patch(p,'''        if version != VERSION {
            return Err(FormatError::UnknownLayout {
                what: "GR2 file information",
                found: format!("format {version}"),
                known: "format 6",
            });
        }''','''        if format7 && version != 7 {
            return Err(FormatError::Unsupported {
                what: "GR2 header",
                detail: format!("format-7 magic with incompatible version {version}"),
            });
        }
        if !format7 && version != VERSION {
            return Err(FormatError::UnknownLayout {
                what: "GR2 file information",
                found: format!("format {version}"),
                known: "format 6",
            });
        }''')
patch(p,'''        let table = HEADER_LEN.saturating_add(info.sections_offset as usize);
        let crc_ok = file''','''        let table = HEADER_LEN.saturating_add(info.sections_offset as usize);
        if format7 && (info.sections_offset != 72
            || info.total_size as usize != bytes.len()
            || info.section_count == 0
            || table + SECTION_HEADER_LEN * info.section_count as usize != header_size as usize
            || header_size as usize > file.len()
            || file.get(HEADER_LEN + INFO_LEN..table) != Some(&[0u8; 16][..])) {
            return Err(FormatError::Damaged {
                what: "GR2 file information",
                detail: "unsupported or damaged format-7 information layout".to_string(),
            });
        }
        let crc_ok = file''')
patch(p,'''        let mut r = Reader::new("GR2 section table", file.get(table..).unwrap_or_default());''','''        if format7 && !crc_ok {
            return Err(FormatError::Damaged {
                what: "GR2 file information",
                detail: "format-7 CRC mismatch".to_string(),
            });
        }

        let mut r = Reader::new("GR2 section table", file.get(table..).unwrap_or_default());''')
patch(p,'''        // Lay the sections out in one image, each at its alignment.''','''        if format7 && sections.iter().any(|s| s.size != 0 &&
            !matches!(s.compression, Compression::None | Compression::Oodle1)) {
            return Err(FormatError::Unsupported {
                what: "GR2 section",
                detail: "format-7 compression outside the qualified static subset".to_string(),
            });
        }
        // Lay the sections out in one image, each at its alignment.''')
p="crates/m2-formats/src/gr2/model.rs"
patch(p,'''        let root = gr2.root();
        let textures_objects''','''        let root = gr2.root();
        // Format-7 curve layouts need separate fidelity qualification.
        // Never silently turn an unsupported animation into a static actor.
        if gr2.info.version == 7 && !root.objects("Animations")?.is_empty() {
            return Err(FormatError::Unsupported {
                what: "GR2 animation",
                detail: "format-7 animation not yet qualified".to_string(),
            });
        }
        let textures_objects''')
p=root/"crates/m2-formats/tests/gr2.rs"
s=p.read_text()
s+=r'''

// Build an internal test envelope using the existing writer's object and
// section data. The real Jinno sources are separate, private test inputs.
fn kos_format7_envelope(mut bytes: Vec<u8>) -> Vec<u8> {
    fn get(b: &[u8], at: usize) -> u32 {
        u32::from_le_bytes(b[at..at+4].try_into().unwrap())
    }
    fn put(b: &mut [u8], at: usize, value: u32) {
        b[at..at+4].copy_from_slice(&value.to_le_bytes());
    }
    let count=get(&bytes,48) as usize;
    let header=get(&bytes,16);
    let total=get(&bytes,36);
    assert_eq!(get(&bytes,44),56);
    bytes.splice(88..88,[0u8;16]);
    bytes[..16].copy_from_slice(&m2_formats::gr2::MAGIC_FORMAT_7);
    put(&mut bytes,16,header+16);
    put(&mut bytes,32,7);
    put(&mut bytes,36,total+16);
    put(&mut bytes,44,72);
    for i in 0..count {
        for field in [4,28,36] {
            let at=104+44*i+field;
            let old=get(&bytes,at);
            if old!=0 { put(&mut bytes,at,old+16); }
        }
    }
    let crc=crc32(&bytes[104..]);
    put(&mut bytes,40,crc);
    bytes
}

#[test]
fn kos_native_gr2_static_format7_readback() {
    for compression in [Compression::None, Compression::Oodle1] {
        let mut model=sample_model();
        model.animations.clear();
        let old=write_model(&model,compression).unwrap();
        let bytes=kos_format7_envelope(old);
        let gr2=Gr2::parse(&bytes).unwrap();
        assert_eq!(gr2.info.version,7);
        assert!(gr2.crc_ok);
        assert_eq!(Gr2File::read(&gr2).unwrap(),model);
        let mut damaged=bytes.clone();
        let last=damaged.len()-1;
        damaged[last]^=1;
        assert!(Gr2::parse(&damaged).is_err());
        let mut unknown=bytes.clone();
        unknown[88]=1;
        assert!(Gr2::parse(&unknown).is_err());
        let mut malformed=bytes.clone();
        malformed[44]=56;
        assert!(Gr2::parse(&malformed).is_err());
        let animated=kos_format7_envelope(write_model(&sample_model(),compression).unwrap());
        let parsed=Gr2::parse(&animated).unwrap();
        assert!(matches!(Gr2File::read(&parsed),
            Err(FormatError::Unsupported {what:"GR2 animation",..})));
    }
    println!("KOS_NATIVE_GR2_STATIC_FORMAT7_READBACK_PASS");
}
'''
p.write_text(s)
