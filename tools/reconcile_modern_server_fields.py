#!/usr/bin/env python3
"""Compare exact modern source records to independently supplied native server data.

Use the actual server loader's validated field values. This is a data
reconciliation, not an automatic conversion or an assertion of game semantics.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from collections import Counter

if __package__:
    from .prepare_modern_proto import STRIDES, split_record, typed, u, validate_source, SCHEMA
    from .prepare_reference_corpus import digest, inventory, write_json
else:
    from prepare_modern_proto import STRIDES, split_record, typed, u, validate_source, SCHEMA
    from prepare_reference_corpus import digest, inventory, write_json

ITEM_SCALARS=("type","subtype","size","anti_flags","flags","wear_flags","immune_flags",
              "shop_buy_price","shop_sell_price","refined_vnum","refine_set",
              "alter_to_magic_item_pct","gain_socket_pct","specular")
MOB_SCALARS=("type","rank","battle_type","level","max_hp","def","exp","str","dex","con","iq")

def read_records(path,table):
    size=validate_source(path,table)
    h=hashlib.sha256()
    rows={}
    with path.open("rb") as f:
        for _ in range(size//STRIDES[table]):
            raw=f.read(STRIDES[table])
            h.update(raw)
            fields=split_record(table,raw)
            vnum=u(fields,"vnum")
            if not vnum or vnum in rows:
                raise ValueError("zero or duplicate modern source identity")
            if table=="ItemTable" and vnum+u(fields,"vnum_range")>0xffffffff:
                raise ValueError("item identity range overflow")
            rows[vnum]=fields
        if f.read(1):
            raise ValueError("source grew")
    if digest(path)!=h.hexdigest():
        raise ValueError("source changed")
    return rows,h.hexdigest()

def native_index(rows):
    if not isinstance(rows,list):
        raise ValueError("invalid native catalog")
    result={}
    for row in rows:
        vnum=row["vnum"]
        if type(vnum) is not int or vnum<=0 or vnum in result:
            raise ValueError("invalid native identity")
        result[vnum]=row
    return result

def compare_record(table,source,native):
    vals=typed(table,source)
    compares={}
    covered={"vnum"}
    def check(field,a,b,*fields):
        compares[field]={"source":a,"native":b,"equal":a==b}
        covered.update(fields or (field,))
    for field in ITEM_SCALARS if table=="ItemTable" else MOB_SCALARS:
        check(field,u(source,field),native[field])
    blockers={}
    if table=="ItemTable":
        limits=[list(v) for v in struct.iter_unpack("<Bi",bytes.fromhex(source["limits"]))]
        applies=vals["applies"]
        # The classic model retains nonzero kinds only. Report omitted
        # empty slots separately; do not infer identical rule semantics.
        for key,entries in (("limits",limits),("applies",applies)):
            check(key,[v for v in entries if v[0]],native[key])
            if any(k==0 and v!=0 for k,v in entries):
                blockers[key+"_nonzero_empty_slot"]=True
        check("values_prefix",vals["values"][:6],native["values"][:6],"values")
        check("sockets_prefix",vals["sockets"][:3],native["sockets"][:3],"sockets")
        check("values_full",vals["values"],native["values"],"values")
        check("sockets_full",vals["sockets"],native["sockets"],"sockets")
        blockers.update({"extra_values":vals["values"][6:],"extra_sockets":vals["sockets"][3:],
                         "apply_kinds_above_u8":[v for v in applies if v[0]>255],
                         "declared_vnum_range":vals["vnum_range"],
                         "material67":vals["material67"],"mask_type":vals["mask_type"],
                         "mask_subtype":vals["mask_subtype"]})
    else:
        check("gold",[u(source,"gold_min"),u(source,"gold_max")],native["gold"],"gold_min","gold_max")
        check("damage_range",list(struct.unpack("<2I",bytes.fromhex(source["damage_range"]))),native["damage_range"])
        multiplier=struct.unpack("<f",bytes.fromhex(source["damage_multiply"]))[0]
        # Non-finite raw data is preserved; JSON must remain valid.
        import math
        if math.isfinite(multiplier):
            check("damage_multiply",multiplier,native["damage_multiply"])
        else:
            blockers["nonfinite_damage_multiply"]=source["damage_multiply"]
        for field in ("attack_speed","moving_speed"):
            check(field,int.from_bytes(bytes.fromhex(source[field]),"little",signed=True),native[field])
        blockers.update({"sungma":vals["sungma"],"sungma_exp":vals["sungma_exp"],
                         "ai_flags_words":vals["ai_flags_words"],"resists":vals["resists"],
                         "elements":vals["elements"],"skills":vals["skills"],
                         "hit_range":vals["hit_range"],"scale":vals["scale"]})
    # Includes the raw names and other unqualified fields. Even a zero raw
    # value or a matching number does not establish semantic equivalence.
    unmapped={k:v for k,v in source.items() if k not in covered}
    return {"field_comparison":compares,
            "different_fields":sorted(k for k,v in compares.items() if not v["equal"]),
            "unmapped_source_fields_hex":unmapped,"extended_or_unqualified_values":blockers,
            "semantic_equivalence_verified":False}

def reconcile(table,records,native):
    common=sorted(records.keys()&native.keys())
    rows=[{"vnum":v,**compare_record(table,records[v],native[v])} for v in common]
    return {"source_count":len(records),"native_count":len(native),"matched_identity_count":len(common),
            "source_only":sorted(records.keys()-native.keys()),
            "native_only":sorted(native.keys()-records.keys()),
            "differing_fields":dict(sorted(Counter(f for r in rows for f in r["different_fields"]).items())),
            "matched":rows,"full_mapping_verified":False}

def qualify(item,mob,content,reader,out,layout):
    if layout!=SCHEMA:
        raise ValueError("explicit verified modern source layout required")
    if any(p.is_symlink() for p in (item,mob,content,reader)):
        raise ValueError("symbolic link input")
    item,mob,content,reader=(p.resolve(strict=True) for p in (item,mob,content,reader))
    out=out.resolve()
    if out.exists() or not content.is_dir() or out.is_relative_to(content) or content.is_relative_to(out):
        raise ValueError("new separate output required")
    if item==mob or any(p.is_relative_to(out) or p.is_relative_to(content) for p in (item,mob,reader)):
        raise ValueError("separate source files and reader required")
    base=inventory(content)
    if any(r["bytes"]>32*1024*1024 for r in base) or sum(r["bytes"] for r in base)>256*1024*1024:
        raise ValueError("server content exceeds loader limits")
    items,ih=read_records(item,"ItemTable")
    mobs,mh=read_records(mob,"MobTable")
    binary=digest(reader)
    out.mkdir()
    report={"schema":1,"source_layout":layout,"source_sha256":{"items":ih,"mobs":mh},
            "native_content_sha256":base,"reader_sha256":binary,"complete":False,
            "server_started":False,"modern_gameplay_verified":False,
            "reference_fidelity_verified":False}
    try:
        # The native executable uses m2_server::content::load_dir; no
        # manually reinterpreted TOML defaults and no actual server startup.
        result=subprocess.run([str(reader),str(content)],capture_output=True,check=False)
        (out/"native-reader.log").write_bytes(result.stderr)
        if result.returncode:
            raise RuntimeError("actual native server loader rejected content")
        catalog=json.loads(result.stdout)
        if catalog["schema"]!=1 or catalog["native_content_validated"] is not True or catalog["server_started"] is not False:
            raise RuntimeError("unexpected native catalog result")
        report["source_apply_kind_limit"]=catalog["source_apply_kind_limit"]
        report["runtime_wide_apply_blocker"]=catalog["runtime_wide_apply_blocker"]
        report["runtime_extended_template_blocker"]=catalog["runtime_extended_template_blocker"]
        report["template_value_capacity"]=catalog["template_value_capacity"]
        report["template_socket_capacity"]=catalog["template_socket_capacity"]
        write_json(out/"native-catalog.json",catalog)
        report["items"]=reconcile("ItemTable",items,native_index(catalog["items"]))
        report["mobs"]=reconcile("MobTable",mobs,native_index(catalog["mobs"]))
        report["source_monsters_above_native_limit"]=sorted(v for v in mobs if v>catalog["monster_vnum_limit"])
        report["source_items_above_native_size_limit"]=sorted(v for v,r in items.items() if u(r,"size")>catalog["item_size_limit"])
        report["inputs_unchanged"]=(inventory(content)==base and digest(item)==ih and digest(mob)==mh and digest(reader)==binary)
        if not report["inputs_unchanged"]:
            raise RuntimeError("input changed during reconciliation")
        report["complete"]=True
        return report
    except Exception as e:
        report["error"]=str(e)
        raise
    finally:
        write_json(out/"result.json",report)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("item-clear","mob-clear","content","reader","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--source-layout",choices=[SCHEMA],required=True)
    a=p.parse_args()
    qualify(a.item_clear,a.mob_clear,a.content,a.reader,a.out,a.source_layout)
    print("KOS_MODERN_NATIVE_SERVER_FIELD_RECONCILIATION_PASS")
if __name__=="__main__":
    main()
