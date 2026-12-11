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
        files.push(("wolfman_m.msm",race,EntryKind::Lzo));
        files.push(("d:/ymir work/pc3/wolfman/general/run.msa",
            motion_script(500.0,1.0),EntryKind::Lzo));
    }
"""+old)
p.write_text(s)
