#!/usr/bin/env python3
"""Compare two local, explicitly versioned complementary-corpus selections.

Uses the actual PR66 selection manifests; no download or automatic version
inference. Reports changed and missing resources and provenance changes.
Never declares gameplay or version parity from bytes alone.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
from collections import Counter
if __package__:
    from .assemble_reference_sources import game_name, unique_object
else:
    from assemble_reference_sources import game_name, unique_object

MAX_MANIFEST=256*1024*1024
MAX_ROWS=300000

def revision(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}",value):
        raise ValueError("explicit numeric reference version required")
    parts=tuple(map(int,value.split(".")))
    if ".".join(map(str,parts))!=value:
        raise ValueError("noncanonical version")
    return parts

def digest(value):
    return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value) is not None

def load(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_MANIFEST:
        raise ValueError("expected bounded regular local manifest")
    raw=path.read_bytes()
    if len(raw)>MAX_MANIFEST:
        raise ValueError("manifest exceeded size limit")
    obj=json.loads(raw,object_pairs_hook=unique_object)
    return obj,hashlib.sha256(raw).hexdigest()

def select(obj):
    if not isinstance(obj,dict) or obj.get("schema")!=1:
        raise ValueError("unexpected selection manifest schema")
    sources=obj.get("sources")
    rows=obj.get("selected")
    if not isinstance(sources,dict) or not sources or not isinstance(rows,list) or not 0<len(rows)<=MAX_ROWS:
        raise ValueError("invalid source inventory")
    for sid,source in sources.items():
        if not isinstance(source,dict) or source.get("id")!=sid or any(
            not isinstance(source.get(k),str) or not source[k].strip()
            for k in ("version","provenance","permission")):
            raise ValueError("missing source provenance")
    def record(row,name=None):
        if not isinstance(row,dict):
            raise ValueError("invalid selected row")
        path=row.get("game_path")
        if not isinstance(path,str) or game_name(path)!=path or (name is not None and name!=path):
            raise ValueError("invalid selected identity")
        sid=row.get("source")
        if not isinstance(sid,str) or sid not in sources or not digest(row.get("sha256")):
            raise ValueError("unknown source or invalid hash")
        size=row.get("bytes")
        if type(size) is not int or size<0:
            raise ValueError("invalid byte length")
        rel=row.get("path")
        if not isinstance(rel,str) or not rel or rel.startswith("/") or "\\" in rel or ":" in rel or any(x in ("",".","..") for x in rel.split("/")):
            raise ValueError("invalid source relative path")
        return {"source":sid,"source_version":sources[sid]["version"],"path":rel,
                "bytes":size,"sha256":row["sha256"],
                "provenance":sources[sid]["provenance"],"permission":sources[sid]["permission"]}
    index={}
    for row in rows:
        rec=record(row)
        name=row["game_path"]
        if name in index:
            raise ValueError("duplicate selected identity")
        alternatives=row.get("alternatives")
        if not isinstance(alternatives,list) or not alternatives or len(alternatives)>len(sources):
            raise ValueError("invalid source alternatives")
        options=[record(a,name) for a in alternatives]
        if len({a["source"] for a in options})!=len(options) or rec not in options:
            raise ValueError("ambiguous alternatives or selection absent")
        index[name]={"selected":rec,"alternatives":sorted(options,key=lambda a:a["source"])}
    loc=obj.get("locale")
    if not isinstance(loc,dict):
        raise ValueError("missing locale selection")
    locale=record({**loc,"game_path":"locale.cfg"})
    return index,locale

def domain(name):
    leaf=name.rsplit("/",1)[-1]
    if leaf in ("mob_proto","item_proto","skilltable.txt","skilldesc.txt"):
        return "gameplay_tables"
    if leaf in ("regen.txt","npc.txt","boss.txt","stone.txt","group.txt","group_group.txt"):
        return "server_spawn_tables"
    if leaf in ("atlasinfo.txt","setting.txt","height.raw","attr.atr","areadata.txt","water.wtr","tile.raw"):
        return "world_maps"
    ext=Path(leaf).suffix
    return {
        ".gr2":"models_animations",".msm":"actors",".msa":"actors",
        ".mse":"effects",".mde":"effects",".msf":"effects",
        ".spt":"vegetation",".dds":"textures",".tga":"textures",
        ".jpg":"textures",".png":"textures",".wav":"audio",".mp3":"audio",
        ".py":"scripts_ui",".lua":"scripts_quests",
    }.get(ext,"other")

def identity(row):
    rec=row["selected"]
    return rec["sha256"],rec["bytes"]

def compare(old,new,old_version,new_version,refresh_same_reference=False):
    a,b=revision(old_version),revision(new_version)
    if b<a or (a==b and not refresh_same_reference):
        raise ValueError("new reference must be newer or explicitly refreshed")
    if refresh_same_reference and a!=b:
        raise ValueError("same-reference refresh requires equal version labels")
    before,old_locale=select(old)
    after,new_locale=select(new)
    changes=[]
    counts=Counter()
    by_domain={}
    for path in sorted(before.keys()|after.keys()):
        a=before.get(path);b=after.get(path)
        if a is None:
            state="added"
        elif b is None:
            state="absent_in_new_selection"
        elif identity(a)!=identity(b):
            state="bytes_changed"
        elif a!=b:
            state="provenance_changed"
        else:
            state="unchanged"
        counts[state]+=1
        d=domain(path)
        by_domain.setdefault(d,Counter())[state]+=1
        if state!="unchanged":
            changes.append({"game_path":path,"domain":d,"state":state,"before":a,"after":b})
    locale_state=("bytes_changed" if (old_locale["sha256"],old_locale["bytes"])!=(new_locale["sha256"],new_locale["bytes"])
                  else "provenance_changed" if old_locale!=new_locale else "unchanged")
    return {"schema":1,"old_reference_label":old_version,"new_reference_label":new_version,
            "labels_operator_declared":True,"same_reference_refresh":refresh_same_reference,
            "official_version_verified":False,
            "reference_fidelity_verified":False,"runtime_verified":False,
            "absence_is_not_confirmed_official_removal":True,
            "old_count":len(before),"new_count":len(after),
            "counts":dict(sorted(counts.items())),
            "domains":{d:dict(sorted(c.items())) for d,c in sorted(by_domain.items())},
            "locale":{"state":locale_state,"before":old_locale,"after":new_locale},
            "changes":changes}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--old",type=Path,required=True)
    p.add_argument("--new",type=Path,required=True)
    p.add_argument("--old-version",required=True)
    p.add_argument("--new-version",required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--refresh-same-reference",action="store_true",
                   help="incorporate newly available source data for the current official target")
    args=p.parse_args()
    old,a=load(args.old);new,b=load(args.new)
    report=compare(old,new,args.old_version,args.new_version,args.refresh_same_reference)
    report["old_manifest_sha256"]=a;report["new_manifest_sha256"]=b
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
