#!/usr/bin/env python3
"""Qualify local, eligible Metin2-specific server tables without replacing imports.

Uses the existing adapted server's content validator. Input data must already
be expressed in its supported schema. No downloads, upload, deployment, or
assertion of reference fidelity.
"""
import argparse
import json
import tomllib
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

def reconcile_transitions(target, transitions):
    """Check all declared transitions and prevent unintended shared-set activation.

    Read only the already staged native tables; do not guess target/set mappings.
    Native content check still runs, independently, for the complete staged world.
    """
    raw = json.loads(transitions.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw or len(raw) > 200000:
        raise ValueError("invalid refinement transition list")
    items = tomllib.loads((target / "items.toml").read_text(encoding="utf-8"))["item"]
    recipes = tomllib.loads((target / "upgrades.toml").read_text(encoding="utf-8")).get("set", [])
    index = {r["vnum"]: r for r in items}
    sets = {r["set"] for r in recipes}
    if len(index) != len(items) or len(sets) != len(recipes):
        raise ValueError("duplicate native item or recipe identity")
    selected = {}
    mismatches = []
    for row in raw:
        if not isinstance(row, dict) or set(row) != {"item", "target", "set"}:
            raise ValueError("invalid transition fields")
        v, dst, sid = (row[k] for k in ("item", "target", "set"))
        if any(type(x) is not int for x in (v, dst, sid)) or not (
            0 < v <= 0xffffffff and 0 < dst <= 0xffffffff and 0 < sid <= 65535
        ) or v == dst or v in selected:
            raise ValueError("invalid or duplicate transition identity")
        selected[v] = (dst, sid)
        native = index.get(v, {})
        reasons = []
        if v not in index or dst not in index:
            reasons.append("missing_native_identity")
        if native.get("upgrade", 0) != dst or native.get("upgrade_set", 0) != sid:
            reasons.append("native_transition_differs")
        if sid not in sets:
            reasons.append("missing_recipe")
        if reasons:
            mismatches.append({"item": v, "reasons": reasons})
    unexpected = sorted(v for v, row in index.items()
                        if row.get("upgrade_set") in sets
                        and row.get("upgrade", 0) not in (0, v)
                        and v not in selected)
    return {"candidate_count": len(selected), "mismatches": mismatches,
            "unexpected_shared_set_items": unexpected,
            "matched": not mismatches and not unexpected,
            "items_modified": False, "gameplay_verified": False}


def qualify(content, operator, out, server, transitions=None):
    # Keep the existing single-directory Python API; the CLI may supply several.
    operators = [operator] if isinstance(operator, Path) else list(operator)
    if not operators:
        raise ValueError("no supplemental content supplied")
    content, server = (p.resolve(strict=True) for p in (content, server))
    operators = [p.resolve(strict=True) for p in operators]
    out = out.resolve()
    separate(content, *operators, out)
    if transitions is not None:
        transitions = transitions.resolve(strict=True)
        if not transitions.is_file() or transitions.stat().st_size > MAX_FILE:
            raise ValueError("invalid transition candidate")
        if transitions.is_relative_to(out):
            raise ValueError("transition candidate must be outside output")
    if out.exists():
        raise FileExistsError("output must be new")
    if not server.is_file() or server.is_relative_to(out):
        raise ValueError("expected existing server executable outside output")
    base = checked_inventory(content)
    inventories = [checked_inventory(p) for p in operators]
    if any(not rows for rows in inventories):
        raise ValueError("empty supplemental directory")
    extra = [row for rows in inventories for row in rows]
    names = {row["path"] for row in base}
    supplied = {row["path"] for row in extra}
    if len({r["path"].casefold() for r in extra}) != len(extra):
        raise ValueError("conflicting supplemental tables; select one source explicitly")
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
        "supplement_count": len(operators), "transition_candidate_checked": transitions is not None,
        "reference_version_verified": False, "playability_verified": False,
        "rights_verified": False, "accepted": False,
        "missing_operator_tables": sorted(TABLES - (names | supplied)),
        "additional_spawn_files": sorted(n for n in names | supplied
                                         if operator_file(n) and n.startswith("spawns/")),
    }
    try:
        copy_verified(content, target, base)
        for operator_root, rows in zip(operators, inventories):
            copy_verified(operator_root, target, rows)
        expected = sorted(base + extra, key=lambda row: row["path"])
        transition_hash = digest(transitions) if transitions is not None else None
        if transitions is not None:
            report["transition_sha256"] = transition_hash
            report["transition_reconciliation"] = reconcile_transitions(target, transitions)
        with (out / "content-check.log").open("xb") as log:
            result = sp.run([str(server), "content", "check", str(target)],
                            stdout=log, stderr=sp.STDOUT, check=False)
        report["content_check_exit"] = result.returncode
        report["inputs_unchanged"] = (inventory(content) == base
                                      and all(inventory(p) == rows for p, rows in zip(operators, inventories))
                                      and digest(server) == binary_hash
                                      and (transitions is None or digest(transitions) == transition_hash))
        report["output_conserved"] = inventory(target) == expected
        report["accepted"] = (result.returncode == 0 and report["inputs_unchanged"]
                              and report["output_conserved"]
                              and (transitions is None or report["transition_reconciliation"]["matched"]))
        return report["accepted"]
    except Exception as e:
        report["error"] = str(e)
        raise
    finally:
        write_json(out / "result.json", report)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("content", "out", "server"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--operator", type=Path, action="append", required=True)
    parser.add_argument("--transitions", type=Path, help="optional exact local refinement transition candidate; no automatic item changes")
    args = parser.parse_args()
    return 0 if qualify(args.content, args.operator, args.out, args.server, args.transitions) else 2

if __name__ == "__main__":
    raise SystemExit(main())
