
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


#[test]
fn kos_native_group_table_import_restores_spawn_and_calls() {
    let folder = Folder::new();
    client(&folder);
    let output=folder.0.join("with-packs");
    let group=folder.0.join("group.txt");
    // Upstream's existing test pack 7 and test-only mob IDs.
    let bytes=b"Group test\n{\nVnum 7\nLeader leader 1001\n1 member 1001\n2 member 1001\n}\n";
    std::fs::write(&group,bytes).unwrap();
    let result=Command::new("python3").arg(std::env::var("KOS_CORPUS_TOOL").unwrap())
        .arg("--client").arg(folder.0.join("client"))
        .arg("--out").arg(&output)
        .arg("--openm2").arg(env!("CARGO_BIN_EXE_openm2"))
        .arg("--server").arg(std::env::var("KOS_CORPUS_SERVER").unwrap())
        .arg("--group-txt").arg(&group)
        .env("OPENM2_KEYS",folder.0.join("keys.toml")).output().unwrap();
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(output.join("result.json")).unwrap()).unwrap();
    assert_eq!(report["steps"]["content-import"],0,"{report}");
    assert_eq!(report["reconciliation_completed"],true,"{report}");
    assert_eq!(result.status.success(),report["commands_succeeded"].as_bool().unwrap());
    assert_eq!(report["server_group_table"]["packs"],1);
    assert_eq!(report["server_group_table"]["members"],2);
    assert_eq!(report["server_group_table"]["source_unchanged"],true);
    assert_eq!(report["server_group_table"]["packs_unchanged"],true);
    assert_eq!(report["server_group_table"]["group_group_supported"],false);
    assert_eq!(report["steps"]["content-check"],0);
    assert_eq!(std::fs::read(&group).unwrap(),bytes);
    let content=parse(&read_content(&output.join("content"))).unwrap();
    let pack=content.groups().iter().find(|g|g.spawned==Spawned::Pack(7)).unwrap();
    assert_eq!(pack.count,3);
    assert_eq!(content.monster(1005).unwrap().calls,[7]);
    let coverage:serde_json::Value=serde_json::from_slice(
        &std::fs::read(output.join("server.json")).unwrap()).unwrap();
    // Pack 8 is not supplied; neither the spawn nor the stone's call is fabricated.
    assert!(coverage["spawn_conversion"]["missing_packs"].get("8").is_some());
    assert_eq!(coverage["spawn_conversion"]["missing_calls"]["1005"],serde_json::json!([8]));
    println!("KOS_NATIVE_GROUP_TABLE_RESTORES_SPAWNS_AND_CALLS_PASS");
}


#[test]
fn kos_native_server_map_spawns_replace_client_map_sources() {
    let folder = Folder::new();
    client(&folder);
    let output=folder.0.join("server-map-corpus");
    let root=folder.0.join("server-maps");
    let map=root.join("test_map");
    std::fs::create_dir_all(&map).unwrap();
    // Existing upstream fixture's identities. These are not game-world data.
    for (name, line) in [
        ("regen.txt","ma 20 30 0 0 0 1 1m 100 2 1001\n"),
        ("npc.txt","m 30 40 0 0 0 3 1m 100 1 1002\n"),
        ("boss.txt","m 40 50 0 0 0 1 2h 100 1 1004\n"),
        ("stone.txt","m 50 60 0 0 0 1 5m 100 1 1005\n"),
    ] {
        std::fs::write(map.join(name),line).unwrap();
    }
    let execute=|name:&Path| {
        Command::new("python3").arg(std::env::var("KOS_CORPUS_TOOL").unwrap())
            .arg("--client").arg(folder.0.join("client"))
            .arg("--out").arg(name)
            .arg("--openm2").arg(env!("CARGO_BIN_EXE_openm2"))
            .arg("--server").arg(std::env::var("KOS_CORPUS_SERVER").unwrap())
            .arg("--server-map-root").arg(&root)
            .env("OPENM2_KEYS",folder.0.join("keys.toml")).output().unwrap()
    };
    let result=execute(&output);
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(output.join("result.json")).unwrap()).unwrap();
    assert_eq!(report["steps"]["content-import"],0,"{report}");
    assert_eq!(report["steps"]["content-check"],0,"{report}");
    assert_eq!(report["server_map_sources"]["source_selection_verified"],true);
    assert_eq!(report["server_map_sources"]["source_unchanged"],true);
    assert_eq!(report["server_map_sources"]["files"].as_array().unwrap().len(),4);
    assert_eq!(result.status.success(),report["commands_succeeded"].as_bool().unwrap());
    let coverage:serde_json::Value=serde_json::from_slice(
        &std::fs::read(output.join("server.json")).unwrap()).unwrap();
    assert_eq!(coverage["spawn_conversion"]["server_spawn_sources"][0],
        serde_json::json!({"map":"test_map","files":["regen.txt","npc.txt","boss.txt","stone.txt"],"lines":4}));
    assert!(!coverage["spawn_conversion"]["client_spawn_maps"].as_array().unwrap().contains(&serde_json::json!("test_map")));
    let content=parse(&read_content(&output.join("content"))).unwrap();
    let groups:Vec<_>=content.groups().iter().filter(|g|
        (460_000..511_200).contains(&g.centre.0) && (960_000..985_600).contains(&g.centre.1)).collect();
    assert_eq!(groups.len(),3);
    for (id,centre,count,time) in [
        (1001,(462_000,963_000),2,60_000),
        (1004,(464_000,965_000),1,7_200_000),
        (1005,(465_000,966_000),1,300_000),
    ] {
        let g=groups.iter().find(|g|g.spawned==Spawned::Monster(id)).unwrap();
        assert_eq!((g.centre,g.count,g.respawn_ms),(centre,count,time));
        assert_eq!(g.force_aggressive,id==1001);
    }
    assert!(content.npcs().iter().any(|n| n.monster==1002 && n.at==(463_000,964_000)));
    // A malformed explicit server source must fail, not silently use client spawns.
    std::fs::write(map.join("boss.txt"),b"broken server line\n").unwrap();
    let bad=folder.0.join("bad-server-map");
    assert!(!execute(&bad).status.success());
    let bad_report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(bad.join("result.json")).unwrap()).unwrap();
    assert_ne!(bad_report["steps"]["content-import"],0);
    assert_eq!(bad_report["steps"]["assets-import"],0);
    assert!(!bad.join("content/spawns/imported.toml").exists());
    // Unknown server map names must not be applied to an unrelated client map.
    std::fs::remove_dir_all(&map).unwrap();
    let unknown=root.join("not_in_atlas");
    std::fs::create_dir(&unknown).unwrap();
    std::fs::write(unknown.join("regen.txt"),b"").unwrap();
    let rejected=folder.0.join("unknown-server-map");
    assert!(!execute(&rejected).status.success());
    assert!(text(&std::fs::read(rejected.join("content-import.log")).unwrap())
        .contains("unknown or duplicate atlas map"));
    println!("KOS_SERVER_MAP_SPAWN_NATIVE_READBACK_PASS");
}


#[test]
fn kos_native_combined_group_collection_and_map_source() {
    let folder = Folder::new();
    client(&folder);
    let output=folder.0.join("all-server-inputs");
    let root=folder.0.join("server-maps");
    let map=root.join("test_map");
    std::fs::create_dir_all(&map).unwrap();
    let groups=folder.0.join("group.txt");
    let collections=folder.0.join("group_group.txt");
    std::fs::write(&groups,b"Group a\n{\nVnum 7\nLeader a 1001\n}\nGroup b\n{\nVnum 8\nLeader b 1004\n1 b 1004\n}\n").unwrap();
    std::fs::write(&collections,b"Group alternatives\n{\nVnum 2052\n1 7 2\n2 8 3\n}\n").unwrap();
    std::fs::write(map.join("regen.txt"),b"ra 20 30 1 1 0 1 1m 100 2 2052\n").unwrap();
    std::fs::write(map.join("npc.txt"),b"m 30 40 0 0 0 3 1m 100 1 1002\n").unwrap();
    let execute=|name:&Path, policy:bool| {
        let mut command=Command::new("python3");
        command.arg(std::env::var("KOS_CORPUS_TOOL").unwrap())
            .arg("--client").arg(folder.0.join("client"))
            .arg("--out").arg(name)
            .arg("--openm2").arg(env!("CARGO_BIN_EXE_openm2"))
            .arg("--server").arg(std::env::var("KOS_CORPUS_SERVER").unwrap())
            .arg("--server-map-root").arg(&root)
            .arg("--group-txt").arg(&groups)
            .arg("--group-group-txt").arg(&collections)
            .env("OPENM2_KEYS",folder.0.join("keys.toml"));
        if policy { command.args(["--collection-policy","relative_weight_v1"]); }
        command.output().unwrap()
    };
    let rejected=folder.0.join("no-policy");
    assert!(!execute(&rejected,false).status.success());
    assert!(!rejected.exists());
    let result=execute(&output,true);
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(output.join("result.json")).unwrap()).unwrap();
    assert_eq!(report["steps"]["content-import"],0,"{report}");
    assert_eq!(report["steps"]["content-check"],0,"{report}");
    assert_eq!(report["reconciliation_completed"],true);
    assert_eq!(result.status.success(),report["commands_succeeded"].as_bool().unwrap());
    assert_eq!(report["server_group_table"]["packs"],2);
    assert_eq!(report["server_group_collections"]["source_selection_verified"],true);
    assert_eq!(report["server_group_collections"]["source_unchanged"],true);
    assert_eq!(report["server_group_collections"]["normalized_unchanged"],true);
    assert_eq!(report["server_group_collections"]["converted_spawn_rows"],1);
    assert_eq!(report["server_map_sources"]["source_selection_verified"],true);
    let content=parse(&read_content(&output.join("content"))).unwrap();
    let spawn=content.groups().iter().find(|g|g.spawned==Spawned::Collection(2052)).unwrap();
    assert_eq!(spawn.centre,(462000,963000));
    assert_eq!(spawn.count,2);
    assert!(spawn.force_aggressive);
    let choices=&spawn.collection.as_ref().unwrap().choices;
    assert_eq!(choices.iter().map(|c|(c.pack,c.weight)).collect::<Vec<_>>(),[(7,2),(8,3)]);
    assert!(content.npcs().iter().any(|n|n.monster==1002&&n.at==(463000,964000)));
    assert_eq!(content.monster(1005).unwrap().calls,[7,8]);
    println!("KOS_COMBINED_NATIVE_SERVER_INPUTS_PASS");
}
