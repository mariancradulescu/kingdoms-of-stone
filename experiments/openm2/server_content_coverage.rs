
#[test]
fn kos_server_import_preserves_lycan_run_motion_and_reports_losses() {
    // Existing upstream fixture, extended only with an identity and motion
    // metadata for the fifth class. The synthetic speed tests transport.
    let folder = Folder::new();
    client_with_lycan(&folder, true);
    let path=folder.0.join("server-coverage.json");
    let output=import(&folder,&["--coverage-report",path.to_str().unwrap()]);
    assert!(output.status.success(),"{}{}",text(&output.stdout),text(&output.stderr));
    let sources=read_content(&folder.0.join("content"));
    let content=parse(&sources).unwrap();
    assert_eq!(content.race(0).unwrap().run_speed,4.5);
    assert_eq!(content.race(8).unwrap().run_speed,5.0);
    assert!(content.race(9).is_none());
    let lycan = content.skill(170).unwrap();
    assert_eq!(lycan.job, SkillJob::Lycan);
    assert_eq!(lycan.job.job(), Some(4));
    assert!(lycan.amount.is_some());
    for id in [171,172,176] {
        assert!(content.skill(id).is_none(), "unqualified Lycan identity {id}");
    }
    assert!(content.skill(1).is_some());
    println!("KOS_LYCAN_SKILL_SOURCE_READBACK_PASS");
    let json:serde_json::Value=serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
    assert_eq!(json["content_import_revision"],10003);
    assert_eq!(json["official_fidelity_verified"],false);
    assert_eq!(json["converted"]["races"][8]["source_motion_found"],true);
    assert_eq!(json["converted"]["races"][8]["run_speed"],5.0);
    assert_eq!(json["converted"]["races"][8]["creation_qualified"],false);
    assert_eq!(json["converted"]["races"][3]["run_speed"],serde_json::Value::Null);
    assert_eq!(json["converted"]["maps"].as_array().unwrap().len(),3);
    assert_eq!(json["conversion_losses"]["skipped_vnums"],1);
    assert_eq!(content.monster(70_000).unwrap().vnum,70_000);
    assert!(content.monster(0).is_none());
    assert_eq!(json["conversion_losses"]["unread_formulas"],1);
    assert!(json["spawn_conversion"]["missing_packs"].is_object());
    assert!(json["operator_only_tables_not_imported"].as_array().unwrap().contains(&serde_json::json!("drops.toml")));
    let original=std::fs::read(&path).unwrap();
    let output=import(&folder,&["--force","--coverage-report",path.to_str().unwrap()]);
    assert!(!output.status.success());
    assert_eq!(std::fs::read(&path).unwrap(),original);
    let forbidden=folder.0.join("client/coverage.json");
    let output=import(&folder,&["--force","--coverage-report",forbidden.to_str().unwrap()]);
    assert!(!output.status.success());
    assert!(!forbidden.exists());
    println!("KOS_SERVER_CONTENT_LYCAN_AND_COVERAGE_PASS");
}
