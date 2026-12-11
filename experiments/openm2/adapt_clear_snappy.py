#!/usr/bin/env python3
"""Reuse the pinned Rust Snappy library for clear MCSP containers.

Only unencrypted MCSP containers are qualified here. Existing LZO handling
is retained, and protected MCSP/entry type 6 remain unsupported. No key
acquisition or access-control changes. The modern proto records are exported
without conversion into the legacy gameplay schema.
"""
from pathlib import Path
import sys

root=Path(sys.argv[1])
def patch(path,old,new,count=1):
    p=root/path
    s=p.read_text()
    if s.count(old)!=count:
        raise ValueError(f"{path}: expected {count} exact matches: {old[:100]}")
    p.write_text(s.replace(old,new))

patch("crates/m2-formats/Cargo.toml",
      "thiserror.workspace = true\n",
      'thiserror.workspace = true\nsnap = "=1.1.2"\n')
patch("Cargo.lock",'''name = "m2-formats"
version = "0.21.0"
dependencies = [
 "lzokay-native",
 "proptest",
 "serde",
 "serde_json",
 "thiserror 2.0.21",
]''','''name = "m2-formats"
version = "0.21.0"
dependencies = [
 "lzokay-native",
 "proptest",
 "serde",
 "serde_json",
 "snap",
 "thiserror 2.0.21",
]''')
patch("Cargo.lock",'''[[package]]
name = "socket2"''','''[[package]]
name = "snap"
version = "1.1.2"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "199905e6153d6405f9728fe44daace35f8f837bbf830bb6e85fbd5828709a886"

[[package]]
name = "socket2"''')
p="crates/m2-formats/src/container.rs"
patch(p,'''    if magic == SNAPPY_MAGIC {
        return Err(FormatError::Unsupported {
            what,
            detail: "Snappy (`MCSP`) containers are not supported yet".to_owned(),
        });
    }
    if magic != MAGIC {''','''    if magic != MAGIC && magic != SNAPPY_MAGIC {''')
# Keep the existing BadMagic text for legacy regression. Explain additional
# accepted magic in the new Snappy path documentation.
patch(p,'''    let header = read_header(what, bytes)?;
    let real_size''','''    let header = read_header(what, bytes)?;
    let magic = Reader::new(what, bytes).array::<4>()?;
    let real_size''')
patch(p,'''    let stream = if header.encrypted_size == 0 {
        r.magic(MAGIC, "`MCOZ` at the start of the payload")?;''','''    if magic == SNAPPY_MAGIC {
        if header.encrypted_size != 0 {
            return Err(FormatError::Unsupported {
                what,
                detail: "protected MCSP containers are not qualified".to_owned(),
            });
        }
        r.magic(SNAPPY_MAGIC, "`MCSP` at the start of the payload")?;
        let stream = r.take(compressed_size)?;
        let error = |e: snap::Error| FormatError::Damaged {
            what,
            detail: format!("Snappy: {e}"),
        };
        // Query the actual Snappy stream length BEFORE allocating. Reject
        // disagreement with the container header, including oversized claims.
        let declared = snap::raw::decompress_len(stream).map_err(error)?;
        if declared != real_size {
            return Err(FormatError::WrongSize {
                what,
                expected: real_size as u64,
                actual: declared as u64,
            });
        }
        let mut output = vec![0; real_size];
        let written = snap::raw::Decoder::new().decompress(stream, &mut output).map_err(error)?;
        if written != real_size {
            return Err(FormatError::WrongSize {
                what,
                expected: real_size as u64,
                actual: written as u64,
            });
        }
        return Ok(output);
    }
    let stream = if header.encrypted_size == 0 {
        r.magic(MAGIC, "`MCOZ` at the start of the payload")?;''')
patch("crates/m2-formats/src/eterpack.rs",'''        } else if magic == container::MAGIC {''',
      '''        } else if magic == container::MAGIC || magic == container::SNAPPY_MAGIC {''')
# Retain a negative regression for mismatched outer and inner signatures.
patch("crates/m2-formats/tests/container.rs",'''fn snappy_is_reported_as_unsupported()''',
      '''fn snappy_rejects_lzo_inner_magic()''')
patch("crates/m2-formats/tests/container.rs",'''    assert!(matches!(error, FormatError::Unsupported { .. }), "{error}");''',
      '''    assert!(matches!(error, FormatError::BadMagic { .. }), "{error}");''')
