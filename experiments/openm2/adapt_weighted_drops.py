"""Integrate neutral one-choice kill pools after the level-conditioned adapter."""
from pathlib import Path
import sys

root = Path(sys.argv[1])


def patch(path, old, new):
    p = root/path
    s = p.read_text()
    if s.count(old) != 1:
        raise ValueError(f'expected unique native anchor in {path}: {old}')
    p.write_text(s.replace(old, new, 1))


patch('crates/m2-content/src/model.rs', '''    pub min_killer_level: u8,
}

impl Drop {''', '''    pub min_killer_level: u8,
    /// A neutral source kill-pool gate. Both fields are zero for an independent drop.
    #[serde(default)]
    pub kill_per_drop: u32,
    #[serde(default)]
    pub kill_weight: u32,
}

impl Drop {''')
patch('crates/m2-content/src/write.rs', '''    if drop.min_killer_level > 0 {
        let _ = writeln!(out, "min_killer_level = {}", drop.min_killer_level);
    }
}''', '''    if drop.min_killer_level > 0 {
        let _ = writeln!(out, "min_killer_level = {}", drop.min_killer_level);
    }
    if drop.kill_per_drop > 0 {
        let _ = writeln!(out, "kill_per_drop = {}", drop.kill_per_drop);
        let _ = writeln!(out, "kill_weight = {}", drop.kill_weight);
    }
}''')
patch('crates/m2-content/src/validate.rs', '''    for drop in capped(&mut ctx, parts.drops, MAX_DROPS, "drops.toml", "drops") {
        if check_drop(&mut ctx, &content, &drop) {''', '''    let mut kill_pools = BTreeMap::<u32, (u32, u64, usize)>::new();
    for drop in capped(&mut ctx, parts.drops, MAX_DROPS, "drops.toml", "drops") {
        let mut ok = check_drop(&mut ctx, &content, &drop);
        let d = &drop.value;
        if d.kill_per_drop > 0 {
            let entry = kill_pools.entry(d.monster).or_insert((d.kill_per_drop, 0, 0));
            entry.1 += u64::from(d.kill_weight);
            entry.2 += 1;
            if entry.0 != d.kill_per_drop || entry.1 > i32::MAX as u64 || entry.2 > 255 {
                ctx.error(&drop.loc, "inconsistent or oversized kill pool".to_owned());
                ok = false;
            }
        }
        if ok {''')
patch('crates/m2-content/src/validate.rs', '''    let chance = d.chance.is_finite() && d.chance > 0.0 && d.chance <= 100.0;
    if !chance {
        ctx.error(
            loc,
            format!("chance {}: a percent above 0 and at most 100", d.chance),
        );
    }
    monster && item && chance''', '''    let chance = if d.kill_per_drop == 0 && d.kill_weight == 0 {
        d.chance.is_finite() && d.chance > 0.0 && d.chance <= 100.0
    } else {
        // A weighted row never carries an independent chance or level threshold.
        d.chance == 0.0 && d.min_killer_level == 0
            && (1..=4_000_000).contains(&d.kill_per_drop)
            && (1..=i32::MAX as u32).contains(&d.kill_weight)
    };
    if !chance {
        ctx.error(loc, "invalid independent chance or kill pool fields".to_owned());
    }
    monster && item && chance''')
patch('crates/m2-server-core/src/server/ground.rs', '''        for drop in content.drops(vnum) {
            if drop.min_killer_level > 0''', '''        for drop in content.drops(vnum) {
            // Pool members are never independent rolls.
            if drop.kill_per_drop > 0 {
                continue;
            }
            if drop.min_killer_level > 0''')
patch('crates/m2-server-core/src/server/ground.rs', '''        }
    }

    /// A point up to [`SCATTER`] from `at` each way.''', '''        }
        // The recovered source has one gate per monster, then a single weighted
        // choice. Neutral context only: delta=100 and roll range=4,000,000.
        let pool: Vec<_> = content.drops(vnum).iter().filter(|d| d.kill_per_drop > 0).collect();
        if let Some(first) = pool.first() {
            let threshold = 4_000_000 / first.kill_per_drop;
            if below(&mut self.world_rng, 4_000_000) < threshold {
                let total: u32 = pool.iter().map(|d| d.kill_weight).sum();
                let mut ticket = below(&mut self.world_rng, total);
                for drop in pool {
                    if ticket < drop.kill_weight {
                        let place = self.scatter(at);
                        self.lay(Held::new(drop.item, drop.count), 0, place, owner.clone(), now);
                        break;
                    }
                    ticket -= drop.kill_weight;
                }
            }
        }
    }

    /// A point up to [`SCATTER`] from `at` each way.''')
for path, anchor in [
    ('crates/m2-content/tests/parse.rs', '                min_killer_level: 0,\n            '),
    ('crates/m2-content/tests/random.rs', '                            min_killer_level: 0,\n                        '),
]:
    p = root/path
    s = p.read_text()
    expected = 2 if 'parse.rs' in path else 1
    if s.count(anchor) != expected:
        raise ValueError(f'unexpected number of native Drop literals in {path}')
    indent = anchor.split('min_killer_level')[0]
    p.write_text(s.replace(anchor, indent+'min_killer_level: 0,\n'+indent+'kill_per_drop: 0,\n'+indent+'kill_weight: 0,\n'+anchor.split('\n')[1]))

with (root/'crates/m2-server-core/tests/items.rs').open('a') as f:
    f.write(r'''

#[test]
fn kos_native_weighted_kill_pool() {
    // Authored fixture; a guaranteed gate chooses one weighted row, in addition
    // to the existing independent drop. No private source data is embedded.
    let pools = r#"
[[drop]]
monster = 1001
item = 3004
count = 1
chance = 0
kill_per_drop = 1
kill_weight = 2
[[drop]]
monster = 1001
item = 3009
count = 1
chance = 0
kill_per_drop = 1
kill_weight = 3
"#;
    let input = format!("{DROPS}{pools}");
    let content = content_with_drops(&input);
    assert_eq!(content.drops(1001).len(), 3);
    let mut sources = Sources::new();
    for (name, data) in content.to_files(m2_content::Header::Plain) {
        sources.insert(&name, &data).unwrap();
    }
    let restored = parse(&sources).unwrap();
    assert_eq!(restored.drops(1001), content.drops(1001));
    let mut h = Harness::with_content(Config::default(), restored);
    h.quiet_ticks = true;
    let game = warrior(&mut h, "alice", "Alice");
    h.walk(game, 1, HOPPER_AT.0, HOPPER_AT.1 - 300);
    h.wait(3_000);
    h.attack(game, HOPPER);
    let ground = h.ground_seen(game);
    assert!(ground.iter().any(|&(_, vnum)| vnum == PEBBLE));
    assert_eq!(ground.iter().filter(|&&(_, vnum)| vnum == RED_DROP || vnum == BLUE_DROP).count(), 1);
    for invalid in [
        input.replacen("kill_per_drop = 1", "kill_per_drop = 2", 1),
        input.replacen("kill_weight = 2", "kill_weight = 0", 1),
        input.replacen("kill_weight = 2", "kill_weight = 2147483647", 1),
        input.replacen("chance = 0", "chance = 100", 1),
    ] {
        let mut bad = Sources::new();
        for (name, data) in content.to_files(m2_content::Header::Plain) {
            bad.insert(&name, if name == "drops.toml" { &invalid } else { &data }).unwrap();
        }
        assert!(parse(&bad).is_err());
    }
    println!("KOS_NATIVE_WEIGHTED_KILL_POOL_PASS");
}
''')
