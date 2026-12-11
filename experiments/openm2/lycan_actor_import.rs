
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


#[test]
fn kos_coverage_exposes_missing_source_and_partial_import() {
    // Existing upstream fixture: two NPC entries, one source script absent.
    // No substitute game files or new visual assets.
    let dir = Dir::new("kos-coverage");
    let client = script_client(&dir);
    let out = dir.path("coverage-assets");
    let path = dir.path("coverage.json");
    let result = openm2(&["assets","import","--client",&client,"--out",&out,
        "--coverage-report",&path]);
    assert!(result.status.success(), "{}{}", stdout(&result), stderr(&result));
    assert!(stdout(&result).contains("KOS_ASSET_COVERAGE_REPORT_WRITTEN"));
    let data: serde_json::Value = serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
    assert_eq!(data["scope"], "all_discovered");
    assert_eq!(data["import_revision"], 10010);
    assert_eq!(data["reference_version_verified"], false);
    assert_eq!(data["official_fidelity_verified"], false);
    let races = data["player_races"].as_array().unwrap();
    assert_eq!(races.len(), 9);
    assert_eq!(races[8]["race"], 8);
    assert_eq!(races[8]["script"], "wolfman_m.msm");
    assert_eq!(races[8]["source_present"], false);
    assert_eq!(races[8]["requested"], true);
    assert_eq!(races[8]["imported"], false);
    assert_eq!(data["npc"]["list_entries_discovered"], 2);
    assert_eq!(data["npc"]["missing_script_ids"], serde_json::json!([102]));
    assert_eq!(data["npc"]["imported_actor_ids"], serde_json::json!([101]));
    assert_eq!(data["maps"]["converted_unique"], 0);
    assert!(data["play"].is_object());
    assert_eq!(data["conversion_failure_count"].as_u64().unwrap() as usize,
        data["conversion_failures"].as_array().unwrap().len());
    assert!(openm2(&["assets","current",&out]).status.success());
    // Selected import cannot pretend to be the entire corpus.
    let selected = dir.path("selected");
    let selected_report = dir.path("selected.json");
    let result = openm2(&["assets","import","--client",&client,"--out",&selected,
        "--actor","d:/ymir work/pc/test/test.msm","--coverage-report",&selected_report]);
    assert!(result.status.success(), "{}{}", stdout(&result), stderr(&result));
    let selected: serde_json::Value = serde_json::from_slice(
        &std::fs::read(&selected_report).unwrap()).unwrap();
    assert_eq!(selected["scope"], "selected");
    assert!(selected["play"].is_null());
    assert_eq!(selected["player_races"][8]["requested"], false);
    // Never overwrite diagnostics or write them inside original/imported data.
    let old = std::fs::read(&path).unwrap();
    let result = openm2(&["assets","import","--client",&client,"--out",&dir.path("second"),
        "--coverage-report",&path]);
    assert!(!result.status.success());
    assert_eq!(std::fs::read(&path).unwrap(), old);
    let result = openm2(&["assets","import","--client",&client,"--out",&dir.path("third"),
        "--coverage-report",&format!("{client}/coverage.json")]);
    assert!(!result.status.success());
    assert!(!Path::new(&client).join("coverage.json").exists());
    println!("KOS_FULL_ASSET_COVERAGE_REPORT_PASS");
}
