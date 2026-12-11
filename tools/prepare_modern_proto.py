#!/usr/bin/env python3
"""Lossless local intake of already-decoded 26.2.9 Metin2 proto record payloads.

Source: independently authored MIT Owsap/m2-proto-unpacker at
af97affceb100474e2f04e5eccf642cdbb9223d4. The compiler ABI probe verifies
all offsets/widths against those original headers. No game files or keys,
no decryption or claims about 26.2.10, no automatic activation in gameplay.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

SCHEMA="26.2.9"
SOURCE_REVISION="af97affceb100474e2f04e5eccf642cdbb9223d4"
MAX_SOURCE=64*1024*1024
# (field name, byte width); exact packed little-endian Windows layout.
ITEM_FIELDS=(
    ("vnum",4),("vnum_range",4),("name",25),("locale_name",25),
    ("type",1),("subtype",1),("weight",1),("size",1),
    ("anti_flags",4),("flags",4),("wear_flags",4),("immune_flags",4),
    ("shop_buy_price",4),("shop_sell_price",4),("limits",10),
    ("applies",24),("values",48),("sockets",28),("refined_vnum",4),
    ("refine_set",2),("material67",4),("alter_to_magic_item_pct",1),
    ("specular",1),("gain_socket_pct",1),("mask_type",1),("mask_subtype",1),
)
MOB_FIELDS=(
    ("vnum",4),("name",25),("locale_name",25),("type",1),("rank",1),
    ("battle_type",1),("level",1),("scale",1),("size",1),
    ("gold_min",4),("gold_max",4),("exp",4),("sungma_exp",4),("max_hp",4),
    ("regen_cycle",1),("regen_percent",1),("def",2),("ai_flags",8),
    ("race_flags",4),("immune_flags",4),("str",1),("dex",1),("con",1),
    ("iq",1),("sungma_str",1),("sungma_dex",1),("damage_range",8),
    ("attack_speed",2),("moving_speed",2),("aggressive_hp_pct",1),
    ("aggressive_sight",2),("attack_range",2),("enchants",6),("resists",14),
    ("elements",6),("resist_dark",1),("resist_ice",1),("resist_earth",1),
    ("resurrection_vnum",4),("drop_item_vnum",4),("mount_capacity",1),
    ("onclick_type",1),("empire",1),("folder",65),("damage_multiply",4),
    ("summon_vnum",4),("drain_sp",4),("monster_color",4),
    ("polymorph_item_vnum",4),("skills",25),("berserk_point",1),
    ("stoneskin_point",1),("godspeed_point",1),("deathblow_point",1),
    ("revive_point",1),("healer_point",1),("reduce_att_speed_point",1),
    ("reduce_cast_speed_point",1),("reduce_hp_regen_point",1),("hit_range",4),
    ("sungma_con",1),("sungma_iq",1),("unknown_data2",4),
)
TABLES={"ItemTable":ITEM_FIELDS,"MobTable":MOB_FIELDS}
STRIDES={"ItemTable":211,"MobTable":292}

def layout(table):
    offset=0
    result=[]
    for name,width in TABLES[table]:
        result.append((name,offset,width))
        offset+=width
    if offset!=STRIDES[table]:
        raise RuntimeError("internal schema length mismatch")
    return result

def verify_compiled_layout(path):
    actual=path.read_text(encoding="utf-8-sig").splitlines()
    expected=[f"schema\t{SCHEMA}\t1.4.6"]
    for table in TABLES:
        expected.append(f"record\t{table}\t{STRIDES[table]}")
        expected.extend(f"{table}\t{name}\t{offset}\t{width}" for name,offset,width in layout(table))
    if actual!=expected:
        raise ValueError("compiled upstream schema does not match local interpretation")
    return True

def split_record(table, data):
    if len(data)!=STRIDES[table]:
        raise ValueError("wrong record length for explicit modern schema")
    return {name:data[offset:offset+width].hex() for name,offset,width in layout(table)}

def join_record(table,fields):
    if set(fields)!=set(dict(TABLES[table])):
        raise ValueError("missing or unexpected field")
    result=[]
    for name,width in TABLES[table]:
        value=fields[name]
        if not isinstance(value,str) or len(value)!=width*2:
            raise ValueError("incorrect field width")
        raw=bytes.fromhex(value)
        if len(raw)!=width or raw.hex()!=value:
            raise ValueError("noncanonical field encoding")
        result.append(raw)
    return b"".join(result)

def u(fields,name):
    return int.from_bytes(bytes.fromhex(fields[name]),"little")

def typed(table,fields):
    """High-priority numeric fields; exact raw hex retains everything else."""
    if table=="ItemTable":
        return {"vnum":u(fields,"vnum"),"vnum_range":u(fields,"vnum_range"),
                "applies":[list(v) for v in struct.iter_unpack("<Hi",bytes.fromhex(fields["applies"]))],
                "values":list(struct.unpack("<12i",bytes.fromhex(fields["values"]))),
                "sockets":list(struct.unpack("<7i",bytes.fromhex(fields["sockets"]))),
                "material67":u(fields,"material67"),"mask_type":u(fields,"mask_type"),
                "mask_subtype":u(fields,"mask_subtype")}
    return {"vnum":u(fields,"vnum"),"scale":u(fields,"scale"),
            "ai_flags_words":list(struct.unpack("<2I",bytes.fromhex(fields["ai_flags"]))),
            "sungma_exp":u(fields,"sungma_exp"),
            "sungma":[u(fields,n) for n in ("sungma_str","sungma_dex","sungma_con","sungma_iq")],
            "hit_range":u(fields,"hit_range"),"unknown_data2":u(fields,"unknown_data2"),
            "resists":list(struct.unpack("<14b",bytes.fromhex(fields["resists"]))),
            "elements":list(struct.unpack("<6b",bytes.fromhex(fields["elements"]))),
            "skills":[list(v) for v in struct.iter_unpack("<IB",bytes.fromhex(fields["skills"]))]}

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def validate_source(path,table):
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected regular local decoded payload")
    size=path.stat().st_size
    stride=STRIDES[table]
    if size==0 or size>MAX_SOURCE or size%stride:
        raise ValueError(f"{table} payload does not align with explicit {SCHEMA} schema")
    return size

def convert_table(path,table,out):
    size=validate_source(path,table)
    before=digest(path)
    count=size//STRIDES[table]
    ids=set()
    ranges=[]
    with path.open("rb") as source,out.open("x",encoding="utf-8",newline="\n") as dest:
        for index in range(count):
            raw=source.read(STRIDES[table])
            fields=split_record(table,raw)
            values=typed(table,fields)
            vnum=values["vnum"]
            if vnum==0 or vnum in ids:
                raise ValueError("zero or duplicate proto identity")
            ids.add(vnum)
            end=vnum+values.get("vnum_range",0)
            if end>0xffffffff:
                raise ValueError("item identity range overflows u32")
            ranges.append((vnum,end))
            if join_record(table,fields)!=raw:
                raise RuntimeError("record readback mismatch")
            row={"index":index,"vnum":vnum,"fields":fields,"typed":values}
            dest.write(json.dumps(row,ensure_ascii=True,separators=(",",":"),allow_nan=False)+"\n")
        if source.read(1):
            raise ValueError("source grew during conversion")
    # Detect range conflicts without silently flattening or removing entries.
    ordered=sorted(ranges)
    overlaps=[]
    greatest_end=-1
    for start,end in ordered:
        if start<=greatest_end:
            overlaps.append(start)
        greatest_end=max(greatest_end,end)
    restored=hashlib.sha256()
    observed=0
    with out.open("r",encoding="utf-8") as f:
        for index,line in enumerate(f):
            row=json.loads(line)
            if row["index"]!=index or typed(table,row["fields"])!=row["typed"] or row["vnum"]!=row["typed"]["vnum"]:
                raise RuntimeError("serialized record readback mismatch")
            restored.update(join_record(table,row["fields"]))
            observed+=1
    if observed!=count or restored.hexdigest()!=before or digest(path)!=before:
        raise RuntimeError("source/readback digest mismatch")
    return {"records":count,"bytes":size,"stride":STRIDES[table],
            "source_sha256":before,"output_sha256":digest(out),
            "byte_exact_readback":True,"range_overlaps":overlaps,
            "ids_above_legacy_u16":sum(v>65535 for v in ids)}

def prepare(item,mob,out,version):
    if version!=SCHEMA:
        raise ValueError("explicit verified source layout required; no version guessing")
    for p,t in ((item,"ItemTable"),(mob,"MobTable")):
        validate_source(p,t)
    if item.resolve()==mob.resolve():
        raise ValueError("item and mob inputs must differ")
    out=out.resolve()
    if out.exists():
        raise FileExistsError("output must be new")
    out.mkdir()
    report={"schema":1,"source_layout":SCHEMA,"schema_source_revision":SOURCE_REVISION,
            "source_layout_assumed_by_operator":True,
            "reference_version_verified":False,"official_fidelity_verified":False,
            "runtime_verified":False,"complete":False,"tables":{}}
    try:
        for path,table,name in ((item,"ItemTable","items.jsonl"),(mob,"MobTable","mobs.jsonl")):
            report["tables"][table]=convert_table(path,table,out/name)
        report["complete"]=True
        return report
    except Exception as e:
        report["error"]=str(e)
        raise
    finally:
        with (out/"result.json").open("x",encoding="utf-8") as f:
            json.dump(report,f,indent=2,sort_keys=True,allow_nan=False)
            f.write("\n")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--item-clear",type=Path,required=True)
    parser.add_argument("--mob-clear",type=Path,required=True)
    parser.add_argument("--source-layout",choices=[SCHEMA],required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    prepare(args.item_clear,args.mob_clear,args.out,args.source_layout)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
