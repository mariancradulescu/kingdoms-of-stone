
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
