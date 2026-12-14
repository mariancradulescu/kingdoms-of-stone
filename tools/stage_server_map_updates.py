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

# Source-specific flags and intervals are not equivalent to the native
# runtime's death-relative fixed timer. Preserve them without approximation.
def source_seconds(token):
    if not re.fullmatch(rb"[0-9smh]+",token) or not any(48 <= c <= 57 for c in token):
        raise ValueError("unsupported source timer token")
    value = pending = 0
    for c in token:
        if 48 <= c <= 57:
            pending = pending*10+c-48
        else:
            value += pending*{115:1,109:60,104:3600}[c]
            pending = 0
        if value+pending > 0xffffffff:
            raise ValueError("source timer overflow")
    return value+pending

def partition_spawn_rows(data, include_single_intervals=False, include_world_intervals=False, include_special_schedules=False):
    ordinary, deferred, count = [], [], 0
    for number,line in enumerate(data.splitlines(keepends=True),1):
        words = line.split()
        if not words or words[0].startswith(b"//"):
            ordinary.append(line)
            continue
        if len(words) != 11:
            raise ValueError(f"unsupported source row {number}")
        kind = words[0].lower()
        if kind[:1] not in (b"m",b"g",b"r",b"e",b"s") or kind[1:] not in (b"",b"a",b"h",b"d"):
            raise ValueError(f"unsupported source kind at row {number}")
        for token in words[1:6]:
            if not re.fullmatch(rb"[+-]?[0-9]+",token) or not -2**31 <= int(token) < 2**31:
                raise ValueError(f"invalid source coordinate at row {number}")
        for token,maximum in zip((words[6],*words[8:]),(255,0xffffffff,0xffffffff,0xffffffff)):
            if not re.fullmatch(rb"[0-9]+",token) or int(token)>maximum:
                raise ValueError(f"invalid source number at row {number}")
        parts = words[7].lower().split(b"-")
        if len(parts) not in (1,2):
            raise ValueError(f"unsupported source interval at row {number}")
        lower = source_seconds(parts[0])
        upper = source_seconds(parts[1]) if len(parts)==2 else None
        flag = {b"h":"high_traffic_hours",b"d":"delayed_first_spawn"}.get(kind[1:])
        # Same syntactic domain as the opt-in native parser. Do not repair
        # source tokens or imply that an unresolved mob is a valid monster.
        eligible = (include_single_intervals and kind == b"m" and words[9] == b"1"
                    and upper is not None and 1 <= lower <= upper <= 86400
                    and all(re.fullmatch(rb"[0-9]+[smh]?",part) for part in parts))
        world_eligible = (include_world_intervals and kind in (b"m",b"ma",b"g",b"ga",b"r",b"ra")
                          and 1 <= int(words[9]) <= 1000 and upper is not None
                          and 1 <= lower <= upper <= 86400
                          and all(re.fullmatch(rb"[0-9]+[smh]?",part) for part in parts)
                          and (kind[:1] == b"m" or int(words[3]) > 0 or int(words[4]) > 0))
        special_eligible = (include_special_schedules and kind in (b"mh",b"gd")
                            and words[9] == b"1" and upper is not None
                            and 1 <= lower <= upper <= 86400
                            and (kind == b"mh" or int(words[3]) > 0 or int(words[4]) > 0))
        if eligible or world_eligible or special_eligible:
            ordinary.append(line)
            count += 1
        elif flag or upper is not None or not re.fullmatch(rb"[0-9]+[smh]?",parts[0]):
            deferred.append({"line":number,"original_hex":line.hex(),
                             "lower_seconds":lower,"upper_seconds":upper,
                             "schedule_flag":flag})
        else:
            ordinary.append(line)
            count += 1
    return b"".join(ordinary),count,deferred

def stage(archives, out, partition_source_schedules=False, include_single_intervals=False, include_world_intervals=False, include_special_schedules=False):
    if include_special_schedules and not include_world_intervals:
        raise ValueError("special schedules require world interval mode")
    if include_single_intervals and include_world_intervals:
        raise ValueError("choose one source interval mode")
    if (include_single_intervals or include_world_intervals) and not partition_source_schedules:
        raise ValueError("single intervals require schedule partition")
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
        ordinary_root = result/("maps_special_schedule_candidate" if include_special_schedules else "maps_world_interval_candidate" if include_world_intervals else "maps_single_interval_candidate" if include_single_intervals else "maps_ordinary_candidate")
        if partition_source_schedules:
            ordinary_root.mkdir()
        for row in rows:
            name, data, index = selected[(row["map"].casefold(),row["file"])]
            if row["sha256"] != hashlib.sha256(data).hexdigest():
                raise RuntimeError("staged source changed")
            row["source_index"] = index
            if partition_source_schedules:
                ordinary,count,deferred=partition_spawn_rows(data,include_single_intervals,include_world_intervals,include_special_schedules)
                baseline_count=partition_spawn_rows(data)[1] if (include_single_intervals or include_world_intervals) else count
                candidate=ordinary_root/name/row["file"]
                candidate.parent.mkdir(exist_ok=True)
                candidate.write_bytes(ordinary)
                # Independently reinsert the deferred lines at original positions.
                pending={r["line"]:bytes.fromhex(r["original_hex"]) for r in deferred}
                it=iter(candidate.read_bytes().splitlines(keepends=True))
                restored=b"".join(pending[n] if n in pending else next(it)
                    for n in range(1,len(data.splitlines(keepends=True))+1))
                if restored != data or next(it,None) is not None:
                    raise RuntimeError("source schedule partition lost original bytes")
                row["ordinary_candidate_sha256"]=hashlib.sha256(ordinary).hexdigest()
                row["ordinary_rows"]=baseline_count
                row["single_interval_rows"]=count-baseline_count if include_single_intervals else 0
                world_count=partition_spawn_rows(data,False,True)[1] if include_special_schedules else count
                row["world_interval_rows"]=world_count-baseline_count if include_world_intervals else 0
                row["special_schedule_rows"]=count-world_count if include_special_schedules else 0
                row["deferred_rows"]=deferred
        receipt = {"schema":1,"sources":sources,"maps":len(spelling),
                   "files":rows,"missing_by_map":missing,
                   "absence_is_not_deletion":True,"runtime_verified":False}
        if partition_source_schedules:
            receipt["source_schedule_partition"]={
                "original_root":"maps","ordinary_candidate_root":ordinary_root.name,
                "requires_native_source_single_intervals":include_single_intervals,
                "requires_native_source_world_intervals":include_world_intervals,
                "world_interval_rows":sum(r["world_interval_rows"] for r in rows),
                "special_schedule_rows":sum(r["special_schedule_rows"] for r in rows),
                "includes_source_special_schedules":include_special_schedules,
                "single_interval_rows":sum(r["single_interval_rows"] for r in rows),
                "ordinary_rows":sum(r["ordinary_rows"] for r in rows),
                "deferred_count":sum(len(r["deferred_rows"]) for r in rows),
                "affected_files":sum(bool(r["deferred_rows"]) for r in rows),
                "exact_reconstruction_verified":True,
                "candidate_is_not_complete_runtime_content":True}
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
    parser.add_argument("--partition-source-schedules",action="store_true",
                        help="separate ordinary syntax candidates; keep all originals and defer unsupported schedules")
    parser.add_argument("--include-single-intervals",action="store_true",
                        help="include count-one ordinary interval candidates for the opt-in native importer")
    parser.add_argument("--include-world-intervals",action="store_true",
                        help="include ordinary world interval candidates, including packs and collections")
    parser.add_argument("--include-special-schedules",action="store_true",
                        help="include qualified mh/gd schedules, with explicit server clock required at runtime")
    args = parser.parse_args()
    receipt=stage(args.archive,args.out,args.partition_source_schedules,args.include_single_intervals,args.include_world_intervals,args.include_special_schedules)
    print(json.dumps({"maps":receipt["maps"],"files":len(receipt["files"]),
                      "sources":receipt["sources"],
                      "source_schedule_partition":receipt.get("source_schedule_partition")},sort_keys=True))

if __name__ == "__main__":
    main()
