"""Export the upstream's existing synthetic combat/equipment fixture verbatim.

No reference numbers are introduced. Exact upstream revision verified by CI.
"""
from pathlib import Path
import sys

root=Path(sys.argv[1])
source=(root/"crates/m2-cli/tests/own_server.rs").read_text()
start=source.index("fn fight_content(monster:")
end=source.index("/// Runs `openm2 bot`", start)
fixture=source[start:end]
assert fixture.count("fn item_content()")==1
dest=root/"crates/m2-server/examples/kos_fixture.rs"
dest.parent.mkdir(exist_ok=True)
dest.write_text(
    "// OpenM2 synthetic test fixtures, MIT OR Apache-2.0; see upstream licenses.\n"
    +fixture+
    """
fn main() {
    let dir = std::path::PathBuf::from(std::env::args_os().nth(1).unwrap());
    for (path, text) in item_content().to_files(m2_content::Header::Plain) {
        let path = dir.join(path);
        std::fs::create_dir_all(path.parent().unwrap()).unwrap();
        std::fs::write(path, text).unwrap();
    }
}
""")
