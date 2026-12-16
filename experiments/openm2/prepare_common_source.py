#!/usr/bin/env python3
"""Materialize identical common Metin2 candidate code before platform patches."""
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys

UPSTREAM = "6f6e5710d56439c2212725105d856aef410d007b"
BLOBS = {
    "LICENSE-MIT": "f8e47884f6d2f7817c35bf5c6df954c903d859fd",
    "LICENSE-APACHE": "d645695673349e3947e8e5ae42332d0ac3164cd7",
    "docs/source-policy.md": "8a5e81d6d642fae720cd40fcf84ad0f2891f3484",
}

def git(root, *args):
    return sp.check_output(["git", "-C", str(root), *args])

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def prepare(root, project, dest):
    if git(root, "rev-parse", "HEAD").decode().strip() != UPSTREAM:
        raise ValueError("unexpected upstream revision")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("source must be clean before applying common adapters")
    for path, oid in BLOBS.items():
        if git(root, "hash-object", path).decode().strip() != oid:
            raise ValueError(f"source provenance mismatch: {path}")
    adapters = [
        ("experiments/textures/adapt_native_textures.py", ["experiments/textures"]),
        ("experiments/openm2/adapt_gr2_format7.py", []),
        ("experiments/openm2/adapt_lycan_assets.py", []),
        ("experiments/openm2/adapt_level_growth.py", []),
        ("experiments/openm2/adapt_level_conditioned_drops.py", []),
        ("experiments/openm2/adapt_weighted_drops.py", []),
        ("experiments/openm2/adapt_server_content.py", []),
        ("experiments/openm2/adapt_regen_flags.py", []),
        ("experiments/openm2/adapt_group_collections.py", []),
        ("experiments/openm2/adapt_clear_snappy.py", []),
        ("experiments/openm2/adapt_modern_mob_catalog.py", ["."]),
        ("experiments/openm2/adapt_modern_item_catalog.py", ["."]),
        ("experiments/openm2/adapt_wide_item_bonuses.py", []),
        ("experiments/openm2/adapt_extended_item_template.py", []),
        ("experiments/openm2/adapt_wide_world_identities.py", []),
        ("experiments/openm2/adapt_refinement_quickslots.py", []),
        ("experiments/openm2/adapt_inventory_partial_move.py", []),
        ("experiments/openm2/adapt_inventory_atomic_grant.py", []),
        ("experiments/openm2/adapt_legacy_inventory_recovery.py", []),
        ("experiments/openm2/adapt_inventory_quickslot_follow.py", []),
        ("experiments/openm2/adapt_inventory_consumption_shortcuts.py", []),
        ("experiments/openm2/adapt_inventory_quantity_ui.py", []),
        ("experiments/openm2/adapt_auto_farm.py", []),
        ("experiments/openm2/adapt_cosmetic_commerce.py", []),
        ("experiments/openm2/adapt_gamma_surface.py", []),
        ("experiments/openm2/adapt_modern_terrain_quality.py", []),
        ("experiments/openm2/adapt_mobile_camera.py", []),
        ("experiments/openm2/adapt_modern_water.py", []),
        ("experiments/openm2/adapt_high_linear_lighting.py", []),
        ("experiments/openm2/adapt_dynamic_model_shadows.py", []),
        ("experiments/openm2/adapt_dynamic_model_receivers.py", []),
    ]
    for script, extra in adapters:
        sp.run([sys.executable, str(project/script), str(root),
                *(str(project/p) for p in extra)], check=True)
    names = set()
    for args in [("diff", "--name-only", "-z", "HEAD"),
                 ("ls-files", "--others", "--exclude-standard", "-z")]:
        names.update(x.decode("utf-8") for x in git(root, *args).split(b"\0") if x)
    if "crates/m2-protocol/src/profile/openm2/lycan_identity.rs" not in names:
        raise ValueError("expected shared identity source missing")
    files = []
    for name in sorted(names):
        p = root/name
        if not p.is_file() or p.is_symlink():
            raise ValueError(f"unexpected source change: {name}")
        files.append({"path":name,"sha256":digest(p)})
    data = {"upstream": UPSTREAM, "upstream_blobs": BLOBS,
            "adapters": [{"path": p,"sha256":digest(project/p)} for p,_ in adapters],
            "files":files}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, sort_keys=True, indent=2)+"\n")
    print("KOS_COMMON_SOURCE_SHA256="+digest(dest), flush=True)

if __name__ == "__main__":
    prepare(*(Path(x).resolve() for x in sys.argv[1:]))
