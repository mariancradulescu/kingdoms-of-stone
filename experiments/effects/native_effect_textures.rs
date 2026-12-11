// Additional KOS qualification of the original effect library, appended to
// the pinned upstream effects integration test. Internal fixture only.
#[test]
fn kos_native_external_effect_textures_match_decoded_png() {
    use m2_formats::{RgbaImage, jpeg, tga};
    use m2_formats::jpeg::Jpeg;
    use m2_formats::dds::Dds;
    use m2_formats::tga::Tga;
    let dir = Dir::new("kos-native-textures");
    let (assets, _) = import(&dir, &client(&dir));
    let effect_path = Path::new(&assets).join(EFFECT);
    let original = std::fs::read_to_string(&effect_path).unwrap();
    assert!(original.contains("textures = [\"white.png\"]"));
    let folder = effect_path.parent().unwrap();
    let gray = RgbaImage::filled(16, 16, [96, 96, 96, 255]).unwrap();
    let dds = solid_dds([96, 96, 96, 255]);
    let tga = tga::encode(&gray, tga::Encoding {depth:32,rle:true,top_down:false}).unwrap();
    let jpg = jpeg::encode(&gray, &[(1,1)], 8, 0).unwrap();
    let progressive = jpeg::encode_progressive(&gray, &[(1,1)], 8).unwrap();
    let cases = [
        ("dds", dds.clone(), Dds::parse(&dds).unwrap().decode(0).unwrap()),
        ("tga", tga.clone(), Tga::parse(&tga).unwrap().decode().unwrap()),
        ("jpg", jpg.clone(), Jpeg::parse(&jpg).unwrap().decode().unwrap()),
        ("jpeg", progressive.clone(), Jpeg::parse(&progressive).unwrap().decode().unwrap()),
    ];
    let draw = |reference: &str, capture: &str, expect_note: bool| {
        std::fs::write(&effect_path, original.replace("white.png", reference)).unwrap();
        let png = dir.path(capture);
        let output = openm2(&["view", "effect", EFFECT, "--assets", &assets,
            "--size", "64x64", "--pitch", "0", "--frames", "4", "--duration", "0.5",
            "--seed", "1", "--software", "--screenshot", &png]);
        assert!(output.status.success(), "{}{}", stdout(&output), stderr(&output));
        let notes = stderr(&output);
        if expect_note {
            assert!(notes.contains("note: texture") && notes.contains(reference), "{notes}");
        } else {
            assert!(!notes.contains("note:"), "{notes}");
        }
        let bytes = std::fs::read(&png).unwrap();
        if let Ok(evidence) = std::env::var("KOS_EFFECT_EVIDENCE") {
            std::fs::write(Path::new(&evidence).join(capture), &bytes).unwrap();
        }
        m2_render::png::decode(&bytes).unwrap()
    };
    let white = draw("white.png", "original-white.png", false);
    for (ext, bytes, decoded) in cases {
        let name = format!("source.{ext}");
        std::fs::write(folder.join(&name), &bytes).unwrap();
        std::fs::write(folder.join("decoded.png"), m2_render::png::encode(&decoded).unwrap()).unwrap();
        let png = draw("decoded.png", &format!("{ext}-decoded.png"), false);
        let native = draw(&name, &format!("{ext}-native.png"), false);
        assert_eq!(native.pixels(), png.pixels(), "{ext}: actual effect frames differ");
        let changed = native.pixels().chunks_exact(4).zip(white.pixels().chunks_exact(4))
            .filter(|(a,b)| a != b).count();
        assert!(changed > 16, "{ext}: no meaningful texture change");
        assert_eq!(std::fs::read(folder.join(&name)).unwrap(), bytes);
        println!("KOS_EFFECT_TEXTURE {ext} exact frames, changed={changed}, source bytes unchanged");
    }
    std::fs::write(folder.join("broken.jpg"), b"not a JPEG").unwrap();
    draw("broken.jpg", "broken.jpg.png", true);
    draw("missing.tga", "missing.tga.png", true);
    println!("KOS_EFFECT_TEXTURE_NEGATIVES missing and malformed references diagnosed");
}
