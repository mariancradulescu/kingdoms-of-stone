#!/usr/bin/env python3
"""Lossless classic group_group.txt intake for an explicitly qualified policy.

The last column has conflicting interpretations across historical servers.
No policy is inferred from the file or claimed to match modern official data.
"""
import argparse
import hashlib
from pathlib import Path
import re
import shlex

if __package__:
    from .prepare_reference_corpus import group_packs, write_json, MT2009_GROUP_PROFILE
else:
    from prepare_reference_corpus import group_packs, write_json, MT2009_GROUP_PROFILE

POLICY = "relative_weight_v1"
MAX_FILE = 32 * 1024 * 1024

def positive(token):
    if not re.fullmatch(r"[0-9]{1,10}", token):
        raise ValueError("expected positive integer")
    value = int(token)
    if not 1 <= value <= 0xffffffff:
        raise ValueError("integer outside u32 range")
    return value

def parse_collections(raw, packs, policy, encoding="utf-8-sig", source_profile=None, audit=None):
    if source_profile not in (None, MT2009_GROUP_PROFILE) or (source_profile and audit is None):
        raise ValueError("unsupported source profile or missing audit")
    if policy != POLICY:
        raise ValueError("unsupported or unqualified collection policy")
    if len(raw) > MAX_FILE:
        raise ValueError("collection source exceeds file limit")
    groups, seen, current, state = [], set(), None, "group"
    for lineno, line in enumerate(raw.decode(encoding).splitlines(), 1):
        try:
            if not line.strip() or line.lstrip().startswith(("#", "//")):
                continue
            words = shlex.split(line, comments=True, posix=True)
            if not words:
                continue
            key = words[0].lower()
            if state == "group":
                if key != "group" or len(words) not in (2,3) or not words[1]:
                    raise ValueError("expected Group name")
                if len(words) == 3 and words[2] != "{":
                    raise ValueError("unsupported header")
                current = {"number":None,"policy":policy,"choices":[]}
                state = "body" if len(words) == 3 else "brace"
            elif state == "brace":
                if words != ["{"]:
                    raise ValueError("expected opening brace")
                state = "body"
            elif words == ["}"]:
                if current["number"] is None or not current["choices"]:
                    raise ValueError("missing collection identity or choices")
                if source_profile:
                    audit.setdefault("raw_collections", []).append({"number":current["number"],
                        "choices":[dict(choice) for choice in current["choices"]]})
                    # The qualified source loader reads the third column but
                    # calls AddMember without it; the default is one.
                    for choice in current["choices"]:
                        choice["weight"] = 1
                if current["number"] in seen:
                    if source_profile is None:
                        raise ValueError("duplicate collection identity")
                    audit.setdefault("shadowed_collection_ids", []).append(current["number"])
                else:
                    if sum(c["weight"] for c in current["choices"]) > 0xffffffff:
                        raise ValueError("collection total weight exceeds u32")
                    if len(groups) >= 65536:
                        raise ValueError("too many collections")
                    groups.append(current)
                    seen.add(current["number"])
                state = "group"
            elif key == "vnum" and len(words) == 2 and current["number"] is None:
                current["number"] = positive(words[1])
            elif len(words) == 3 and key == str(len(current["choices"])+1):
                pack, weight = positive(words[1]), positive(words[2])
                if pack not in packs:
                    raise ValueError("unknown source pack")
                if len(current["choices"]) >= 64:
                    raise ValueError("too many collection choices")
                current["choices"].append({"pack":pack,"weight":weight})
            else:
                raise ValueError("unsupported or missing explicit weight")
        except ValueError as exc:
            raise ValueError(f"group_group.txt line {lineno}: {exc}") from exc
    if state != "group" or not groups:
        raise ValueError("incomplete or empty collection source")
    return groups

def source(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE:
        raise ValueError("expected regular local source within file limit")
    raw = path.read_bytes()
    if len(raw) > MAX_FILE:
        raise ValueError("source exceeds file limit")
    return raw

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def convert(group_txt, group_group_txt, out, policy, encoding, source_profile=None):
    out = out.resolve()
    if out.exists():
        raise FileExistsError("output must be new")
    raw_packs, raw_collections = source(group_txt), source(group_group_txt)
    pack_audit, collection_audit = {}, {}
    pack_toml, packs = group_packs(raw_packs,encoding,source_profile,pack_audit)
    groups = parse_collections(raw_collections,{p["number"] for p in packs},policy,encoding,source_profile,collection_audit)
    out.mkdir()
    if source_profile:
        (out/"packs.toml").write_text(pack_toml,encoding="utf-8")
    target = out/"collections.json"
    write_json(target,groups)
    import json
    if json.loads(target.read_text(encoding="utf-8")) != groups:
        raise ValueError("collection readback mismatch")
    if source(group_txt) != raw_packs or source(group_group_txt) != raw_collections:
        raise ValueError("source changed during conversion")
    write_json(out/"result.json",{
        "schema":1,"policy":policy,"encoding":encoding,
        "group_txt_sha256":sha(raw_packs),"group_group_txt_sha256":sha(raw_collections),
        "collections_sha256":sha(target.read_bytes()),"collections":len(groups),
        "choices":sum(len(g["choices"]) for g in groups),
        "raw_weights_preserved":True,"source_labels_not_used_by_target":True,
        "source_profile":source_profile,"pack_source_audit":pack_audit,
        "collection_source_audit":collection_audit,
        "effective_weights_equal_raw":source_profile is None,
        "packs":len(packs),
        "packs_sha256":sha((out/"packs.toml").read_bytes()) if source_profile else None,
        "official_fidelity_verified":False,"reference_version_verified":False,
        "runtime_verified":False
    })
    return groups

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group-txt",type=Path,required=True)
    parser.add_argument("--group-group-txt",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--policy",choices=[POLICY],required=True)
    parser.add_argument("--encoding",default="utf-8-sig")
    parser.add_argument("--source-profile",choices=[MT2009_GROUP_PROFILE])
    args=parser.parse_args()
    convert(args.group_txt,args.group_group_txt,args.out,args.policy,args.encoding,args.source_profile)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
