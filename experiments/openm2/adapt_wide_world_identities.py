#!/usr/bin/env python3
"""Widen entity and mount identities in our own protocol, not Gameforge's.

Use the upstream protocol generator and version negotiation. Preserve
player class and per-instance inventory widths. No asset or gameplay
semantics are inferred from the widened identifier.
"""
from pathlib import Path
import subprocess as sp
import sys
root=Path(sys.argv[1])
def patch(path,old,new,count=1):
    p=root/path
    s=p.read_text()
    if s.count(old)!=count:
        raise ValueError(f"{path}: unexpected boundary {old[:120]}")
    p.write_text(s.replace(old,new))

p="crates/m2-protocol/packets/openm2.toml"
patch(p,'{ name = "race", type = "u16", doc = "Players: class and gender. Others: the monster number." }',
        '{ name = "race", type = "u32", doc = "Players: class and gender. Others: the monster number." }')
patch(p,'{ name = "look", type = "u16", doc = "The monster','{ name = "look", type = "u32", doc = "The monster',3)
patch("crates/m2-protocol/src/profile/openm2/mod.rs","pub const PROTOCOL: u16 = 4;","pub const PROTOCOL: u16 = 5;")
patch("docs/specs/protocol/openm2/README.md","**The minor version** is 4,","**The minor version** is 5,")
patch("docs/specs/protocol/openm2/session.md","the server speaks only 4,","the server speaks only 5,")
p="crates/m2-content/src/validate.rs"
patch(p,"/// The highest monster number: EntitySpawn's race is 16 bits.\npub const MAX_MONSTER_VNUM: u32 = 65_535;",
        "/// The highest monster number: the native version 5 entity identity is 32 bits.\npub const MAX_MONSTER_VNUM: u32 = u32::MAX;")
# MAX is the entire u32 domain; retain the explicit zero rejection.
patch(p,"if m.vnum == 0 || m.vnum > MAX_MONSTER_VNUM {","if m.vnum == 0 {")
p="crates/m2-server-core/src/server/mobs.rs"
patch(p,"race: u16::try_from(mob.vnum).unwrap_or(0),","race: mob.vnum,")
patch("crates/m2-server-core/src/server/world.rs","race: u16::from(player.character.class),","race: u32::from(player.character.class),")
p="crates/m2-server-core/src/server/mounts.rs"
patch(p,"grade.and_then(|g| u16::try_from(g.look).ok()).unwrap_or(0)","grade.map_or(0, |g| g.look)")
patch(p,".and_then(|grade| u16::try_from(grade.look).ok())",".map(|grade| grade.look)",2)
patch(p,"look: u16::try_from(grade.look).unwrap_or(0),","look: grade.look,")
patch(p,"fn tell_mount(&mut self, conn: ConnId, vid: u32, look: u16)","fn tell_mount(&mut self, conn: ConnId, vid: u32, look: u32)")
p="crates/m2-core/src/world.rs"
patch(p,"pub race: u16,","pub race: u32,")
patch(p,"pub mount: u16,","pub mount: u32,")
patch(p,"pub look: u16,","pub look: u32,",2)
p="crates/m2-core/src/session.rs"
patch(p,"        race: u16,","        race: u32,")
patch(p,"        look: u16,","        look: u32,")
patch("crates/m2-core/src/session.rs","                race: class,","                race: u32::from(class),")
p="crates/m2-cli/src/play.rs"
patch(p,"    Monster(u16),","    Monster(u32),")
# The already existing class/race branch proves the cast is exact.
# Do not widen unrelated player equipment fields.
patch(p,"                race: entity.race,","                race: entity.race as u16,")
patch(p,"    look: u16,\n    model: Option<usize>,","    look: u32,\n    model: Option<usize>,")
p="crates/m2-cli/src/actors.rs"
patch(p,"fn load_monster(source: &Source, vnum: u16)","fn load_monster(source: &Source, vnum: u32)")
patch(p,".find(|m| m.vnum == u32::from(vnum))",".find(|m| m.vnum == vnum)")
for p in ("crates/m2-core/tests/scenarios.rs","crates/m2-cli/tests/bot_transcript.rs"):
    patch(p,"race: u16,","race: u32,")
patch("crates/m2-cli/src/fight.rs",
      '''                let class = world.me.as_ref().map_or(me.race, |m| m.class);
                let grade = skill_of_motion(class, number)''',
      '''                let class = world.me.as_ref().map(|m| m.class)
                    .or_else(|| u16::try_from(me.race).ok());
                let grade = class.and_then(|class| skill_of_motion(class, number))''')
patch("crates/m2-cli/tests/play.rs","race: u16,","race: u32,")
p="crates/m2-protocol/tests/openm2_vectors.rs"
patch(p,"0x21, // frame length = 33\n        0x0F,","0x23, // frame length = 35\n        0x0F,")
patch(p,"0xE9, 0x03, // race = 1001","0xE9, 0x03, 0x01, 0x00, // race = 66537")
patch(p,"        race: 1001,","        race: 66537,")
patch(p,"&[0x07],                   // frame length = 7\n        &[0x30],","&[0x09],                   // frame length = 9\n        &[0x30],")
patch(p,"&[0xB1, 0x04],             // look = 1201","&[0xB1, 0x04, 0x01, 0x00], // look = 66737")
patch(p,"&[0x13],                         // frame length = 19\n        &[0x31],","&[0x15],                         // frame length = 21\n        &[0x31],")
patch(p,"&[0xB1, 0x04],                   // look = 1201","&[0xB1, 0x04, 0x01, 0x00],       // look = 66737")
patch(p,"        look: 1201,","        look: 66737,",2)
patch(p,"&[0x1A],                   // frame length = 26\n        &[0x33],","&[0x1C],                   // frame length = 28\n        &[0x33],")
patch(p,"&[0xB2, 0x04],             //   look = 1202","&[0xB2, 0x04, 0x01, 0x00], //   look = 66738")
patch(p,"            look: 1202,","            look: 66738,")
patch(p,"(any::<u32>(), any::<u16>())\n            .prop_map(|(vid, look)| ServerMessage::EntityMount",
        "(any::<u32>(), any::<u32>())\n            .prop_map(|(vid, look)| ServerMessage::EntityMount")
patch(p,"(any::<u8>(), any::<u8>(), any::<u16>()),\n            (any::<u16>(), any::<u16>(), any::<u16>()),",
        "(any::<u8>(), any::<u8>(), any::<u32>()),\n            (any::<u16>(), any::<u16>(), any::<u16>()),")
patch(p,"fn mount_offer() -> impl Strategy<Value = MountOffer> {\n    (\n        (\n            any::<u8>(),\n            any::<u8>(),\n            any::<u16>(),",
        "fn mount_offer() -> impl Strategy<Value = MountOffer> {\n    (\n        (\n            any::<u8>(),\n            any::<u8>(),\n            any::<u32>(),")


patch("crates/m2-server-core/tests/mounts.rs","let seen: Vec<u16> = h","let seen: Vec<u32> = h")
patch("crates/m2-core/tests/scenarios.rs",
    "it speaks protocol versions 5 to 6, this client 4",
    "it speaks protocol versions 5 to 6, this client 5")
# Explicitly prove old v4 refusal and preserve the original error/log tests.

p="crates/m2-content/tests/snapshots/parse__every_broken_rule_is_named_with_its_line.snap"
patch(p,"monsters.toml:15:1: monster number 0: it must be from 1 to 65535",
        "monsters.toml:15:1: monster number 0: it must be from 1 to 4294967295")
patch(p,"monsters.toml:21:1: monster number 70000: it must be from 1 to 65535\n","")

# Upstream's snapshot logs record the exact negotiated minor version.
# Only version fields are changed; do not auto-accept other differences.
import re
for p in (root/"crates").rglob("*.snap"):
    original=p.read_text()
    updated=re.sub(r"\b(protocol|oldest|newest)([:=] ?| )4\b",r"\g<1>\g<2>5",original)
    updated=updated.replace("versions 4-4","versions 5-5")
    if p.name=="scenarios__hello.snap":
        updated=updated.replace('conn#1 sends Hello protocol=5','conn#1 sends Hello protocol=6',1)
        updated=updated.replace("conn#1: openm2 test speaks protocol 5","conn#1: openm2 test speaks protocol 6",1)
    if updated!=original:
        p.write_text(updated)

# Generate from the protocol source of truth using the pinned upstream
# generator, including Markdown. No hand editing of generated.rs.
sp.run(["rustup","toolchain","install","1.99.1","--profile","minimal","--component","rustfmt"],check=True,cwd=root)
sp.run(["rustup","run","1.99.1","cargo","run","--locked","-p","xtask","--","gen"],check=True,cwd=root)
sp.run(["rustup","run","1.99.1","cargo","run","--locked","-p","xtask","--","drift"],check=True,cwd=root)

# Test actual native runtime spawn path, including a deliberately colliding
# low 16-bit value. Use existing authored world fixture; no real game art.
p=root/"crates/m2-server-core/tests/world.rs"
with p.open("a") as out:
    out.write("""
#[test]
fn kos_native_wide_monster_spawn_identity() {
    let base=content();
    let mut sources=Sources::new();
    for (name,data) in base.to_files(m2_content::Header::Plain) {
        let data=if name=="monsters.toml" {
            data.replace("vnum = 1001", "vnum = 66537")
        } else { data.replace("monster = 1001", "monster = 66537") };
        sources.insert(name,data).unwrap();
    }
    let wide=parse(&sources).unwrap();
    assert!(wide.monster(66537).is_some());
    assert!(wide.monster(1001).is_none());
    let mut h=Harness::with_content(Config::default(),wide);
    let alice=enter(&mut h,"alice","Hero",0);
    let seen:Vec<_>=h.sent.iter().filter_map(|(to,p)| match p {
        ServerMessage::EntitySpawn(s) if *to==alice && NEAR.contains(&s.vid) => Some(s.race),
        _=>None,
    }).collect();
    assert_eq!(seen,vec![66537;3]);
    println!("KOS_NATIVE_WIDE_MONSTER_SPAWN_PASS");
}
""")
p=root/"crates/m2-core/tests/scenarios.rs"
with p.open("a") as out:
    out.write("""
#[test]
fn kos_client_wide_world_identity() {
    let mut s=in_game();
    s.message(140,GAME,spawn(MY_VID,6,3,START,150));
    s.message(150,GAME,spawn(WOLF,0,66537,Point::new(959_000,273_000),100));
    s.message(151,GAME,spawn(WOLF+1,0,1001,Point::new(959_100,273_000),100));
    assert_eq!(s.session.world().entities[&WOLF].race,66537);
    assert_eq!(s.session.world().entities[&(WOLF+1)].race,1001);
    s.message(152,GAME,ServerMessage::EntityMount(msg::EntityMount {vid:MY_VID,look:66737}));
    assert_eq!(s.session.world().my_entity().unwrap().mount,66737);
    println!("KOS_NATIVE_WIDE_CLIENT_WORLD_PASS");
}
""")

p=root/"crates/m2-server-core/tests/scenarios.rs"
with p.open("a") as out:
    out.write("""
#[test]
fn kos_native_refuses_previous_world_protocol() {
    let mut h=harness();
    for version in [PROTOCOL-1,PROTOCOL+1] {
        let c=h.accept_from(Listener::Auth,support::HOME);
        h.hello(c,version);
        assert!(h.client(c).closed);
        assert!(!h.client(c).welcomed);
        assert!(h.sent.iter().any(|(to,p)| match p {
            ServerMessage::Refused(r) if *to==c =>
                r.reason==1 && r.oldest==PROTOCOL && r.newest==PROTOCOL,
            _=>false,
        }));
    }
    println!("KOS_NATIVE_WORLD_PROTOCOL_VERSION_GUARD_PASS");
}
""")

# The wider runtime intentionally imports a previously rejected valid
# monster (70000). Verify the actual extra row, and retain zero rejection.
patch("crates/m2-cli/src/content.rs",
      "entries with a number of 0 or above 65535 left out",
      "entries with a number of 0 left out")
p="crates/m2-cli/tests/content.rs"
patch(p,"6 monsters (1 with a run speed), 2 items, 3 skills, 1 races",
        "7 monsters (1 with a run speed), 2 items, 3 skills, 1 races")
patch(p,"note: 2 entries with a number of 0 or above 65535 left out",
        "note: 1 entries with a number of 0 left out")
patch(p,"assert!(content.monster(70_000).is_none() && content.monster(1003).is_none());",
        '''let wide = content.monster(70_000).expect("wide source monster preserved");
    assert_eq!(wide.vnum, 70_000);
    assert_eq!(wide.name, "Too Big");
    assert!(content.monster(0).is_none() && content.monster(1003).is_none());''')
patch(p,"assert_eq!(parse(&sources).unwrap().monsters().count(), 6);",
        '''let loaded = parse(&sources).unwrap();
    assert_eq!(loaded.monsters().count(), 7);
    assert_eq!(loaded.monster(70_000).unwrap().vnum, 70_000);''')

# The graphical binary unit-test harness also constructs entities. Keep
# test identities full width, like the production world model.
patch("crates/m2-cli/src/interface.rs",
      "let entity = |vid: u32, kind: EntityKind, race: u16| Entity {",
      "let entity = |vid: u32, kind: EntityKind, race: u32| Entity {")
patch("crates/m2-cli/src/nametags.rs",
      "fn entity(kind: EntityKind, race: u16, info: Option<(&str, u32)>) -> Entity {",
      "fn entity(kind: EntityKind, race: u32, info: Option<(&str, u32)>) -> Entity {")
