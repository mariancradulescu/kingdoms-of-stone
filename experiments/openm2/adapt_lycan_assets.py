"""Add the documented classic Lycan source identity to the existing asset importer.

No gameplay/class-stat/protocol changes. This is asset discovery and identity only.
"""
from pathlib import Path
import sys
root = Path(sys.argv[1])
def patch(path, old, new):
    p = root / path
    text = p.read_text()
    assert text.count(old) == 1, (path, old)
    p.write_text(text.replace(old, new, 1))
patch("crates/m2-assets/src/actor.rs",
      '        7 => b"shaman_m.msm",\n        _ => return None,',
      '        7 => b"shaman_m.msm",\n        8 => b"wolfman_m.msm", // documented classic Lycan asset identity\n        _ => return None,')
patch("crates/m2-cli/src/assets.rs",
      'let players: Vec<(u16, Vec<u8>)> = (0..8)',
      'let players: Vec<(u16, Vec<u8>)> = (0..=8)')
# The historical test of the original eight identities is preserved.
patch("crates/m2-assets/tests/actor.rs",
      '    assert_eq!(player_script(8), None);',
      '    assert_eq!(player_script(8), Some(b"wolfman_m.msm".as_slice()));\n    assert_eq!(player_script(9), None);')

# Documented classic item subtype and skilldesc token. No combat formulas.
patch("crates/m2-assets/src/actor.rs",
      '        5 => (b"fan", b"horse_fan", Hands::Right),\n        _ => return None,',
      '        5 => (b"fan", b"horse_fan", Hands::Right),\n        8 => (b"claw", b"horse_claw", Hands::Both),\n        _ => return None,')
patch("crates/m2-assets/src/skills.rs",
      'pub const JOB_WORDS: [&[u8]; 4] = [b"WARRIOR", b"ASSASSIN", b"SURA", b"SHAMAN"];',
      'pub const JOB_WORDS: [&[u8]; 5] = [b"WARRIOR", b"ASSASSIN", b"SURA", b"SHAMAN", b"WOLFMAN"];')
patch("crates/m2-assets/src/skills.rs",
      '        b"FAN" => 5,\n        _ => return None,',
      '        b"FAN" => 5,\n        b"CLAW" => 8,\n        _ => return None,')
patch("crates/m2-assets/tests/actor.rs",
      '    assert_eq!(grip(6), None, "arrows are not held");',
      '''    assert_eq!(grip(6), None, "arrows are not held");
    assert_eq!(grip(7), None);
    assert_eq!(grip(9), None);
    assert_eq!(grip(8), Some(Grip {
        motions: b"claw", riding: b"horse_claw", hands: Hands::Both
    }));
    assert_eq!(weapon_grip(&item(2, 8, 1, [0; 6])), None);
    assert_eq!(player_motion(b"d:/ymir work/pc3/wolfman/body.gr2",
        grip(8).unwrap().motions, b"run"), b"d:/ymir work/pc3/wolfman/claw/run.msa");
    assert_eq!(player_motion(b"d:/ymir work/pc3/wolfman/body.gr2",
        grip(8).unwrap().riding, b"combo_01"), b"d:/ymir work/pc3/wolfman/horse_claw/combo_01.msa");''')
patch("crates/m2-assets/tests/actor.rs",
      '''    assert_eq!(
        names(hand_bones(&assassin, Hands::Both)),
        ["equip_right", "Equip_Left"]
    );''',
      '''    assert_eq!(
        names(hand_bones(&assassin, Hands::Both)),
        ["equip_right", "Equip_Left"]
    );
    let lycan = Skeleton {
        name: RawStr::from("Bip01"),
        bones: vec![bone("Bip01"), bone("equip_right_hand"), bone("equip_left")],
    };
    assert_eq!(names(hand_bones(&lycan, Hands::Both)), ["equip_right_hand", "equip_left"]);''')
patch("crates/m2-assets/src/skills.rs",
      '    #[test]\n    fn skills_that_need_a_weapon_say_which() {',
      '''    #[test]
    fn kos_lycan_claw_skill_resources() {
        let mut wolf = line(174, "WOLFMAN", "red_possession", Some(5));
        wolf.flags = vec![RawStr::from("WEAPON_LIMITATION")];
        wolf.weapons = vec![RawStr::from("CLAW")];
        let skills = Skills::new(vec![wolf, line(1, "WARRIOR", "samyeon", Some(1))]);
        let wolf = skills.get(174).unwrap();
        assert_eq!(skills.of_job(4).map(|l| l.vnum).collect::<Vec<_>>(), [174]);
        assert_eq!(skills.of_job(0).map(|l| l.vnum).collect::<Vec<_>>(), [1]);
        assert_eq!(skills.of_job(5).count(), 0);
        assert!(weapon_allows(wolf, Some(8)));
        for other in [None, Some(0), Some(1), Some(6), Some(7), Some(9)] {
            assert!(!weapon_allows(wolf, other));
        }
        assert_eq!(weapon_subtype(b"CLAW"), Some(8));
        assert_eq!(skill_icon(wolf, 2).unwrap(), b"d:/ymir work/ui/skill/wolfman/red_possession_03.sub");
        assert_eq!(skill_motion_paths(b"d:/ymir work/pc3/wolfman/body.gr2",
            b"red_possession", 2)[0], b"d:/ymir work/pc3/wolfman/skill/red_possession_3.msa");
        println!("KOS_LYCAN_CLAW_SKILL_SOURCE_PASS");
    }

    #[test]
    fn skills_that_need_a_weapon_say_which() {''')

# Client display only: the classic eighth race is not warrior, and unknown
# identities must not wrap modulo four. Do not enable server-side creation.
patch("crates/m2-cli/src/screens.rs",
      '''    CLASSES[usize::from(class % 4)].0''',
      '''    match display_job(class) {
        Some(4) => "Lycan",
        Some(job) => CLASSES[usize::from(job)].0,
        None => "unknown",
    }''')
patch("crates/m2-cli/src/screens.rs",
      '''/// A class's job as a word:''',
      '''/// Client presentation identity, not server creation authorization.
pub(crate) fn display_job(class: u16) -> Option<u8> {
    match class {
        0..=7 => Some((class % 4) as u8),
        8 => Some(4),
        _ => None,
    }
}

/// A class's job as a word:''')
patch("crates/m2-cli/src/screens.rs",
      '        7 => "Shaman (male)",\n        _ => "unknown",',
      '        7 => "Shaman (male)",\n        8 => "Lycan (male)",\n        _ => "unknown",')
patch("crates/m2-cli/src/character.rs",
      'use crate::screens::job_name;',
      'use crate::screens::{display_job, job_name};')
patch("crates/m2-cli/src/character.rs",
      '''            let face = match me.class % 4 {
                0 => "face_warrior",
                1 => "face_ninja",
                2 => "face_sura",
                _ => "face_shaman",
            };
            ui.set_look(ids::CHARACTER_FACE, face);''',
      '''            let face = match display_job(me.class) {
                Some(0) => Some("face_warrior"),
                Some(1) => Some("face_ninja"),
                Some(2) => Some("face_sura"),
                Some(3) => Some("face_shaman"),
                _ => None,
            };
            // No unrelated portrait when the actual Lycan resource is absent.
            ui.set_visible(ids::CHARACTER_FACE, face.is_some());
            if let Some(face) = face {
                ui.set_look(ids::CHARACTER_FACE, face);
            }''')
patch("crates/m2-cli/src/skills.rs",
      'use crate::inventory::SkillShown;',
      'use crate::inventory::SkillShown;\nuse crate::screens::display_job;')
patch("crates/m2-cli/src/skills.rs",
      '.and_then(|me| u8::try_from(me.class % 4).ok())',
      '.and_then(|me| display_job(me.class))')
patch("crates/m2-cli/src/skills.rs",
      '        u8::try_from(class % 4)\n            .ok()',
      '        display_job(class)')
patch("crates/m2-cli/src/skills.rs",
      '        let group = class.and_then(|class| group_skills(class, shown_group));',
      '''        let group = class.and_then(|class| {
            if class == 8 {
                // Classic single specialization; modern extra skills are a
                // separate gate. Display IDs only; no damage or server rules.
                (shown_group == 1).then_some([170, 171, 172, 173, 174, 175])
            } else {
                group_skills(class, shown_group)
            }
        });''')
patch("crates/m2-cli/src/skills.rs",
      '        let described = |skill: &u8| self.skills.is_empty() || self.line(*skill).is_some();',
      '''        let described = |skill: &u8| {
            if class == Some(8) {
                self.line(*skill).is_some_and(|line| line.job.as_bytes() == b"WOLFMAN")
            } else {
                self.skills.is_empty() || self.line(*skill).is_some()
            }
        };''')
patch("crates/m2-cli/src/skills.rs",
      '            ui.set_visible(button, !self.chosen && class.is_some());',
      '            ui.set_visible(button, !self.chosen && class.is_some_and(|c| c < 8));')
patch("crates/m2-cli/src/character.rs",
      '    #[test]\n    fn the_character_tab_shows_the_stats_and_what_they_make() {',
      '''    #[test]
    fn kos_lycan_character_identity_without_wrong_portrait() {
        let mut ui = ui();
        let mut window = CharacterWindow::new();
        window.open(&mut ui, Tab::Status);
        let mut character = world(2);
        character.me.as_mut().unwrap().class = 8;
        window.update(&mut ui, &character);
        assert_eq!(ui.text(ids::CHARACTER_CLASS), Some("Lycan, level 12"));
        assert!(!ui.is_visible(ids::CHARACTER_FACE));
        character.me.as_mut().unwrap().class = 99;
        window.update(&mut ui, &character);
        assert_eq!(ui.text(ids::CHARACTER_CLASS), Some("unknown, level 12"));
        assert!(!ui.is_visible(ids::CHARACTER_FACE));
        window.update(&mut ui, &world(2));
        assert!(ui.is_visible(ids::CHARACTER_FACE));
        assert_eq!(ui.look(ids::CHARACTER_FACE), Some("face_ninja"));
        println!("KOS_LYCAN_CHARACTER_IDENTITY_PASS");
    }

    #[test]
    fn the_character_tab_shows_the_stats_and_what_they_make() {''')
patch("crates/m2-cli/src/skills.rs",
      '    #[test]\n    fn the_window_shows_the_groups_skills_by_grade_as_the_original() {',
      '''    #[test]
    fn kos_lycan_skill_window_source_identity() {
        let mut ui = ui();
        let mut window = SkillWindow::new();
        let mut wolf = line(170, "fixture", "fixture", 1);
        wolf.job = RawStr::from("WOLFMAN");
        let groups = [((4, 1), "Instinct".to_owned())].into();
        window.set_skills(Skills::new(vec![wolf, line(1, "other", "samyeon", 1)])
            .with_group_names(groups));
        let mut state = world(3);
        state.me.as_mut().unwrap().class = 8;
        state.skills.clear();
        state.skills.insert(170, Skill { level: 5, grade: 0, next_read: 0 });
        let shown = window.shown(&state);
        assert!(shown.contains_key(&170) && !shown.contains_key(&1));
        window.update(&mut ui, &state);
        assert_eq!(ui.text(ids::SKILLS_GROUP), Some("Instinct"));
        assert_eq!(window.skill_at(ids::SKILLS_ICON[0][0]), Some(170));
        assert!(ui.slot(ids::SKILLS_ICON[1][0], 0).is_none());
        state.skill_group = 2;
        window.update(&mut ui, &state);
        assert!(ui.slot(ids::SKILLS_ICON[0][0], 0).is_none());
        state.me.as_mut().unwrap().class = 99;
        assert!(window.shown(&state).is_empty());
        println!("KOS_LYCAN_SKILL_WINDOW_PASS");
    }

    #[test]
    fn the_window_shows_the_groups_skills_by_grade_as_the_original() {''')

# Canonical metadata shared by the existing client and server through their
# already common protocol crate. Do not assign new wire opcodes or formulas.
profile = root / "crates/m2-protocol/src/profile/openm2/lycan_identity.rs"
assert not profile.exists()
profile.write_text('''//! Classic Metin2 class and skill group identity; not combat rules.
/// Maps a known race to its class/job without aliasing unknown values.
pub fn class_job(race: u16) -> Option<u8> {
    match race {
        0..=7 => Some((race % 4) as u8),
        8 => Some(4),
        _ => None,
    }
}

/// The classic skill membership, not eligibility to create or cast.
pub fn classic_group_skills(race: u16, group: u8) -> Option<[u8; 6]> {
    let job = class_job(race)?;
    if job == 4 {
        return (group == 1).then_some([170, 171, 172, 173, 174, 175]);
    }
    if !(1..=2).contains(&group) {
        return None;
    }
    let first = 30 * job + 15 * (group - 1) + 1;
    Some(std::array::from_fn(|i| first + i as u8))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn classic_identity_does_not_alias_other_classes() {
        for race in 0..=7 {
            assert_eq!(class_job(race), Some((race % 4) as u8));
            for group in 1..=2 {
                let first = 30 * (race % 4) as u8 + 15 * (group - 1) + 1;
                assert_eq!(classic_group_skills(race, group).unwrap(),
                    std::array::from_fn(|i| first + i as u8));
            }
        }
        assert_eq!(class_job(8), Some(4));
        assert_eq!(classic_group_skills(8, 1), Some([170, 171, 172, 173, 174, 175]));
        for race in [9, 255, 256, u16::MAX] {
            assert_eq!(class_job(race), None);
            assert_eq!(classic_group_skills(race, 1), None);
        }
        for group in [0, 2, 3, 255] {
            assert_eq!(classic_group_skills(8, group), None);
        }
    }
}
''')
patch("crates/m2-protocol/src/profile/openm2/mod.rs",
      'mod generated;\n\npub use generated::*;',
      'mod generated;\nmod lycan_identity;\n\npub use generated::*;\npub use lycan_identity::{class_job, classic_group_skills};')
patch("crates/m2-core/src/world.rs",
      '''    let job = job(class)?;
    if !(1..=2).contains(&group) {
        return None;
    }
    let first = 30 * job + 15 * (group - 1) + 1;
    Some(std::array::from_fn(|n| first + n as u8))''',
      '''    m2_protocol::profile::openm2::classic_group_skills(class, group)''')
# Keep the existing motion codec unchanged: Lycan motion wire semantics have
# not been qualified. In particular, do NOT map its skill IDs to Warrior.
patch("crates/m2-cli/src/screens.rs",
      '''    match class {
        0..=7 => Some((class % 4) as u8),
        8 => Some(4),
        _ => None,
    }''',
      '''    m2_protocol::profile::openm2::class_job(class)''')
patch("crates/m2-cli/src/skills.rs",
      '''        let group = class.and_then(|class| {
            if class == 8 {
                // Classic single specialization; modern extra skills are a
                // separate gate. Display IDs only; no damage or server rules.
                (shown_group == 1).then_some([170, 171, 172, 173, 174, 175])
            } else {
                group_skills(class, shown_group)
            }
        });''',
      '''        let group = class.and_then(|class| group_skills(class, shown_group));''')
patch("crates/m2-server-core/src/server/skills.rs",
      '''/// Skills in a group.
const GROUP_SKILLS: u8 = 6;
''', '')
patch("crates/m2-server-core/src/server/skills.rs",
      '''pub(super) fn job_of(class: u8) -> u8 {
    class % 4
}''',
      '''pub(super) fn job_of(class: u8) -> Option<u8> {
    m2_protocol::profile::openm2::class_job(u16::from(class))
}''')
patch("crates/m2-server-core/src/server/skills.rs",
      '''    let first = (group == 1 || group == 2).then(|| 30 * job_of(class) + 15 * (group - 1) + 1);
    first
        .into_iter()
        .flat_map(|first| first..first + GROUP_SKILLS)''',
      '''    m2_protocol::profile::openm2::classic_group_skills(u16::from(class), group)
        .into_iter().flatten()''')
patch("crates/m2-server-core/src/server/skills.rs",
      '        if teacher.job.job() != Some(job_of(c.class)) {',
      '        if job_of(c.class).is_none() || teacher.job.job() != job_of(c.class) {')
patch("crates/m2-server-core/src/server/skills.rs",
      '        assert_eq!(group_skills(1, 3).count(), 0);',
      '''        assert_eq!(group_skills(1, 3).count(), 0);
        assert_eq!(group_skills(8, 1).collect::<Vec<_>>(), [170,171,172,173,174,175]);
        assert_eq!(group_skills(8, 2).count(), 0);
        assert_eq!(group_skills(9, 1).count(), 0);
        assert_eq!(group_skills(255, 1).count(), 0);
        assert_eq!(job_of(8), Some(4));
        assert_eq!(job_of(9), None);
        println!("KOS_LYCAN_SHARED_SERVER_MEMBERSHIP_PASS");''')
# Creation remains deliberately unchanged until class stats/start data exist.
# A stored unsupported character must not enter using warrior's base stats.
patch("crates/m2-server-core/src/server/select.rs",
      '''        let vid = self.take_vid(Holder::Player(conn));''',
      '''        if character.class > 7 {
            self.close(now, conn, "character class has no qualified server profile");
            return;
        }
        let vid = self.take_vid(Holder::Player(conn));''')

# Skill reset/training must use the same validated job identity. Preserve
# historical reset ranges for the original jobs; never clear another job
# or unrelated support/horse skills for Lycan.
patch("crates/m2-server-core/src/server/training.rs",
      '''    (30 * job + 1..=30 * job + 30).contains(&skill)''',
      '''    match job {
        0..=3 => (30 * job + 1..=30 * job + 30).contains(&skill),
        4 => m2_protocol::profile::openm2::classic_group_skills(8, 1)
            .is_some_and(|skills| skills.contains(&skill)),
        _ => false,
    }''')
patch("crates/m2-server-core/src/server/training.rs",
      '        let job = job_of(c.class);',
      '''        let Some(job) = job_of(c.class) else {
            self.info(conn, "Unknown character class.");
            return;
        };''')
patch("crates/m2-server-core/src/server/training.rs",
      '        assert!(of_job(3, 91) && of_job(3, 111) && !of_job(3, 90));',
      '''        assert!(of_job(3, 91) && of_job(3, 111) && !of_job(3, 90));
        for skill in 0..=u8::MAX {
            assert_eq!(of_job(4, skill), (170..=175).contains(&skill));
            assert!(!of_job(5, skill));
            assert!(!of_job(255, skill));
        }
        println!("KOS_LYCAN_TRAINING_RESET_MEMBERSHIP_PASS");''')

# Report actual source coverage rather than mistaking a successful partial
# conversion for a complete Metin2 client. The report stays outside the
# imported corpus and is never part of a distributed APK.
patch("crates/m2-cli/src/assets.rs",
      'pub const IMPORT: u32 = 10;',
      '''// KOS adaptation revision; deliberately distinct from upstream import 10.
pub const IMPORT: u32 = 10010;''')
patch("crates/m2-cli/src/assets.rs",
      '''    /// Threads to read and convert on (default: one for each of the''',
      '''    /// Write a complete local conversion coverage report (new file, outside client and assets).
    #[arg(long, value_name = "FILE")]
    coverage_report: Option<PathBuf>,
    /// Threads to read and convert on (default: one for each of the''')
patch("crates/m2-cli/src/assets.rs",
      '''    let mut import = Import {
        vfs: &vfs,''',
      '''    // Check before doing expensive conversion; never overwrite a report,
    // modify the original client or include diagnostic data in the assets.
    let coverage_path = args.coverage_report.as_ref().map(|path| -> Result<PathBuf> {
        let parent = path.parent().filter(|p| !p.as_os_str().is_empty())
            .unwrap_or_else(|| Path::new(".")).canonicalize()?;
        let name = path.file_name().context("coverage report file name required")?;
        let absolute = parent.join(name);
        if absolute.starts_with(args.out.canonicalize()?)
            || absolute.starts_with(args.client.canonicalize()?) {
            bail!("coverage report must stay outside the client and imported assets");
        }
        if absolute.symlink_metadata().is_ok() {
            bail!("coverage report already exists");
        }
        Ok(absolute)
    }).transpose()?;
    let mut import = Import {
        vfs: &vfs,''')
patch("crates/m2-cli/src/assets.rs",
      '''    report(&import.tally, &folder, play.as_ref(), &args.out);
    Ok(ExitCode::SUCCESS)''',
      '''    report(&import.tally, &folder, play.as_ref(), &args.out);
    if let Some(path) = coverage_path {
        use std::io::Write as _;
        let tally = &import.tally;
        let races: Vec<_> = (0..=8u16).map(|race| {
            let script = player_script(race).expect("known classic identity");
            let normalized = normalize_name(script);
            let present = vfs.source(&normalized).is_some();
            let requested = everything || wanted.as_ref().is_some_and(|w| w.contains(&normalized));
            serde_json::json!({
                "race": race,
                "script": script.escape_ascii().to_string(),
                "source_present": present,
                "requested": requested,
                "imported": folder.players.iter().any(|p| p.race == race)
            })
        }).collect();
        let npc_ids: BTreeSet<_> = npcs.iter().map(|n| n.vnum).collect();
        let imported_npcs: BTreeSet<_> = folder.monsters.iter()
            .filter(|m| m.actor.is_some()).map(|m| m.vnum).collect();
        let missing_npc_scripts: Vec<_> = npc_ids.iter()
            .filter(|id| !monsters.contains_key(*id)).copied().collect();
        let unconverted_npcs: Vec<_> = monsters.keys()
            .filter(|id| !imported_npcs.contains(*id))
            .filter(|id| everything || wanted.as_ref().is_some_and(|w| w.contains(&monsters[*id])))
            .copied().collect();
        let play = play.as_ref().map(|p| serde_json::json!({
            "interface_looks": p.looks, "interface_images": p.images,
            "items": p.items, "item_icons": p.icons, "item_models": p.item_models,
            "skills": p.skills, "named_monsters": p.monsters,
            "music": p.music, "hit_sounds": p.hit_sounds,
            "potion_sound": p.potion_sound, "effects": p.effects,
            "damage_numbers": p.numbers, "left_out": p.left_out
        }));
        let coverage = serde_json::json!({
            "schema": 1, "import_revision": IMPORT,
            "scope": if everything { "all_discovered" } else { "selected" },
            "reference_version_verified": false,
            "official_fidelity_verified": false,
            "player_races": races,
            "npc": {
                "list_entries_discovered": npc_ids.len(),
                "scripts_discovered": monsters.len(),
                "imported_actor_ids": imported_npcs,
                "missing_script_ids": missing_npc_scripts,
                "unconverted_requested_ids": unconverted_npcs
            },
            "maps": {
                "requested": maps.iter().map(|m| m.escape_ascii().to_string()).collect::<Vec<_>>(),
                "converted_unique": tally.maps,
                "atlas_entries": folder.maps.iter().map(|m| serde_json::json!({
                    "asset": m.map, "at": m.at, "size": m.size
                })).collect::<Vec<_>>(),
                "areas": tally.areas, "objects": tally.objects,
                "sound_spots": tally.spots,
                "objects_lost": tally.objects_lost, "unknown_properties": tally.objects_unknown,
                "unsupported_objects": tally.objects_other
            },
            "resources": {
                "actors": tally.actors, "motions": tally.motions,
                "model_files": tally.model_files, "models": tally.models,
                "animations": tally.animations, "textures": tally.textures,
                "sounds": tally.sounds, "effects": tally.effects,
                "mesh_effects": tally.mesh_effects, "flying_effects": tally.flights,
                "effects_lost": tally.effects_lost, "bytes_written": tally.bytes,
                "curve_values_compared": tally.compared,
                "worst_curve_relative_error": tally.worst_curve.0,
                "worst_curve_at": tally.worst_curve.1
            },
            "play": play,
            "missing_references": tally.missing,
            "conversion_failures": tally.failed,
            "missing_reference_count": tally.missing.values().map(|s| s.len()).sum::<usize>(),
            "conversion_failure_count": tally.failed.len()
        });
        let mut output = std::fs::OpenOptions::new().write(true).create_new(true).open(&path)?;
        serde_json::to_writer_pretty(&mut output, &coverage)?;
        output.write_all(b"\\n")?;
        output.sync_all()?;
        println!("KOS_ASSET_COVERAGE_REPORT_WRITTEN");
    }
    Ok(ExitCode::SUCCESS)''')

# Armonia2 original nine player scripts declare 999 in both part lists,
# while each contains a contiguous, shorter sequence of actual blocks.
# Accept this observed sentinel only; reject gaps, duplicates, malformed
# or out-of-range group names. Other declared counts retain strict parsing.
patch("crates/m2-formats/src/script/race.rs",
      '''        let mut entries = Vec::new();
        for n in 0..count {
            let name = format!("{kind}Data{n:02}");
            let block = group.group(&name).ok_or_else(|| FormatError::Damaged {''',
      '''        let count = if count == 999 {
            let prefix = format!("{kind}Data").to_ascii_lowercase();
            let count_key = format!("{prefix}count");
            let mut numbers = std::collections::BTreeSet::new();
            for entry in &group.entries {
                let name = entry.name.as_bytes().to_ascii_lowercase();
                let Some(suffix) = name.strip_prefix(prefix.as_bytes()) else { continue; };
                if name == count_key.as_bytes() { continue; }
                let index = std::str::from_utf8(suffix).ok()
                    .and_then(|s| s.parse::<u32>().ok())
                    .filter(|&n| n < count && suffix == format!("{n:02}").as_bytes());
                let Some(index) = index else {
                    return Err(FormatError::Damaged {
                        what: WHAT, detail: format!("invalid {kind}Data sentinel block name"),
                    });
                };
                if !matches!(&entry.body, script::Body::Group(_)) || !numbers.insert(index) {
                    return Err(FormatError::Damaged {
                        what: WHAT, detail: format!("duplicate or invalid {kind}Data sentinel block {index}"),
                    });
                }
            }
            let actual = numbers.len() as u32;
            if actual == 0 || !numbers.iter().copied().eq(0..actual) {
                return Err(FormatError::Damaged {
                    what: WHAT, detail: format!("noncontiguous {kind}Data sentinel blocks"),
                });
            }
            actual
        } else { count };
        let mut entries = Vec::new();
        for n in 0..count {
            let name = format!("{kind}Data{n:02}");
            let block = group.group(&name).ok_or_else(|| FormatError::Damaged {''')
with (root/"crates/m2-formats/src/script/race.rs").open("a") as out:
    out.write(r'''
#[cfg(test)]
mod kos_modern_part_count_tests {
    use super::*;
    fn make(kind: &str, count: u32, ids: &[u32]) -> Vec<u8> {
        let mut script = format!("ScriptType RaceDataScript\nGroup {kind}Data\n{{\n {kind}DataCount {count}\n PathName \"test/\"\n");
        for (i, id) in ids.iter().enumerate() {
            script.push_str(&format!(" Group {kind}Data{id:02}\n {{\n {kind}Index {}\n Model \"part.gr2\"\n }}\n", i+50));
        }
        script.push_str("}\n");
        script.into_bytes()
    }
    #[test]
    fn kos_modern_part_count_sentinel_preserves_all_entries() {
        for (kind, actual) in [("Shape",260),("Shape",222),("Hair",165),("Hair",218),("Hair",144)] {
            let ids:Vec<u32>=(0..actual).collect();
            let race=RaceData::parse(&make(kind,999,&ids)).unwrap();
            let entries=if kind=="Shape" { race.shapes.entries } else { race.hairs.entries };
            assert_eq!(entries.len(),actual as usize);
            assert_eq!(entries[0].index,50);
            assert_eq!(entries.last().unwrap().index,49+actual);
        }
        for kind in ["Shape","Hair"] {
            for ids in [&[0,2][..], &[0,0][..], &[999][..], &[][..]] {
                assert!(RaceData::parse(&make(kind,999,ids)).is_err());
            }
            assert!(RaceData::parse(&make(kind,2,&[0])).is_err());
            assert!(RaceData::parse(&make(kind,1,&[0])).is_ok());
        }
        println!("KOS_MODERN_RACE_PART_COUNT_SENTINEL_PASS");
    }
}
''')


# Actual Armonia2 RO source uses Windows-1250. Preserve original bytes
# until the existing interface text decoder, rather than rewriting input.
# Mapping is the standard Windows-1250 code page, undefined bytes '?'.
patch("crates/m2-cli/src/interface.rs",
      '''    if codepage != 1252 {
        return readable(bytes);
    }''',
      '''    if codepage == 1250 {
        return bytes.iter().map(|&b| match b {
            b' '..=b'~' => char::from(b),
            0x80..=0xff => KOS_CP1250_HIGH[usize::from(b - 0x80)],
            _ => '?',
        }).collect();
    }
    if codepage != 1252 {
        return readable(bytes);
    }''')
with (root/"crates/m2-cli/src/interface.rs").open("a") as out:
    table = ", ".join("'"+bytes([i]).decode("cp1250",errors="replace").replace("\ufffd","?")+"'" for i in range(128,256))
    out.write("\nconst KOS_CP1250_HIGH: [char;128] = ["+table+"];\n")
    out.write(r'''
#[cfg(test)]
mod kos_romanian_locale_tests {
    use super::*;
    #[test]
    fn kos_lycan_romanian_codepage_native() {
        assert_eq!(decode(b"Incizie Tripl\xe3",1250),"Incizie Triplă");
        assert_eq!(decode(b"Love\xbate du\xbamanul rapid ca fulgerul.",1250),
            "Loveşte duşmanul rapid ca fulgerul.");
        assert_eq!(decode(b"C\xe2ine s\xe3lbatic \x8e\x81\x00",1250),"Câine sălbatic Ž??");
        assert_eq!(decode(b"Schwert\xfc \x80",1252),"Schwertü €");
        assert_eq!(decode(b"Schwert\xfc",949),"Schwert?");
        println!("KOS_ROMANIAN_CP1250_NATIVE_PASS");
    }
}
''')

# Actual PASSIVE entries in modern RO skilldesc use p_/pp_ icon stems.
# In this source each has three exact grade sub-images in skill/passive.
# Retain the old generic lookup for all other jobs, and all other grades.
patch("crates/m2-assets/src/skills.rs",
      '''    let path = if JOB_WORDS.contains(&job) {''',
      '''    let path = if job == b"PASSIVE" && (icon.starts_with(b"p_") || icon.starts_with(b"pp_")) {
        let number = grade.min(ICON_GRADES - 1) + 1;
        [b"d:/ymir work/ui/skill/passive/".as_slice(), icon,
            format!("_{number:02}.sub").as_bytes()].concat()
    } else if JOB_WORDS.contains(&job) {''')
with (root/"crates/m2-assets/src/skills.rs").open("a") as out:
    out.write(r'''
#[cfg(test)]
mod kos_modern_passive_icons {
    use super::*;
    #[test]
    fn kos_passive_grade_source_paths() {
        // Parse the same public-format rows, with neutral fixture names.
        let lines = skill_desc::parse(b"221\tPASSIVE\tTest\t\t\tDescription\t\t\t\t\tPASSIVE\t\tp_palbang\t\t\t\t\t\t\t\t\t\t\n236\tPASSIVE\tTest\t\t\tDescription\t\t\t\t\tPASSIVE\t\tpp_palbang\t\t\t\t\t\t\t\t\t\t\n").unwrap();
        assert_eq!(lines.len(),2);
        for (line,stem) in lines.iter().zip(["p_palbang","pp_palbang"]) {
            for grade in 0..=3 {
                assert_eq!(skill_icon(line,grade).unwrap(),
                    format!("d:/ymir work/ui/skill/passive/{stem}_{:02}.sub",grade.min(2)+1).into_bytes());
            }
        }
        println!("KOS_MODERN_PASSIVE_GRADE_ICON_PATHS_PASS");
    }
}
''')


# Actual original riding skill has three grade crops, while older clients
# use riding.sub. Never override an existing legacy resource or invent
# a missing grade. The chosen source paths feed the existing asset importer.
patch("crates/m2-assets/src/skills.rs",
      '''    Ok(Skills::new(lines))
}''',
      '''    let mut icons = BTreeMap::new();
    for line in &lines {
        if line.vnum == 130 && line.job.as_bytes() == b"SUPPORT"
            && line.icon.as_bytes() == b"riding" {
            if let Some(paths) = kos_riding_icon_paths(|path| vfs.source(path).is_some()) {
                icons.insert(line.vnum, paths);
            }
        }
    }
    Ok(Skills::with_icons(lines, icons))
}

fn kos_riding_icon_paths(exists: impl Fn(&[u8]) -> bool) -> Option<Vec<Vec<u8>>> {
    const PREFIX: &str = "d:/ymir work/ui/skill/common/support/riding";
    if exists(format!("{PREFIX}.sub").as_bytes()) { return None; }
    let paths: Vec<Vec<u8>> = (1..=3)
        .map(|grade| format!("{PREFIX}_{grade:02}.sub").into_bytes())
        .collect();
    paths.iter().all(|path| exists(path)).then_some(paths)
}''')
with (root/"crates/m2-assets/src/skills.rs").open("a") as out:
    out.write(r'''
#[cfg(test)]
mod kos_riding_icon_tests {
    use super::*;
    #[test]
    fn kos_riding_icon_source_precedence() {
        let p = |n: u8| format!("d:/ymir work/ui/skill/common/support/riding_{n:02}.sub").into_bytes();
        let paths = vec![p(1), p(2), p(3)];
        assert_eq!(kos_riding_icon_paths(|x| paths.iter().any(|v| v.as_slice()==x)), Some(paths.clone()));
        assert!(kos_riding_icon_paths(|x| paths[..2].iter().any(|v| v.as_slice()==x)).is_none());
        assert!(kos_riding_icon_paths(|_| false).is_none());
        assert!(kos_riding_icon_paths(|_| true).is_none());
        println!("KOS_RIDING_GRADED_SOURCE_ICON_PASS");
    }
}
''')
