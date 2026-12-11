#!/usr/bin/env python3
"""Qualify local, eligible Metin2-specific server tables without replacing imports.

Uses the existing adapted server's content validator. Input data must already
be expressed in its supported schema. No downloads, upload, deployment, or
assertion of reference fidelity.
"""
import argparse
from pathlib import Path
import re
import subprocess as sp

if __package__:
    from .prepare_reference_corpus import digest, inventory, write_json
else:
    from prepare_reference_corpus import digest, inventory, write_json

TABLES = frozenset({
    "levels.toml", "drops.toml", "start.toml", "shops.toml",
    "teachers.toml", "training.toml", "mounts.toml", "upgrades.toml",
    "fishing.toml", "packs.toml",
})
IMPORTED = frozenset({
    "content.toml", "maps.toml", "monsters.toml", "items.toml",
    "races.toml", "skills.toml", "spawns/imported.toml",
})
MAX_FILE = 32 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024

def operator_file(name):
    if name in TABLES:
        return True
    return (re.fullmatch(r"spawns/[A-Za-z0-9_-]{1,64}\.toml", name)
            is not None and name.lower() != "spawns/imported.toml")

def checked_inventory(root):
    if not root.is_dir():
        raise ValueError("expected a directory")
    rows = inventory(root)
    if any(row["bytes"] > MAX_FILE for row in rows):
        raise ValueError("content file exceeds upstream size cap")
    if len({r["path"].casefold() for r in rows}) != len(rows):
        raise ValueError("case-conflicting file identities")
    return rows

def separate(*paths):
    for i, a in enumerate(paths):
        for b in paths[i+1:]:
            if a.is_relative_to(b) or b.is_relative_to(a):
                raise ValueError("input and output directories must be disjoint")

def copy_verified(src, dest, rows):
    for row in rows:
        rel = row["path"]
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        data = (src / rel).read_bytes()
        with p.open("xb") as f:
            f.write(data)
        if p.stat().st_size != row["bytes"] or digest(p) != row["sha256"]:
            raise ValueError("source changed while copying: " + rel)

def qualify(content, operator, out, server):
    content, operator, server = (p.resolve(strict=True) for p in (content, operator, server))
    out = out.resolve()
    separate(content, operator, out)
    if out.exists():
        raise FileExistsError("output must be new")
    if not server.is_file() or server.is_relative_to(out):
        raise ValueError("expected existing server executable outside output")
    base = checked_inventory(content)
    extra = checked_inventory(operator)
    names = {row["path"] for row in base}
    supplied = {row["path"] for row in extra}
    if not {"content.toml", "maps.toml", "monsters.toml", "items.toml"}.issubset(names):
        raise ValueError("incomplete imported server content")
    if not supplied:
        raise ValueError("no supplemental content supplied")
    if any(not operator_file(name) for name in supplied):
        raise ValueError("supplement includes unsupported or importer-owned file")
    if {n.casefold() for n in names} & {n.casefold() for n in supplied}:
        raise ValueError("supplement must not replace any existing content")
    if sum(r["bytes"] for r in base + extra) > MAX_TOTAL:
        raise ValueError("combined content exceeds upstream total size cap")
    if sum(n.startswith("spawns/") for n in names | supplied) > 1024:
        raise ValueError("combined content exceeds upstream spawn-file cap")
    binary_hash = digest(server)
    out.mkdir()
    target = out / "content"
    target.mkdir()
    report = {
        "schema": 1, "imported_files": base, "supplemental_files": extra,
        "server_sha256": binary_hash, "official_fidelity_verified": False,
        "reference_version_verified": False, "playability_verified": False,
        "rights_verified": False, "accepted": False,
        "missing_operator_tables": sorted(TABLES - (names | supplied)),
        "additional_spawn_files": sorted(n for n in names | supplied
                                         if operator_file(n) and n.startswith("spawns/")),
    }
    try:
        copy_verified(content, target, base)
        copy_verified(operator, target, extra)
        expected = sorted(base + extra, key=lambda row: row["path"])
        with (out / "content-check.log").open("xb") as log:
            result = sp.run([str(server), "content", "check", str(target)],
                            stdout=log, stderr=sp.STDOUT, check=False)
        report["content_check_exit"] = result.returncode
        report["inputs_unchanged"] = (inventory(content) == base and inventory(operator) == extra
                                      and digest(server) == binary_hash)
        report["output_conserved"] = inventory(target) == expected
        report["accepted"] = (result.returncode == 0 and report["inputs_unchanged"]
                              and report["output_conserved"])
        return report["accepted"]
    except Exception as e:
        report["error"] = str(e)
        raise
    finally:
        write_json(out / "result.json", report)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("content", "operator", "out", "server"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    return 0 if qualify(args.content, args.operator, args.out, args.server) else 2

if __name__ == "__main__":
    raise SystemExit(main())
