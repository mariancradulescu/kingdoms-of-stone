"""Persist optional observed Metin2 level gains without inventing legacy data.

The pair is atomic, absent means unknown. No gameplay formulas or class
creation enabled by this storage increment.
"""
from pathlib import Path
import sys
root = Path(sys.argv[1])
def patch(path, old, new):
    p = root / path
    s = p.read_text()
    assert s.count(old) == 1, (path, old)
    p.write_text(s.replace(old, new, 1))
core = "crates/m2-server-core/src/store.rs"
patch(core, "    pub incognito: bool,", """    pub incognito: bool,
    /// Accumulated level-up HP and SP gains, excluding base and equipment.
    /// None means no observed or migrated growth history, not zero gains.
    pub level_growth: Option<[u32; 2]>,""")
patch("crates/m2-server-core/src/server/select.rs",
      "            incognito: false,", "            incognito: false,\n            level_growth: None,")
file = "crates/m2-server/src/store/file.rs"
patch(file, "    incognito: bool,", """    incognito: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    level_growth: Option<[u32; 2]>,""")
patch(file, "                    incognito: c.incognito,",
      "                    incognito: c.incognito,\n                    level_growth: c.level_growth,")
patch(file, "            incognito: self.incognito,",
      "            incognito: self.incognito,\n            level_growth: self.level_growth,")
patch(file, "        assert_eq!(parse(&written).unwrap(), data);",
      """        assert_eq!(parse(&written).unwrap(), data);
        assert!(!String::from_utf8_lossy(&written).contains("level_growth"));
        // Existing format-1 saves without the new field remain readable.
        let grown = HERO.replace("\\\"incognito\\\": false",
            "\\\"incognito\\\": false, \\\"level_growth\\\": [42, 19]");
        let observed = parse(world(&grown).as_bytes()).unwrap();
        let written = serde_json::to_vec(&WorldFile::of(&observed)).unwrap();
        assert_eq!(parse(&written).unwrap(), observed);
        assert!(String::from_utf8_lossy(&written).contains("\\\"level_growth\\\":[42,19]"));
        for invalid in ["[42]", "[42,-1]", "[42,19,1]", "[42,4294967296]"] {
            let broken = grown.replace("[42, 19]", invalid);
            assert!(matches!(parse(world(&broken).as_bytes()), Err(ParseError::Damaged(_))));
        }
        println!("KOS_GROWTH_LEGACY_AND_PAIR_READBACK_PASS");""")
pg = "crates/m2-server/src/store/postgres.rs"
patch(pg, "mount_level, mount_stamina, mount_skill_points, incognito\n             FROM characters",
      "mount_level, mount_stamina, mount_skill_points, incognito, level_hp_gain, level_sp_gain\n             FROM characters")
patch(pg, """skill_group, mount_level, mount_stamina, mount_skill_points)
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16,
                 $17, $18, $19, $20, $21, $22, $23, $24)""",
      """skill_group, mount_level, mount_stamina, mount_skill_points, level_hp_gain, level_sp_gain)
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16,
                 $17, $18, $19, $20, $21, $22, $23, $24, $25, $26)""")
patch(pg, """        .bind(i16::from(character.mount_skill_points))
        .fetch_one(&mut *tx)""",
      """        .bind(i16::from(character.mount_skill_points))
        .bind(character.level_growth.map(|g| i64::from(g[0])))
        .bind(character.level_growth.map(|g| i64::from(g[1])))
        .fetch_one(&mut *tx)""")
patch(pg, "                 incognito = $23,\n                 saved_at = now()",
      "                 incognito = $23, level_hp_gain = $24, level_sp_gain = $25,\n                 saved_at = now()")
patch(pg, "        .bind(character.incognito)\n        .execute(&mut *tx)",
      """        .bind(character.incognito)
        .bind(character.level_growth.map(|g| i64::from(g[0])))
        .bind(character.level_growth.map(|g| i64::from(g[1])))
        .execute(&mut *tx)""")
patch(pg, '        incognito: row.try_get("incognito")?,',
      '''        incognito: row.try_get("incognito")?,
        level_growth: match (
            row.try_get::<Option<i64>, _>("level_hp_gain")?,
            row.try_get::<Option<i64>, _>("level_sp_gain")?,
        ) {
            (None, None) => None,
            (Some(hp), Some(sp)) => Some([convert(hp, "level_hp_gain")?, convert(sp, "level_sp_gain")?]),
            _ => return Err(sqlx::Error::Protocol("incomplete level growth pair".to_owned())),
        },''')
migration = root / "crates/m2-server/src/store/migrations/0013_level_growth.sql"
assert not migration.exists()
migration.write_text("""-- Preserve observed permanent level gains separately from current HP/SP.
-- NULL on legacy records means unknown, never an invented historical roll.
ALTER TABLE characters
  ADD COLUMN level_hp_gain bigint CHECK (level_hp_gain BETWEEN 0 AND 4294967295),
  ADD COLUMN level_sp_gain bigint CHECK (level_sp_gain BETWEEN 0 AND 4294967295),
  ADD CONSTRAINT characters_level_growth_pair CHECK
      ((level_hp_gain IS NULL) = (level_sp_gain IS NULL));
""")
tests = "crates/m2-server/tests/storage.rs"
patch(tests, "        incognito: false,", "        incognito: false,\n        level_growth: None,")
patch(tests, '    let mage = create(alice, character(2, "Mage")).unwrap();',
      '''    let mage = create(alice, Character {
        level_growth: Some([0, 0]),
        ..character(2, "Mage")
    }).unwrap();
    assert_eq!(mage.level_growth, Some([0, 0]));''')
patch(tests, "        incognito: true,\n        ..mage.clone()",
      "        incognito: true,\n        level_growth: Some([440, 220]),\n        ..mage.clone()")
patch(tests, "                items: Vec::new(),\n                ..moved.clone()",
      "                items: Vec::new(),\n                level_growth: None,\n                ..moved.clone()")
patch(tests, "        assert_eq!(stored().mount_stamina, 65_535);",
      "        assert_eq!(stored().mount_stamina, 65_535);\n        assert_eq!(stored().level_growth, Some([440, 220]));")
# Existing test exercises creation, save, stale saves, memory, file reopen and
# PostgreSQL; subsequent behavior is unchanged when the profile is unknown.

# This server registers migrations explicitly, not via a directory scan.
patch(pg, '''        include_str!("migrations/0012_item_sockets.sql"),
    ),
];''', '''        include_str!("migrations/0012_item_sockets.sql"),
    ),
    (
        13,
        "level growth",
        include_str!("migrations/0013_level_growth.sql"),
    ),
];''')
patch(tests, "[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]",
      "[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]")
patch(tests, "[6, 7, 8, 9, 10, 11, 12]", "[6, 7, 8, 9, 10, 11, 12, 13]")
