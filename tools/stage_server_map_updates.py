#!/usr/bin/env python3
"""Stage supplied local Metin2 server ZIP map tables for the existing importer.

Archives are explicit, oldest first, and must belong to a compatible family.
No server execution or publication. Missing files in updates are not deletions.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import tempfile
import zipfile

from .prepare_reference_corpus import SERVER_SPAWN_NAMES, server_spawn_inputs

MAP_FILE = re.compile(r"(?:^|/)map/([A-Za-z0-9_-]{1,128})/(regen|npc|boss|stone)\.txt$")
MAX_FILE = 32 * 1024**2
MAX_TOTAL = 256 * 1024**2

def stage(archives, out):
    if not archives:
        raise ValueError("supply at least one source archive")
    out = Path(out)
    if out.exists():
        raise FileExistsError("output must be new")
    selected, spelling, sources = {}, {}, []
    total = 0
    for archive in map(Path, archives):
        with archive.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        local = {}
        added = replaced = unchanged = 0
        with zipfile.ZipFile(archive) as z:
            for member in z.infolist():
                match = MAP_FILE.search(member.filename)
                if not match:
                    continue
                if ("\\" in member.filename or any(p in ("",".","..") for p in member.filename.split("/"))
                    or stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG)
                    or member.flag_bits & 1 or member.file_size > MAX_FILE):
                    raise ValueError("unsupported map table member")
                name, kind = match.groups()
                leaf = kind + ".txt"
                key = (name.casefold(), leaf)
                if key in local or (key[0] in spelling and spelling[key[0]] != name):
                    raise ValueError("ambiguous map table identity")
                spelling[key[0]] = name
                total += member.file_size
                if total > MAX_TOTAL:
                    raise ValueError("map source size exceeded")
                data = z.read(member)
                local[key] = (name, data, len(sources))
                if key not in selected:
                    added += 1
                elif selected[key][1] == data:
                    unchanged += 1
                else:
                    replaced += 1
        if not local:
            raise ValueError("archive contains no recognized map tables")
        selected.update(local)
        sources.append({"sha256":sha,"files":len(local),"added":added,
                        "changed":replaced,"unchanged":unchanged})
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        result = Path(tmp)/"stage"
        root = result/"maps"
        root.mkdir(parents=True)
        for (_,leaf),(name,data,_) in sorted(selected.items()):
            dest = root/name/leaf
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(data)
        _, rows, missing = server_spawn_inputs(root)
        for row in rows:
            name, data, index = selected[(row["map"].casefold(),row["file"])]
            if row["sha256"] != hashlib.sha256(data).hexdigest():
                raise RuntimeError("staged source changed")
            row["source_index"] = index
        receipt = {"schema":1,"sources":sources,"maps":len(spelling),
                   "files":rows,"missing_by_map":missing,
                   "absence_is_not_deletion":True,"runtime_verified":False}
        (result/"receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8")
        if out.exists():
            raise FileExistsError("output must be new")
        result.rename(out)
    return receipt

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path,action="append",required=True,
                        help="compatible local server ZIP, oldest first")
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    receipt=stage(args.archive,args.out)
    print(json.dumps({"maps":receipt["maps"],"files":len(receipt["files"]),
                      "sources":receipt["sources"]},sort_keys=True))

if __name__ == "__main__":
    main()
