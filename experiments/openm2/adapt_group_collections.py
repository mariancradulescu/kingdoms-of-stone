"""Native collection selection with explicitly qualified relative-weight semantics.

No default interpretation of an unknown server's group_group probability
column; the caller must select a supported policy and the source is retained.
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
    /// Force aggression''','''pub struct Group {
    /// Explicit alternative pack selection, not an ordinary pack.
    #[serde(default)]
    pub collection: Option<PackCollection>,
    /// Force aggression''')
patch(model,'''/// Monsters that live together (`packs.toml`): a leader and the others,''','''/// One source collection with an explicitly supported selection policy.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PackCollection {
    pub number: u32,
    pub policy: String,
    pub choices: Vec<PackChoice>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PackChoice {
    pub pack: u32,
    pub weight: u32,
}

impl PackCollection {
    /// The sum fits in a u32; zero weights and unknown policies are invalid.
    pub fn total_weight(&self) -> Option<u32> {
        if self.number == 0 || self.policy != "relative_weight_v1"
            || self.choices.is_empty() || self.choices.len() > 64 {
            return None;
        }
        self.choices.iter().try_fold(0u32, |sum, choice| {
            if choice.pack == 0 || choice.weight == 0 { None }
            else { sum.checked_add(choice.weight) }
        })
    }

    /// A zero-based ticket in [0,total). Keep source order and multiplicity.
    pub fn choose(&self, mut ticket: u32) -> Option<u32> {
        if ticket >= self.total_weight()? { return None; }
        for choice in &self.choices {
            if ticket < choice.weight { return Some(choice.pack); }
            ticket -= choice.weight;
        }
        None
    }
}

/// Monsters that live together (`packs.toml`): a leader and the others,''')
patch(model,'''    Pack(u32),
}''','''    Pack(u32),
    /// A collection identity, separate from the pack ID namespace.
    Collection(u32),
}''')
patch(model,'''#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct GroupSpawn {''','''#[derive(Debug, Clone, PartialEq, Eq)]
pub struct GroupSpawn {
    pub collection: Option<PackCollection>,''')
patch(model,'''            Spawned::Pack(number) => self.pack(number).map_or(0, Pack::size),''','''            Spawned::Pack(number) => self.pack(number).map_or(0, Pack::size),
            // Upper bound: the largest selectable pack, not a simultaneous
            // sum of alternatives or an expected count.
            Spawned::Collection(_) => group.collection.as_ref().and_then(|c|
                c.choices.iter().filter_map(|choice| self.pack(choice.pack))
                    .map(Pack::size).max()).unwrap_or(0),''')
patch(model,'''    /// How many monsters the groups put in the world.''','''    /// Maximum monsters the groups can put in the world at once.''')
patch(model,'''    /// How many monsters `group` puts in the world.''','''    /// Maximum monsters `group` puts in the world.''')
patch("crates/m2-content/src/lib.rs","OnFail, Pack, PackMember, Parts,","OnFail, Pack, PackChoice, PackCollection, PackMember, Parts,")
valid="crates/m2-content/src/validate.rs"
patch(valid,'''    let spawned = match (g.monster, g.pack) {''','''    let spawned = if let Some(collection) = &g.collection {
        if g.monster.is_some() || g.pack.is_some() {
            ctx.error(loc, "a collection cannot also specify a monster or pack");
            None
        } else if collection.total_weight().is_none() {
            ctx.error(loc, "invalid collection policy, identities or weights");
            None
        } else if collection.choices.iter().any(|c| content.pack(c.pack).is_none()) {
            ctx.error(loc, "collection names an unknown pack");
            None
        } else {
            Some(Spawned::Collection(collection.number))
        }
    } else { match (g.monster, g.pack) {''')
patch(valid,'''            Some(_) => Some(Spawned::Pack(number)),
        },
    };
    let area''','''            Some(_) => Some(Spawned::Pack(number)),
        },
    }};
    let area''')
patch(valid,'''    Some(GroupSpawn {
        force_aggressive:''','''    Some(GroupSpawn {
        collection: g.collection.clone(),
        force_aggressive:''')
patch("crates/m2-content/src/write.rs",'''    if let Some(pack) = g.pack {
        let _ = writeln!(out, "pack = {pack}");
    }''','''    if let Some(pack) = g.pack {
        let _ = writeln!(out, "pack = {pack}");
    }
    if let Some(c) = &g.collection {
        let choices: Vec<_> = c.choices.iter().map(|p|
            format!("{{ pack = {}, weight = {} }}", p.pack, p.weight)).collect();
        let _ = writeln!(out, "collection = {{ number = {}, policy = {}, choices = [{}] }}",
            c.number, string(&c.policy), choices.join(", "));
    }''')
content="crates/m2-cli/src/content.rs"
# A collection import must never infer an ambiguous probability convention.
patch(content,'''    /// Write a complete local server-conversion report outside input/output.''','''    /// Local normalized group collection JSON with explicitly qualified policy.
    #[arg(long, value_name = "FILE")]
    group_collections: Option<PathBuf>,
    /// Write a complete local server-conversion report outside input/output.''')
p=root/content
s=p.read_text()
# Support both the client-only and server-map-source forms of the existing
# importer. The collection path is identical after source selection.
old="    let spawns = spawns(&vfs, &maps, &monsters, &packs, &mut spawn_tally);"
new="    let spawns = spawns(&vfs, &maps, &monsters, &packs, &server_spawns, &mut spawn_tally);"
assert (s.count(old),s.count(new)) in [(1,0),(0,1)]
line=new if new in s else old
s=s.replace(line,'''    let collections = read_collections(args.group_collections.as_deref(), &packs)?;
'''+line.replace("&server_spawns, ", "").replace("&mut spawn_tally", "&collections, " + ("&server_spawns, " if line == new else "") + "&mut spawn_tally"))
p.write_text(s)
patch(content,'''    packs: &[Pack],
''','''    packs: &[Pack],
    collections: &BTreeMap<u32, m2_content::PackCollection>,
''')
patch(content,'''            spawn(map, line, monsters, &packs, &mut file, tally);''','''            spawn(map, line, monsters, &packs, collections, &mut file, tally);''')
patch(content,'''    packs: &BTreeSet<u32>,
    file: &mut SpawnFile,''','''    packs: &BTreeSet<u32>,
    collections: &BTreeMap<u32, m2_content::PackCollection>,
    file: &mut SpawnFile,''')
patch(content,'''    let (monster, pack) = match line.kind {''','''    let mut collection = None;
    let (monster, pack) = match line.kind {''')
patch(content,'''        SpawnKind::GroupCollection => {
            tally.collections += 1;
            return;
        }''','''        SpawnKind::GroupCollection => {
            let Some(source) = collections.get(&line.vnum) else {
                tally.collections += 1;
                return;
            };
            collection = Some(source.clone());
            (None, None)
        }''')
patch(content,'''    file.groups.push(Group {
        force_aggressive:''','''    file.groups.push(Group {
        collection,
        force_aggressive:''')
patch(content,'''            "spawn_conversion": {''','''            "spawn_conversion": {
                "collection_definitions": collections.len(),
                "converted_collection_groups": content.groups().iter()
                    .filter(|g| g.collection.is_some()).count(),''')
patch(content,'''/// What the import of the spawn lists counted, for its summary.''','''fn read_collections(path: Option<&Path>, packs: &[Pack])
    -> Result<BTreeMap<u32, m2_content::PackCollection>>
{
    let mut result = BTreeMap::new();
    let Some(path) = path else { return Ok(result) };
    if std::fs::metadata(path)?.len() > 32 * 1024 * 1024 {
        bail!("collection source exceeds size limit");
    }
    let entries: Vec<m2_content::PackCollection> =
        serde_json::from_slice(&std::fs::read(path)?)?;
    if entries.is_empty() || entries.len() > 65_536 {
        bail!("invalid collection count");
    }
    let known: BTreeSet<_> = packs.iter().map(|p| p.number).collect();
    for entry in entries {
        if entry.total_weight().is_none() || entry.choices.iter().any(|c| !known.contains(&c.pack)) {
            bail!("invalid policy, weights or pack reference in collection {}", entry.number);
        }
        let number = entry.number;
        if result.insert(number, entry).is_some() {
            bail!("duplicate collection {number}");
        }
    }
    Ok(result)
}

/// What the import of the spawn lists counted, for its summary.''')
mobs="crates/m2-server-core/src/server/mobs.rs"
patch(mobs,'''pub(super) struct Group {
    /// Source ma/ga''','''pub(super) struct Group {
    collection: Option<m2_content::PackCollection>,
    /// Source ma/ga''')
patch(mobs,'''                        force_aggressive: spawn.force_aggressive,''','''                        collection: None,
                        force_aggressive: spawn.force_aggressive,''',2)
patch(mobs,'''                Spawned::Pack(number) => {''','''                Spawned::Pack(number) => {''') # assert old branch exists
patch(mobs,'''        for npc in content.npcs() {''','''        for npc in content.npcs() {''') # assert boundary exists
patch(mobs,'''                }
            }
        }
        for npc in content.npcs() {''','''                }
                Spawned::Collection(_) => {
                    let Some(collection) = &spawn.collection else { continue };
                    for _ in 0..spawn.count {
                        let Some(number) = self.choose_collection(collection) else { continue };
                        let id = GroupId(u32::try_from(self.groups.len()).unwrap_or(u32::MAX));
                        let centre = self.random_point(spawn.centre, spawn.area);
                        let members = self.place_pack(number, id, centre, spawn.rotation);
                        self.grid.insert_group(id, centre);
                        self.groups.push(Group {
                            collection: Some(collection.clone()),
                            force_aggressive: spawn.force_aggressive,
                            centre,
                            area: Area::Circle(PACK_RADIUS),
                            roams: Some((spawn.centre, spawn.area)),
                            members,
                            caller: None,
                            rotation: spawn.rotation,
                            respawn: spawn.respawn_ms,
                        });
                    }
                }
            }
        }
        for npc in content.npcs() {''')
patch(mobs,'''    /// Pack `number`'s monsters, for group `id`: its leader at `centre`,''','''    fn choose_collection(&mut self, collection: &m2_content::PackCollection) -> Option<u32> {
        let ticket = below(&mut self.world_rng, collection.total_weight()?);
        collection.choose(ticket)
    }

    /// Pack `number`'s monsters, for group `id`: its leader at `centre`,''')
patch(mobs,'''            force_aggressive: false,
        });''','''            force_aggressive: false,
            collection: None,
        });''')
patch(mobs,'''        let (mut centre, area, roams, rotation, members) = (''','''        let collection = group.collection.clone();
        let (mut centre, area, roams, rotation, members) = (''')
patch(mobs,'''        for (index, vid) in members.iter().enumerate() {''','''        if let Some(collection) = collection {
            // The previous pack is wholly gone when its respawn timer fires.
            // Retire its identities before selecting and creating the next
            // pack, whose size and monster types may differ.
            if members.iter().any(|vid| self.mobs.get(vid).is_some_and(|m| m.doing != Doing::Gone)) {
                return;
            }
            let Some(number) = self.choose_collection(&collection) else { return };
            for vid in members {
                self.clear_timer(vid);
                self.mobs.remove(&vid);
                self.warps.remove(&vid);
                self.vids.remove(&vid);
            }
            let members = self.place_pack(number, id, centre, rotation);
            if let Some(group) = self.groups.get_mut(id.0 as usize) {
                group.members.clone_from(&members);
            }
            for vid in &members {
                self.show_mob(*vid, now);
            }
            if self.awake.contains(&id) { self.wake(id, now); }
            for vid in members { self.look_around(vid, now); }
            return;
        }
        for (index, vid) in members.iter().enumerate() {''')
patch("crates/m2-content/tests/parse.rs","            GroupSpawn {\n                force_aggressive:","            GroupSpawn {\n                collection: None,\n                force_aggressive:",3)
patch("crates/m2-cli/tests/content.rs","        m2_content::GroupSpawn {\n            force_aggressive:","        m2_content::GroupSpawn {\n            collection: None,\n            force_aggressive:")
patch("crates/m2-content/tests/random.rs",'''|(x, y, radius, count, respawn, rotation, size, packed)| Group {
                                force_aggressive:''','''|(x, y, radius, count, respawn, rotation, size, packed)| Group {
                                collection: None,
                                force_aggressive:''')

# Retain the old default fixture's skipped-row assertion, but describe the
# actual reason now that explicit definitions can be supplied.
patch(content,"spawn lines with a collection of groups (r) left out: openm2 has none yet",
      "spawn lines with a collection of groups (r) left out: definition not supplied")
patch("crates/m2-cli/tests/content.rs",
      "spawn lines with a collection of groups (r) left out: openm2 has none yet",
      "spawn lines with a collection of groups (r) left out: definition not supplied")

# Test exact source choice boundaries and actual server group lifecycle,
# not a separate simulation of the selection algorithm.
patch(mobs,'''    #[test]
    fn draws_stay_below_their_bound()''','''    #[test]
    fn kos_collection_respawn_reselects_and_retires_old_entities() {
        let mut sources = m2_content::Sources::new();
        sources.insert("content.toml", "format = 1\\nname = \\"test collection\\"\\n").unwrap();
        sources.insert("maps.toml", "format = 1\\n[[map]]\\nname = \\"test_map\\"\\nbase = [4600,9600]\\nsize = [256,256]\\n").unwrap();
        sources.insert("monsters.toml", r#"format = 1
[[monster]]
vnum = 1001
name = "First fixture"
kind = "monster"
hp = 50
[[monster]]
vnum = 1002
name = "Second fixture"
kind = "monster"
hp = 60
"#).unwrap();
        sources.insert("packs.toml", r#"format = 1
[[pack]]
number = 7
leader = 1001
[[pack]]
number = 8
leader = 1002
members = [{monster = 1002, count = 2}]
"#).unwrap();
        let spawns = r#"format = 1
[[group]]
map = "test_map"
at = [150, 100]
collection = {number = 7, policy = "relative_weight_v1", choices = [{pack = 7, weight = 1}, {pack = 8, weight = 3}]}
respawn = 1
force_aggressive = true
"#;
        sources.insert("spawns/field.toml", spawns).unwrap();
        let content = m2_content::parse(&sources).unwrap();
        assert_eq!(content.spawned(), 3); // safe maximum, not simultaneous alternatives
        let definition = content.groups()[0].collection.as_ref().unwrap();
        assert_eq!(definition.total_weight(), Some(4));
        assert_eq!((0..4).map(|ticket| definition.choose(ticket).unwrap()).collect::<Vec<_>>(), [7,8,8,8]);
        assert_eq!(definition.choose(4), None);
        let mut server = Server::with_content(crate::Config::default(), Arc::new(content), [1;32]);
        let mut seen = BTreeSet::new();
        let mut now = Millis(0);
        for _ in 0..64 {
            let old = server.groups[0].members.clone();
            assert!(server.groups[0].force_aggressive);
            let kinds: BTreeSet<_> = old.iter().map(|v| server.mobs[v].vnum).collect();
            assert_eq!(kinds.len(), 1);
            let kind = *kinds.first().unwrap();
            assert_eq!(old.len(), if kind == 1001 { 1 } else { assert_eq!(kind,1002); 3 });
            seen.insert(kind);
            assert_eq!(server.entities(), old.len());
            // Use the actual corpse removal and scheduled world respawn path.
            for vid in &old {
                server.mobs.get_mut(vid).unwrap().doing = Doing::Dead;
                server.remove_corpse(*vid, now);
            }
            assert_eq!(server.group_timers.len(), 1);
            now = now.plus(1000);
            server.world_tick(now);
            assert!(old.iter().all(|v| !server.mobs.contains_key(v) && !server.vids.contains_key(v)));
            assert_eq!(server.group_timers.len(), 0);
        }
        assert_eq!(seen, BTreeSet::from([1001,1002]));
        println!("KOS_COLLECTION_NATIVE_RESPAWN_PASS");
    }

    #[test]
    fn draws_stay_below_their_bound()''')
patch("crates/m2-content/tests/parse.rs",'''#[test]
fn teachers_are_npcs_of_a_job_without_a_shop()''','''#[test]
fn kos_collection_schema_and_limits() {
    let mut sources = folder();
    let valid = r#"format = 1
[[group]]
map = "test_map"
at = [100, 50]
collection = {number = 7, policy = "relative_weight_v1", choices = [{pack = 7, weight = 2}, {pack = 7, weight = 3}]}
"#;
    sources.insert("spawns/field.toml", valid).unwrap();
    let content = parse(&sources).unwrap();
    assert_eq!(content.groups()[0].spawned, Spawned::Collection(7));
    assert_eq!(content.spawned(), 3);
    assert_eq!(parse(&sources_of(content.to_files(Header::Imported))).unwrap(),content);
    for bad in [
        valid.replace("relative_weight_v1","unknown"),
        valid.replace("weight = 2","weight = 0"),
        valid.replace("weight = 2","weight = 4294967295"),
        valid.replace("pack = 7","pack = 999"),
        valid.replace("number = 7","number = 0"),
        valid.replace("collection =","pack = 7\\ncollection ="),
    ] {
        sources.insert("spawns/field.toml",bad).unwrap();
        assert!(parse(&sources).is_err());
    }
    println!("KOS_COLLECTION_SCHEMA_READBACK_PASS");
}

#[test]
fn teachers_are_npcs_of_a_job_without_a_shop()''')
patch("crates/m2-cli/tests/content.rs",'''#[test]
fn warps_go_onto_the_portal_their_map_draws_beside_them()''','''#[test]
fn kos_collection_source_import() {
    let folder = Folder::new();
    client(&folder);
    assert!(import(&folder, &[]).status.success());
    std::fs::write(folder.0.join("content/packs.toml"), r#"format = 1
[[pack]]
number = 7
leader = 1001
[[pack]]
number = 8
leader = 1004
members = [{monster=1004,count=1}]
"#).unwrap();
    let raw = folder.0.join("group_group.txt");
    std::fs::write(&raw,b"Group fixture\\n{\\nVnum 2052\\n1 7 2\\n2 8 3\\n}\\n").unwrap();
    let groups = folder.0.join("group.txt");
    std::fs::write(&groups,b"Group a\\n{\\nVnum 7\\nLeader a 1001\\n}\\nGroup b\\n{\\nVnum 8\\nLeader b 1004\\n1 b 1004\\n}\\n").unwrap();
    let out = folder.0.join("collections");
    let conversion = Command::new("python3")
        .arg(std::env::var("KOS_COLLECTION_TOOL").unwrap())
        .arg("--group-txt").arg(&groups)
        .arg("--group-group-txt").arg(&raw)
        .arg("--policy").arg("relative_weight_v1")
        .arg("--out").arg(&out).output().unwrap();
    assert!(conversion.status.success(),"{}",text(&conversion.stderr));
    let json = out.join("collections.json");
    let output = import(&folder,&["--force","--group-collections",json.to_str().unwrap()]);
    assert!(output.status.success(),"{}",text(&output.stderr));
    let content = parse(&read_content(&folder.0.join("content"))).unwrap();
    let group = content.groups().iter().find(|g|g.spawned==Spawned::Collection(2052)).unwrap();
    let choices = &group.collection.as_ref().unwrap().choices;
    assert_eq!(choices.iter().map(|c|(c.pack,c.weight)).collect::<Vec<_>>(),[(7,2),(8,3)]);
    assert_eq!(group.count,1);
    assert_eq!(group.centre,(461000,961000));
    std::fs::write(&json,b"[{\\"number\\":2052,\\"policy\\":\\"unknown\\",\\"choices\\":[{\\"pack\\":7,\\"weight\\":2}]}]").unwrap();
    assert!(!import(&folder,&["--force","--group-collections",json.to_str().unwrap()]).status.success());
    println!("KOS_COLLECTION_SOURCE_NATIVE_IMPORT_PASS");
}

#[test]
fn warps_go_onto_the_portal_their_map_draws_beside_them()''')

patch(content,'''                "spawned_monsters": content.spawned()''','''                "spawned_monsters_semantics": if content.groups().iter().any(|g| g.source_period.is_some() && !matches!(g.spawned, m2_content::Spawned::Monster(_))) {
                    "initial_capacity_excludes_released_pack_survivors"
                } else { "maximum_concurrent_count" },
                "spawned_monsters": content.spawned()''')

# Preserve the original test assertions; borrow now that GroupSpawn owns a vector.
patch("crates/m2-cli/tests/content.rs","    let whole = groups[0];","    let whole = &groups[0];")


# Opt-in source-specific periodic single-monster interval, based on the
# recovered MT2009 regen_event/GetSpawnDelay. Keep legacy behavior for
# all existing fixed timers. Other schedules are not silently normalized.
fmt="crates/m2-formats/src/script/spawn_list.rs"
patch(fmt,'''    pub respawn: u32,
    /// A chance''','''    pub respawn: u32,
    /// Inclusive upper bound for a qualified periodic single spawn.
    pub source_period_upper: Option<u32>,
    /// Qualified source flag: 1 = high traffic, 2 = delayed initial spawn.
    pub source_schedule: Option<u8>,
    /// A chance''')
patch(fmt,'''pub fn parse(bytes: &[u8]) -> Result<Vec<SpawnLine>, FormatError> {
    if bytes.len()''','''pub fn parse(bytes: &[u8]) -> Result<Vec<SpawnLine>, FormatError> {
    parse_impl(bytes, false, false)
}

/// Explicit opt-in for the recovered source's ordinary single-monster intervals.
pub fn parse_source_single_intervals(bytes: &[u8]) -> Result<Vec<SpawnLine>, FormatError> {
    parse_impl(bytes, true, false)
}

/// Opt-in ordinary world rows, including packs and collections.
pub fn parse_source_world_intervals(bytes: &[u8]) -> Result<Vec<SpawnLine>, FormatError> {
    parse_impl(bytes, true, true)
}

fn parse_impl(bytes: &[u8], allow_intervals: bool, allow_world: bool) -> Result<Vec<SpawnLine>, FormatError> {
    if bytes.len()''')
patch(fmt,"lines.push(parse_line(index + 1, text)?);","lines.push(parse_line(index + 1, text, allow_intervals, allow_world)?);")
patch(fmt,"fn parse_line(line: usize, text: &[u8])","fn parse_line(line: usize, text: &[u8], allow_intervals: bool, allow_world: bool)")
patch(fmt,'''    let (kind, aggressive) = match kind {''','''    let source_schedule = if allow_world {
        match kind { b"mh" => Some(1), b"gd" => Some(2), _ => None }
    } else { None };
    let (kind, aggressive) = match kind {
        [letter, b'h' | b'd'] if source_schedule.is_some() => (SpawnKind::from_letter(*letter), false),''')
patch(fmt,'''    let respawn = parse_time(respawn).ok_or_else(|| {''','''    let (lower, source_period_upper) = if allow_intervals && respawn.contains(&b'-') {
        let parts: Vec<_> = respawn.split(|b| *b == b'-').collect();
        let supported = if allow_world {
            let n = natural("the count", count)?;
            (1..=1000).contains(&n) && match kind {
                SpawnKind::Monster => true,
                SpawnKind::Group | SpawnKind::GroupCollection =>
                    number("the range",range_x)? > 0 || number("the range",range_y)? > 0,
                _ => false,
            }
        } else { kind == SpawnKind::Monster && !aggressive && count == b"1" };
        if parts.len() != 2 || !supported || (source_schedule.is_some() && count != b"1") {
            return Err(damaged("unsupported source interval spawn kind or count".into()));
        }
        let timer = if source_schedule.is_some() { parse_source_schedule_time } else { parse_time };
        let lo = timer(parts[0]).ok_or_else(|| damaged("invalid source lower timer".into()))?;
        let hi = timer(parts[1]).ok_or_else(|| damaged("invalid source upper timer".into()))?;
        if lo == 0 || hi < lo || hi > 86_400 {
            return Err(damaged("source timer bounds outside supported range".into()));
        }
        (parts[0], Some(hi))
    } else { (respawn, None) };
    if source_schedule.is_some() && source_period_upper.is_none() {
        return Err(damaged("source special schedule requires an interval".into()));
    }
    let timer = if source_schedule.is_some() { parse_source_schedule_time } else { parse_time };
    let respawn = timer(lower).ok_or_else(|| {''')
patch(fmt,'''        respawn,
        chance: natural''','''        respawn,
        source_period_upper,
        source_schedule,
        chance: natural''')
patch(fmt,'''            format!("{}s", line.respawn),''','''            match line.source_period_upper {
                Some(upper) => format!("{}s-{}s", line.respawn, upper),
                None => format!("{}s", line.respawn),
            },''')
for path in ("crates/m2-formats/tests/script.rs","crates/m2-cli/tests/content.rs","crates/m2-assets/tests/map.rs"):
    f=root/path
    import re
    txt=f.read_text()
    # Restrict the insertion to SpawnLine struct literals. Closure parameter
    # lists have similar field names, but no struct literal opening.
    def adapt_literal(match):
        body=match.group(0)
        # Struct-update literals inherit the new field from their base.
        if re.search(r"\.\.[A-Za-z_]",body):
            return body
        updated,n=re.subn(r"(?m)^([ \t]*)(respawn(?:\s*:\s*[^,\n]+)?,)\n([ \t]*)chance(?=:|,)",r"\1\2\n\1source_period_upper: None,\n\1source_schedule: None,\n\3chance",body)
        assert n==1,(path,body)
        return updated
    txt,n=re.subn(r"\bSpawnLine\s*\{[^{}]*\}",adapt_literal,txt)
    assert n>=1,(path,n)
    f.write_text(txt)

patch(model,'''    pub respawn: f64,
    /// The direction they face''','''    pub respawn: f64,
    /// Explicit source periodic upper bound, in whole seconds.
    #[serde(default)]
    pub source_period_upper: Option<u32>,
    /// Source-specific flag (1 high traffic, 2 delayed initial spawn).
    #[serde(default)]
    pub source_schedule: Option<u8>,
    /// The direction they face''')
patch(model,'''    pub respawn_ms: u64,
    /// The direction they face''','''    pub respawn_ms: u64,
    /// Inclusive source periodic interval, in whole seconds.
    pub source_period: Option<(u32,u32)>,
    pub source_schedule: Option<u8>,
    /// The direction they face''')
patch(valid,'''    let (spawned, (_, area, _), centre) = (spawned?, area?, centre?);
    if !respawn''','''    let (spawned, (_, area, _), centre) = (spawned?, area?, centre?);
    let source_period = if let Some(upper) = g.source_period_upper {
        if g.count == 0 || (!matches!(spawned, Spawned::Monster(_)) && area.extent() == 0)
            || g.respawn < 1.0 || g.respawn.fract() != 0.0
            || f64::from(upper) < g.respawn || f64::from(upper) > MAX_RESPAWN {
            ctx.error(loc, "invalid source periodic world interval");
            return None;
        }
        Some((g.respawn as u32,upper))
    } else { None };
    if let Some(flag) = g.source_schedule {
        if source_period.is_none() || g.count != 1 || g.force_aggressive
            || !match (flag,spawned) {
                (1,Spawned::Monster(_)) | (2,Spawned::Pack(_)) => true,
                _ => false,
            } {
            ctx.error(loc, "invalid qualified source special schedule");
            return None;
        }
    }
    if !respawn''')
patch(valid,'''        respawn_ms: (g.respawn * 1_000.0).round() as u64,
        rotation,''','''        respawn_ms: (g.respawn * 1_000.0).round() as u64,
        source_period,
        source_schedule: g.source_schedule,
        rotation,''')
patch("crates/m2-content/src/write.rs",'''    let _ = writeln!(out, "respawn = {}", float(g.respawn));''','''    let _ = writeln!(out, "respawn = {}", float(g.respawn));
    if let Some(upper) = g.source_period_upper {
        let _ = writeln!(out, "source_period_upper = {upper}");
    }
    if let Some(flag) = g.source_schedule {
        let _ = writeln!(out, "source_schedule = {flag}");
    }''')
patch("crates/m2-content/tests/random.rs",'''                                collection: None,
                                force_aggressive:''','''                                source_period_upper: None,
                                source_schedule: None,
                                collection: None,
                                force_aggressive:''')
patch("crates/m2-content/tests/parse.rs","            GroupSpawn {\n                collection: None,","            GroupSpawn {\n                source_period: None,\n                source_schedule: None,\n                collection: None,",3)
patch("crates/m2-cli/tests/content.rs","        m2_content::GroupSpawn {\n            collection: None,","        m2_content::GroupSpawn {\n            source_period: None,\n            source_schedule: None,\n            collection: None,")

patch(content,'''    server_spawn_manifest: Option<PathBuf>,''','''    server_spawn_manifest: Option<PathBuf>,
    /// Enable only the recovered source's single-monster periodic intervals.
    #[arg(long, requires = "server_spawn_manifest")]
    source_single_intervals: bool,
    /// Enable ordinary source world intervals, including packs and collections.
    #[arg(long, requires = "server_spawn_manifest", conflicts_with = "source_single_intervals")]
    source_world_intervals: bool,''')
patch(content,'''read_server_spawns(args.server_spawn_manifest.as_deref(), &maps)?''','''read_server_spawns(args.server_spawn_manifest.as_deref(), &maps, args.source_single_intervals, args.source_world_intervals)?''')
patch(content,'''fn read_server_spawns(path: Option<&Path>, maps: &[Map])''','''fn read_server_spawns(path: Option<&Path>, maps: &[Map], source_single_intervals: bool, source_world_intervals: bool)''')
patch(content,'''            let lines = m2_formats::script::spawn_list::parse(&bytes)
                .with_context''','''            let lines = if source_world_intervals {
                m2_formats::script::spawn_list::parse_source_world_intervals(&bytes)
            } else if source_single_intervals {
                m2_formats::script::spawn_list::parse_source_single_intervals(&bytes)
            } else {
                m2_formats::script::spawn_list::parse(&bytes)
            }
                .with_context''')
patch(content,'''            if monster.kind == MonsterKind::Npc {
                file.npcs.push(Npc {''','''            if monster.kind == MonsterKind::Npc {
                if line.source_period_upper.is_some() {
                    tally.unread.push("source interval on NPC not supported".into());
                    return;
                }
                file.npcs.push(Npc {''')
patch(content,'''    file.groups.push(Group {
        collection,''','''    file.groups.push(Group {
        source_period_upper: line.source_period_upper,
        source_schedule: line.source_schedule,
        collection,''')
patch(content,'''                "converted_collection_groups": content.groups().iter()''','''                "source_periodic_single_groups": content.groups().iter()
                    .filter(|g| g.source_period.is_some() && g.source_schedule.is_none() && g.count == 1 && matches!(g.spawned, m2_content::Spawned::Monster(_))).count(),
                "source_periodic_shared_rows": content.groups().iter()
                    .filter(|g| g.source_period.is_some() && (g.source_schedule.is_some() || g.count != 1 || !matches!(g.spawned, m2_content::Spawned::Monster(_)))).count(),
                "source_high_traffic_rows": content.groups().iter().filter(|g| g.source_schedule==Some(1)).count(),
                "source_delayed_first_rows": content.groups().iter().filter(|g| g.source_schedule==Some(2)).count(),
                "converted_collection_groups": content.groups().iter()''')

# Use the actual server's clock and timer queue, not a second simulation.
# Periodic events remain armed when the monster is alive; a removal
# never starts a fresh death-relative timer for this explicit profile.
patch(mobs,'''    collection: Option<m2_content::PackCollection>,
    /// Source ma/ga''','''    collection: Option<m2_content::PackCollection>,
    source_period: Option<(u32,u32)>,
    /// Source ma/ga''')
patch(mobs,'''                        collection: None,
                        force_aggressive: spawn.force_aggressive,''','''                        collection: None,
                        source_period: spawn.source_period,
                        force_aggressive: spawn.force_aggressive,''',2)
patch(mobs,'''                            collection: Some(collection.clone()),
                            force_aggressive:''','''                            collection: Some(collection.clone()),
                            source_period: None,
                            force_aggressive:''')
patch(mobs,'''            force_aggressive: false,
            collection: None,''','''            force_aggressive: false,
            collection: None,
            source_period: None,''')
patch(mobs,'''                        force_aggressive: spawn.force_aggressive,
                    });
                }
                Spawned::Pack''','''                        force_aggressive: spawn.force_aggressive,
                    });
                    if let Some(bounds) = spawn.source_period {
                        self.arm_source_period(id, Millis(0), bounds);
                    }
                }
                Spawned::Pack''')
patch(mobs,'''    /// The world's part of a tick: groups wake, sleep and come back,''','''    fn arm_source_period(&mut self, id: GroupId, now: Millis, (lower,upper): (u32,u32)) {
        let seconds = lower + below(&mut self.world_rng, upper-lower+1);
        let at = now.plus(u64::from(seconds)*1000);
        // No timer can advance beyond u64::MAX.
        if at > now { self.group_timers.insert((at,id)); }
    }

    /// The world's part of a tick: groups wake, sleep and come back,''')
patch(mobs,'''            self.group_timers.pop_first();
            self.respawn(id, now);''','''            self.group_timers.pop_first();
            if let Some(bounds) = self.groups.get(id.0 as usize).and_then(|g| g.source_period) {
                let vacant = self.groups[id.0 as usize].members.iter()
                    .all(|v| self.mobs.get(v).is_some_and(|m| m.doing == Doing::Gone));
                if vacant { self.respawn(id, now); }
                self.arm_source_period(id, now, bounds);
            } else {
                self.respawn(id, now);
            }''')
patch(mobs,'''            None => {
                let at = now.plus(group.respawn.max(1));''','''            None => {
                if group.source_period.is_some() { return; }
                let at = now.plus(group.respawn.max(1));''')
patch(mobs,'''    #[test]
    fn draws_stay_below_their_bound()''','''    #[test]
    fn kos_source_interval_uses_world_timer_not_death_relative_delay() {
        let mut sources=m2_content::Sources::new();
        sources.insert("content.toml","format = 1\\nname = \\"periodic test\\"\\n").unwrap();
        sources.insert("maps.toml","format = 1\\n[[map]]\\nname = \\"test_map\\"\\nbase = [4600,9600]\\nsize = [256,256]\\n").unwrap();
        sources.insert("monsters.toml","format = 1\\n[[monster]]\\nvnum = 1001\\nname = \\"fixture\\"\\nkind = \\"monster\\"\\nhp = 50\\n").unwrap();
        sources.insert("spawns/field.toml","format = 1\\n[[group]]\\nmap = \\"test_map\\"\\nat = [150,100]\\nmonster = 1001\\nrespawn = 2\\nsource_period_upper = 4\\n").unwrap();
        let content=m2_content::parse(&sources).unwrap();
        assert_eq!(content.groups()[0].source_period,Some((2,4)));
        let mut server=Server::with_content(crate::Config::default(),Arc::new(content),[7;32]);
        let vid=server.groups[0].members[0];
        let first=server.group_timers.first().unwrap().0;
        assert!((2000..=4000).contains(&first.0));
        server.world_tick(first);
        assert!(server.mobs[&vid].doing != Doing::Gone);
        let second=server.group_timers.first().unwrap().0;
        assert!((2000..=4000).contains(&second.since(first)));
        let death=second.0-1;
        server.mobs.get_mut(&vid).unwrap().doing=Doing::Dead;
        server.remove_corpse(vid,Millis(death));
        assert_eq!(server.group_timers.len(),1);
        assert_eq!(server.group_timers.first().unwrap().0,second);
        server.world_tick(second);
        assert!(server.mobs[&vid].doing != Doing::Gone);
        assert!((2000..=4000).contains(&server.group_timers.first().unwrap().0.since(second)));
        println!("KOS_SOURCE_SINGLE_INTERVAL_RUNTIME_PASS");
    }

    #[test]
    fn draws_stay_below_their_bound()''')
patch("crates/m2-cli/tests/content.rs",'''#[test]
fn warps_go_onto_the_portal_their_map_draws_beside_them()''','''#[test]
fn kos_source_single_interval_native_import() {
    let folder=Folder::new();
    client(&folder);
    let path=folder.0.join("regen.txt");
    std::fs::write(&path,b"m 20 30 0 0 0 1 2m-4m 100 1 1001\\n").unwrap();
    let manifest=folder.0.join("server-spawns.json");
    std::fs::write(&manifest,serde_json::to_vec(&serde_json::json!([
        {"map":"test_map","files":[path]}
    ])).unwrap()).unwrap();
    let args=["--server-spawn-manifest",manifest.to_str().unwrap()];
    assert!(!import(&folder,&args).status.success());
    let output=import(&folder,&[args[0],args[1],"--source-single-intervals"]);
    assert!(output.status.success(),"{}",text(&output.stderr));
    let content=parse(&read_content(&folder.0.join("content"))).unwrap();
    let source=content.groups().iter().find(|g|g.source_period.is_some()).unwrap();
    assert_eq!(source.source_period,Some((120,240)));
    assert_eq!(source.count,1);
    let written=std::fs::read_to_string(folder.0.join("content/spawns/imported.toml")).unwrap();
    assert!(written.contains("source_period_upper = 240"));
    println!("KOS_SOURCE_SINGLE_INTERVAL_IMPORT_PASS");
}

#[test]
fn warps_go_onto_the_portal_their_map_draws_beside_them()''')


# The recovered world regen counts occupied slots by the character owning
# the regen pointer: the leader for a pack, each individual for m. The
# destruction of that owner releases a slot even if pack followers remain.
# Keep one periodic timer per original row, not a timer per death or pack.
server_mod="crates/m2-server-core/src/server/mod.rs"
patch(server_mod,'''    group_timers: BTreeSet<(Millis, GroupId)>,''','''    group_timers: BTreeSet<(Millis, GroupId)>,
    source_world_rows: Vec<mobs::SourceWorldRow>,
    source_world_timers: BTreeSet<(Millis, usize)>,
    source_world_owners: BTreeMap<GroupId, usize>,
    source_clock_initialized: bool,''')
patch(server_mod,'''            group_timers: BTreeSet::new(),''','''            group_timers: BTreeSet::new(),
            source_world_rows: Vec::new(),
            source_world_timers: BTreeSet::new(),
            source_world_owners: BTreeMap::new(),
            source_clock_initialized: false,''')
patch(mobs,'''pub(super) fn below(rng: &mut ChaCha20Rng, n: u32) -> u32 {''','''pub(super) fn below(rng: &mut ChaCha20Rng, n: u32) -> u32 {''')
# Insert before the Group declaration's derive, not between a doc and its function.
patch(mobs,'''/// Monsters that live in one area: those of a group of one monster, or one''','''/// One original row and its occupied owner slots.
#[derive(Debug)]
pub(super) struct SourceWorldRow {
    spawn: m2_content::GroupSpawn,
    active: BTreeSet<GroupId>,
}

/// Monsters that live in one area: those of a group of one monster, or one''')
patch(mobs,'''        for spawn in content.groups() {
            match spawn.spawned {''','''        for spawn in content.groups() {
            if spawn.source_period.is_some() &&
                (spawn.source_schedule.is_some() || spawn.count != 1 || !matches!(spawn.spawned, Spawned::Monster(_))) {
                let row = self.source_world_rows.len();
                self.source_world_rows.push(SourceWorldRow {
                    spawn: spawn.clone(), active: BTreeSet::new()
                });
                match spawn.source_schedule {
                    Some(1) => {}, // The real server clock arrives via started_at.
                    Some(2) => {
                        let delay = 300 + below(&mut self.world_rng, 901);
                        self.source_world_timers.insert((Millis(u64::from(delay)*1000),row));
                    }
                    _ => {
                        self.fill_source_world_row(row, Millis(0));
                        self.arm_source_world_row(row, Millis(0));
                    }
                }
                continue;
            }
            match spawn.spawned {''')
patch(mobs,'''    fn arm_source_period(&mut self, id: GroupId, now: Millis, (lower,upper): (u32,u32)) {''','''    fn arm_source_world_row(&mut self, row: usize, now: Millis) {
        let Some((lower,upper)) = self.source_world_rows.get(row).and_then(|r| r.spawn.source_period)
            else { return };
        let seconds = lower + below(&mut self.world_rng, upper-lower+1);
        let at = now.plus(u64::from(seconds)*1000);
        if at > now { self.source_world_timers.insert((at,row)); }
    }

    fn fill_source_world_row(&mut self, row: usize, now: Millis) {
        let Some(source) = self.source_world_rows.get(row) else { return };
        let spawn = source.spawn.clone();
        if spawn.source_schedule==Some(1) && !self.source_high_traffic(now) { return; }
        let vacancies = usize::from(spawn.count).saturating_sub(source.active.len());
        let content = Arc::clone(&self.content);
        let mut added = Vec::new();
        for _ in 0..vacancies {
            let (number, packed) = match spawn.spawned {
                Spawned::Monster(vnum) => (vnum,false),
                Spawned::Pack(number) => (number,true),
                Spawned::Collection(_) => {
                    let Some(collection) = &spawn.collection else { continue };
                    let Some(number) = self.choose_collection(collection) else { continue };
                    (number,true)
                }
            };
            let size = if packed { content.pack(number).map_or(0, |p| p.size()) } else { 1 };
            // Followers can outlive their leader. Use the existing native
            // population budget, including stored entities, rather than
            // silently deleting surviving monsters. Retry on the next event.
            if size == 0 || (self.mobs.len() as u64).saturating_add(size) > m2_content::MAX_SPAWNED {
                break;
            }
            let centre = if packed { self.random_point(spawn.centre,spawn.area) } else { spawn.centre };
            let id = self.new_group(Group {
                collection: None, source_period: None,
                force_aggressive: spawn.force_aggressive,
                centre, area: if packed { Area::Circle(PACK_RADIUS) } else { spawn.area },
                roams: packed.then_some((spawn.centre,spawn.area)),
                members: Vec::new(), caller: None, rotation: spawn.rotation,
                respawn: spawn.respawn_ms,
            });
            let members = if packed {
                self.place_pack(number,id,centre,spawn.rotation)
            } else if let Some(monster) = content.monster(number) {
                let at = self.random_point(centre,spawn.area);
                let rotation = self.facing(spawn.rotation);
                vec![self.add_mob(monster,Some(id),at,rotation,spawn.area.narrowest() >= MIN_STROLL_RADIUS)]
            } else { Vec::new() };
            if members.is_empty() {
                self.spare_groups.push(id);
                continue;
            }
            if let Some(group) = self.groups.get_mut(id.0 as usize) {
                group.members.clone_from(&members);
            }
            self.grid.insert_group(id,centre);
            self.source_world_owners.insert(id,row);
            self.source_world_rows[row].active.insert(id);
            added.extend(members);
        }
        if !added.is_empty() {
            self.refresh_activity(now);
            for vid in added {
                self.show_mob(vid,now);
                self.look_around(vid,now);
            }
        }
    }

    fn arm_source_period(&mut self, id: GroupId, now: Millis, (lower,upper): (u32,u32)) {''')
patch(mobs,'''        while let Some(&(at, vid)) = self.timers.first() {''','''        while let Some(&(at, row)) = self.source_world_timers.first() {
            if at > now { break; }
            self.source_world_timers.pop_first();
            self.fill_source_world_row(row, now);
            self.arm_source_world_row(row, now);
        }
        while let Some(&(at, vid)) = self.timers.first() {''')
patch(mobs,'''        if !all_gone {
            return;
        }
        let Some(group) = self.groups.get(id.0 as usize) else {''','''        if let Some(row) = self.source_world_owners.get(&id).copied() {
            if members.first() == Some(&vid) || all_gone {
                if let Some(source) = self.source_world_rows.get_mut(row) {
                    source.active.remove(&id);
                }
            }
            if all_gone {
                self.source_world_owners.remove(&id);
                self.retire_group(id);
            }
            return;
        }
        if !all_gone {
            return;
        }
        let Some(group) = self.groups.get(id.0 as usize) else {''')
patch(mobs,'''    fn dismiss(&mut self, id: GroupId, stone: u32) {
        let Some(group) = self.groups.get_mut(id.0 as usize) else {''','''    fn dismiss(&mut self, id: GroupId, stone: u32) {
        if self.groups.get(id.0 as usize).is_none() { return; }
        self.retire_group(id);
        if let Some(stone) = self.mobs.get_mut(&stone) {
            stone.called.retain(|called| *called != id);
        }
    }

    fn retire_group(&mut self, id: GroupId) {
        let Some(group) = self.groups.get_mut(id.0 as usize) else {''')
patch(mobs,'''        self.awake.remove(&id);
        if let Some(stone) = self.mobs.get_mut(&stone) {
            stone.called.retain(|called| *called != id);
        }
        self.spare_groups.push(id);''','''        self.awake.remove(&id);
        self.spare_groups.push(id);''')

patch(mobs,'''    #[test]
    fn draws_stay_below_their_bound()''','''    #[test]
    fn kos_source_world_row_refills_on_leader_removal_and_keeps_followers() {
        for selection in ["pack = 7",
            "collection = {number = 9, policy = \\"relative_weight_v1\\", choices = [{pack = 7, weight = 1}]}"] {
            let mut sources=m2_content::Sources::new();
            sources.insert("content.toml","format = 1\\nname = \\"shared row test\\"\\n").unwrap();
            sources.insert("maps.toml","format = 1\\n[[map]]\\nname = \\"test_map\\"\\nbase = [4600,9600]\\nsize = [256,256]\\n").unwrap();
            sources.insert("monsters.toml","format = 1\\n[[monster]]\\nvnum = 1001\\nname = \\"leader\\"\\nkind = \\"monster\\"\\nhp = 50\\n[[monster]]\\nvnum = 1002\\nname = \\"follower\\"\\nkind = \\"monster\\"\\nhp = 60\\n").unwrap();
            sources.insert("packs.toml","format = 1\\n[[pack]]\\nnumber = 7\\nleader = 1001\\nmembers = [{monster = 1002, count = 1}]\\n").unwrap();
            let spawns=format!("format = 1\\n[[group]]\\nmap = \\"test_map\\"\\nat = [150,100]\\nradius = 10\\n{selection}\\ncount = 2\\nrespawn = 2\\nsource_period_upper = 4\\nforce_aggressive = true\\n");
            sources.insert("spawns/field.toml",&spawns).unwrap();
            let content=m2_content::parse(&sources).unwrap();
            let mut server=Server::with_content(crate::Config::default(),Arc::new(content),[7;32]);
            assert_eq!(server.source_world_rows.len(),1);
            assert_eq!(server.source_world_rows[0].active.len(),2);
            assert_eq!(server.entities(),4);
            let first=server.source_world_timers.first().unwrap().0;
            assert!((2000..=4000).contains(&first.0));
            server.world_tick(first);
            assert_eq!(server.entities(),4);
            let id=*server.source_world_rows[0].active.first().unwrap();
            let old=server.groups[id.0 as usize].members.clone();
            let follower_at=server.mobs[&old[1]].at;
            let follower_hp=server.mobs[&old[1]].hp;
            let second=server.source_world_timers.first().unwrap().0;
            server.mobs.get_mut(&old[0]).unwrap().doing=Doing::Dead;
            server.remove_corpse(old[0],Millis(second.0-1));
            assert_eq!(server.source_world_rows[0].active.len(),1);
            assert!(server.source_world_owners.contains_key(&id));
            assert_eq!(server.source_world_timers.first().unwrap().0,second);
            assert!(server.group_timers.is_empty());
            server.world_tick(second);
            assert_eq!(server.source_world_rows[0].active.len(),2);
            assert!(!server.source_world_rows[0].active.contains(&id));
            assert_eq!(server.mobs[&old[1]].at,follower_at);
            assert_eq!(server.mobs[&old[1]].hp,follower_hp);
            assert_eq!(server.mobs[&old[1]].group,Some(id));
            assert_eq!(server.entities(),6);
            server.mobs.get_mut(&old[1]).unwrap().doing=Doing::Dead;
            server.remove_corpse(old[1],second);
            assert!(!server.source_world_owners.contains_key(&id));
            assert!(server.spare_groups.contains(&id));
            assert!(old.iter().all(|v| !server.mobs.contains_key(v)));
            assert_eq!(server.entities(),4);
            assert_eq!(server.source_world_rows[0].active.len(),2);
            assert!(server.group_timers.is_empty());
        }
        println!("KOS_SOURCE_SHARED_WORLD_ROW_RUNTIME_PASS");
    }

    #[test]
    fn draws_stay_below_their_bound()''')
patch("crates/m2-cli/tests/content.rs",'''#[test]
fn warps_go_onto_the_portal_their_map_draws_beside_them()''','''#[test]
fn kos_source_world_intervals_native_import() {
    let folder=Folder::new();
    client(&folder);
    assert!(import(&folder,&[]).status.success());
    std::fs::write(folder.0.join("content/packs.toml"),
        b"format = 1\\n[[pack]]\\nnumber = 7\\nleader = 1001\\n").unwrap();
    let collections=folder.0.join("collections.json");
    std::fs::write(&collections,b"[{\\"number\\":9,\\"policy\\":\\"relative_weight_v1\\",\\"choices\\":[{\\"pack\\":7,\\"weight\\":1}]}]").unwrap();
    let path=folder.0.join("regen.txt");
    std::fs::write(&path,b"ga 20 30 1 1 0 1 2m-4m 100 2 7\\nr 30 40 1 1 0 1 3m-5m 100 3 9\\nm 40 50 1 1 0 1 2m-4m 100 2 1001\\n").unwrap();
    let manifest=folder.0.join("server-spawns.json");
    std::fs::write(&manifest,serde_json::to_vec(&serde_json::json!([
        {"map":"test_map","files":[path]}
    ])).unwrap()).unwrap();
    let args=["--force","--server-spawn-manifest",manifest.to_str().unwrap(),
        "--group-collections",collections.to_str().unwrap()];
    assert!(!import(&folder,&[args[0],args[1],args[2],args[3],args[4],"--source-single-intervals"]).status.success());
    let output=import(&folder,&[args[0],args[1],args[2],args[3],args[4],"--source-world-intervals"]);
    assert!(output.status.success(),"{}",text(&output.stderr));
    let content=parse(&read_content(&folder.0.join("content"))).unwrap();
    let groups:Vec<_>=content.groups().iter().filter(|g| g.source_period.is_some()).collect();
    assert_eq!(groups.len(),3);
    assert!(groups.iter().any(|g|g.spawned==Spawned::Pack(7) && g.count==2 && g.force_aggressive && g.source_period==Some((120,240))));
    assert!(groups.iter().any(|g|g.spawned==Spawned::Collection(9) && g.count==3 && g.source_period==Some((180,300))));
    assert!(groups.iter().any(|g|g.spawned==Spawned::Monster(1001) && g.count==2 && g.source_period==Some((120,240))));
    println!("KOS_SOURCE_SHARED_WORLD_ROW_IMPORT_PASS");
}

#[test]
fn warps_go_onto_the_portal_their_map_draws_beside_them()''')


# Source-specific interval arithmetic for the two observed schedule flags.
# The original reader consumes successive h/m/s segments. Thus 85mm is
# 85 minutes followed by a zero-minute segment, not a different time.
patch(fmt,'''/// A time with s''','''/// A time with s''') if False else None
patch(fmt,'''fn parse_time(value: &[u8]) -> Option<u32> {''','''fn parse_time(value: &[u8]) -> Option<u32> {''')
patch(fmt,'''/// Writes a spawn list with tabs''','''fn parse_source_schedule_time(value: &[u8]) -> Option<u32> {
    let (mut sum,mut pending)=(0u32,0u32);
    let mut digit=false;
    for &byte in value {
        if byte.is_ascii_digit() {
            digit=true;
            pending=pending.checked_mul(10)?.checked_add(u32::from(byte-b'0'))?;
        } else {
            let unit=match byte { b's'=>1,b'm'=>60,b'h'=>3600,_=>return None };
            sum=sum.checked_add(pending.checked_mul(unit)?)?;
            pending=0;
        }
    }
    if digit { sum.checked_add(pending) } else { None }
}

/// Writes a spawn list with tabs''')
patch(fmt,'''        if line.aggressive {
            out.push(b'a');
        }''','''        match line.source_schedule {
            Some(1) => out.push(b'h'),
            Some(2) => out.push(b'd'),
            _ if line.aggressive => out.push(b'a'),
            _ => {},
        }''')

# The source uses host localtime. Do not silently use the phone's clock
# or UTC. Explicit fixed-offset server clock; DST is not inferred.
cfg="crates/m2-server-core/src/config.rs"
patch(cfg,'''pub struct Config {
    /// Where each empire''','''pub struct Config {
    /// Fixed offset in minutes for explicitly selected source local-clock rows.
    /// No implicit timezone; absent offset disables these rows in the core.
    pub source_clock_offset_minutes: Option<i16>,
    /// Where each empire''')
patch(cfg,'''        Self {
            starts: [''','''        Self {
            source_clock_offset_minutes: None,
            starts: [''')
patch(server_mod,'''        self.epoch = epoch;
        self
    }''','''        self.epoch = epoch;
        self.initialize_source_clock();
        self
    }''')
patch(mobs,'''    fn arm_source_world_row(&mut self, row: usize, now: Millis) {''','''    pub(super) fn initialize_source_clock(&mut self) {
        if self.source_clock_initialized || !self.config.source_clock_offset_minutes
            .is_some_and(|offset| (-840..=840).contains(&offset)) { return; }
        self.source_clock_initialized=true;
        for row in 0..self.source_world_rows.len() {
            if self.source_world_rows[row].spawn.source_schedule==Some(1) {
                self.fill_source_world_row(row,Millis(0));
                self.arm_source_world_row(row,Millis(0));
            }
        }
    }

    fn source_high_traffic(&self, now: Millis) -> bool {
        if !self.source_clock_initialized { return false; }
        let Some(offset)=self.config.source_clock_offset_minutes else { return false };
        let local_seconds = (i128::from(self.epoch)+i128::from(now.0/1000)
            + i128::from(offset)*60).rem_euclid(86400);
        (17*3600..22*3600).contains(&local_seconds)
    }

    fn arm_source_world_row(&mut self, row: usize, now: Millis) {''')

# Native server edge refuses scheduled content when its clock policy is
# missing, rather than silently losing the source's mobs.
runner="crates/m2-server/src/runner.rs"
patch(runner,'''pub async fn start(config: ServerConfig, store: Store) -> Result<Running, StartError> {
    let identity''','''pub async fn start(config: ServerConfig, store: Store) -> Result<Running, StartError> {
    if config.content.groups().iter().any(|g|g.source_schedule==Some(1))
        && !config.core.source_clock_offset_minutes.is_some_and(|m|(-840..=840).contains(&m)) {
        return Err(std::io::Error::new(std::io::ErrorKind::InvalidInput,
            "source high-traffic schedules require an explicit server clock offset").into());
    }
    let identity''')
main="crates/m2-server/src/main.rs"
patch(main,'''    content: Option<PathBuf>,
    /// The OpenID Connect providers''','''    content: Option<PathBuf>,
    /// Fixed local clock offset (minutes east of UTC) for qualified source schedules.
    #[arg(long,env="OPENM2_SOURCE_CLOCK_OFFSET_MINUTES",allow_hyphen_values=true,
          value_parser=clap::value_parser!(i16).range(-840..=840))]
    source_clock_offset_minutes: Option<i16>,
    /// The OpenID Connect providers''')
patch(main,'''        core: m2_server_core::Config {
            game_masters,''','''        core: m2_server_core::Config {
            source_clock_offset_minutes: args.source_clock_offset_minutes,
            game_masters,''')

patch(mobs,'''    #[test]
    fn draws_stay_below_their_bound()''','''    #[test]
    fn kos_source_special_schedules_respect_server_clock_and_initial_delay() {
        let mut sources=m2_content::Sources::new();
        sources.insert("content.toml","format = 1\\nname = \\"schedule test\\"\\n").unwrap();
        sources.insert("maps.toml","format = 1\\n[[map]]\\nname = \\"test_map\\"\\nbase = [4600,9600]\\nsize = [256,256]\\n").unwrap();
        sources.insert("monsters.toml","format = 1\\n[[monster]]\\nvnum = 1001\\nname = \\"fixture\\"\\nkind = \\"monster\\"\\nhp = 50\\n").unwrap();
        sources.insert("packs.toml","format = 1\\n[[pack]]\\nnumber = 7\\nleader = 1001\\n").unwrap();
        sources.insert("spawns/field.toml","format = 1\\n[[group]]\\nmap = \\"test_map\\"\\nat = [150,100]\\nmonster = 1001\\nrespawn = 1\\nsource_period_upper = 1\\nsource_schedule = 1\\n[[group]]\\nmap = \\"test_map\\"\\nat = [100,100]\\nradius = 10\\npack = 7\\nrespawn = 2\\nsource_period_upper = 4\\nsource_schedule = 2\\n").unwrap();
        let content=Arc::new(m2_content::parse(&sources).unwrap());
        let config=crate::Config { source_clock_offset_minutes:Some(120), ..crate::Config::default() };
        // At 14:59:59 UTC, the explicitly selected clock is 16:59:59.
        let mut server=Server::with_content(config.clone(),Arc::clone(&content),[7;32])
            .started_at(15*3600-1);
        assert_eq!(server.entities(),0);
        assert!(!server.source_high_traffic(Millis(0)));
        assert!(server.source_high_traffic(Millis(1000)));
        assert!(!server.source_high_traffic(Millis(5*3600*1000+1000)));
        let high=server.source_world_rows.iter().position(|r|r.spawn.source_schedule==Some(1)).unwrap();
        let delayed=server.source_world_rows.iter().position(|r|r.spawn.source_schedule==Some(2)).unwrap();
        let first=server.source_world_timers.iter().find(|(_,r)|*r==delayed).unwrap().0;
        assert!((300000..=1200000).contains(&first.0));
        server.world_tick(Millis(1000));
        assert_eq!(server.source_world_rows[high].active.len(),1);
        assert!(server.source_world_rows[delayed].active.is_empty());
        server.world_tick(first);
        assert_eq!(server.source_world_rows[delayed].active.len(),1);
        let next=server.source_world_timers.iter().find(|(_,r)|*r==delayed).unwrap().0;
        assert!((2000..=4000).contains(&next.since(first)));
        // A live high-traffic mob must not be deleted on leaving the window.
        let end=Millis(5*3600*1000+1000);
        server.world_tick(end);
        let id=*server.source_world_rows[high].active.first().unwrap();
        let vid=server.groups[id.0 as usize].members[0];
        assert!(server.mobs.contains_key(&vid));
        server.mobs.get_mut(&vid).unwrap().doing=Doing::Dead;
        server.remove_corpse(vid,end);
        server.world_tick(end.plus(1000));
        assert!(server.source_world_rows[high].active.is_empty());
        // Starting within the window immediately populates h, not d.
        let inside=Server::with_content(config,Arc::clone(&content),[7;32]).started_at(16*3600);
        assert_eq!(inside.entities(),1);
        let unknown=Server::with_content(crate::Config::default(),content,[7;32]).started_at(16*3600);
        assert_eq!(unknown.entities(),0);
        println!("KOS_SOURCE_SPECIAL_SCHEDULE_RUNTIME_PASS");
    }

    #[test]
    fn draws_stay_below_their_bound()''')
patch("crates/m2-cli/tests/content.rs",'''#[test]
fn warps_go_onto_the_portal_their_map_draws_beside_them()''','''#[test]
fn kos_source_special_schedule_native_import() {
    let folder=Folder::new();
    client(&folder);
    assert!(import(&folder,&[]).status.success());
    std::fs::write(folder.0.join("content/packs.toml"),
        b"format = 1\\n[[pack]]\\nnumber = 7\\nleader = 1001\\n").unwrap();
    let path=folder.0.join("regen.txt");
    std::fs::write(&path,b"mh 20 30 0 0 0 1 2m-4m 100 1 1001\\ngd 30 40 1 1 0 1 55m-85mm 100 1 7\\n").unwrap();
    let manifest=folder.0.join("server-spawns.json");
    std::fs::write(&manifest,serde_json::to_vec(&serde_json::json!([
        {"map":"test_map","files":[path]}
    ])).unwrap()).unwrap();
    let args=["--force","--server-spawn-manifest",manifest.to_str().unwrap()];
    assert!(!import(&folder,&[args[0],args[1],args[2],"--source-single-intervals"]).status.success());
    let output=import(&folder,&[args[0],args[1],args[2],"--source-world-intervals"]);
    assert!(output.status.success(),"{}",text(&output.stderr));
    let content=parse(&read_content(&folder.0.join("content"))).unwrap();
    assert!(content.groups().iter().any(|g|g.source_schedule==Some(1) && g.source_period==Some((120,240))));
    assert!(content.groups().iter().any(|g|g.source_schedule==Some(2) && g.source_period==Some((3300,5100))));
    let written=std::fs::read_to_string(folder.0.join("content/spawns/imported.toml")).unwrap();
    assert!(written.contains("source_schedule = 1"));
    assert!(written.contains("source_schedule = 2"));
    println!("KOS_SOURCE_SPECIAL_SCHEDULE_IMPORT_PASS");
}

#[test]
fn warps_go_onto_the_portal_their_map_draws_beside_them()''')
