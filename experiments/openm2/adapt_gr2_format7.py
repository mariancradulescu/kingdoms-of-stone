"""Enable the observed 32-bit little-endian GR2 format-7 subset.

The original file remains intact. Share the existing Oodle1, relocations,
reflection, model and texture readers; no new renderer or decompressor.
Read only the eleven typed curve layouts observed in the original animations.
Unknown layouts, malformed curves and other compression types remain refused.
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
patch(p, '            .map(|a| read_animation(*a))',
         '            .map(|a| read_animation(*a, gr2.info.version == 7))')
patch(p, 'fn read_animation(animation: Object) -> Result<Animation, FormatError> {',
         'fn read_animation(animation: Object, format7: bool) -> Result<Animation, FormatError> {')
for name, dim in (("PositionCurve",3),("OrientationCurve",4),("ScaleShearCurve",9)):
    patch(p, f'read_curve(*t, "{name}", {dim})?', f'read_curve(*t, "{name}", {dim}, format7)?')
patch(p, '''fn read_curve(track: Object, name: &str, dimension: usize) -> Result<Curve, FormatError> {
    let Some(curve)''', '''fn read_curve(track: Object, name: &str, dimension: usize, format7: bool) -> Result<Curve, FormatError> {
    if format7 {
        let missing = || FormatError::Unsupported {
            what: "GR2 animation",
            detail: format!("format-7 track {name} has no qualified typed CurveData"),
        };
        let wrapper = track.object(name)?.ok_or_else(missing)?;
        let data = wrapper.object("CurveData")?.ok_or_else(missing)?;
        return format7_curve(data, dimension);
    }
    let Some(curve)''')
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


# Decode only the specific typed curves seen in private format-7 sources.
# Algorithm reference: Norbyte/lslib revision
# 6f5f6987d10d8485876b8368431c948e4dea4f83, LSLib/Granny/Model/CurveData.
# MIT license included in adapted native source below. No game bytes.
p=root/"crates/m2-formats/src/gr2/model.rs"
with p.open("a") as out:
    out.write(r'''

// Typed-curve decoding adapted from the independently authored LSLib
// (https://github.com/Norbyte/lslib/tree/6f5f6987d10d8485876b8368431c948e4dea4f83).
// Copyright (c) 2015 Norbyte
// The MIT License (MIT)
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.

fn format7_damaged(detail: impl Into<String>) -> FormatError {
    FormatError::Damaged { what: "GR2 typed curve", detail: detail.into() }
}

// Strict reflection: accept numeric inline arrays or arrays of one exact
// numeric member; do not silently substitute zero for malformed fields.
fn format7_values(data: Object<'_>, name: &str, kind: MemberKind)
    -> Result<Vec<f32>, FormatError>
{
    let values = match data.field(name)? {
        Some(Value::Numbers(n)) if n.kind() == kind => {
            if n.len() > MAX_ELEMENTS { return Err(too_many("GR2 typed curve", n.len())); }
            n.to_f32()?
        }
        Some(Value::Objects(a)) => {
            if a.len() > MAX_ELEMENTS { return Err(too_many("GR2 typed curve", a.len())); }
            let mut values = Vec::with_capacity(a.len());
            for o in a.iter() {
                let members = o.members()?;
                if members.len() != 1 || members[0].kind != kind {
                    return Err(format7_damaged(format!("invalid {name} element layout")));
                }
                match o.value(&members[0])? {
                    Value::Numbers(n) if n.kind() == kind && n.len() == 1 => {
                        values.push(n.get_f32(0)?);
                    }
                    _ => return Err(format7_damaged(format!("invalid {name} element"))),
                }
            }
            values
        }
        _ => return Err(format7_damaged(format!("missing or invalid {name}"))),
    };
    if values.iter().any(|v| !v.is_finite()) {
        return Err(format7_damaged(format!("nonfinite {name}")));
    }
    Ok(values)
}

fn format7_scalar(data: Object<'_>, name: &str, kind: MemberKind)
    -> Result<f32, FormatError>
{
    let values = format7_values(data, name, kind)?;
    if values.len() != 1 { return Err(format7_damaged(format!("invalid {name} width"))); }
    Ok(values[0])
}

fn format7_quantized(data: Object<'_>, format: u32)
    -> Result<(Vec<f32>, Vec<f32>), FormatError>
{
    let quaternion = matches!(format, 8 | 9);
    let scalar = matches!(format, 17 | 18);
    let wide = matches!(format, 8 | 10 | 17);
    let kind = if wide { MemberKind::UInt16 } else { MemberKind::UInt8 };
    let raw = format7_values(data, "KnotsControls", kind)?;
    let stride = if scalar { 2 } else { 4 };
    if raw.is_empty() || raw.len() % stride != 0 {
        return Err(format7_damaged("invalid packed knot/control length"));
    }
    let n = raw.len() / stride;
    let reciprocal = if quaternion {
        format7_scalar(data, "OneOverKnotScale", MemberKind::Real32)?
    } else {
        let upper = format7_scalar(data, "OneOverKnotScaleTrunc", MemberKind::UInt16)? as u32;
        f32::from_bits(upper << 16)
    };
    if !reciprocal.is_finite() || reciprocal <= 0.0 {
        return Err(format7_damaged("invalid reciprocal knot scale"));
    }
    let knots: Vec<f32> = raw[..n].iter().map(|x| x / reciprocal).collect();
    let mut controls = Vec::with_capacity(n * if quaternion { 4 } else { 3 });
    if quaternion {
        // LSLib D4nK8uC7u and D4nK16uC15u: the sign bit and two
        // swizzle bits describe the omitted component. The nibble table
        // gives separate offset/scale for each of the four components.
        const SCALE: [f32; 16] = [
            1.4142135, 0.70710677, 0.35355338, 0.35355338,
            0.35355338, 0.17677669, 0.17677669, 0.17677669,
            -1.4142135, -0.70710677, -0.35355338, -0.35355338,
            -0.35355338, -0.17677669, -0.17677669, -0.17677669,
        ];
        const OFFSET: [f32; 16] = [
            -0.70710677, -0.35355338, -0.53033006, -0.17677669,
            0.17677669, -0.17677669, -0.088388346, 0.0,
            0.70710677, 0.35355338, 0.53033006, 0.17677669,
            -0.17677669, 0.17677669, 0.088388346, -0.0,
        ];
        let selector = format7_scalar(data, "ScaleOffsetTableEntries", MemberKind::UInt16)? as u32;
        let high = if wide { 0x8000u32 } else { 0x80u32 };
        let mask = high - 1;
        let factor = if wide { 0.000030518509f32 } else { 0.0078740157f32 };
        let index = |j: usize| ((selector >> (4*j)) & 15) as usize;
        for packed in raw[n..].chunks_exact(3) {
            let a = packed[0] as u32;
            let b = packed[1] as u32;
            let c = packed[2] as u32;
            let omit = (((b & high != 0) as usize) << 1) | ((c & high != 0) as usize);
            let mut q = [0.0f32; 4];
            for (i, v) in [a,b,c].into_iter().enumerate() {
                let j = (omit + i + 1) & 3;
                q[j] = (v & mask) as f32 * (SCALE[index(j)] * factor) + OFFSET[index(j)];
            }
            let x = q[(omit+1)&3];
            let y = q[(omit+2)&3];
            let z = q[(omit+3)&3];
            let remainder = 1.0 - (x*x + y*y + z*z);
            if !remainder.is_finite() || remainder < 0.0 {
                return Err(format7_damaged("invalid packed quaternion"));
            }
            q[omit] = if a & high != 0 { -remainder.sqrt() } else { remainder.sqrt() };
            controls.extend_from_slice(&q);
        }
    } else {
        let scale = format7_values(data, "ControlScales", MemberKind::Real32)?;
        let offset = format7_values(data, "ControlOffsets", MemberKind::Real32)?;
        if scale.len() != 3 || offset.len() != 3 {
            return Err(format7_damaged("invalid position scale/offset width"));
        }
        for i in 0..n {
            for j in 0..3 {
                let v = raw[n + if scalar { i } else { 3*i+j }];
                controls.push(v * scale[j] + offset[j]);
            }
        }
    }
    Ok((knots, controls))
}

fn format7_curve(data: Object<'_>, dimension: usize) -> Result<Curve, FormatError> {
    let fields = data.members()?;
    let header = fields.first().ok_or_else(|| format7_damaged("empty typed curve"))?;
    let (format, expected_dim) = match header.name {
        b"CurveDataHeader_DaK32fC32f" => (1, dimension),
        b"CurveDataHeader_DaIdentity" => (2, dimension),
        b"CurveDataHeader_DaConstant32f" => (3, 9),
        b"CurveDataHeader_D3Constant32f" => (4, 3),
        b"CurveDataHeader_D4Constant32f" => (5, 4),
        b"CurveDataHeader_D4nK16uC15u" => (8, 4),
        b"CurveDataHeader_D4nK8uC7u" => (9, 4),
        b"CurveDataHeader_D3K16uC16u" => (10, 3),
        b"CurveDataHeader_D3K8uC8u" => (11, 3),
        b"CurveDataHeader_D3I1K16uC16u" => (17, 3),
        b"CurveDataHeader_D3I1K8uC8u" => (18, 3),
        _ => return Err(FormatError::Unsupported {
            what: "GR2 typed curve",
            detail: format!("unqualified type {}", header.name_text()),
        }),
    };
    if expected_dim != dimension || !matches!(dimension, 3|4|9) {
        return Err(format7_damaged("curve type does not match track dimension"));
    }
    let Value::Inline(h) = data.value(header)? else {
        return Err(format7_damaged("invalid typed curve header"));
    };
    if format7_scalar(h, "Format", MemberKind::UInt8)? as u32 != format {
        return Err(format7_damaged("curve format code/header mismatch"));
    }
    let degree = format7_scalar(h, "Degree", MemberKind::UInt8)? as u32;
    if degree > MAX_DEGREE || (matches!(format, 2..=5) && degree != 0) {
        return Err(format7_damaged("unsupported curve degree"));
    }
    let (knots, controls) = match format {
        1 => (format7_values(data, "Knots", MemberKind::Real32)?,
              format7_values(data, "Controls", MemberKind::Real32)?),
        2 => {
            if format7_scalar(data, "Dimension", MemberKind::Int16)? != dimension as f32 {
                return Err(format7_damaged("identity dimension mismatch"));
            }
            let identity = match dimension {
                3 => vec![0.0; 3],
                4 => vec![0.0,0.0,0.0,1.0],
                9 => vec![1.0,0.0,0.0,0.0,1.0,0.0,0.0,0.0,1.0],
                _ => unreachable!(),
            };
            (vec![0.0],identity)
        }
        3..=5 => (vec![0.0],format7_values(data, "Controls", MemberKind::Real32)?),
        _ => format7_quantized(data,format)?,
    };
    // Older exporter data can explicitly store an unanimated component as
    // two empty float arrays. Preserve the existing native empty-curve
    // semantics (no sample; pose keeps its rest component), not identity keys.
    // Only the exact format-1, degree-zero, two-empty-array case is qualified.
    if format == 1 && degree == 0 && knots.is_empty() && controls.is_empty() {
        return Ok(Curve { degree, dimension, knots, controls });
    }
    if knots.is_empty() || knots.len() > MAX_ELEMENTS ||
        knots.len().checked_mul(dimension) != Some(controls.len()) ||
        knots.iter().any(|t| !t.is_finite() || *t < 0.0) ||
        knots.windows(2).any(|p| p[0] > p[1]) ||
        controls.iter().any(|x| !x.is_finite()) {
        return Err(format7_damaged("invalid decoded knots or controls"));
    }
    Ok(Curve { degree, dimension, knots, controls })
}
''')

# Test uses native writer and reader, not a second renderer.
with (root/"crates/m2-formats/tests/gr2.rs").open("a") as out:
    out.write(Path(__file__).with_name("gr2_typed_curve_tests.rs").read_text())


# 64-bit little-endian stored format-7 reader, for the distinct Tieru and
# Armonia2 pointer layout identified in #139. Keep the 32-bit writer unchanged.
# Format facts: Norbyte/lslib Format.cs and Reader.cs, pinned revision
# 6f5f6987d10d8485876b8368431c948e4dea4f83. No private payloads in the fixture.
p="crates/m2-formats/src/gr2/mod.rs"
patch(p,"/// The file format version emitted by the existing writer (format 6).",
        """/// Observed little-endian 64-bit format-7 signature.
pub const MAGIC_FORMAT_7_64: [u8; 16] = [
    0xE5, 0x9B, 0x49, 0x5E, 0x6F, 0x63, 0x1F, 0x14, 0x1E, 0x13, 0xEB, 0xA9, 0x90, 0xBE, 0xED, 0xC4,
];

/// The file format version emitted by the existing writer (format 6).""")
patch(p,"    image: Vec<u8>,\n    relocations:", "    pointer_width: u32,\n    image: Vec<u8>,\n    relocations:")
patch(p,"        let format7 = magic == MAGIC_FORMAT_7;",
        """        let format64 = magic == MAGIC_FORMAT_7_64;
        let format7 = magic == MAGIC_FORMAT_7 || format64;
        let pointer_width = if format64 { 8 } else { 4 };""")
patch(p,"        // Lay the sections out in one image, each at its alignment.",
        """        // Oodle1 operates on byte streams, independent of serialized pointer
        // width. Admit the observed format-7 LE64 layout with uncompressed
        // relocation tables, ordered stream ends and no mixed marshalling.
        // Leave all other compression codes outside this qualification.
        if format64 && sections.iter().any(|s| match s.compression {
            Compression::None => s.data_size != s.size,
            Compression::Oodle1 => s.marshallings != 0
                || s.first16 > s.first8 || s.first8 > s.size
                || (s.size == 0) != (s.data_size == 0),
            _ => true,
        }) {
            return Err(FormatError::Unsupported {
                what: "GR2 64-bit section",
                detail: "only exact stored or bounded Oodle1 sections without mixed marshalling are qualified".to_string(),
            });
        }
        // Lay the sections out in one image, each at its alignment.""")
patch(p,"offset.checked_add(4).is_none_or(|end| end > section.size)",
        "offset.checked_add(pointer_width).is_none_or(|end| end > section.size)")
patch(p,"                relocations.insert(base + offset, address);",
        """                if relocations.insert(base + offset, address).is_some() && format64 {
                    return Err(FormatError::Damaged {
                        what: "GR2 relocations",
                        detail: "duplicate 64-bit relocation slot".to_string(),
                    });
                }""")
patch(p,"            crc_ok,\n            image,", "            crc_ok,\n            pointer_width,\n            image,")
patch(p,"    /// Size of the decompressed image.",
        """    /// Serialized pointer width, independent of the host architecture.
    pub fn pointer_width(&self) -> u32 {
        self.pointer_width
    }

    /// Size of the decompressed image.""")
p="crates/m2-formats/src/gr2/object.rs"
patch(p,"    /// True for the number kinds (integers and floats).",
        """    // Keep element_size() as the 32-bit writer contract.
    fn read_element_size(self, width: u32) -> u32 {
        match self {
            Self::Reference | Self::String | Self::EmptyReference => width,
            Self::VariantReference => 2 * width,
            Self::ReferenceToArray | Self::ArrayOfReferences => 4 + width,
            Self::ReferenceToVariantArray => 4 + 2 * width,
            _ => self.element_size(),
        }
    }

    /// True for the number kinds (integers and floats).""")
patch(p,"        let mut members = Vec::new();\n        let mut offset = 0u32;",
        """        let width = self.pointer_width();
        // packed type/name/type-reference/array/three tags/unused pointer
        let member_len = 20 + 3 * width;
        let mut members = Vec::new();
        let mut offset = 0u32;""")
patch(p,".checked_add(index as u32 * MEMBER_LEN)",".checked_add(index as u32 * member_len)")
patch(p,"            let raw = self.u32_at(record)?;",
        """            self.bytes(record, member_len as usize)?;
            let raw = self.u32_at(record)?;""")
patch(p,"            let nested = self.pointer_at(record + 8);\n            let array = self.u32_at(record + 12)?;",
        """            let nested = self.pointer_at(record + 4 + width);
            let array = self.u32_at(record + 4 + 2 * width)?;""")
patch(p,"                _ => kind.element_size(),","                _ => kind.read_element_size(width),")
patch(p,"        let count = member.array.max(1);","        let width = gr2.pointer_width();\n        let count = member.array.max(1);")
patch(p,"                let target = gr2.pointer_at(at + 4);","                let target = gr2.pointer_at(at + width);")
patch(p,"                let count = gr2.u32_at(at + 4)?;\n                match (layout, gr2.pointer_at(at + 8)) {",
        """                let count = gr2.u32_at(at + width)?;
                match (layout, gr2.pointer_at(at + width + 4)) {""")
patch(p,"                        let len = (count as usize).saturating_mul(4);",
        "                        let len = (count as usize).saturating_mul(width as usize);")
patch(p,"                                    gr2.pointer_at(list + 4 * i)","                                    gr2.pointer_at(list + width * i)")
# The section offsets/relocations remain u32; only serialized pointer slots
# and packed reflected member/array sizes widen. No magic rewriting.
with (root/"crates/m2-formats/tests/gr2.rs").open("a") as out:
    out.write(r'''

// Independent generated 64-bit stored fixture: packed reflection records,
// every pointer-bearing layout used by the reader, and a malformed slot.
fn kos_stored64_fixture() -> Vec<u8> {
    fn put(b: &mut [u8], at: usize, v: u32) {
        b[at..at+4].copy_from_slice(&v.to_le_bytes());
    }
    let mut image = vec![0u8; 1024];
    let mut reloc: Vec<(u32,u32)> = Vec::new();
    let leaf = 440u32;
    let mut string_at = 660usize;
    let defs = [
        (8, "Text", false), (2, "Ref", true), (5, "Variant", false),
        (3, "Array", true), (4, "Refs", true), (7, "Variants", false),
        (22, "Empty", false), (20, "Number", false), (1, "Inline", true),
    ];
    for (i, (kind, name, nested)) in defs.into_iter().enumerate() {
        let rec = 44*i;
        put(&mut image, rec, kind);
        reloc.push((rec as u32+4, string_at as u32));
        if nested { reloc.push((rec as u32+12, leaf)); }
        image[string_at..string_at+name.len()].copy_from_slice(name.as_bytes());
        string_at += name.len()+1;
    }
    put(&mut image, leaf as usize, 19);
    reloc.push((leaf+4, string_at as u32));
    image[string_at] = b'X';
    let obj = 528u32;
    reloc.extend([
        (obj,648), (obj+8,624),
        (obj+16,leaf), (obj+24,628),
        (obj+36,624), (obj+48,632),
        (obj+56,leaf), (obj+68,624),
        (632,624), (640,628),
    ]);
    put(&mut image,(obj+32) as usize,2);
    put(&mut image,(obj+44) as usize,2);
    put(&mut image,(obj+64) as usize,2);
    put(&mut image,(obj+84) as usize,77);
    put(&mut image,(obj+88) as usize,99);
    put(&mut image,624,11);
    put(&mut image,628,22);
    image[648..654].copy_from_slice(b"hello\0");
    let header = 148usize;
    let data_offset = header+12*reloc.len();
    let mut file = vec![0u8; data_offset+image.len()];
    file[..16].copy_from_slice(&m2_formats::gr2::MAGIC_FORMAT_7_64);
    let total=file.len() as u32;
    for (at,value) in [
        (16,header as u32),(32,7),(36,total),(44,72),(48,1),
        (52,0),(56,0),(60,0),(64,obj),
        (108,data_offset as u32),(112,image.len() as u32),
        (116,image.len() as u32),(120,8),(124,image.len() as u32),
        (128,image.len() as u32),(132,header as u32),(136,reloc.len() as u32),
    ] { put(&mut file,at,value); }
    for (i,(slot,target)) in reloc.into_iter().enumerate() {
        put(&mut file,header+12*i,slot);
        put(&mut file,header+12*i+8,target);
    }
    file[data_offset..].copy_from_slice(&image);
    let crc=crc32(&file[104..]);
    put(&mut file,40,crc);
    file
}

#[test]
fn kos_native_gr2_stored64_reflection() {
    let bytes=kos_stored64_fixture();
    let gr2=Gr2::parse(&bytes).unwrap();
    assert_eq!(gr2.pointer_width(),8);
    assert!(gr2.crc_ok);
    let root=gr2.root();
    assert_eq!(root.str("Text").unwrap(),Some(&b"hello"[..]));
    assert_eq!(root.object("Ref").unwrap().unwrap().int("X").unwrap(),Some(11));
    assert_eq!(root.object("Variant").unwrap().unwrap().int("X").unwrap(),Some(22));
    for name in ["Array","Refs","Variants"] {
        let rows=root.objects(name).unwrap();
        assert_eq!(rows.len(),2);
        assert_eq!(rows[0].int("X").unwrap(),Some(11));
        assert_eq!(rows[1].int("X").unwrap(),Some(22));
    }
    assert!(matches!(root.field("Empty").unwrap(),Some(Value::Empty)));
    assert_eq!(root.int("Number").unwrap(),Some(77));
    assert_eq!(root.object("Inline").unwrap().unwrap().int("X").unwrap(),Some(99));
    let mut bad=bytes.clone();
    bad[148..152].copy_from_slice(&1020u32.to_le_bytes());
    let crc=crc32(&bad[104..]);
    bad[40..44].copy_from_slice(&crc.to_le_bytes());
    assert!(Gr2::parse(&bad).is_err());
    let mut unsupported=bytes.clone();
    unsupported[104..108].copy_from_slice(&3u32.to_le_bytes());
    let crc=crc32(&unsupported[104..]);
    unsupported[40..44].copy_from_slice(&crc.to_le_bytes());
    assert!(Gr2::parse(&unsupported).is_err());

    println!("KOS_NATIVE_GR2_STORED64_REFLECTION_PASS");
}

#[test]
fn kos_native_gr2_oodle1_64_reflection() {
    fn put(b: &mut [u8], at: usize, v: u32) {
        b[at..at+4].copy_from_slice(&v.to_le_bytes());
    }
    fn seal(b: &mut [u8]) {
        let c=crc32(&b[104..]);
        put(b,40,c);
    }
    let stored=kos_stored64_fixture();
    let at=u32::from_le_bytes(stored[108..112].try_into().unwrap()) as usize;
    let raw=&stored[at..];
    let expected=Gr2::parse(&stored).unwrap();
    for ends in [[256,512,1024],[256,256,1024],[1024,1024,1024]] {
        let payload=m2_formats::oodle1::compress(raw,ends).unwrap();
        let mut f=stored[..at].to_vec();
        f.extend_from_slice(&payload);
        let len=f.len() as u32;
        put(&mut f,36,len);
        put(&mut f,104,2);
        put(&mut f,112,payload.len() as u32);
        put(&mut f,124,ends[0] as u32);
        put(&mut f,128,ends[1] as u32);
        seal(&mut f);
        let decoded=Gr2::parse(&f).unwrap();
        assert_eq!(decoded.pointer_width(),8);
        assert!(decoded.crc_ok);
        let root=decoded.root();
        assert_eq!(root.str("Text").unwrap(),expected.root().str("Text").unwrap());
        assert_eq!(root.object("Ref").unwrap().unwrap().int("X").unwrap(),Some(11));
        assert_eq!(root.object("Variant").unwrap().unwrap().int("X").unwrap(),Some(22));
        for n in ["Array","Refs","Variants"] {
            let rows=root.objects(n).unwrap();
            assert_eq!(rows.len(),2);
            assert_eq!(rows[0].int("X").unwrap(),Some(11));
            assert_eq!(rows[1].int("X").unwrap(),Some(22));
        }
        assert!(matches!(root.field("Empty").unwrap(),Some(Value::Empty)));
        assert_eq!(root.int("Number").unwrap(),Some(77));
        assert_eq!(root.object("Inline").unwrap().unwrap().int("X").unwrap(),Some(99));
        for (off,value) in [(104,3),(124,1025),(144,1),(112,0),(148,1020)] {
            let mut bad=f.clone();
            put(&mut bad,off,value);
            seal(&mut bad);
            assert!(Gr2::parse(&bad).is_err(),"accepted malformed field {off}");
        }
        let mut corrupt=f.clone();
        let last=corrupt.len()-1;
        corrupt[last]^=1;
        assert!(Gr2::parse(&corrupt).is_err());
    }
    println!("KOS_NATIVE_GR2_OODLE1_64_REFLECTION_PASS");
}
''')
