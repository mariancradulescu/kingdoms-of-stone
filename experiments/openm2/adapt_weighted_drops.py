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
# Persist successful pickup through the existing character-save path. Refusals
# return before this point. Ground is removed before the save is requested.
patch('crates/m2-server-core/src/server/ground.rs', '''        self.remove_ground(vid);
    }

    /// What monster''', '''        self.remove_ground(vid);
        self.save(now, conn);
    }

    /// What monster''')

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
    let bob = warrior(&mut h, "bob", "Bob");
    h.walk(game, 1, HOPPER_AT.0, HOPPER_AT.1 - 300);
    h.walk(bob, 1, HOPPER_AT.0 + 200, HOPPER_AT.1 - 300);
    h.wait(3_000);
    h.attack(game, HOPPER);
    let ground = h.ground_seen(game);
    assert!(ground.iter().any(|&(_, vnum)| vnum == PEBBLE));
    assert_eq!(ground.iter().filter(|&&(_, vnum)| vnum == RED_DROP || vnum == BLUE_DROP).count(), 1);
    assert_eq!(ground, h.ground_seen(bob));
    let (pool_vid, pool_item) = *ground.iter().find(|&&(_, vnum)| vnum == RED_DROP || vnum == BLUE_DROP).unwrap();
    let pebble_vid = ground.iter().find(|&&(_, vnum)| vnum == PEBBLE).unwrap().0;
    let gold_vid = ground.iter().find(|&&(_, vnum)| vnum == 1).unwrap().0;
    let saved = |h: &Harness, name: &str| {
        let c = &h.store.characters.values().find(|(_, c)| c.name == name).unwrap().1;
        let mut rows = c.items.iter().map(|i| (i.slot, i.vnum, i.count)).collect::<Vec<_>>();
        rows.sort_unstable();
        (c.gold, rows)
    };
    let count = |state: &(u32, Vec<(u16, u32, u8)>), vnum| -> u32 {
        state.1.iter().filter(|i| i.1 == vnum).map(|i| u32::from(i.2)).sum()
    };
    let before_alice = saved(&h, "Alice");
    let before_bob = saved(&h, "Bob");
    // All three rewards are owner protected, including the weighted draw.
    for vid in [pool_vid, pebble_vid, gold_vid] { h.pick_up(bob, vid); }
    assert_eq!(saved(&h, "Bob"), before_bob);
    assert_eq!(h.ground_seen(bob), ground);
    h.pick_up(game, pool_vid);
    assert_eq!(count(&saved(&h, "Alice"), pool_item), count(&before_alice, pool_item) + 1);
    h.pick_up(game, pebble_vid);
    assert_eq!(count(&saved(&h, "Alice"), PEBBLE), count(&before_alice, PEBBLE) + 3);
    h.pick_up(game, gold_vid);
    let after = saved(&h, "Alice");
    assert!((5..=10).contains(&(after.0 - before_alice.0)));
    assert!(h.ground_seen(game).is_empty());
    assert!(h.ground_seen(bob).is_empty());
    // Replay the removed ground ids from both clients: no additional rewards.
    for vid in [pool_vid, pebble_vid, gold_vid] {
        h.pick_up(game, vid);
        h.pick_up(bob, vid);
    }
    assert_eq!(saved(&h, "Alice"), after);
    assert_eq!(saved(&h, "Bob"), before_bob);
    h.close(game);
    let game = h.join("alice");
    enter(&mut h, game);
    h.close(game);
    assert_eq!(saved(&h, "Alice"), after);
    println!("KOS_NATIVE_PERSISTENT_LOOT_RECONNECT_PASS");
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

# Update the two existing item scenario snapshots only at the new, explicit
# save effects. Retain all original movement, ownership and inventory evidence.
snap = 'crates/m2-server-core/tests/snapshots/'
patch(snap+'items__dropping_and_picking_up.snap', '''   -> send conn#4 GroundItemRemove vid=5
-- bob walks''', '''   -> send conn#4 GroundItemRemove vid=5
   -> store #11: save #2 at (475000, 966100) played 10s gold=500 items=[0:3004x8 1:3006x1 2:3002x1 3:3008x1 90:3003x1 94:3001x1]
@11000 store answers #11: saved: Ok(())
-- bob walks''')
patch(snap+'items__dropping_and_picking_up.snap', '''   -> send conn#4 GroundItemRemove vid=4
-- gone: nothing''', '''   -> send conn#4 GroundItemRemove vid=4
   -> store #12: save #2 at (475000, 966100) played 140s gold=600 items=[0:3004x8 1:3006x1 2:3002x1 3:3008x1 90:3003x1 94:3001x1]
@141000 store answers #12: saved: Ok(())
-- gone: nothing''')
patch(snap+'items__monster_drops_belong_to_the_killer_for_a_while.snap', '''   -> send conn#4 GroundItemRemove vid=5
-- 5 min''', '''   -> send conn#4 GroundItemRemove vid=5
   -> store #9: save #2 at (475200, 966700) played 33s gold=500 items=[0:3004x5 1:3006x1 2:3002x1 3:3008x1 4:3005x3 90:3003x1 94:3001x1]
@34000 store answers #9: saved: Ok(())
-- 5 min''')
patch(snap+'items__monster_drops_belong_to_the_killer_for_a_while.snap', '''   -> store #9: save #1 at (475000, 966700) played 303s gold=500 items=[0:3004x5 1:3006x1 2:3002x1 3:3008x1 90:3003x1 94:3001x1]
   -> store #10: save #2 at (475200, 966700) played 303s gold=500 items=[0:3004x5 1:3006x1 2:3002x1 3:3008x1 4:3005x3 90:3003x1 94:3001x1]
   -> send conn#2 GroundItemRemove vid=4
   -> send conn#4 GroundItemRemove vid=4
@304000 store answers #9: saved: Ok(())
@304000 store answers #10: saved: Ok(())''', '''   -> store #10: save #1 at (475000, 966700) played 303s gold=500 items=[0:3004x5 1:3006x1 2:3002x1 3:3008x1 90:3003x1 94:3001x1]
   -> store #11: save #2 at (475200, 966700) played 303s gold=500 items=[0:3004x5 1:3006x1 2:3002x1 3:3008x1 4:3005x3 90:3003x1 94:3001x1]
   -> send conn#2 GroundItemRemove vid=4
   -> send conn#4 GroundItemRemove vid=4
@304000 store answers #10: saved: Ok(())
@304000 store answers #11: saved: Ok(())''')
