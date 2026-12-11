"""Reuse original graphical integration test assets only; no product art."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/"crates/m2-cli/tests/play.rs"
s=p.read_text()
start=s.index("fn client(dir: &Dir) -> String {")
end=s.index("/// ["+chr(96)+"client"+chr(96)+"] with the English locale", start)
copy=s[start:end]
for old,new in [
    ("fn client(dir: &Dir)", "fn kos_runtime_client(dir: &Dir)"),
    ('base_position: Some([0, 0])', 'base_position: Some([960000, 270000])'),
    ('base: [0, 0]', 'base: [960000, 270000]'),
    ('metin2_map_test', 'm'),
    ('vnum: 102,', 'vnum: 1001,'),
]:
    assert old in copy, old
    copy=copy.replace(old,new)
p.write_text(s+"\n"+copy+'''
#[test]
fn kos_export_existing_runtime_assets() {
    let dir = Dir::new("kos-native-runtime");
    let client = kos_runtime_client(&dir);
    let out = std::env::var("KOS_NATIVE_ASSETS_OUT").unwrap();
    let output = openm2(&["assets","import","--client",&client,"--out",&out]);
    assert!(output.status.success(), "{}{}", text(&output.stdout), text(&output.stderr));
    let output = openm2(&["assets","check",&out]);
    assert!(output.status.success(), "{}{}", text(&output.stdout), text(&output.stderr));
    assert!(Path::new(&out).join("assets.toml").is_file());
    println!("KOS_EXISTING_NATIVE_RUNTIME_ASSET_EXPORT_PASS");
}
''')
