"""Extend the existing upstream test client with an optional Lycan motion."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/"crates/m2-cli/tests/content.rs"
s=p.read_text()
old="fn client(folder: &Folder) {"
assert s.count(old)==1
s=s.replace(old,"""fn client(folder: &Folder) {
    client_with_lycan(folder, false)
}

fn client_with_lycan(folder: &Folder, lycan: bool) {""")
old="    let files: Vec<(&str, Vec<u8>, EntryKind)> = vec!["
assert s.count(old)==1
s=s.replace(old,old.replace("let files","let mut files"))
old="    let keys = keys();\n    let mut writer = ArchiveWriter::new();\n    for (name, bytes, kind) in &files {"
assert s.count(old)==1
s=s.replace(old,"""    if lycan {
        let race = RaceData {
            base_model: Some(RawStr::from("d:/ymir work/pc3/wolfman/body.gr2")),
            ..RaceData::default()
        }.write().unwrap();
        // Modify only this opt-in authored test corpus. The numeric formulas
        // below are test inputs, not reference gameplay.
        let table = files.iter_mut().find(|f| f.0 == "locale/xx/skilltable.txt").unwrap();
        let mut rows = skill_table::parse(&table.1).unwrap();
        for (vnum,category) in [(170,7),(171,7),(172,1),(176,7)] {
            rows.push(SkillTableLine {
                vnum, category, name: RawStr::from("fixture"),
                point: RawStr::from("HP"), amount: RawStr::from("2*k"),
                ..SkillTableLine::default()
            });
        }
        table.1 = skill_table::write(&rows).unwrap();
        let desc = files.iter_mut().find(|f| f.0 == "locale/xx/skilldesc.txt").unwrap();
        let mut lines = skill_desc::parse(&desc.1).unwrap();
        for vnum in [170,172,176] {
            lines.push(SkillLine { vnum, job: RawStr::from("WOLFMAN"),
                names: [RawStr::from("fixture"),RawStr::from(""),RawStr::from("")],
                ..SkillLine::default() });
        }
        desc.1 = skill_desc::write(&lines).unwrap();
        files.push(("wolfman_m.msm",race,EntryKind::Lzo));
        files.push(("d:/ymir work/pc3/wolfman/general/run.msa",
            motion_script(500.0,1.0),EntryKind::Lzo));
    }
"""+old)
p.write_text(s)
