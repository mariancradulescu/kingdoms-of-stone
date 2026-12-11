"""Preserve Metin2 regen source percent and apply source ma/ga aggression.

Historical regen percent is metadata, not an invented Bernoulli respawn.
The same monster type can have aggressive and ordinary spawn groups.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def patch(path,old,new,count=1):
    p=root/path
    s=p.read_text()
    assert s.count(old)==count,(path,old,s.count(old))
    p.write_text(s.replace(old,new))
model="crates/m2-content/src/model.rs"
patch(model,'''pub struct Group {
    /// The map.''','''pub struct Group {
    /// Force aggression for this group (the source ma/ga suffix).
    #[serde(default)]
    pub force_aggressive: bool,
    /// Original regen percent column, retained without interpreting it as
    /// a respawn probability. None for hand-authored groups without it.
    #[serde(default)]
    pub source_percent: Option<u32>,
    /// The map.''')
patch(model,'''pub struct GroupSpawn {
    /// What it puts in the world.''','''pub struct GroupSpawn {
    /// Per-group source aggression override; never mutates the mob proto.
    pub force_aggressive: bool,
    /// What it puts in the world.''')
patch("crates/m2-content/src/validate.rs",'''    Some(GroupSpawn {
        spawned,''','''    Some(GroupSpawn {
        force_aggressive: g.force_aggressive,
        spawned,''')
patch("crates/m2-content/src/write.rs",'''    let _ = writeln!(out, "respawn = {}", float(g.respawn));
    if let Some(rotation) = g.rotation''','''    let _ = writeln!(out, "respawn = {}", float(g.respawn));
    if g.force_aggressive {
        let _ = writeln!(out, "force_aggressive = true");
    }
    if let Some(percent) = g.source_percent {
        let _ = writeln!(out, "source_percent = {percent}");
    }
    if let Some(rotation) = g.rotation''')
content="crates/m2-cli/src/content.rs"
# A new server content layout requires reimport from the same source.
patch(content,"pub const IMPORT: u32 = 10001;","pub const IMPORT: u32 = 10002;")
patch(content,'''    tally.chances += usize::from(line.chance < 100);''','''    tally.chances += usize::from(line.chance != 100);''')
patch(content,'''    file.groups.push(Group {
        map: map.name.clone(),''','''    file.groups.push(Group {
        force_aggressive: line.aggressive,
        source_percent: Some(line.chance),
        map: map.name.clone(),''')
patch(content,'''spawn lines marked aggressive (a): the monsters' own setting kept''','''spawn lines marked aggressive (a): aggression retained per group''')
patch(content,'''spawn lines with a chance below 100: they always come''','''spawn lines with percent other than 100: source column retained, not used as probability''')
patch(content,''' "aggressive_flag_ignored": spawn_tally.aggressive,''',''' "aggressive_flag_preserved": spawn_tally.aggressive,''')
patch(content,''' "chance_not_preserved": spawn_tally.chances,''',''' "non100_percent_preserved": spawn_tally.chances,
                "percent_runtime_policy": "classic_metadata_only",''')
mobs="crates/m2-server-core/src/server/mobs.rs"
patch(mobs,'''pub(super) struct Group {
    /// The area's centre:''','''pub(super) struct Group {
    /// Source ma/ga override retained through the whole group lifetime.
    force_aggressive: bool,
    /// The area's centre:''')
patch(mobs,'''respawn: spawn.respawn_ms,''','''respawn: spawn.respawn_ms,
                        force_aggressive: spawn.force_aggressive,''',2)
patch(mobs,'''            caller: Some(vid),
            rotation: None,
            respawn: 0,''','''            caller: Some(vid),
            rotation: None,
            respawn: 0,
            force_aggressive: false,''')
patch(mobs,'''        monster.aggressive.then(|| self.sight(monster))''','''        let forced = mob.group.and_then(|id| self.groups.get(id.0 as usize))
            .is_some_and(|group| group.force_aggressive);
        (monster.aggressive || forced).then(|| self.sight(monster))''')
# Existing old fixture expected structs retain explicit false.
patch("crates/m2-content/tests/parse.rs","            GroupSpawn {\n                spawned:","            GroupSpawn {\n                force_aggressive: false,\n                spawned:",3)
patch("crates/m2-cli/tests/content.rs","        m2_content::GroupSpawn {\n            spawned:","        m2_content::GroupSpawn {\n            force_aggressive: false,\n            spawned:")
patch("crates/m2-cli/tests/content.rs","spawn lines marked aggressive (a): the monsters' own setting kept","spawn lines marked aggressive (a): aggression retained per group")
patch("crates/m2-cli/tests/content.rs","spawn lines with a chance below 100: they always come","spawn lines with percent other than 100: source column retained, not used as probability")
patch("crates/m2-cli/tests/content.rs",'''    assert_eq!((pack.count, pack.centre), (3, (480_000, 970_000)));''','''    assert_eq!((pack.count, pack.centre), (3, (480_000, 970_000)));
    assert!(pack.force_aggressive);
    let imported = std::fs::read_to_string(folder.0.join("content/spawns/imported.toml")).unwrap();
    assert!(imported.contains("force_aggressive = true"));
    assert!(imported.contains("source_percent = 50"));
    assert!(imported.contains("source_percent = 100"));
    println!("KOS_REGEN_SOURCE_FLAGS_READBACK_PASS");''')
# New integration test uses same established combat harness and world.
combat="crates/m2-server-core/tests/combat.rs"
patch(combat,'''fn content(levels: Option<&str>) -> Content {
    let mut sources''','''fn content(levels: Option<&str>) -> Content {
    content_with_spawn_rules(levels, MONSTERS, SPAWNS)
}

fn content_with_spawn_rules(levels: Option<&str>, monsters: &str, spawns: &str) -> Content {
    let mut sources''')
patch(combat,'''    sources.insert("monsters.toml", MONSTERS).unwrap();
    sources.insert("spawns/field.toml", SPAWNS).unwrap();''','''    sources.insert("monsters.toml", monsters).unwrap();
    sources.insert("spawns/field.toml", spawns).unwrap();''')
patch(combat,'''#[test]
fn an_aggressive_monster_kills_a_player_who_restarts()''','''#[test]
fn kos_source_aggression_is_local_to_spawn_and_percent_is_metadata() {
    // Same Rock Jaw proto, passive globally. Only the selected spawn is
    // forced aggressive. Percent 0 does not delete the classic spawn.
    let passive = MONSTERS.replace("aggressive = true", "aggressive = false");
    for force in [false, true] {
        let spawns = SPAWNS.replace("monster = 1003\\n",
            &format!("monster = 1003\\nforce_aggressive = {force}\\nsource_percent = 0\\n"));
        let content = content_with_spawn_rules(None, &passive, &spawns);
        assert!(!content.monster(1003).unwrap().aggressive);
        assert_eq!(content.groups()[2].force_aggressive, force);
        let mut h = Harness::with_content(Config::default(), content);
        h.quiet_ticks = true;
        let alice = enter(&mut h, "alice", "Hero");
        assert_eq!(h.server.mob_at(ROCK_JAW), Some(ROCK_JAW_AT));
        h.walk(alice, 1, ROCK_JAW_AT.0, ROCK_JAW_AT.1 - 600);
        run_for(&mut h, 10_000);
        assert_eq!(h.events.iter().any(|e| matches!(e, Event::Died { .. })), force);
    }
    println!("KOS_REGEN_GROUP_AGGRESSION_RUNTIME_PASS");
}

#[test]
fn an_aggressive_monster_kills_a_player_who_restarts()''')

# Extend the existing property test, rather than dropping it: round-trip
# both new fields for generated groups, including varying percent values.
patch("crates/m2-content/tests/random.rs",
      '''|(x, y, radius, count, respawn, rotation, size, packed)| Group {
                                map: map.clone(),''',
      '''|(x, y, radius, count, respawn, rotation, size, packed)| Group {
                                force_aggressive: packed,
                                source_percent: Some(u32::from(count)),
                                map: map.clone(),''')
