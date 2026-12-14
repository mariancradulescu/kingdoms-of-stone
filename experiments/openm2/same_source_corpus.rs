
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


#[test]
fn kos_complementary_sources_feed_same_native_importers() {
    // Split the original upstream fixture, NOT real game data. Reassemble
    // using the existing native archive writer and actual game-path reader.
    let folder=Folder::new();
    client(&folder);
    let original=folder.0.join("client");
    let vfs=m2_assets::Vfs::open_client(&original,&keys()).unwrap();
    let a=folder.0.join("source_a");
    let b=folder.0.join("source_b");
    for root in [&a,&b] {
        std::fs::create_dir_all(root.join("data")).unwrap();
        std::fs::create_dir_all(root.join("ymir")).unwrap();
    }
    std::fs::copy(original.join("locale.cfg"),a.join("locale.cfg")).unwrap();
    for (index,(name,_,_)) in vfs.files().enumerate() {
        let name=std::str::from_utf8(name).unwrap();
        let base=if name=="atlasinfo.txt" || index%2==0 { &a } else { &b };
        let path=if let Some(rel)=name.strip_prefix("d:/ymir work/") {
            base.join("ymir").join(rel)
        } else { base.join("data").join(name) };
        std::fs::create_dir_all(path.parent().unwrap()).unwrap();
        std::fs::write(path,vfs.read(name.as_bytes()).unwrap()).unwrap();
    }
    // A genuinely different alternate for one identity; explicit choice
    // must preserve the correct atlas rather than silently overlay it.
    std::fs::write(b.join("data/atlasinfo.txt"),b"not the selected atlas").unwrap();
    // A byte-identical duplicate must not cause another runtime identity.
    let atlas=vfs.read(b"atlasinfo.txt").unwrap();
    std::fs::write(a.join("data/fixture_duplicate"),b"same").unwrap();
    std::fs::write(b.join("data/fixture_duplicate"),b"same").unwrap();
    let source=|id:&str,root:&Path| serde_json::json!({
        "id":id,"root":root,"version":"test-only",
        "provenance":"OpenM2 original authored test fixture",
        "permission":"test-only",
        "mounts":[{"directory":"data","prefix":""},{"directory":"ymir","prefix":"d:/ymir work"}]
    });
    let manifest=folder.0.join("sources.json");
    let plan=serde_json::json!({
        "schema":1,"sources":[source("a",&a),source("b",&b)],
        "choices":{"atlasinfo.txt":"a"},
        "locale":{"source":"a","path":"locale.cfg"}
    });
    std::fs::write(&manifest,serde_json::to_vec(&plan).unwrap()).unwrap();
    let assembled=folder.0.join("assembled");
    let result=Command::new("python3").arg(std::env::var("KOS_ASSEMBLY_TOOL").unwrap())
        .arg("--manifest").arg(&manifest).arg("--out").arg(&assembled)
        .arg("--packer").arg(std::env::var("KOS_NATIVE_PACKER").unwrap())
        .output().unwrap();
    assert!(result.status.success(),"{}{}",text(&result.stdout),text(&result.stderr));
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(assembled.join("result.json")).unwrap()).unwrap();
    assert_eq!(report["complete"],true);
    assert_eq!(report["source_count"],2);
    assert_eq!(report["conflicts_resolved"],1);
    assert_eq!(report["native_archive_readback"],true);
    assert_eq!(report["source_unchanged"],true);
    assert_eq!(report["reference_fidelity_verified"],false);
    let combined=m2_assets::Vfs::open_client(&assembled.join("client"),&keys()).unwrap();
    assert_eq!(combined.files().count(),vfs.files().count()+1);
    assert!(combined.shadowed().is_empty());
    assert_eq!(combined.read(b"atlasinfo.txt").unwrap(),atlas);
    for (name,_,_) in vfs.files() {
        assert_eq!(combined.read(name).unwrap(),vfs.read(name).unwrap(),
                   "native readback for {:?}",name);
    }
    let paired=|name:&str,input:&Path| {
        let output=folder.0.join(name);
        let result=Command::new("python3").arg(std::env::var("KOS_CORPUS_TOOL").unwrap())
            .arg("--client").arg(input).arg("--out").arg(&output)
            .arg("--openm2").arg(env!("CARGO_BIN_EXE_openm2"))
            .arg("--server").arg(std::env::var("KOS_CORPUS_SERVER").unwrap())
            .env("OPENM2_KEYS",folder.0.join("keys.toml")).output().unwrap();
        let report:serde_json::Value=serde_json::from_slice(
            &std::fs::read(output.join("result.json")).unwrap()).unwrap();
        assert_eq!(report["steps"]["assets-import"],0,"{report}");
        assert_eq!(report["steps"]["content-import"],0,"{report}");
        assert_eq!(report["steps"]["content-check"],0,"{report}");
        assert_eq!(report["reconciliation_completed"],true);
        assert_eq!(result.status.success(),report["commands_succeeded"].as_bool().unwrap());
        output
    };
    let before=paired("baseline",&original);
    let after=paired("combined",&assembled.join("client"));
    let old=parse(&read_content(&before.join("content"))).unwrap();
    let new=parse(&read_content(&after.join("content"))).unwrap();
    assert_eq!(old,new,"server behavior tables must agree for same bytes");
    let reconciliation=|root:&Path| {
        serde_json::from_slice::<serde_json::Value>(
            &std::fs::read(root.join("reconciliation.json")).unwrap()).unwrap()
    };
    let old=reconciliation(&before);
    let new=reconciliation(&after);
    for field in ["races","monster_actor_ids","item_ids","skill_ids","maps"] {
        assert_eq!(old[field],new[field],"paired identity mismatch for {field}");
    }
    println!("KOS_COMPLEMENTARY_SOURCES_NATIVE_PAIRED_PASS");
}


#[test]
fn kos_modern_mob_catalog_reaches_native_assets() {
    // All values are independently authored test data, not game files.
    let folder = Folder::new();
    client(&folder);
    let mut raw = vec![0u8; 292*2];
    raw[..4].copy_from_slice(&1001u32.to_le_bytes());
    raw[29..41].copy_from_slice(b"Modern Caf\xe9!");
    raw[57] = 77;
    raw[58] = 125;
    raw[291] = 0xfe; // Unknown modern tail is retained, not reinterpreted.
    raw[292..296].copy_from_slice(&80001u32.to_le_bytes());
    raw[321..334].copy_from_slice(b"Missing actor");
    raw[349] = 119;
    raw[350] = 100;
    let envelope = |records: &[u8]| {
        let payload = m2_formats::container::encode(records,None);
        let mut bytes = b"MMPT".to_vec();
        bytes.extend_from_slice(&2u32.to_le_bytes());
        bytes.extend_from_slice(&(payload.len() as u32).to_le_bytes());
        bytes.extend_from_slice(&payload);
        bytes
    };
    let bytes = envelope(&raw);
    let records = m2_formats::modern_mob::read_modern_mobs(&bytes).unwrap();
    assert_eq!(records.len(),2);
    assert_eq!(records[0].raw().as_slice(), &raw[..292]);
    assert_eq!(records[1].raw().as_slice(), &raw[292..]);
    assert_eq!(records[0].locale_name.as_bytes(),b"Modern Caf\xe9!");
    assert_eq!((records[0].level,records[0].scale),(77,125));
    assert_eq!((records[1].vnum,records[1].level),(80001,119));
    let mut duplicate=raw.clone();
    duplicate[292..296].copy_from_slice(&1001u32.to_le_bytes());
    assert!(m2_formats::modern_mob::read_modern_mobs(&envelope(&duplicate)).is_err());
    let mut zero=raw.clone();
    zero[..4].fill(0);
    assert!(m2_formats::modern_mob::read_modern_mobs(&envelope(&zero)).is_err());
    for n in [0,4,11,bytes.len()-1] {
        assert!(m2_formats::modern_mob::read_modern_mobs(&bytes[..n]).is_err());
    }
    let mut protected=bytes.clone();
    protected[16..20].copy_from_slice(&8u32.to_le_bytes());
    assert!(m2_formats::modern_mob::read_modern_mobs(&protected).is_err());
    let overlay = |bytes:&[u8]| {
        let mut w=ArchiveWriter::new();
        w.add(b"locale/xx/mob_proto",bytes,EntryKind::Stored,&keys()).unwrap();
        let (eix,epk)=w.finish(None).unwrap();
        std::fs::write(folder.0.join("client/pack/000_modern.eix"),eix).unwrap();
        std::fs::write(folder.0.join("client/pack/000_modern.epk"),epk).unwrap();
    };
    let run=|label:&str,modern:bool| {
        let mut cmd=Command::new(env!("CARGO_BIN_EXE_openm2"));
        cmd.args(["assets","import","--client"]).arg(folder.0.join("client"))
            .arg("--out").arg(folder.0.join(label))
            .arg("--coverage-report").arg(folder.0.join(format!("{label}.json")))
            .env("OPENM2_KEYS",folder.0.join("keys.toml"));
        if modern {cmd.args(["--modern-mob-layout","26.2.9"]);}
        cmd.output().unwrap()
    };
    overlay(&bytes);
    let result=run("modern_assets",true);
    assert!(result.status.success(),"{}{}",text(&result.stdout),text(&result.stderr));
    let coverage:serde_json::Value=serde_json::from_slice(
        &std::fs::read(folder.0.join("modern_assets.json")).unwrap()).unwrap();
    assert_eq!(coverage["modern_mob_catalog"]["source_ids"],serde_json::json!([1001,80001]));
    assert_eq!(coverage["modern_mob_catalog"]["metadata_only"],true);
    assert_eq!(coverage["modern_mob_catalog"]["server_behavior_verified"],false);
    assert_eq!(coverage["modern_mob_catalog"]["scale_applied"],false);
    assert!(coverage["modern_mob_catalog"]["missing_actor_ids"].as_array().unwrap()
        .contains(&serde_json::json!(80001)));
    let manifest:toml::Value=toml::from_str(&std::fs::read_to_string(
        folder.0.join("modern_assets/assets.toml")).unwrap()).unwrap();
    let monsters=manifest["monster"].as_array().unwrap();
    let find=|id:i64| monsters.iter().find(|m|m["vnum"].as_integer()==Some(id)).unwrap();
    assert_eq!(find(1001)["name"].as_str(),Some("Modern Café!"));
    assert_eq!(find(1001)["level"].as_integer(),Some(77));
    assert_eq!(find(80001)["name"].as_str(),Some("Missing actor"));
    assert_eq!(find(80001)["level"].as_integer(),Some(119));
    // Invalid explicit modern table fails BEFORE writing an asset folder.
    overlay(&envelope(&duplicate));
    assert!(!run("bad_modern",true).status.success());
    assert!(!folder.0.join("bad_modern").exists());
    // Default mode remains unchanged for classic source when overlay removed.
    std::fs::remove_file(folder.0.join("client/pack/000_modern.eix")).unwrap();
    std::fs::remove_file(folder.0.join("client/pack/000_modern.epk")).unwrap();
    assert!(run("classic_assets",false).status.success());
    let old:serde_json::Value=serde_json::from_slice(
        &std::fs::read(folder.0.join("classic_assets.json")).unwrap()).unwrap();
    assert!(old["modern_mob_catalog"].is_null());
    println!("KOS_MODERN_MOB_CATALOG_NATIVE_ASSET_PASS");
}


#[test]
fn kos_modern_item_catalog_reaches_native_assets() {
    // Test-only records and a tiny authored icon, not game resources.
    let folder=Folder::new();
    client(&folder);
    let mut raw=vec![0u8;211*4];
    for (i,(id,name,size)) in [(70001u32,b"Modern Caf\xe9".as_slice(),2u8),
        (70002,b"Conflict".as_slice(),1),(70003,b"Too tall".as_slice(),4),
        (70004,b"No listing".as_slice(),1)].into_iter().enumerate() {
        let start=i*211;
        raw[start..start+4].copy_from_slice(&id.to_le_bytes());
        raw[start+33..start+33+name.len()].copy_from_slice(name);
        raw[start+58]=1;
        raw[start+61]=size;
        raw[start+210]=0xee;
    }
    raw[4..8].copy_from_slice(&2u32.to_le_bytes());
    let envelope=|records:&[u8]| {
        let payload=m2_formats::container::encode(records,None);
        let mut bytes=b"MIPX".to_vec();
        for n in [1u32,211,4,payload.len() as u32] {
            bytes.extend_from_slice(&n.to_le_bytes());
        }
        bytes.extend_from_slice(&payload);
        bytes
    };
    let bytes=envelope(&raw);
    let records=m2_formats::modern_item::read_modern_items(&bytes).unwrap();
    assert_eq!(records.len(),4);
    for (i,r) in records.iter().enumerate() {
        assert_eq!(r.raw().as_slice(),&raw[i*211..(i+1)*211]);
    }
    assert_eq!(records[0].locale_name.as_bytes(),b"Modern Caf\xe9");
    assert_eq!((records[0].vnum,records[0].vnum_range,records[0].kind,records[0].size),(70001,2,1,2));
    let mut duplicate=raw.clone();
    duplicate[211..215].copy_from_slice(&70001u32.to_le_bytes());
    assert!(m2_formats::modern_item::read_modern_items(&envelope(&duplicate)).is_err());
    let mut overflow=raw.clone();
    overflow[4..8].copy_from_slice(&u32::MAX.to_le_bytes());
    assert!(m2_formats::modern_item::read_modern_items(&envelope(&overflow)).is_err());
    let mut protected=bytes.clone();
    protected[24..28].copy_from_slice(&8u32.to_le_bytes());
    assert!(m2_formats::modern_item::read_modern_items(&protected).is_err());
    assert!(m2_formats::modern_item::read_modern_items(&bytes[..bytes.len()-1]).is_err());
    let list=b"70001\tETC\ticon/item/70001.tga\n70001\tETC\ticon/item/70001.tga\n70002\tETC\ticon/item/70001.tga\n70002\tETC\ticon/item/other.tga\n70003\tETC\ticon/item/70001.tga\n70005\tETC\ticon/item/70001.tga\n";
    let mut icon=vec![0u8;18];
    icon[2]=2; icon[12]=1; icon[14]=1; icon[16]=24; icon[17]=0x20;
    icon.extend_from_slice(&[50,100,150]);
    let overlay=|payload:&[u8]| {
        let mut w=ArchiveWriter::new();
        for (name,data) in [(b"locale/xx/item_proto".as_slice(),payload),
            (b"locale/xx/item_list.txt".as_slice(),list.as_slice()),
            (b"icon/item/70001.tga".as_slice(),icon.as_slice())] {
            w.add(name,data,EntryKind::Stored,&keys()).unwrap();
        }
        let (eix,epk)=w.finish(None).unwrap();
        std::fs::write(folder.0.join("client/pack/000_modern_items.eix"),eix).unwrap();
        std::fs::write(folder.0.join("client/pack/000_modern_items.epk"),epk).unwrap();
    };
    let run=|label:&str| {
        Command::new(env!("CARGO_BIN_EXE_openm2"))
            .args(["assets","import","--client"]).arg(folder.0.join("client"))
            .arg("--out").arg(folder.0.join(label))
            .arg("--coverage-report").arg(folder.0.join(format!("{label}.json")))
            .args(["--modern-item-layout","26.2.9"])
            .env("OPENM2_KEYS",folder.0.join("keys.toml")).output().unwrap()
    };
    overlay(&bytes);
    let result=run("modern_item_assets");
    assert!(result.status.success(),"{}{}",text(&result.stdout),text(&result.stderr));
    let coverage:serde_json::Value=serde_json::from_slice(
        &std::fs::read(folder.0.join("modern_item_assets.json")).unwrap()).unwrap();
    let catalog=&coverage["modern_item_catalog"];
    assert_eq!(catalog["source_ids"],serde_json::json!([70001,70002,70003,70004]));
    assert_eq!(catalog["represented_ids"],serde_json::json!([70001,70002,70004]));
    assert_eq!(catalog["unsupported_size_ids"],serde_json::json!([70003]));
    assert_eq!(catalog["declared_ranges"],serde_json::json!([[70001,2]]));
    assert_eq!(catalog["duplicate_list_ids"],serde_json::json!([70001,70002]));
    assert_eq!(catalog["conflicting_list_ids"],serde_json::json!([70002]));
    assert_eq!(catalog["missing_list_ids"],serde_json::json!([70004]));
    assert_eq!(catalog["unjoined_list_ids"],serde_json::json!([70005]));
    assert_eq!(catalog["declared_icon_ids"],serde_json::json!([70001]));
    assert_eq!(catalog["equipment_and_economy_verified"],false);
    let file=m2_assets::items_file::ItemsFile::parse(&std::fs::read_to_string(
        folder.0.join("modern_item_assets/items.toml")).unwrap()).unwrap();
    let get=|id:u32| file.items.iter().find(|r|r.vnum==id).unwrap();
    assert_eq!(get(70001).name,"Modern Café");
    assert_eq!(get(70001).size,2);
    assert!(get(70001).icon.is_some());
    assert_eq!(get(70001).kind,0); // no legacy semantics invented
    assert!(get(70002).icon.is_none());
    assert!(get(70004).icon.is_none());
    assert_eq!(file.items.len(),3);
    overlay(&envelope(&duplicate));
    assert!(!run("bad_modern_item").status.success());
    assert!(!folder.0.join("bad_modern_item").exists());

    // Exercise both modern tables in the common source-corpus command.
    let mut mob_raw=vec![0u8;292*2];
    mob_raw[..4].copy_from_slice(&1001u32.to_le_bytes());
    mob_raw[29..35].copy_from_slice(b"Modern");
    mob_raw[57]=77;
    mob_raw[291]=0xff;
    mob_raw[292..296].copy_from_slice(&80001u32.to_le_bytes());
    mob_raw[321..328].copy_from_slice(b"Missing");
    mob_raw[349]=119;
    let payload=m2_formats::container::encode(&mob_raw,None);
    let mut mob=b"MMPT".to_vec();
    mob.extend_from_slice(&2u32.to_le_bytes());
    mob.extend_from_slice(&(payload.len() as u32).to_le_bytes());
    mob.extend_from_slice(&payload);
    overlay(&bytes);
    let mut w=ArchiveWriter::new();
    w.add(b"locale/xx/mob_proto",&mob,EntryKind::Stored,&keys()).unwrap();
    let (eix,epk)=w.finish(None).unwrap();
    std::fs::write(folder.0.join("client/pack/000_modern_mob.eix"),eix).unwrap();
    std::fs::write(folder.0.join("client/pack/000_modern_mob.epk"),epk).unwrap();
    let paired=folder.0.join("modern_combined");
    let result=Command::new("python3").arg(std::env::var("KOS_CORPUS_TOOL").unwrap())
        .arg("--client").arg(folder.0.join("client"))
        .arg("--out").arg(&paired)
        .arg("--openm2").arg(env!("CARGO_BIN_EXE_openm2"))
        .arg("--modern-visual-layout").arg("26.2.9")
        .arg("--modern-exporter").arg(std::env::var("KOS_MODERN_EXPORTER").unwrap())
        .env("OPENM2_KEYS",folder.0.join("keys.toml")).output().unwrap();
    assert_eq!(result.status.code(),Some(2),"{}{}",text(&result.stdout),text(&result.stderr));
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(paired.join("result.json")).unwrap()).unwrap();
    assert_eq!(report["visual_intake_completed"],true,"{report}");
    assert_eq!(report["source_unchanged"],true);
    assert_eq!(report["server_mapping_verified"],false);
    assert_eq!(report["reconciliation_completed"],false);
    assert!(report["steps"].get("content-import").is_none());
    assert!(!paired.join("content").exists());
    assert_eq!(std::fs::read(paired.join("clear/item.clear")).unwrap(),raw);
    assert_eq!(std::fs::read(paired.join("clear/mob.clear")).unwrap(),mob_raw);
    let r:serde_json::Value=serde_json::from_slice(
        &std::fs::read(paired.join("modern-visual-reconciliation.json")).unwrap()).unwrap();
    assert_eq!(r["items_preserved"],serde_json::json!([70001,70002,70003,70004]));
    assert_eq!(r["items_visual"],serde_json::json!([70001,70002,70004]));
    assert_eq!(r["items_withheld"],serde_json::json!([70003]));
    assert_eq!(r["mobs_preserved"],serde_json::json!([1001,80001]));
    assert!(r["mobs_missing_actors"].as_array().unwrap().contains(&serde_json::json!(80001)));
    assert_eq!(r["lossless_records_verified"],true);
    assert_eq!(r["server_mapping_verified"],false);

    let rejected=folder.0.join("modern_with_server");
    let result=Command::new("python3").arg(std::env::var("KOS_CORPUS_TOOL").unwrap())
        .arg("--client").arg(folder.0.join("client"))
        .arg("--out").arg(&rejected)
        .arg("--openm2").arg(env!("CARGO_BIN_EXE_openm2"))
        .arg("--modern-visual-layout").arg("26.2.9")
        .arg("--modern-exporter").arg(std::env::var("KOS_MODERN_EXPORTER").unwrap())
        .arg("--server").arg(std::env::var("KOS_CORPUS_SERVER").unwrap())
        .output().unwrap();
    assert!(!result.status.success());
    assert!(!rejected.exists());
    overlay(&envelope(&duplicate));
    let invalid=folder.0.join("modern_invalid_combined");
    let result=Command::new("python3").arg(std::env::var("KOS_CORPUS_TOOL").unwrap())
        .arg("--client").arg(folder.0.join("client"))
        .arg("--out").arg(&invalid)
        .arg("--openm2").arg(env!("CARGO_BIN_EXE_openm2"))
        .arg("--modern-visual-layout").arg("26.2.9")
        .arg("--modern-exporter").arg(std::env::var("KOS_MODERN_EXPORTER").unwrap())
        .env("OPENM2_KEYS",folder.0.join("keys.toml")).output().unwrap();
    assert!(!result.status.success());
    let failure:serde_json::Value=serde_json::from_slice(
        &std::fs::read(invalid.join("result.json")).unwrap()).unwrap();
    assert_eq!(failure["visual_intake_completed"],false);
    assert_eq!(failure["server_mapping_verified"],false);
    assert_ne!(failure["steps"]["modern-export"],0);
    assert_ne!(failure["steps"]["assets-import"],0);
    assert!(!invalid.join("modern-visual-reconciliation.json").exists());
    assert!(!invalid.join("clear").exists());
    assert!(!invalid.join("content").exists());

    println!("KOS_MODERN_CORPUS_LOSSLESS_VISUAL_INTAKE_PASS");

    println!("KOS_MODERN_ITEM_CATALOG_NATIVE_ASSET_PASS");
}


#[test]
fn kos_modern_records_compare_actual_server_model() {
    // Import the existing authored classic corpus into the actual server
    // model. Compare a separate modern test payload, not a game data claim.
    let folder=Folder::new();
    client(&folder);
    let imported=import(&folder,&[]);
    assert!(imported.status.success(),"{}{}",text(&imported.stdout),text(&imported.stderr));
    let mut items=vec![0u8;211*2];
    items[..4].copy_from_slice(&2001u32.to_le_bytes());
    items[4..8].copy_from_slice(&2u32.to_le_bytes());
    items[58]=1;
    items[61]=2;
    items[70..74].copy_from_slice(&16u32.to_le_bytes());
    items[78..82].copy_from_slice(&40u32.to_le_bytes());
    items[82..86].copy_from_slice(&4u32.to_le_bytes());
    items[86]=1;
    items[87..91].copy_from_slice(&3i32.to_le_bytes());
    items[96..98].copy_from_slice(&321u16.to_le_bytes());
    items[98..102].copy_from_slice(&(-123i32).to_le_bytes());
    for (i,n) in [0i32,0,0,5,9,1,77,0,0,0,0,0].into_iter().enumerate() {
        items[120+i*4..124+i*4].copy_from_slice(&n.to_le_bytes());
    }
    items[180..184].copy_from_slice(&(-9i32).to_le_bytes());
    items[211..215].copy_from_slice(&70001u32.to_le_bytes());
    items[211+61]=10;
    let mut mobs=vec![0u8;292*2];
    mobs[..4].copy_from_slice(&1001u32.to_le_bytes());
    mobs[57]=2;
    mobs[58]=125;
    mobs[68..72].copy_from_slice(&13u32.to_le_bytes());
    mobs[72..76].copy_from_slice(&999u32.to_le_bytes());
    mobs[76..80].copy_from_slice(&50u32.to_le_bytes());
    mobs[291]=0xff;
    mobs[292..296].copy_from_slice(&80001u32.to_le_bytes());
    let item=folder.0.join("modern-item.clear");
    let mob=folder.0.join("modern-mob.clear");
    std::fs::write(&item,items).unwrap();
    std::fs::write(&mob,mobs).unwrap();
    let run=|label:&str| {
        Command::new("python3").arg(std::env::var("KOS_SERVER_RECONCILE_TOOL").unwrap())
            .arg("--item-clear").arg(&item).arg("--mob-clear").arg(&mob)
            .arg("--content").arg(folder.0.join("content"))
            .arg("--reader").arg(std::env::var("KOS_SERVER_CATALOG_READER").unwrap())
            .arg("--source-layout").arg("26.2.9").arg("--out").arg(folder.0.join(label))
            .output().unwrap()
    };
    let result=run("modern-server-audit");
    assert!(result.status.success(),"{}{}",text(&result.stdout),text(&result.stderr));
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(folder.0.join("modern-server-audit/result.json")).unwrap()).unwrap();
    assert_eq!(report["complete"],true);
    assert_eq!(report["inputs_unchanged"],true);
    assert_eq!(report["server_started"],false);
    assert_eq!(report["modern_gameplay_verified"],false);
    assert_eq!(report["source_monsters_above_native_limit"],serde_json::json!([]));
    assert_eq!(report["source_items_above_native_size_limit"],serde_json::json!([70001]));
    assert_eq!(report["items"]["source_only"],serde_json::json!([70001]));
    assert_eq!(report["mobs"]["source_only"],serde_json::json!([80001]));
    let i=&report["items"]["matched"][0];
    assert_eq!(i["vnum"],2001);
    assert_eq!(i["field_comparison"]["values_prefix"]["equal"],true);
    assert_eq!(i["field_comparison"]["limits"]["equal"],true);
    assert_eq!(i["field_comparison"]["applies"]["equal"],false);
    assert_eq!(i["extended_or_unqualified_values"]["apply_kinds_above_u8"],serde_json::json!([[321,-123]]));
    assert_eq!(i["extended_or_unqualified_values"]["extra_values"][0],77);
    assert_eq!(i["extended_or_unqualified_values"]["extra_sockets"][0],-9);
    assert_eq!(i["extended_or_unqualified_values"]["declared_vnum_range"],2);
    let m=&report["mobs"]["matched"][0];
    assert_eq!(m["vnum"],1001);
    assert_eq!(m["field_comparison"]["max_hp"]["equal"],true);
    assert_eq!(m["field_comparison"]["level"]["equal"],true);
    assert_eq!(m["field_comparison"]["exp"]["equal"],false);
    assert_eq!(m["extended_or_unqualified_values"]["sungma_exp"],999);
    assert_eq!(m["unmapped_source_fields_hex"]["unknown_data2"],"000000ff");
    assert_eq!(m["semantic_equivalence_verified"],false);
    // After widening the actual native catalog, the exact modern apply can
    // be represented without aliasing, but gameplay is still not authorized.
    let path=folder.0.join("content/items.toml");
    let original=std::fs::read_to_string(&path).unwrap();
    let wide=original.replacen("values = ",
        "applies = [{ kind = 321, value = -123 }]\nvalues = ",1);
    assert_ne!(wide,original);
    std::fs::write(&path,wide).unwrap();
    let next=run("modern-server-wide");
    assert!(next.status.success(),"{}{}",text(&next.stdout),text(&next.stderr));
    let wide_report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(folder.0.join("modern-server-wide/result.json")).unwrap()).unwrap();
    assert_eq!(wide_report["items"]["matched"][0]["field_comparison"]["applies"]["equal"],true);
    assert_eq!(wide_report["modern_gameplay_verified"],false);
    assert_eq!(wide_report["runtime_wide_apply_blocker"],serde_json::json!([2001,321]));

    std::fs::write(folder.0.join("content/items.toml"),b"format=99\n").unwrap();
    let bad=run("modern-server-invalid");
    assert!(!bad.status.success());
    let failed:serde_json::Value=serde_json::from_slice(
        &std::fs::read(folder.0.join("modern-server-invalid/result.json")).unwrap()).unwrap();
    assert_eq!(failed["complete"],false);
    assert!(!folder.0.join("modern-server-invalid/native-catalog.json").exists());
    println!("KOS_MODERN_SERVER_FIELDS_NATIVE_LOADER_PASS");
}


#[test]
fn kos_native_wide_apply_catalog_roundtrip_and_runtime_guard() {
    // Real native importer and content loader, using authored test data only.
    let folder=Folder::new();
    client(&folder);
    let imported=import(&folder,&[]);
    assert!(imported.status.success(),"{}{}",text(&imported.stdout),text(&imported.stderr));
    let dir=folder.0.join("content");
    let path=dir.join("items.toml");
    let original=std::fs::read_to_string(&path).unwrap();
    let wide=original.replacen("values = ",
        "applies = [{ kind = 321, value = -123 }, { kind = 65, value = 9 }, { kind = 65535, value = 8 }]\nvalues = ",1);
    assert_ne!(wide,original);
    std::fs::write(&path,&wide).unwrap();
    let catalog=m2_server::content::load_catalog_dir(&dir).unwrap();
    let item=catalog.item(2001).unwrap();
    assert_eq!(item.applied_source(321),-123);
    assert_eq!(item.applied_source(65535),8);
    // 321 narrowed to u8 would equal 65. Never alias it.
    assert_eq!(item.applied(65),9);
    assert_eq!(item.applied_source(65),9);
    assert_eq!(catalog.first_wide_apply(),Some((2001,321)));
    let mut rebuilt=Sources::new();
    for (name,data) in catalog.to_files(m2_content::Header::Plain) {
        rebuilt.insert(name,data).unwrap();
    }
    for (name,data) in catalog.walk_files(m2_content::Header::Plain).unwrap() {
        rebuilt.insert_walk(name,data).unwrap();
    }
    let roundtrip=parse(&rebuilt).unwrap();
    assert_eq!(catalog,roundtrip);
    // The network entry point must reject the catalog before binding either
    // listener, even if a caller bypasses the normal folder loader.
    let config=m2_server::ServerConfig {
        content:std::sync::Arc::new(catalog.clone()),
        auth_port:0,game_port:0,..m2_server::ServerConfig::default()
    };
    let start=m2_server::runtime().unwrap().block_on(
        m2_server::start(config,m2_server::store::Store::memory()));
    match start {
        Err(err)=>assert!(err.to_string().contains("source apply 321")),
        Ok(_)=>panic!("unsupported wide apply must not start a server"),
    }
    let actual=m2_server::content::load_dir(&dir).unwrap_err();
    assert!(actual.to_string().contains("source apply 321"));
    let check=Command::new(std::env::var("KOS_CORPUS_SERVER").unwrap())
        .args(["content","check"]).arg(&dir).output().unwrap();
    assert!(!check.status.success());
    // Actual standalone reader must preserve the new width.
    let reader=Command::new(std::env::var("KOS_SERVER_CATALOG_READER").unwrap())
        .arg(&dir).output().unwrap();
    assert!(reader.status.success(),"{}{}",text(&reader.stdout),text(&reader.stderr));
    let result:serde_json::Value=serde_json::from_slice(&reader.stdout).unwrap();
    assert_eq!(result["source_apply_kind_limit"],65535);
    assert_eq!(result["runtime_wide_apply_blocker"],serde_json::json!([2001,321]));
    let i=result["items"].as_array().unwrap().iter().find(|i|i["vnum"]==2001).unwrap();
    assert_eq!(i["applies"],serde_json::json!([[321,-123],[65,9],[65535,8]]));
    // Preserve the actual source width, not arbitrary widening of limits.
    std::fs::write(&path,wide.replace("kind = 65535","kind = 65536")).unwrap();
    assert!(m2_server::content::load_catalog_dir(&dir).is_err());
    let limit=wide.replacen("kind = 1, value = 3","kind = 256, value = 3",1);
    assert_ne!(limit,wide);
    std::fs::write(&path,limit).unwrap();
    assert!(m2_server::content::load_catalog_dir(&dir).is_err());
    std::fs::write(&path,original).unwrap();
    assert!(m2_server::content::load_dir(&dir).is_ok());
    println!("KOS_NATIVE_WIDE_ITEM_APPLY_ROUNDTRIP_AND_GUARD_PASS");
}


#[test]
fn kos_native_extended_item_templates_roundtrip_and_guard() {
    // Real native template loading and canonical writing. Player inventory
    // packets and persistence are deliberately unchanged in this increment.
    let folder=Folder::new();
    client(&folder);
    let imported=import(&folder,&[]);
    assert!(imported.status.success(),"{}{}",text(&imported.stdout),text(&imported.stderr));
    let dir=folder.0.join("content");
    let path=dir.join("items.toml");
    let original=std::fs::read_to_string(&path).unwrap();
    let classic=m2_server::content::load_dir(&dir).unwrap();
    let classic_item=classic.item(2001).unwrap();
    assert_eq!(classic_item.values,[0,0,0,5,9,1,0,0,0,0,0,0]);
    assert_eq!(classic_item.sockets,[0;7]);
    let old_values="values = [0, 0, 0, 5, 9, 1]";
    let new_values="values = [0, 0, 0, 5, 9, 1, 77, -4, 0, 0, 0, -2147483648]";
    let old_sockets="sockets = [0, 0, 0]";
    let new_sockets="sockets = [0, 0, 0, -9, 0, 42, 2147483647]";
    assert!(original.contains(old_values)&&original.contains(old_sockets));
    let wide=original.replacen(old_values,new_values,1).replacen(old_sockets,new_sockets,1);
    std::fs::write(&path,&wide).unwrap();
    let content=m2_server::content::load_catalog_dir(&dir).unwrap();
    let item=content.item(2001).unwrap();
    assert_eq!(item.values,[0,0,0,5,9,1,77,-4,0,0,0,i32::MIN]);
    assert_eq!(item.sockets,[0,0,0,-9,0,42,i32::MAX]);
    assert_eq!(item.weapon_damage(),classic_item.weapon_damage());
    assert_eq!(content.first_extended_template(),Some(2001));
    let mut rebuilt=Sources::new();
    for (name,data) in content.to_files(m2_content::Header::Plain) {
        rebuilt.insert(name,data).unwrap();
    }
    for (name,data) in content.walk_files(m2_content::Header::Plain).unwrap() {
        rebuilt.insert_walk(name,data).unwrap();
    }
    assert_eq!(parse(&rebuilt).unwrap(),content);
    let reader=Command::new(std::env::var("KOS_SERVER_CATALOG_READER").unwrap())
        .arg(&dir).output().unwrap();
    assert!(reader.status.success(),"{}{}",text(&reader.stdout),text(&reader.stderr));
    let result:serde_json::Value=serde_json::from_slice(&reader.stdout).unwrap();
    assert_eq!(result["template_value_capacity"],12);
    assert_eq!(result["template_socket_capacity"],7);
    assert_eq!(result["runtime_extended_template_blocker"],2001);
    let row=result["items"].as_array().unwrap().iter().find(|i|i["vnum"]==2001).unwrap();
    assert_eq!(row["values"],serde_json::json!([0,0,0,5,9,1,77,-4,0,0,0,i32::MIN]));
    assert_eq!(row["sockets"],serde_json::json!([0,0,0,-9,0,42,i32::MAX]));
    let config=m2_server::ServerConfig {
        content:std::sync::Arc::new(content),
        auth_port:0,game_port:0,..m2_server::ServerConfig::default()
    };
    match m2_server::runtime().unwrap().block_on(m2_server::start(config,m2_server::store::Store::memory())) {
        Err(err)=>assert!(err.to_string().contains("extended source template")),
        Ok(_)=>panic!("unqualified extended template started server"),
    }
    for unqualified in [&wide, &original.replacen(old_values,new_values,1),
                        &original.replacen(old_sockets,new_sockets,1)] {
        std::fs::write(&path,unqualified).unwrap();
        assert!(m2_server::content::load_catalog_dir(&dir).is_ok());
        assert!(m2_server::content::load_dir(&dir).unwrap_err().to_string().contains("extended source template"));
    }
    for invalid in [original.replacen(old_values,"values = [0,0,0,5,9,1,7]",1),
                    original.replacen(old_sockets,"sockets = [0,0,0,7]",1),
                    original.replacen(old_sockets,"sockets = [0,0,0,0,0,0,2147483648]",1)] {
        std::fs::write(&path,invalid).unwrap();
        assert!(m2_server::content::load_catalog_dir(&dir).is_err());
    }
    let zeros=original.replacen(old_values,"values = [0,0,0,5,9,1,0,0,0,0,0,0]",1)
        .replacen(old_sockets,"sockets = [0,0,0,0,0,0,0]",1);
    std::fs::write(&path,zeros).unwrap();
    assert_eq!(m2_server::content::load_dir(&dir).unwrap(),classic);
    std::fs::write(&path,original).unwrap();
    assert!(m2_server::content::load_dir(&dir).is_ok());
    println!("KOS_NATIVE_EXTENDED_TEMPLATE_ROUNDTRIP_AND_GUARD_PASS");
}


#[test]
fn kos_go_refinement_source_native_loader() {
    let folder=Folder::new();
    client(&folder);
    let imported=import(&folder,&[]);
    assert!(imported.status.success(),"{}",text(&imported.stderr));
    // Upstream m2-content authored upgrade fixture identities and schema.
    // These are test-only, not production item data.
    let items=folder.0.join("content/items.toml");
    let mut existing=std::fs::read_to_string(&items).unwrap();
    existing.push_str(r#"
[[item]]
vnum = 2301
name = "Pale Blade+0"
kind = 1
wear_flags = 16
upgrade = 2302
upgrade_set = 1

[[item]]
vnum = 2302
name = "Pale Blade+1"
kind = 1
wear_flags = 16

[[item]]
vnum = 2311
name = "Grey Grit"
kind = 5
flags = 4
"#);
    std::fs::write(&items,&existing).unwrap();
    let source=folder.0.join("go-refine.json");
    let input=serde_json::json!({"templates":[
        {"vnum":2301,"refineable":true,"refine_info":{
            "result_vnum":2302,"cost":300,"probability":90,
            "materials":[{"vnum":2311,"count":2}]}},
        {"vnum":2302},{"vnum":2311}]});
    std::fs::write(&source,serde_json::to_vec(&input).unwrap()).unwrap();
    let out=folder.0.join("qualified-refine");
    let result=Command::new("python3").arg(std::env::var("KOS_GO_REFINE_TOOL").unwrap())
        .arg("--snapshot").arg(&source).arg("--content").arg(folder.0.join("content"))
        .arg("--out").arg(&out).arg("--server").arg(std::env::var("KOS_CORPUS_SERVER").unwrap())
        .args(["--smith","1002","--mode","destroyed","--provenance","authored cross-schema fixture"])
        .output().unwrap();
    assert!(result.status.success(),"{}{}",text(&result.stdout),text(&result.stderr));
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(out.join("refine-source.json")).unwrap()).unwrap();
    assert_eq!(report["native_content_accepted"],true);
    assert_eq!(report["source_unchanged"],true);
    assert_eq!(report["sets"],1);
    assert_eq!(report["runtime_verified"],false);
    let mut sources=read_content(&out.join("content"));
    sources.insert("upgrades.toml",std::fs::read_to_string(out.join("content/upgrades.toml")).unwrap()).unwrap();
    let content=parse(&sources).unwrap();
    assert!(content.upgrades().smith(1002).is_some());
    assert_eq!(content.upgrades().sets().count(),1);
    assert_eq!(std::fs::read_to_string(&items).unwrap(),existing);
    // Qualify independently produced tables together with the original import.
    let first=folder.0.join("refine-operator");
    let second=folder.0.join("level-operator");
    std::fs::create_dir(&first).unwrap();
    std::fs::create_dir(&second).unwrap();
    std::fs::copy(out.join("content/upgrades.toml"),first.join("upgrades.toml")).unwrap();
    std::fs::write(second.join("levels.toml"),b"format = 1\n[[level]]\nlevel = 1\nexperience = 250\n[[level]]\nlevel = 2\nexperience = 900\n").unwrap();
    let transitions=folder.0.join("transitions.json");
    std::fs::write(&transitions,b"[{\"item\":2301,\"target\":2302,\"set\":1}]").unwrap();
    let combined=folder.0.join("combined-operator");
    let execute=|destination:&std::path::Path| Command::new("python3")
        .arg(std::env::var("KOS_OPERATOR_TOOL").unwrap())
        .arg("--content").arg(folder.0.join("content"))
        .arg("--operator").arg(&first).arg("--operator").arg(&second)
        .arg("--transitions").arg(&transitions)
        .arg("--out").arg(destination)
        .arg("--server").arg(std::env::var("KOS_CORPUS_SERVER").unwrap())
        .output().unwrap();
    let result=execute(&combined);
    assert!(result.status.success(),"{}{}",text(&result.stdout),text(&result.stderr));
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(combined.join("result.json")).unwrap()).unwrap();
    assert_eq!(report["accepted"],true);
    assert_eq!(report["supplement_count"],2);
    assert_eq!(report["transition_reconciliation"]["matched"],true);
    assert_eq!(report["inputs_unchanged"],true);
    assert_eq!(report["output_conserved"],true);
    std::fs::write(&transitions,b"[{\"item\":2301,\"target\":2302,\"set\":2}]").unwrap();
    let mismatch=folder.0.join("mismatch-operator");
    assert!(!execute(&mismatch).status.success());
    let report:serde_json::Value=serde_json::from_slice(
        &std::fs::read(mismatch.join("result.json")).unwrap()).unwrap();
    assert_eq!(report["accepted"],false);
    assert_eq!(report["transition_reconciliation"]["matched"],false);
    std::fs::copy(first.join("upgrades.toml"),second.join("upgrades.toml")).unwrap();
    let conflict=folder.0.join("conflict-operator");
    assert!(!execute(&conflict).status.success());
    assert!(!conflict.exists());
    assert_eq!(std::fs::read_to_string(&items).unwrap(),existing);
    println!("KOS_GO_REFINEMENT_NATIVE_CONTENT_PASS");
}


#[test]
fn kos_multiple_zip_sources_feed_both_native_importers() {
    // All content is the pinned upstream's authored synthetic corpus.
    // The test keys apply exclusively to that fixture; outer ZIP packs
    // are written clear. This is not a route to protected game content.
    let folder=Folder::new();
    client(&folder);
    let original=folder.0.join("client");
    let vfs=m2_assets::Vfs::open_client(&original,&keys()).unwrap();
    let mut writers=[ArchiveWriter::new(),ArchiveWriter::new()];
    let mut counts=[0usize,0usize];
    for (i,(name,_,_)) in vfs.files().enumerate() {
        let n=if name==b"atlasinfo.txt" {0} else {i%2};
        writers[n].add(name,&vfs.read(name).unwrap(),EntryKind::Stored,&Keys::none()).unwrap();
        counts[n]+=1;
    }
    // A conflicting alternate must not replace the valid atlas.
    writers[1].add(b"atlasinfo.txt",b"unselected test alternate",EntryKind::Stored,&Keys::none()).unwrap();
    assert!(counts.iter().all(|n|*n>0));
    for (n,writer) in writers.into_iter().enumerate() {
        let root=folder.0.join(format!("zip-source-{n}"));
        std::fs::create_dir_all(root.join("pack")).unwrap();
        let (eix,epk)=writer.finish(None).unwrap();
        std::fs::write(root.join("pack/root.eix"),eix).unwrap();
        std::fs::write(root.join("pack/root.epk"),epk).unwrap();
        if n==0 {
            std::fs::copy(original.join("locale.cfg"),root.join("locale.cfg")).unwrap();
        }
    }
    let draft=folder.0.join("zip-draft");
    let made=Command::new("python3").arg("-c")
        .arg("import sys, zipfile, hashlib, json; from pathlib import Path; r=Path(sys.argv[1]); sources=[]\nfor i in range(2):\n c=r/f'zip-source-{i}'; z=r/f'zip-source-{i}.zip'\n with zipfile.ZipFile(z,'x') as a:\n  for p in sorted(c.rglob('*')):\n   if p.is_file(): a.write(p,'Client/'+p.relative_to(c).as_posix())\n sources.append(dict(id=f's{i}',archive=z.name,sha256=hashlib.sha256(z.read_bytes()).hexdigest(),version='test-only',provenance='Pinned upstream authored synthetic fixture',permission='test-only'))\n(r/'zip-plan.json').write_text(json.dumps(dict(schema=1,sources=sources,locale_source='s0')))")
        .arg(&folder.0).output().unwrap();
    assert!(made.status.success(),"{}{}",text(&made.stdout),text(&made.stderr));
    let prepare=Command::new("python3").arg(std::env::var("KOS_MULTI_ZIP_TOOL").unwrap())
        .arg("--plan").arg(folder.0.join("zip-plan.json")).arg("--out").arg(&draft)
        .arg("--exporter").arg(std::env::var("KOS_CLEAR_PACK_EXPORTER").unwrap())
        .output().unwrap();
    assert!(prepare.status.success(),"{}{}",text(&prepare.stdout),text(&prepare.stderr));
    let q:serde_json::Value=serde_json::from_slice(&std::fs::read(draft.join("qualification.json")).unwrap()).unwrap();
    assert_eq!(q["packed_conflicts"].as_array().unwrap().len(),1);
    assert_eq!(q["packed_conflicts"][0]["name"],"atlasinfo.txt");
    assert_eq!(q["selection_finalized"],false);
    assert_eq!(q["rights_verified"],false);
    let mut plan:serde_json::Value=serde_json::from_slice(&std::fs::read(draft.join("assembly.json")).unwrap()).unwrap();
    plan["choices"]=serde_json::json!({"atlasinfo.txt":"s0"});
    let chosen=draft.join("chosen.json");
    std::fs::write(&chosen,serde_json::to_vec(&plan).unwrap()).unwrap();
    let assembled=folder.0.join("zip-assembled");
    let built=Command::new("python3").arg(std::env::var("KOS_ASSEMBLY_TOOL").unwrap())
        .arg("--manifest").arg(&chosen).arg("--out").arg(&assembled)
        .arg("--packer").arg(std::env::var("KOS_NATIVE_PACKER").unwrap())
        .output().unwrap();
    assert!(built.status.success(),"{}{}",text(&built.stdout),text(&built.stderr));
    let report:serde_json::Value=serde_json::from_slice(&std::fs::read(assembled.join("result.json")).unwrap()).unwrap();
    assert_eq!(report["complete"],true);
    assert_eq!(report["selected_files"],vfs.files().count());
    assert_eq!(report["conflicts_resolved"],1);
    let rebuilt=assembled.join("client");
    let combined=m2_assets::Vfs::open_client(&rebuilt,&keys()).unwrap();
    assert_eq!(combined.files().count(),vfs.files().count());
    assert!(combined.shadowed().is_empty());
    for (name,_,_) in vfs.files() {
        assert_eq!(combined.read(name).unwrap(),vfs.read(name).unwrap(),"source bytes changed for {:?}",name);
    }
    assert_eq!(std::fs::read(rebuilt.join("locale.cfg")).unwrap(),std::fs::read(original.join("locale.cfg")).unwrap());
    let paired=|name:&str,input:&Path| {
        let output=folder.0.join(name);
        let result=Command::new("python3").arg(std::env::var("KOS_CORPUS_TOOL").unwrap())
            .arg("--client").arg(input).arg("--out").arg(&output)
            .arg("--openm2").arg(env!("CARGO_BIN_EXE_openm2"))
            .arg("--server").arg(std::env::var("KOS_CORPUS_SERVER").unwrap())
            .env("OPENM2_KEYS",folder.0.join("keys.toml")).output().unwrap();
        let report:serde_json::Value=serde_json::from_slice(&std::fs::read(output.join("result.json")).unwrap()).unwrap();
        for step in ["assets-import","content-import","content-check"] {
            assert_eq!(report["steps"][step],0,"{report}");
        }
        assert_eq!(report["source_unchanged"],true);
        assert_eq!(report["reconciliation_completed"],true);
        assert_eq!(report["playability_verified"],false);
        assert_eq!(result.status.success(),report["commands_succeeded"].as_bool().unwrap());
        output
    };
    let before=paired("direct-paired",&original);
    let after=paired("zip-paired",&rebuilt);
    assert_eq!(parse(&read_content(&before.join("content"))).unwrap(),parse(&read_content(&after.join("content"))).unwrap());
    let read_report=|root:&Path| serde_json::from_slice::<serde_json::Value>(&std::fs::read(root.join("reconciliation.json")).unwrap()).unwrap();
    let a=read_report(&before);
    let b=read_report(&after);
    for field in ["races","monster_actor_ids","item_ids","skill_ids","maps"] {
        assert_eq!(a[field],b[field],"paired identity mismatch for {field}");
    }
    let equality=Command::new("python3").arg("-c")
        .arg("import sys, hashlib; from pathlib import Path; inventory=lambda r:{p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in r.rglob('*') if p.is_file()}; a=inventory(Path(sys.argv[1])); b=inventory(Path(sys.argv[2])); assert a and a==b, (a.keys()^b.keys(), [k for k in a.keys()&b.keys() if a[k]!=b[k]]); print(len(a))")
        .arg(before.join("assets")).arg(after.join("assets")).output().unwrap();
    assert!(equality.status.success(),"{}{}",text(&equality.stdout),text(&equality.stderr));
    println!("KOS_MULTI_ZIP_PAIRED_IMPORT_PASS sources=2 files={} assets={}",vfs.files().count(),text(&equality.stdout).trim());
}


#[test]
fn kos_actual_server_suite_item_index_reconciliation() {
    // The external index is a real pinned Server Suite tooling file.
    // The native comparison side remains the existing upstream test corpus.
    let folder=Folder::new();
    client(&folder);
    let imported=import(&folder,&[]);
    assert!(imported.status.success(),"{}",text(&imported.stderr));
    let out=folder.0.join("suite-index");
    let result=Command::new("python3").arg(std::env::var("KOS_SUITE_INDEX_TOOL").unwrap())
        .arg("--index").arg(std::env::var("KOS_SUITE_INDEX").unwrap())
        .arg("--out").arg(&out)
        .arg("--source-revision").arg("ba8c0a99f7ad3a668c167f7c7618b5aff81f2bd7")
        .arg("--provenance").arg("Server Suite authored tooling index; rights to underlying game data not inferred")
        .arg("--content").arg(folder.0.join("content"))
        .arg("--reader").arg(std::env::var("KOS_SERVER_CATALOG_READER").unwrap())
        .output().unwrap();
    assert!(result.status.success(),"{}{}",text(&result.stdout),text(&result.stderr));
    let report:serde_json::Value=serde_json::from_slice(&std::fs::read(out.join("coverage.json")).unwrap()).unwrap();
    assert_eq!(report["reference_count"],9867);
    assert_eq!(report["categories"].as_object().unwrap().len(),16);
    assert_eq!(report["categories"]["weapon"],1852);
    assert_eq!(report["categories"]["armor"],3461);
    assert_eq!(report["native_catalog_compared"],true);
    assert_eq!(report["templates_modified"],false);
    assert_eq!(report["semantic_equivalence_verified"],false);
    assert_eq!(report["runtime_verified"],false);
    let matched=report["matched_count"].as_u64().unwrap() as usize;
    let native=report["native_count"].as_u64().unwrap() as usize;
    assert_eq!(report["reference_only"].as_array().unwrap().len()+matched,9867);
    assert_eq!(report["native_only"].as_array().unwrap().len()+matched,native);
    assert_eq!(report["matched"].as_array().unwrap().len(),matched);
    assert!(matched>0);
    println!("KOS_ACTUAL_SUITE_INDEX_NATIVE_RECONCILIATION_PASS reference=9867 categories=16 matched={matched}");
}
