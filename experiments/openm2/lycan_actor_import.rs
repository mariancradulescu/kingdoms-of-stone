
#[test]
fn kos_import_discovers_lycan_identity_and_source_motions() {
    // Reuse the upstream binary fixture writer. The fixture is NOT Lycan art.
    // Test only the Metin2-specific script identity and existing import path.
    let dir = Dir::new("kos-lycan-identity");
    let client = script_client(&dir);
    let race = RaceData {
        base_model: Some(RawStr::from("d:/ymir work/pc3/wolfman/body.gr2")),
        ..RaceData::default()
    };
    let motion = MotionData {
        motion_file: RawStr::from("d:/ymir work/pc3/wolfman/general/run.gr2"),
        duration: Some(1.0), ..MotionData::default()
    };
    let keys = Keys::none();
    let mut pack = ArchiveWriter::new();
    let mut add = |name: &str, bytes: &[u8]| {
        pack.add(name.as_bytes(), bytes, EntryKind::Lzo, &keys).unwrap();
    };
    add("wolfman_m.msm", &race.write().unwrap());
    add("d:/ymir work/pc3/wolfman/body.gr2", &write_model(&quad(&[]), Compression::None).unwrap());
    add("d:/ymir work/pc3/wolfman/general/run.msa", &motion.write().unwrap());
    add("d:/ymir work/pc3/wolfman/general/run.gr2", &write_model(&slide(), Compression::None).unwrap());
    let (eix, epk) = pack.finish(None).unwrap();
    dir.write("client/pack/wolfman.eix", &eix);
    dir.write("client/pack/wolfman.epk", &epk);
    let out = dir.path("lycan-assets");
    let output = openm2(&["assets","import","--client",&client,"--out",&out,"--actor","wolfman_m.msm"]);
    assert!(output.status.success(), "{}{}", stdout(&output), stderr(&output));
    assert!(stdout(&output).contains("imported 1 actors (1 player races, 0 monsters)"), "{}", stdout(&output));
    let folder = std::fs::read_to_string(Path::new(&out).join("assets.toml")).unwrap();
    assert!(folder.contains("race = 8\nactor = \"wolfman_m.actor.toml\""), "{folder}");
    let actor = std::fs::read_to_string(Path::new(&out).join("wolfman_m.actor.toml")).unwrap();
    assert!(actor.contains("ymir work/pc3/wolfman/body.glb"), "{actor}");
    assert!(actor.contains("ymir work/pc3/wolfman/general/run.motion.toml"), "{actor}");
    let output = openm2(&["assets","check",&out]);
    assert!(output.status.success(), "{}{}", stdout(&output), stderr(&output));
    // Removing the original race script must not silently invent a replacement.
    std::fs::remove_file(dir.path("client/pack/wolfman.eix")).unwrap();
    std::fs::remove_file(dir.path("client/pack/wolfman.epk")).unwrap();
    let absent = dir.path("absent-lycan-assets");
    let output = openm2(&["assets","import","--client",&client,"--out",&absent,"--actor","wolfman_m.msm"]);
    assert!(!output.status.success(), "missing source accepted");
    assert!(stderr(&output).contains("wolfman_m.msm is not in the client"), "{}", stderr(&output));
    println!("KOS_LYCAN_ACTOR_SOURCE_IDENTITY_AND_MOTION_PASS");
}
