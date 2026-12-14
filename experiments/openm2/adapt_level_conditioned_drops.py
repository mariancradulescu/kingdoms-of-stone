"""Add the recovered level-conditioned loot rule to the existing native engine."""
from pathlib import Path
import sys
root = Path(sys.argv[1])
def patch(path, old, new):
    p = root/path
    s = p.read_text()
    assert s.count(old) == 1, (path, old)
    p.write_text(s.replace(old, new, 1))

patch("crates/m2-content/src/model.rs", """    pub chance: f64,
}

impl Drop {""", """    pub chance: f64,
    /// Optional minimum killer level. Zero (legacy content) is unrestricted.
    #[serde(default)]
    pub min_killer_level: u8,
}

impl Drop {""")
patch("crates/m2-content/src/write.rs", """    let _ = writeln!(out, "chance = {}", float(drop.chance));
}""", """    let _ = writeln!(out, "chance = {}", float(drop.chance));
    if drop.min_killer_level > 0 {
        let _ = writeln!(out, "min_killer_level = {}", drop.min_killer_level);
    }
}""")
patch("crates/m2-server-core/src/server/ground.rs", """        for drop in content.drops(vnum) {
            if below(&mut self.world_rng, 1_000_000) < drop.chance_ppm() {""", """        // Experience is granted before loot, as in the recovered server.
        let killer_level = self.player(killer).map(|p| p.character.level);
        for drop in content.drops(vnum) {
            if drop.min_killer_level > 0
                && !killer_level.is_some_and(|level| level >= drop.min_killer_level)
            {
                continue;
            }
            if below(&mut self.world_rng, 1_000_000) < drop.chance_ppm() {""")
patch("crates/m2-content/tests/parse.rs", """                chance: 12.5,
            },""", """                chance: 12.5,
                min_killer_level: 0,
            },""")
patch("crates/m2-content/tests/parse.rs", """                chance: 0.01,
            }""", """                chance: 0.01,
                min_killer_level: 0,
            }""")
patch("crates/m2-content/tests/random.rs", """                            chance: f64::from(chance) / 100.0,
                        })""", """                            chance: f64::from(chance) / 100.0,
                            min_killer_level: 0,
                        })""")
patch("crates/m2-server-core/tests/items.rs", """fn content() -> Content {
    let mut sources""", """fn content() -> Content {
    content_with_drops(DROPS)
}
fn content_with_drops(drops: &str) -> Content {
    let mut sources""")
patch("crates/m2-server-core/tests/items.rs", """    sources.insert("drops.toml", DROPS).unwrap();""",
      """    sources.insert("drops.toml", drops).unwrap();""")
with (root/"crates/m2-server-core/tests/items.rs").open("a") as f:
    f.write(r'''

#[test]
fn kos_native_level_conditioned_drop() {
    // Deterministic authored fixtures, not the recovered private table.
    let restricted = format!("{DROPS}\nmin_killer_level = 5\n");
    let content = content_with_drops(&restricted);
    assert_eq!(content.drops(1001)[0].min_killer_level, 5);
    let mut sources = Sources::new();
    for (name, data) in content.to_files(m2_content::Header::Plain) {
        sources.insert(&name, &data).unwrap();
    }
    let restored = parse(&sources).unwrap();
    assert_eq!(restored.drops(1001)[0].min_killer_level, 5);
    for level in [4, 5, 6] {
        let mut h = Harness::with_content(Config::default(), content_with_drops(&restricted));
        h.quiet_ticks = true;
        let game = edited(&mut h, "alice", "Alice", |c| c.level = level);
        enter(&mut h, game);
        h.walk(game, 1, HOPPER_AT.0, HOPPER_AT.1 - 300);
        h.wait(3_000);
        h.attack(game, HOPPER);
        let ground = h.ground_seen(game);
        assert!(ground.iter().any(|&(_, vnum)| vnum == 1), "monster was not killed");
        assert_eq!(ground.iter().any(|&(_, vnum)| vnum == PEBBLE), level >= 5);
    }
    println!("KOS_NATIVE_LEVEL_CONDITIONED_DROP_PASS");
}
''')
