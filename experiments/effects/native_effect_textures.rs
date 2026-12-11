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


#[test]
fn kos_effect_import_preserves_original_particle_and_mesh_sources() {
    use m2_formats::{RgbaImage, jpeg, tga};
    let dir = Dir::new("kos-native-import");
    let gray = RgbaImage::filled(16, 16, [96, 96, 96, 255]).unwrap();
    let tga = tga::encode(&gray, tga::Encoding {depth:32,rle:true,top_down:false}).unwrap();
    let jpg = jpeg::encode(&gray, &[(1,1)], 8, 0).unwrap();
    let progressive = jpeg::encode_progressive(&gray, &[(1,1)], 8).unwrap();
    let mut additional = effect();
    for element in &mut additional.elements {
        if let Element::Particle(p) = element {
            p.particle.textures = ["source.tga", "source.jpg", "source.jpeg", "white.dds"]
                .iter().map(|name| RawStr::from(*name)).collect();
        }
    }
    let client = client_with(&dir, vec![
        ("d:/ymir work/effect/test/native.mse", additional.write().unwrap()),
        ("d:/ymir work/effect/test/source.tga", tga.clone()),
        ("d:/ymir work/effect/test/source.jpg", jpg.clone()),
        ("d:/ymir work/effect/test/source.jpeg", progressive.clone()),
        // The modelling path says JPG but the candidate prefers the existing DDS.
        ("d:/ymir work/effect/test/ground copy.jpg", jpg),
    ]);
    let (png_assets, _) = import(&dir, &client);
    let native_assets = dir.path("native-assets");
    let output = openm2(&["assets","import","--client",&client,"--out",&native_assets,
        "--effect",SCRIPT,"--effect","d:/ymir work/effect/test/native.mse",
        "--preserve-effect-sources"]);
    assert!(output.status.success(), "{}{}", stdout(&output), stderr(&output));
    let native = Path::new(&native_assets).join("ymir work/effect/test");
    for (name, bytes) in [
        ("source.tga", tga),
        ("source.jpg", jpeg::encode(&gray, &[(1,1)], 8, 0).unwrap()),
        ("source.jpeg", progressive),
        ("white.dds", solid_dds([255,255,255,255])),
        ("ground copy.dds", solid_dds([255,255,255,255])),
    ] {
        assert_eq!(std::fs::read(native.join(name)).unwrap(), bytes, "{name}");
    }
    assert!(!native.join("ground copy.jpg").exists(), "DDS precedence was lost");
    assert!(!native.join("white.png").exists(), "native effect texture was flattened");
    let text = std::fs::read_to_string(native.join("native.effect.toml")).unwrap();
    assert!(text.contains("textures = [\"source.tga\", \"source.jpg\", \"source.jpeg\", \"white.dds\"]"), "{text}");
    let glb = std::fs::read(native.join("ground.glb")).unwrap();
    let parsed = m2_formats::gltf::Gltf::parse(&glb).unwrap().mesh_effect().unwrap();
    assert_eq!(parsed.effect.frame_count(), 2);
    assert_eq!(parsed.textures[0].as_ref().unwrap().file.to_text(), "ground copy.dds");
    let output = openm2(&["assets", "check", &native_assets]);
    assert!(output.status.success(), "{}{}", stdout(&output), stderr(&output));
    assert!(stdout(&output).contains("5 original texture images"), "{}", stdout(&output));
    let draw = |assets: &str, reference: &str, filename: &str| {
        let png = dir.path(filename);
        let output = openm2(&["view","effect",reference,"--assets",assets,
            "--size","64x64","--pitch","35","--frames","4","--duration","0.5",
            "--seed","1","--software","--screenshot",&png]);
        assert!(output.status.success(), "{}{}", stdout(&output), stderr(&output));
        assert!(!stderr(&output).contains("note:"), "{}", stderr(&output));
        let bytes = std::fs::read(&png).unwrap();
        if let Ok(evidence) = std::env::var("KOS_EFFECT_EVIDENCE") {
            std::fs::write(Path::new(&evidence).join(filename), &bytes).unwrap();
        }
        m2_render::png::decode(&bytes).unwrap()
    };
    let expected = draw(&png_assets,EFFECT,"import-png.png");
    let actual = draw(&native_assets,EFFECT,"import-native.png");
    assert_eq!(actual.pixels(), expected.pixels());
    draw(&native_assets,"ymir work/effect/test/native.effect.toml","import-mixed.png");
    // A native import cannot pass the checker with a missing mesh texture
    // or a malformed source container.
    std::fs::remove_file(native.join("ground copy.dds")).unwrap();
    let output = openm2(&["assets","check",&native_assets]);
    assert!(!output.status.success() && stdout(&output).contains("ground copy.dds"), "{}", stdout(&output));
    std::fs::write(native.join("ground copy.dds"), solid_dds([255,255,255,255])).unwrap();
    std::fs::write(native.join("source.jpeg"), b"invalid").unwrap();
    let output = openm2(&["assets","check",&native_assets]);
    assert!(!output.status.success() && stdout(&output).contains("source.jpeg"), "{}", stdout(&output));
    println!("KOS_EFFECT_IMPORT exact originals, DDS precedence, mesh binding, native frames and checker negatives");
}
