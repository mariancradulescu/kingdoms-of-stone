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
