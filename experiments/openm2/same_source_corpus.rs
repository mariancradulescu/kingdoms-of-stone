
#[test]
fn kos_same_source_corpus_reconciliation() {
    // Use the existing upstream Metin2 content test corpus verbatim.
    // Missing graphic models and maps are intentional in this fixture.
    let folder = Folder::new();
    client(&folder);
    let output=folder.0.join("combined");
    let tool=std::env::var("KOS_CORPUS_TOOL").unwrap();
    let server=std::env::var("KOS_CORPUS_SERVER").unwrap();
    let result=Command::new("python3").arg(tool)
        .arg("--client").arg(folder.0.join("client"))
        .arg("--out").arg(&output)
        .arg("--openm2").arg(env!("CARGO_BIN_EXE_openm2"))
        .arg("--server").arg(server)
        .env("OPENM2_KEYS",folder.0.join("keys.toml")).output().unwrap();
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(output.join("result.json")).unwrap()).unwrap();
    assert_eq!(report["source_unchanged"],true,"{report}");
    assert_eq!(report["binaries_unchanged"],true);
    assert_eq!(report["steps"]["assets-import"],0,"{report}");
    assert_eq!(report["steps"]["content-import"],0,"{report}");
    assert_eq!(report["reconciliation_completed"],true,"{report}");
    assert_eq!(report["playability_verified"],false);
    let audit:serde_json::Value=serde_json::from_slice(
        &std::fs::read(output.join("reconciliation.json")).unwrap()).unwrap();
    assert!(audit["maps"].as_array().unwrap().iter().any(|m| m["name"]=="bare_map" && m["state"]=="missing_client_map"),"{audit}");
    assert!(audit["races"]["server_only"].as_array().unwrap().contains(&serde_json::json!(0)));
    assert!(audit["classic_races_without_actor"].as_array().unwrap().contains(&serde_json::json!(8)));
    assert!(audit["operator_only_tables_not_imported"].as_array().unwrap().contains(&serde_json::json!("drops.toml")));
    assert_eq!(result.status.success(),report["commands_succeeded"].as_bool().unwrap());
    println!("KOS_SAME_SOURCE_CORPUS_RECONCILIATION_PASS");
}


#[test]
fn kos_operator_tables_native_validation() {
    let folder = Folder::new();
    client(&folder);
    let imported = import(&folder,&[]);
    assert!(imported.status.success(),"{}",text(&imported.stderr));
    let supplement=folder.0.join("operator");
    std::fs::create_dir(&supplement).unwrap();
    // Existing upstream m2-content/tests/parse.rs authored test levels.
    let levels=b"format = 1\n\n[[level]]\nlevel = 1\nexperience = 250\n\n[[level]]\nlevel = 2\nexperience = 900\n";
    std::fs::write(supplement.join("levels.toml"),levels).unwrap();
    let tool=std::env::var("KOS_OPERATOR_TOOL").unwrap();
    let server=std::env::var("KOS_CORPUS_SERVER").unwrap();
    let execute=|name:&str| {
        Command::new("python3").arg(&tool)
            .arg("--content").arg(folder.0.join("content"))
            .arg("--operator").arg(&supplement)
            .arg("--out").arg(folder.0.join(name))
            .arg("--server").arg(&server).output().unwrap()
    };
    let result=execute("qualified");
    assert!(result.status.success(),"{}{}",text(&result.stdout),text(&result.stderr));
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(folder.0.join("qualified/result.json")).unwrap()).unwrap();
    assert_eq!(report["accepted"],true);
    assert_eq!(report["inputs_unchanged"],true);
    assert_eq!(report["output_conserved"],true);
    assert_eq!(report["official_fidelity_verified"],false);
    assert!(!report["missing_operator_tables"].as_array().unwrap().contains(&serde_json::json!("levels.toml")));
    assert_eq!(std::fs::read(folder.0.join("qualified/content/levels.toml")).unwrap(),levels);
    assert!(!folder.0.join("content/levels.toml").exists());
    // An actual native server schema failure, not a mock validator.
    std::fs::write(supplement.join("levels.toml"),b"format = 1\n[[level]]\nlevel = 0\nexperience = 0\n").unwrap();
    assert!(!execute("invalid").status.success());
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(folder.0.join("invalid/result.json")).unwrap()).unwrap();
    assert_eq!(report["accepted"],false);
    assert_ne!(report["content_check_exit"],0);
    // Importer-owned tables cannot be replaced even with a valid file.
    std::fs::write(supplement.join("maps.toml"),b"format = 1\n").unwrap();
    assert!(!execute("collision").status.success());
    assert!(!folder.0.join("collision").exists());
    println!("KOS_OPERATOR_TABLES_NATIVE_VALIDATION_PASS");
}
