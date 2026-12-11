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
