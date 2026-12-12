#!/usr/bin/env python3
"""Project eligible Go Metin2 item-template refine_info onto native upgrades.

Schema reference: MikelCalvo/go-metin2-server bced45fd3b6118581a0b94113d487c78d1b5fe5d
(internal/itemstore/store.go, MIT). Only the representable subset is accepted.
No item identities, recipes, chances, smiths or failure policies are fabricated.
"""
import argparse
import json
from pathlib import Path
import tempfile
import tomllib

if __package__:
    from .assemble_reference_sources import unique_object
    from .prepare_reference_corpus import digest, write_json
    from .qualify_operator_content import qualify
else:
    from assemble_reference_sources import unique_object
    from prepare_reference_corpus import digest, write_json
    from qualify_operator_content import qualify

SOURCE_REVISION="bced45fd3b6118581a0b94113d487c78d1b5fe5d"

def number(value,lo,hi,label):
    if type(value) is not int or not lo<=value<=hi:
        raise ValueError("invalid or unrepresentable "+label)
    return value

def index(rows):
    if not isinstance(rows,list):
        raise ValueError("expected item rows")
    result={}
    for row in rows:
        v=number(row["vnum"],1,0xffffffff,"item identity")
        if v in result:
            raise ValueError("duplicate item identity")
        result[v]=row
    return result

def convert(snapshot,native,smith,mode):
    if set(snapshot)!={"templates"} or mode not in ("destroyed","down","kept"):
        raise ValueError("invalid source snapshot or smith failure mode")
    number(smith,1,0xffffffff,"smith")
    source=index(snapshot["templates"])
    items=index(native["item"])
    sets={}
    selected={}
    for v,row in sorted(source.items()):
        r=row.get("refine_info")
        if r is None:
            continue
        if row.get("refineable") is not True or not isinstance(r,dict):
            raise ValueError("recipe without source refineable flag")
        if set(r)-{"result_vnum","cost","probability","keep_on_fail","fail_result_vnum","materials"}:
            raise ValueError("unknown recipe fields")
        dst=number(r["result_vnum"],1,0xffffffff,"result identity")
        gold=number(r["cost"],0,2_000_000_000,"gold cost")
        chance=number(r["probability"],1,100,"success probability")
        if v==dst or v not in items or dst not in items or dst not in source:
            raise ValueError("source/result item missing or self-referential")
        item=items[v]
        if item.get("upgrade")!=dst:
            raise ValueError("native upgrade target disagrees with source")
        sid=number(item.get("upgrade_set"),1,65535,"native upgrade set")
        keep=r.get("keep_on_fail",False)
        if type(keep) is not bool:
            raise ValueError("invalid keep_on_fail")
        fail=number(r.get("fail_result_vnum",0),0,0xffffffff,"failure identity")
        if keep and fail or chance==100 and (keep or fail) or fail in (v,dst):
            raise ValueError("inconsistent source failure recipe")
        actual="kept" if keep else "down" if fail else "destroyed"
        if chance<100 and actual!=mode:
            raise ValueError("source failure mode differs from explicit smith mode")
        if fail:
            previous=sorted(k for k,t in items.items() if k!=v and t.get("upgrade")==v)
            if fail not in source or not previous or previous[0]!=fail:
                raise ValueError("native downgrade would differ from exact failure identity")
        materials=r.get("materials",[])
        if not isinstance(materials,list) or len(materials)>4:
            raise ValueError("native material slot capacity exceeded")
        costs={}
        for m in materials:
            if set(m)!={"vnum","count"}:
                raise ValueError("invalid material row")
            mid=number(m["vnum"],2,0xffffffff,"material identity")
            count=number(m["count"],1,65535,"material count")
            if mid in costs or mid not in items or mid not in source:
                raise ValueError("duplicate or missing material")
            costs[mid]=count
        recipe={"set":sid,"chance":chance,"gold":gold,
                "items":[{"item":k,"count":n} for k,n in sorted(costs.items())]}
        if sid in sets and sets[sid]!=recipe:
            raise ValueError("conflicting recipes share native set identity")
        sets[sid]=recipe
        selected[v]={"source_vnum":v,"result_vnum":dst,"failure_mode":actual,
                     "failure_vnum":fail,"native_set":sid}
    if not selected or len(sets)>4096:
        raise ValueError("no compatible recipes or too many sets")
    # A set activates every native item referring to it. Never implicitly
    # enable an unqualified recipe just because it has the same set number.
    for v,row in items.items():
        if row.get("upgrade_set") in sets and row.get("upgrade",0) not in (0,v):
            if v not in selected:
                raise ValueError("unqualified native item shares selected set")
    lines=["format = 1","","[[smith]]",f"npc = {smith}",f'on_fail = "{mode}"']
    for sid,recipe in sorted(sets.items()):
        materials=", ".join("{ item = %d, count = %d }"%(m["item"],m["count"]) for m in recipe["items"])
        lines+=["","[[set]]",f"set = {sid}",f'chance = {recipe["chance"]}',
                f'gold = {recipe["gold"]}',"items = ["+materials+"]"]
    output="\n".join(lines)+"\n"
    check=tomllib.loads(output)
    if check["set"]!=[sets[sid] for sid in sorted(sets)] or check["smith"]!=[{"npc":smith,"on_fail":mode}]:
        raise RuntimeError("native table serialization mismatch")
    return output,{"source_revision":SOURCE_REVISION,"recipes":list(selected.values()),
                   "sets":len(sets),"source_items":len(source),"smith":smith,"smith_failure":mode,
                   "reference_version_verified":False,"source_rights_verified":False,
                   "runtime_verified":False,"unconverted_other_template_fields":True}

def prepare(snapshot,content,out,server,smith,mode,provenance):
    if not provenance.strip():
        raise ValueError("source provenance required")
    if snapshot.is_symlink() or not snapshot.is_file() or snapshot.stat().st_size>32*1024*1024:
        raise ValueError("invalid local snapshot")
    source_hash=digest(snapshot)
    item_path=content/"items.toml"
    item_hash=digest(item_path)
    if out.exists():
        raise FileExistsError(out)
    data=json.loads(snapshot.read_text(encoding="utf-8"),object_pairs_hook=unique_object)
    native=tomllib.loads(item_path.read_text(encoding="utf-8"))
    output,report=convert(data,native,smith,mode)
    with tempfile.TemporaryDirectory() as temp:
        supp=Path(temp)
        (supp/"upgrades.toml").write_text(output,encoding="utf-8")
        accepted=qualify(content,supp,out,server)
    report.update(source_sha256=source_hash,items_sha256=item_hash,declared_provenance=provenance,
                  native_content_accepted=accepted,
                  source_unchanged=digest(snapshot)==source_hash and digest(item_path)==item_hash)
    write_json(out/"refine-source.json",report)
    return accepted and report["source_unchanged"]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("snapshot","content","out","server"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--smith",type=int,required=True)
    p.add_argument("--mode",choices=("destroyed","down","kept"),required=True)
    p.add_argument("--provenance",required=True)
    a=p.parse_args()
    return 0 if prepare(a.snapshot,a.content,a.out,a.server,a.smith,a.mode,a.provenance) else 2

if __name__=="__main__":
    raise SystemExit(main())
