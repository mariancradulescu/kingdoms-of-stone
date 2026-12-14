#!/usr/bin/env python3
"""Convert the same local Metin2 corpus for the existing native client and server.

No downloads, uploads, credentials in reports, or automatic server startup.
Python 3.11+. A completed audit is not certification of game fidelity.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import subprocess as sp
import re
import shlex
import tomllib

ASSET_REVISION=10010
CONTENT_REVISION=10003

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def inventory(root):
    root=Path(root)
    rows=[]
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError(f"symbolic link in corpus: {p.relative_to(root)}")
        if p.is_dir():
            continue
        if not p.is_file():
            raise ValueError(f"nonregular corpus entry: {p.relative_to(root)}")
        rows.append({"path":p.relative_to(root).as_posix(),"bytes":p.stat().st_size,"sha256":digest(p)})
    return rows

def write_json(path,value):
    with path.open("x",encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")

def read_toml(root,rel):
    path=PurePosixPath(rel.lstrip("/"))
    if not path.parts or ".." in path.parts or "\\" in rel:
        raise ValueError("invalid imported reference")
    p=root.joinpath(*path.parts)
    if not p.resolve(strict=True).is_relative_to(root.resolve(strict=True)):
        raise ValueError("imported reference leaves asset directory")
    with p.open("rb") as f:
        return tomllib.load(f)

def identity_set(ids,label):
    if not isinstance(ids,list) or any(type(x) is not int or x<0 for x in ids) or len(set(ids))!=len(ids):
        raise ValueError(f"invalid or duplicate {label} identities")
    return set(ids)

def unique_ids(records,key):
    return identity_set([row[key] for row in records],key)

def difference(a,b):
    return {"both":sorted(a&b),"client_only":sorted(a-b),"server_only":sorted(b-a)}

def numeric_pair(values,label,positive=False):
    if (not isinstance(values,list) or len(values)!=2 or
            any(type(v) not in (int,float) or not math.isfinite(v) or
                (positive and v<=0) for v in values)):
        raise ValueError(f"invalid {label} coordinates or dimensions")
    return values

def close_pair(a,b):
    return all(math.isclose(x,y,abs_tol=0.005,rel_tol=0) for x,y in zip(a,b))

def map_key(name):
    normalized=name.replace("\\","/")
    parts=PurePosixPath(normalized).parts
    if not parts or normalized.startswith("/") or ":" in normalized or "\x00" in normalized or ".." in parts:
        raise ValueError("invalid map identity")
    return "/".join(parts).lower()

def reconcile(assets,graphic,server):
    if (graphic["schema"],graphic["import_revision"],graphic["scope"]) != (1,ASSET_REVISION,"all_discovered"):
        raise ValueError("wrong graphical import revision or scope")
    if (server["schema"],server["content_import_revision"]) != (1,CONTENT_REVISION):
        raise ValueError("wrong server import revision")
    folder=read_toml(assets,"assets.toml")
    if folder["import"]!=ASSET_REVISION:
        raise ValueError("asset manifest revision mismatch")
    converted=server["converted"]
    races=unique_ids(folder.get("player",[]),"race")
    unique_ids(graphic["player_races"],"race")
    if any(type(r["imported"]) is not bool for r in graphic["player_races"]):
        raise ValueError("invalid player import status")
    if races != {r["race"] for r in graphic["player_races"] if r["imported"]}:
        raise ValueError("player report disagrees with imported manifest")
    server_races=unique_ids(converted["races"],"race")
    motion=set()
    for r in converted["races"]:
        speed=r["run_speed"]
        if speed is not None:
            if type(speed) not in (int,float) or not math.isfinite(speed) or speed<=0:
                raise ValueError("invalid reported run speed")
            motion.add(r["race"])
    unique_ids(folder.get("monster",[]),"vnum")
    actors=unique_ids([m for m in folder.get("monster",[]) if m.get("actor")],"vnum")
    if actors!=identity_set(graphic["npc"]["imported_actor_ids"],"graphic monster"):
        raise ValueError("actor report disagrees with imported manifest")
    def table_ids(field,row):
        path=folder.get(field)
        return unique_ids(read_toml(assets,path).get(row,[]),"vnum") if path else set()
    by_name={}
    unplaced=[]
    for entry in folder.get("map",[]):
        path=entry["map"]
        if not path.endswith("/map.toml"):
            raise ValueError("unknown map file identity")
        name=map_key(path[:-len("/map.toml")])
        if entry.get("at") is None:
            unplaced.append(name)
            continue
        data=read_toml(assets,path)
        areas=entry.get("size",data["size"])
        if len(areas)!=2 or not all(type(v) is int and v>0 for v in areas):
            raise ValueError("invalid map area dimensions")
        cell=data["cell"]
        if type(cell) not in (int,float) or not math.isfinite(cell) or cell<=0:
            raise ValueError("invalid map cell size")
        extent=numeric_pair([v*128*cell for v in areas],"client map extent",positive=True)
        base=numeric_pair(entry["at"],"client map origin")
        by_name.setdefault(name,[]).append({"base":base,"size":extent})
    seen=set()
    maps=[]
    for row in converted["maps"]:
        name=map_key(row["name"])
        if name in seen:
            raise ValueError("ambiguous server map identity")
        seen.add(name)
        matches=by_name.get(name,[])
        base=numeric_pair(row["base"],"server map origin")
        extent=numeric_pair(row["size"],"server map extent",positive=True)
        matching=[a for a in matches if close_pair(a["base"],base) and close_pair(a["size"],extent)]
        if name in unplaced:
            state="ambiguous_or_mismatched" if matches or unplaced.count(name)>1 else "unplaced_client_map"
        else:
            state="aligned" if len(matches)==1 and len(matching)==1 else (
                "missing_client_map" if not matches else "ambiguous_or_mismatched")
        maps.append({"name":name,"state":state,"server_base":row["base"],"server_size":row["size"],
                     "client_placements":matches,"walk_mask":row["walk_mask"],"water_mask":row["water_mask"]})
    return {"races":difference(races,motion),"classic_races_without_actor":sorted(set(range(9))-races),
            "classic_races_without_run_speed":sorted(set(range(9))-motion),
            "server_races_without_run_speed":sorted(server_races-motion),
            "monster_actor_ids":difference(actors,identity_set(converted["monster_ids"],"server monster")),
            "item_ids":difference(table_ids("items","item"),identity_set(converted["item_ids"],"server item")),
            "skill_ids":difference(table_ids("skills","skill"),identity_set(converted["skill_ids"],"server skill")),
            "maps":maps,"client_only_maps":sorted(set(by_name)-seen),"unplaced_client_maps":sorted(unplaced),
            "source_conversion_losses":{"graphics_missing":graphic["missing_reference_count"],
                "graphics_failed":graphic["conversion_failure_count"],
                "server":server["conversion_losses"],"spawn":server["spawn_conversion"]},
            "operator_only_tables_not_imported":server["operator_only_tables_not_imported"]}


MT2009_GROUP_PROFILE = "mt2009_2_12_loader_v1"

def group_packs(raw, encoding="utf-8-sig", source_profile=None, audit=None):
    """Read the classic server group.txt grammar; reject unsupported variants.

    Names are metadata only; group and mob IDs and member order are retained.
    group_group.txt weighted selections are not equivalent to a pack.
    """
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError("group table exceeds input size limit")
    if source_profile not in (None, MT2009_GROUP_PROFILE) or (source_profile and audit is None):
        raise ValueError("unsupported source profile or missing audit")
    groups, seen, current, state = [], set(), None, "group"

    def number(token, maximum=4294967295):
        if not re.fullmatch(r"[0-9]{1,10}", token):
            raise ValueError("expected positive decimal integer")
        value = int(token)
        if not 1 <= value <= maximum:
            raise ValueError("numeric identity outside supported range")
        return value

    for lineno, line in enumerate(raw.decode(encoding).splitlines(), 1):
        try:
            if not line.strip() or line.lstrip().startswith(("#", "//")):
                continue
            words = shlex.split(line, comments=True, posix=True)
            if not words:
                continue
            key = words[0].lower()
            if state == "group":
                if key != "group" or len(words) not in (2, 3) or not words[1]:
                    raise ValueError("expected Group name")
                if len(words) == 3 and words[2] != "{":
                    raise ValueError("unsupported group header")
                current = {"number": None, "leader": None, "members": []}
                state = "body" if len(words) == 3 else "brace"
            elif state == "brace":
                if words != ["{"]:
                    raise ValueError("expected opening brace")
                state = "body"
            elif words == ["}"]:
                if current["number"] is None or current["leader"] is None:
                    raise ValueError("group requires Vnum and Leader")
                if current["number"] in seen:
                    if source_profile is None:
                        raise ValueError("duplicate group number")
                    audit.setdefault("shadowed_groups", []).append(current)
                else:
                    seen.add(current["number"])
                    groups.append(current)
                state = "group"
            elif key == "vnum" and len(words) == 2 and current["number"] is None:
                current["number"] = number(words[1])
            elif key == "leader" and len(words) == 3 and current["leader"] is None:
                current["leader"] = number(words[2], 65535)
            elif len(words) == 3 and key == str(len(current["members"]) + 1):
                current["members"].append(number(words[2], 65535))
            else:
                raise ValueError("unsupported, duplicate or out-of-order group field")
        except ValueError as exc:
            raise ValueError(f"group.txt line {lineno}: {exc}") from exc
    if state != "group" or not groups:
        raise ValueError("incomplete or empty group table")
    lines = ["format = 1"]
    for group in groups:
        members = ", ".join("{ monster = %d, count = 1 }" % n for n in group["members"])
        lines += ["", "[[pack]]", "number = %d" % group["number"],
                  "leader = %d" % group["leader"], "members = [" + members + "]"]
    result = "\n".join(lines) + "\n"
    if len(result.encode("utf-8")) > 32 * 1024 * 1024:
        raise ValueError("converted packs exceed server file limit")
    # Independent parse verifies exact numeric semantics before writing.
    parsed = tomllib.loads(result)["pack"]
    restored = [{"number": p["number"], "leader": p["leader"],
                 "members": [m["monster"] for m in p["members"]]} for p in parsed]
    if restored != groups:
        raise ValueError("group conversion readback mismatch")
    return result, groups


SERVER_SPAWN_NAMES = ("regen.txt", "npc.txt", "boss.txt", "stone.txt")

def server_spawn_inputs(root):
    """Select exact server map names and the four known source files.

    Ignore unrelated server files, never follow symbolic links, and hash every
    selected file. A supplied map replaces client spawns, including an empty
    file. Unprovided categories are reported, not manufactured or filled in.
    """
    if root.is_symlink() or not root.is_dir():
        raise ValueError("expected real server map directory")
    root = root.resolve(strict=True)
    by_map, rows, identities = {}, [], set()
    total = 0
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError("symbolic link in server map directory")
        if p.name not in SERVER_SPAWN_NAMES:
            continue
        if not p.is_file():
            raise ValueError("spawn source is not a regular file")
        rel = p.relative_to(root)
        name = rel.parent.as_posix()
        if name == "." or not re.fullmatch(r"[A-Za-z0-9_./-]{1,128}", name) or ".." in name:
            raise ValueError("invalid or missing server map directory identity")
        ident = (name.casefold(), p.name)
        if ident in identities:
            raise ValueError("case-conflicting server map identity")
        identities.add(ident)
        size = p.stat().st_size
        total += size
        if size > 32*1024*1024 or total > 256*1024*1024:
            raise ValueError("server spawn source exceeds size limits")
        rows.append({"map": name, "file":p.name,"bytes":size,"sha256":digest(p)})
        by_map.setdefault(name, {})[p.name] = p
    if not by_map:
        raise ValueError("no recognized server spawn files")
    if len({n.casefold() for n in by_map}) != len(by_map):
        raise ValueError("case-conflicting server map directories")
    manifest = [{"map": name, "files":[str(files[n]) for n in SERVER_SPAWN_NAMES if n in files]}
                for name, files in sorted(by_map.items())]
    missing = [{"map": name, "missing_files":[n for n in SERVER_SPAWN_NAMES if n not in files]}
               for name, files in sorted(by_map.items())]
    return manifest, rows, missing

def prepare(client,out,openm2,server,group_txt=None,group_encoding="utf-8-sig",server_map_root=None,
            group_group_txt=None,collection_policy=None,group_source_profile=None,source_single_intervals=False,source_world_intervals=False):
    client=client.resolve(strict=True)
    openm2=openm2.resolve(strict=True)
    server=server.resolve(strict=True)
    out=out.resolve()
    if not client.is_dir() or out.is_relative_to(client) or client.is_relative_to(out):
        raise ValueError("input and new output must be separate directories")
    if out.exists():
        raise FileExistsError("output must be new; no overwrite")
    if not (client/"pack").is_dir():
        raise ValueError("expected local Metin2 client pack directory")
    source_before=inventory(client)
    if not source_before:
        raise ValueError("empty source")
    binaries={"openm2":digest(openm2),"openm2_server":digest(server)}
    group_data = None
    if group_source_profile and group_txt is None:
        raise ValueError("group source profile requires group.txt")
    if group_txt is not None:
        if group_txt.is_symlink():
            raise ValueError("group table must not be a symlink")
        group_txt = group_txt.resolve(strict=True)
        if not group_txt.is_file() or group_txt.is_relative_to(out):
            raise ValueError("group table must be a regular file outside output")
        if group_txt.stat().st_size > 32 * 1024 * 1024:
            raise ValueError("group table exceeds input size limit")
        raw = group_txt.read_bytes()
        group_audit = {}
        packs, groups = group_packs(raw, group_encoding, group_source_profile, group_audit)
        group_data = {"source_sha256": hashlib.sha256(raw).hexdigest(),
                      "source_bytes": len(raw), "encoding": group_encoding,
                      "packs": len(groups), "members": sum(len(g["members"]) for g in groups),
                      "source_labels_not_used_by_target": True,
                      "group_group_supported": False,
                      "source_profile":group_source_profile,"source_audit":group_audit}
    collection_data = None
    if (group_group_txt is None) != (collection_policy is None):
        raise ValueError("group_group.txt requires an explicit collection policy")
    if group_group_txt is not None:
        if group_data is None:
            raise ValueError("group_group.txt requires group.txt")
        if __package__:
            from .convert_group_collections import parse_collections, source
        else:
            from convert_group_collections import parse_collections, source
        if group_group_txt.is_symlink():
            raise ValueError("collection source must not be a symbolic link")
        group_group_txt = group_group_txt.resolve(strict=True)
        if group_group_txt.is_relative_to(out) or group_group_txt == group_txt:
            raise ValueError("collection source must be distinct and outside output")
        collection_raw = source(group_group_txt)
        collection_audit = {}
        collections = parse_collections(collection_raw,{g["number"] for g in groups},
                                        collection_policy,group_encoding,group_source_profile,collection_audit)
        collection_data = {"source_sha256":hashlib.sha256(collection_raw).hexdigest(),
            "source_bytes":len(collection_raw),"policy":collection_policy,
            "encoding":group_encoding,"definitions":len(collections),
            "choices":sum(len(c["choices"]) for c in collections),
            "source_labels_not_used_by_target":True,"official_fidelity_verified":False,
            "source_profile":group_source_profile,"source_audit":collection_audit}
        group_data["group_group_supported"] = True
    if source_single_intervals and source_world_intervals:
        raise ValueError("choose one source interval mode")
    if (source_single_intervals or source_world_intervals) and server_map_root is None:
        raise ValueError("source intervals require explicit server map root")
    spawn_inputs = None
    if server_map_root is not None:
        if server_map_root.is_symlink():
            raise ValueError("server map root must not be a symbolic link")
        server_map_root = server_map_root.resolve(strict=True)
        for other in (client, out):
            if server_map_root.is_relative_to(other) or other.is_relative_to(server_map_root):
                raise ValueError("server map root, client and output must be separate")
        spawn_inputs, spawn_rows, spawn_missing = server_spawn_inputs(server_map_root)
    out.mkdir()
    write_json(out/"source-manifest.json",source_before)
    manifest={"schema":1,"official_fidelity_verified":False,"reference_version_verified":False,
              "playability_verified":False,"binaries":binaries,"source_files":len(source_before),
              "source_bytes":sum(row["bytes"] for row in source_before),"steps":{}}
    def run(name,command):
        with (out/(name+".log")).open("xb") as log:
            result=sp.run([str(x) for x in command],stdout=log,stderr=sp.STDOUT,check=False)
        manifest["steps"][name]=result.returncode
        return result.returncode==0
    try:
        if group_data is not None:
            (out/"content").mkdir()
            pack_path = out/"content/packs.toml"
            with pack_path.open("x", encoding="utf-8", newline="\n") as f:
                f.write(packs)
            group_data["packs_sha256"] = digest(pack_path)
            manifest["server_group_table"] = group_data
        extra = []
        if collection_data is not None:
            collection_path = out/"collections.json"
            write_json(collection_path,collections)
            collection_data["normalized_sha256"] = digest(collection_path)
            manifest["server_group_collections"] = collection_data
            extra.extend(["--group-collections",collection_path])
        if spawn_inputs is not None:
            spawn_manifest = out/"server-spawn-manifest.json"
            write_json(spawn_manifest,spawn_inputs)
            spawn_hash = digest(spawn_manifest)
            manifest["server_map_sources"] = {"files":spawn_rows,"missing_by_map":spawn_missing,
                "mode":"replace_client_spawns_for_supplied_maps"}
            extra.extend(["--server-spawn-manifest",spawn_manifest])
            if source_single_intervals:
                extra.append("--source-single-intervals")
            if source_world_intervals:
                extra.append("--source-world-intervals")
            manifest["server_map_sources"]["source_single_intervals"]=source_single_intervals
            manifest["server_map_sources"]["source_world_intervals"]=source_world_intervals
        # Both independent imports execute even if one fails. Do not start
        # any server or install anything onto a device automatically.
        g=run("assets-import",[openm2,"assets","import","--client",client,"--out",out/"assets",
              "--preserve-effect-sources","--coverage-report",out/"graphics.json"])
        s=run("content-import",[openm2,"content","import","--client",client,"--out",out/"content",
              "--coverage-report",out/"server.json",*extra])
        if g:
            run("assets-current",[openm2,"assets","current",out/"assets"])
            run("assets-check",[openm2,"assets","check",out/"assets"])
        if s:
            run("content-current",[openm2,"content","current",out/"content"])
            run("content-check",[server,"content","check",out/"content"])
        manifest["source_unchanged"]=inventory(client)==source_before
        manifest["binaries_unchanged"]=binaries=={"openm2":digest(openm2),"openm2_server":digest(server)}
        if group_data is not None:
            group_data["source_unchanged"] = digest(group_txt) == group_data["source_sha256"]
            group_data["packs_unchanged"] = digest(pack_path) == group_data["packs_sha256"]
            if not (group_data["source_unchanged"] and group_data["packs_unchanged"]):
                raise RuntimeError("group source or converted packs changed during import")
        if collection_data is not None:
            collection_data["source_unchanged"] = digest(group_group_txt) == collection_data["source_sha256"]
            collection_data["normalized_unchanged"] = digest(collection_path) == collection_data["normalized_sha256"]
            if not (collection_data["source_unchanged"] and collection_data["normalized_unchanged"]):
                raise RuntimeError("group collection source or normalized definitions changed")
            if s:
                conversion = json.loads((out/"server.json").read_text(encoding="utf-8"))["spawn_conversion"]
                if conversion["collection_definitions"] != len(collections):
                    raise RuntimeError("native collection definition count mismatch")
                known = {c["number"]:c for c in collections}
                imported_spawns = out/"content/spawns/imported.toml"
                rows = tomllib.loads(imported_spawns.read_text(encoding="utf-8")).get("group",[]) if imported_spawns.exists() else []
                observed = [r["collection"] for r in rows if "collection" in r]
                if len(observed) != conversion["converted_collection_groups"] or any(
                    not isinstance(c,dict) or known.get(c.get("number")) != c for c in observed):
                    raise RuntimeError("native collection choice readback mismatch")
                collection_data["converted_spawn_rows"] = len(observed)
                collection_data["source_selection_verified"] = True
        if spawn_inputs is not None:
            spawn_info = manifest["server_map_sources"]
            spawn_info["source_unchanged"] = server_spawn_inputs(server_map_root) == (spawn_inputs,spawn_rows,spawn_missing)
            spawn_info["manifest_unchanged"] = digest(spawn_manifest) == spawn_hash
            if not (spawn_info["source_unchanged"] and spawn_info["manifest_unchanged"]):
                raise RuntimeError("server spawn inputs changed during import")
            if s:
                conversion = json.loads((out/"server.json").read_text(encoding="utf-8"))["spawn_conversion"]
                expected = {e["map"]:[Path(p).name for p in e["files"]] for e in spawn_inputs}
                actual = {e["map"]:e["files"] for e in conversion["server_spawn_sources"]}
                if expected != actual or set(expected) & set(conversion["client_spawn_maps"]):
                    raise RuntimeError("server spawn source readback mismatch")
                spawn_info["source_selection_verified"] = True
        if not (manifest["source_unchanged"] and manifest["binaries_unchanged"]):
            raise RuntimeError("source or executable changed during import")
        if g and s:
            graphics=json.loads((out/"graphics.json").read_text(encoding="utf-8"))
            content=json.loads((out/"server.json").read_text(encoding="utf-8"))
            report=reconcile(out/"assets",graphics,content)
            write_json(out/"reconciliation.json",report)
            manifest["reconciliation_completed"]=True
        else:
            manifest["reconciliation_completed"]=False
        manifest["commands_succeeded"]=all(v==0 for v in manifest["steps"].values())
        return manifest["commands_succeeded"] and manifest["reconciliation_completed"]
    except Exception as e:
        manifest["error"]=str(e)
        raise
    finally:
        write_json(out/"result.json",manifest)


def prepare_modern_visual(client,out,openm2,exporter,layout):
    """Run the same VFS source through lossless intake and modern graphics.
    Explicitly not a playable paired corpus: modern server mapping is open.
    """
    if layout!="26.2.9":
        raise ValueError("unqualified modern visual layout")
    if __package__:
        from .prepare_modern_proto import prepare as preserve
    else:
        from prepare_modern_proto import prepare as preserve
    client=client.resolve(strict=True)
    openm2=openm2.resolve(strict=True)
    exporter=exporter.resolve(strict=True)
    out=out.resolve()
    if out.exists() or not (client/"pack").is_dir() or out.is_relative_to(client) or client.is_relative_to(out):
        raise ValueError("expected separate local client and new output")
    before=inventory(client)
    binaries={"openm2":digest(openm2),"modern_exporter":digest(exporter)}
    out.mkdir()
    write_json(out/"source-manifest.json",before)
    report={"schema":1,"mode":"modern_visual_and_lossless_intake",
            "source_layout":layout,"binaries":binaries,"steps":{},
            "official_fidelity_verified":False,"reference_version_verified":False,
            "playability_verified":False,"server_mapping_verified":False,
            "server_import_status":"blocked_modern_gameplay_mapping_not_qualified",
            "reconciliation_completed":False,"visual_intake_completed":False}
    def run(name,command):
        with (out/(name+".log")).open("xb") as log:
            result=sp.run([str(x) for x in command],stdout=log,stderr=sp.STDOUT,check=False)
        report["steps"][name]=result.returncode
        return result.returncode==0
    try:
        # Never pass modern records to the classic server importer.
        e=run("modern-export",[exporter,client,out/"clear"])
        if e:
            preserved=preserve(out/"clear/item.clear",out/"clear/mob.clear",out/"modern-records",layout)
            report["lossless_intake"]=preserved
        g=run("assets-import",[openm2,"assets","import","--client",client,"--out",out/"assets",
              "--preserve-effect-sources","--coverage-report",out/"graphics.json",
              "--modern-item-layout",layout,"--modern-mob-layout",layout])
        if g:
            run("assets-current",[openm2,"assets","current",out/"assets"])
            run("assets-check",[openm2,"assets","check",out/"assets"])
        if e and g:
            graphics=json.loads((out/"graphics.json").read_text(encoding="utf-8"))
            if (graphics["schema"],graphics["import_revision"],graphics["scope"])!=(1,ASSET_REVISION,"all_discovered"):
                raise ValueError("wrong graphical import revision or scope")
            folder=read_toml(out/"assets","assets.toml")
            if folder["import"]!=ASSET_REVISION:
                raise ValueError("asset manifest revision mismatch")
            def preserved_ids(filename):
                with (out/"modern-records"/filename).open(encoding="utf-8") as f:
                    return identity_set([json.loads(line)["vnum"] for line in f],filename)
            items=preserved_ids("items.jsonl")
            mobs=preserved_ids("mobs.jsonl")
            ig=graphics["modern_item_catalog"]
            mg=graphics["modern_mob_catalog"]
            for cat,ids in ((ig,items),(mg,mobs)):
                if cat["layout"]!=layout or cat["metadata_only"] is not True or identity_set(cat["source_ids"],"catalog")!=ids:
                    raise RuntimeError("modern graphics and exact record identities disagree")
            item_ids=unique_ids(read_toml(out/"assets",folder["items"]).get("item",[]),"vnum")
            represented=identity_set(ig["represented_ids"],"represented item")
            withheld=identity_set(ig["unsupported_size_ids"],"withheld item")
            if item_ids!=represented or represented&withheld or represented|withheld!=items:
                raise RuntimeError("modern item identity partition mismatch")
            monster_ids=unique_ids(folder.get("monster",[]),"vnum")
            actors=unique_ids([m for m in folder.get("monster",[]) if m.get("actor")],"vnum")
            if not mobs<=monster_ids or actors!=identity_set(graphics["npc"]["imported_actor_ids"],"actor"):
                raise RuntimeError("modern monster manifest mismatch")
            actor_ids=identity_set(mg["actor_ids"],"catalog actor")
            missing=identity_set(mg["missing_actor_ids"],"missing catalog actor")
            if actor_ids!=mobs&actors or missing!=mobs-actors:
                raise RuntimeError("modern monster identity partition mismatch")
            write_json(out/"modern-visual-reconciliation.json",{
                "layout":layout,"items_preserved":sorted(items),"items_visual":sorted(item_ids),
                "items_withheld":sorted(withheld),"mobs_preserved":sorted(mobs),
                "mobs_with_actors":sorted(actor_ids),"mobs_missing_actors":sorted(missing),
                "extra_graphic_monsters":sorted(monster_ids-mobs),
                "lossless_records_verified":True,"visual_metadata_verified":True,
                "server_mapping_verified":False,"reference_fidelity_verified":False})
            report["visual_intake_completed"]=True
        report["source_unchanged"]=before==inventory(client)
        report["binaries_unchanged"]=binaries=={"openm2":digest(openm2),"modern_exporter":digest(exporter)}
        if not (report["source_unchanged"] and report["binaries_unchanged"]):
            raise RuntimeError("source or executable changed during modern import")
        report["commands_succeeded"]=all(v==0 for v in report["steps"].values())
        # A partial visual/metadata intake must never return paired success.
        return False
    except Exception as e:
        report["error"]=str(e)
        raise
    finally:
        write_json(out/"result.json",report)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("client","out","openm2"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--server",type=Path,help="required for classic paired import")
    parser.add_argument("--modern-visual-layout",choices=["26.2.9"],help="partial modern visual and lossless intake, no server mapping")
    parser.add_argument("--modern-exporter",type=Path,help="native modern VFS exporter")
    parser.add_argument("--group-txt", type=Path, help="eligible local server group.txt")
    parser.add_argument("--group-encoding", default="utf-8-sig",
                        help="explicit source encoding, e.g. cp949; no lossy decoding")
    parser.add_argument("--server-map-root",type=Path,
                        help="local server map folders named exactly as the client atlas")
    parser.add_argument("--group-group-txt",type=Path,help="local server group_group.txt")
    parser.add_argument("--collection-policy",choices=["relative_weight_v1"],
                        help="must be positively established for the source server")
    parser.add_argument("--group-source-profile",choices=[MT2009_GROUP_PROFILE],
                        help="explicit source-specific loader semantics; never inferred")
    parser.add_argument("--source-single-intervals",action="store_true")
    parser.add_argument("--source-world-intervals",action="store_true")
    args=parser.parse_args()
    if args.modern_visual_layout:
        if not args.modern_exporter or any((args.server,args.group_txt,args.server_map_root,args.group_group_txt,args.collection_policy,args.group_source_profile,args.source_single_intervals,args.source_world_intervals)):
            parser.error("modern visual mode requires exporter and no server mapping inputs")
        prepare_modern_visual(args.client,args.out,args.openm2,args.modern_exporter,args.modern_visual_layout)
        print("Modern visual/record reports only; server gameplay mapping remains blocked.")
        return 2
    if not args.server or args.modern_exporter:
        parser.error("classic paired import requires server and no modern exporter")
    passed=prepare(args.client,args.out,args.openm2,args.server,args.group_txt,args.group_encoding,args.server_map_root,
                   args.group_group_txt,args.collection_policy,args.group_source_profile,args.source_single_intervals,args.source_world_intervals)
    print("Local conversion reports written. Review reconciliation and losses; no playability certification.")
    return 0 if passed else 2

if __name__=="__main__":
    raise SystemExit(main())
