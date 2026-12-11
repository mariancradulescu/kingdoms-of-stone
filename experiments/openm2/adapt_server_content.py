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

# The historic Metin2 category 7 plus source WOLFMAN descriptor and known
# classic group IDs establish scoped identity; no automatic modern skill
# mapping, no copied formulas, and no authorization to create a character.
patch(model,'''    Shaman,
    /// Every job's: support skills that work by themselves.''','''    Shaman,
    /// The Lycan's classic single specialization (race 8).
    Lycan,
    /// Every job's: support skills that work by themselves.''')
patch(model,"pub const ALL: [(SkillJob, &'static str); 6]","pub const ALL: [(SkillJob, &'static str); 7]")
patch(model,'        (SkillJob::Shaman, "shaman"),','        (SkillJob::Shaman, "shaman"),\n        (SkillJob::Lycan, "lycan"),')
patch(model,"            SkillJob::Shaman => Some(3),","            SkillJob::Shaman => Some(3),\n            SkillJob::Lycan => Some(4),")
patch(content,'''    for line in &table {
        let job = match line.category {''','''    for line in &table {
        let wolfman = descriptions.as_ref().and_then(|d| d.get(line.vnum))
            .is_some_and(|d| d.job.as_bytes() == b"WOLFMAN");
        // Preserve only the mutually corroborating classic source identity.
        // Unknown/contradictory categories remain counted as losses.
        let classic_lycan = (170..=175).contains(&line.vnum);
        if (wolfman || classic_lycan || line.category == 7)
            && !(wolfman && classic_lycan && line.category == 7) {
            tally.skipped_skills += 1;
            continue;
        }
        let job = match line.category {''')
patch(content,"            5 => SkillJob::Horse,","            5 => SkillJob::Horse,\n            7 => SkillJob::Lycan,")
# A candidate-specific data table may name a Lycan teacher. It must not
# silently authorize a second specialization. Actual quest NPCs remain unknown.
patch(valid,"    if !matches!(t.group, 1 | 2) {","""    if t.job == crate::model::SkillJob::Lycan && t.group != 1 {
        ctx.error(loc, format!("group {}: Lycan has only group 1", t.group));
        ok = false;
    } else if !matches!(t.group, 1 | 2) {""")
patch("crates/m2-content/tests/parse.rs",'''#[test]
fn teachers_are_npcs_of_a_job_without_a_shop() {''','''#[test]
fn kos_lycan_skill_and_teacher_schema_roundtrip() {
    let mut sources = folder();
    sources.insert("skills.toml", SKILLS.replace("vnum = 1\\n", "vnum = 170\\n")
        .replacen("job = \\"warrior\\"", "job = \\"lycan\\"", 1)).unwrap();
    // NPC 1004 is the existing upstream teacher fixture, not a real NPC ID.
    sources.insert("teachers.toml", "format = 1\\n[[teacher]]\\nnpc = 1004\\njob = \\"lycan\\"\\ngroup = 1\\n").unwrap();
    let content = parse(&sources).unwrap();
    assert_eq!(content.skill(170).unwrap().job.job(), Some(4));
    assert_eq!(content.skill(170).unwrap().job.name(), "lycan");
    assert_eq!(content.teacher(1004).unwrap().group, 1);
    sources.insert("teachers.toml", "format = 1\\n[[teacher]]\\nnpc = 1004\\njob = \\"lycan\\"\\ngroup = 2\\n").unwrap();
    assert!(errors(&sources).contains("Lycan has only group 1"));
    println!("KOS_LYCAN_SKILL_TEACHER_SCHEMA_PASS");
}

#[test]
fn teachers_are_npcs_of_a_job_without_a_shop() {''')


# Server item eligibility previously mapped race 8 to warrior via %4.
# Keep the original eight identities unchanged and recognize the documented
# historical WOLFMAN restriction bit, without assigning unverified equipment.
patch(model,'''/// The anti flags of the two sexes and the four classes.
const ANTI_FEMALE: u32 = 1;
const ANTI_MALE: u32 = 2;
const ANTI_CLASS: [u32; 4] = [4, 8, 16, 32];''','''/// Classic source anti flags for the two sexes and five classes.
const ANTI_FEMALE: u32 = 1;
const ANTI_MALE: u32 = 2;
const ANTI_CLASS: [u32; 4] = [4, 8, 16, 32];
const ANTI_LYCAN: u32 = 1 << 18;''')
patch(model,'''    /// Whether a player of race `race` (0 to 7, as on the wire: the class
    /// is the race modulo 4, races 1, 3, 4 and 6 are female) may not use it.
    pub fn refuses(&self, race: u8) -> bool {
        let sex = if matches!(race, 1 | 3 | 4 | 6) {
            ANTI_FEMALE
        } else {
            ANTI_MALE
        };
        let class = ANTI_CLASS
            .get(usize::from(race % 4))
            .copied()
            .unwrap_or_default();
        self.anti_flags & (sex | class) != 0
    }''','''    /// Whether a known classic race is excluded by the source anti flags.
    /// Unknown race identities are refused instead of aliasing another class.
    pub fn refuses(&self, race: u8) -> bool {
        let sex = if matches!(race, 1 | 3 | 4 | 6) {
            ANTI_FEMALE
        } else {
            ANTI_MALE
        };
        let class = match race {
            0..=7 => ANTI_CLASS.get(usize::from(race % 4)).copied().unwrap_or_default(),
            8 => ANTI_LYCAN,
            _ => return true,
        };
        self.anti_flags & (sex | class) != 0
    }''')
patch(model,'''    /// The races (0 to 7, as on the wire) that get it; every race without
    /// it.''','''    /// The classic races (0 to 8) that get it; every supported race
    /// when unspecified. This does not grant character creation.''')
patch(valid,'''/// A starting item: an item that exists, races 0 to 7, and worn only if''',
            '''/// A starting item: an item that exists, races 0 to 8, and worn only if''')
patch(valid,'''    if let Some(race) = s.races.iter().find(|race| **race > 7) {
        ctx.error(loc, format!("race {race}: races are 0 to 7"));''',
            '''    if let Some(race) = s.races.iter().find(|race| **race > 8) {
        ctx.error(loc, format!("race {race}: starting races are 0 to 8"));''')
patch("crates/m2-content/tests/parse.rs","races = [8]","races = [9]")
patch("crates/m2-content/tests/snapshots/parse__every_broken_rule_is_named_with_its_line.snap",
      "start.toml:5:1: race 8: races are 0 to 7",
      "start.toml:5:1: race 9: starting races are 0 to 8")
patch("crates/m2-content/tests/parse.rs",'''#[test]
fn items_follow_the_clients_numbering() {''','''#[test]
fn kos_lycan_item_restrictions_and_starting_data() {
    let mut sources = folder();
    sources.insert("start.toml", START.replace("races = [0, 4]", "races = [8]")).unwrap();
    let content = parse(&sources).unwrap();
    assert_eq!(content.start().items[0].races, [8]);
    let restored = parse(&sources_of(content.to_files(Header::Imported))).unwrap();
    assert_eq!(restored.start(), content.start());
    let mut item = (*content.item(2001).unwrap()).clone();
    let bits = [4, 8, 16, 32, 1 << 18];
    for (job, bit) in bits.into_iter().enumerate() {
        item.anti_flags = bit;
        for race in 0..=8u8 {
            let expected = if race == 8 { 4 } else { usize::from(race % 4) };
            assert_eq!(item.refuses(race), job == expected);
        }
    }
    item.anti_flags = 2;
    assert!(item.refuses(8));
    item.anti_flags = 1;
    assert!(!item.refuses(8));
    item.anti_flags = 0;
    for race in [9, 127, 255] { assert!(item.refuses(race)); }
    println!("KOS_LYCAN_ITEM_RESTRICTIONS_AND_START_PASS");
}

#[test]
fn items_follow_the_clients_numbering() {''')
