"""Preserve existing Metin2 run motion data and expose server import losses.

Do not enable class creation or invent skill categories, spawn probabilities,
combat formulas, group definitions or operator-only tables.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def patch(path,old,new):
    p=root/path
    s=p.read_text()
    assert s.count(old)==1,(path,old)
    p.write_text(s.replace(old,new,1))

model="crates/m2-content/src/model.rs"
patch(model,"    /// The race, as on the wire: class and gender, 0 to 7.",
            "    /// Classic source race identity, 0 to 8. Not class creation eligibility.")
valid="crates/m2-content/src/validate.rs"
patch(valid,'''    if race.value.race > 7 {
        ctx.error(
            &race.loc,
            format!("race {}: races are 0 to 7", race.value.race),''',
'''    if race.value.race > 8 {
        ctx.error(
            &race.loc,
            format!("race {}: source races are 0 to 8", race.value.race),''')
snap=root/"crates/m2-content/tests/snapshots/parse__every_broken_rule_is_named_with_its_line.snap"
s=snap.read_text()
assert s.count("race 9: races are 0 to 7")==2
snap.write_text(s.replace("race 9: races are 0 to 7","race 9: source races are 0 to 8"))
# Starting item eligibility and the still-blocked server creation profile
# intentionally unchanged; movement speed is source metadata.
content="crates/m2-cli/src/content.rs"
patch(content,"pub const IMPORT: u32 = 1;","pub const IMPORT: u32 = 10001;")
patch(content,"let races: Vec<Race> = (0..8u8)","let races: Vec<Race> = (0..=8u8)")
patch(content,'''    /// The content's name in content.toml''','''    /// Write a complete local server-conversion report outside input/output.
    #[arg(long, value_name = "FILE")]
    coverage_report: Option<PathBuf>,
    /// The content's name in content.toml''')
patch(content,'''    write(&content, &args.out, args.force)?;

    println!(''','''    write(&content, &args.out, args.force)?;

    if let Some(path) = &args.coverage_report {
        use std::io::Write as _;
        let parent = path.parent().filter(|p| !p.as_os_str().is_empty())
            .unwrap_or_else(|| Path::new(".")).canonicalize()?;
        let absolute = parent.join(path.file_name().context("report file name required")?);
        if absolute.starts_with(args.out.canonicalize()?)
            || absolute.starts_with(args.client.canonicalize()?) {
            bail!("coverage report must stay outside the client and imported content");
        }
        let races: Vec<_> = (0..=8u8).map(|race| {
            serde_json::json!({
                "race": race,
                "run_speed": content.race(race).map(|r| r.run_speed),
                "source_motion_found": player_run_motion(&vfs, u16::from(race))
                    .is_some_and(|p| vfs.source(&p).is_some()),
                "creation_qualified": false
            })
        }).collect();
        let data = serde_json::json!({
            "schema": 1, "content_import_revision": IMPORT,
            "official_fidelity_verified": false,
            "reference_version_verified": false,
            "source_counts": {
                "mob_records": mobs.records.len(), "item_records": items.records.len(),
                "npc_list_records": npcs.len()
            },
            "converted": {
                "maps": content.maps().map(|m| serde_json::json!({
                    "name": m.name, "base": m.base, "size": m.size,
                    "walk_mask": m.walk.is_some(), "water_mask": m.water.is_some()
                })).collect::<Vec<_>>(),
                "monster_ids": content.monsters().map(|m| m.vnum).collect::<Vec<_>>(),
                "item_ids": content.items().map(|i| i.vnum).collect::<Vec<_>>(),
                "skill_ids": content.skills().map(|s| s.vnum).collect::<Vec<_>>(),
                "races": races,
                "groups": content.groups().len(),
                "npcs": content.npcs().len(),
                "spawned_monsters": content.spawned()
            },
            "conversion_losses": {
                "skipped_vnums": tally.skipped_vnums, "skipped_kinds": tally.skipped_kinds,
                "duplicates": tally.duplicates, "clamped": tally.clamped,
                "unnamed": tally.unnamed, "replaced_characters": tally.replaced_characters,
                "without_setting": tally.without_setting, "bad_maps": tally.bad_maps,
                "repeated_maps": tally.repeated_maps, "skipped_skills": tally.skipped_skills,
                "unread_formulas": tally.unread_formulas, "dropped_words": tally.dropped_words,
                "without_attributes": tally.without_attributes, "long_calls": tally.long_calls,
                "unread_warps": tally.unread_warps
            },
            "spawn_conversion": {
                "maps": spawn_tally.maps, "unread": spawn_tally.unread,
                "unknown_monsters": spawn_tally.unknown_monsters,
                "missing_packs": spawn_tally.missing_packs, "missing_calls": spawn_tally.missing_calls,
                "calling": spawn_tally.calling, "missing_pack_lines": spawn_tally.missing_pack_lines,
                "collections": spawn_tally.collections, "unsupported_kinds": spawn_tally.others,
                "outside": spawn_tally.outside, "clipped": spawn_tally.clipped,
                "shrunk": spawn_tally.shrunk, "aggressive_flag_ignored": spawn_tally.aggressive,
                "chance_not_preserved": spawn_tally.chances, "counts_changed": spawn_tally.counts,
                "respawn_clamped": spawn_tally.long, "onto_portals": spawn_tally.onto_portals
            },
            "operator_only_tables_not_imported": [
                "levels.toml","drops.toml","start.toml","shops.toml","teachers.toml",
                "training.toml","mounts.toml","upgrades.toml","fishing.toml",
                "packs.toml","spawns/other"
            ]
        });
        let mut file = std::fs::OpenOptions::new().write(true).create_new(true).open(absolute)?;
        serde_json::to_writer_pretty(&mut file, &data)?;
        file.write_all(b"\\n")?;
        file.sync_all()?;
        println!("KOS_SERVER_CONTENT_COVERAGE_REPORT_WRITTEN");
    }

    println!(''')
