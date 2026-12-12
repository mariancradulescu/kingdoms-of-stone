#!/usr/bin/env python3
"""Project exact clear modern item records into the native offline catalog.

The native reader must be the project's adapted read_native_server_catalog.
No gameplay activation, no inference of modern item effects, no expansion of
VNUM ranges. The exact source payload and every unmapped field are retained.
"""
import argparse
import codecs
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import tomllib

if __package__:
    from .prepare_modern_proto import SCHEMA, typed, u, join_record
    from .reconcile_modern_server_fields import read_records, native_index, compare_record
    from .prepare_reference_corpus import digest, write_json
else:
    from prepare_modern_proto import SCHEMA, typed, u, join_record
    from reconcile_modern_server_fields import read_records, native_index, compare_record
    from prepare_reference_corpus import digest, write_json

SCALARS={
    "kind":"type","subtype":"subtype","size":"size","anti_flags":"anti_flags",
    "flags":"flags","wear_flags":"wear_flags","immune_flags":"immune_flags",
    "buy_price":"shop_buy_price","sell_price":"shop_sell_price","upgrade":"refined_vnum",
    "upgrade_set":"refine_set","magic_percent":"alter_to_magic_item_pct",
    "socket_percent":"gain_socket_pct","specular":"specular",
}
def project(fields,encoding,size_limit):
    raw=bytes.fromhex(fields["locale_name"]).split(b"\0",1)[0]
    name=raw.decode(encoding,errors="strict")
    if not name or len(name.encode("utf-8"))>64 or any(ord(c)<32 or 127<=ord(c)<160 for c in name):
        raise ValueError("unrepresentable locale name")
    vals=typed("ItemTable",fields)
    row={"vnum":vals["vnum"],"name":name}
    row.update({k:u(fields,v) for k,v in SCALARS.items()})
    if not 1<=row["size"]<=size_limit:
        raise ValueError("item size outside native catalog capacity")
    for key,entries in (("limits",struct.iter_unpack("<Bi",bytes.fromhex(fields["limits"]))),
                        ("applies",vals["applies"])):
        # Empty kinds are not represented in the native carrier. Refuse
        # nonzero values on such slots rather than silently dropping them.
        entries=list(entries)
        if any(k==0 and v!=0 for k,v in entries):
            raise ValueError("nonzero value in empty "+key+" slot")
        row[key]=[{"kind":k,"value":v} for k,v in entries if k]
    row["values"]=vals["values"]
    row["sockets"]=vals["sockets"]
    return row

def toml_value(value):
    if type(value) is int:
        return str(value)
    if isinstance(value,str):
        return json.dumps(value,ensure_ascii=False)
    if isinstance(value,list):
        return "["+", ".join(toml_value(x) for x in value)+"]"
    if isinstance(value,dict):
        return "{ "+", ".join(k+" = "+toml_value(v) for k,v in value.items())+" }"
    raise ValueError("unsupported catalog value")

def qualify(source,out,reader,layout,encoding,provenance):
    if layout!=SCHEMA or not provenance.strip():
        raise ValueError("explicit verified source layout and provenance required")
    codecs.lookup(encoding)
    source,reader=Path(source),Path(reader)
    out=Path(out)
    if source.is_symlink() or reader.is_symlink() or out.is_symlink():
        raise ValueError("symbolic link input or output")
    source,reader=source.resolve(strict=True),reader.resolve(strict=True)
    out=out.resolve()
    if out.exists() or any(p.is_relative_to(out) for p in (source,reader)):
        raise ValueError("new separate output required")
    rows,sha=read_records(source,"ItemTable")
    reader_sha=digest(reader)
    # First query the exact native catalog reader's capacity with an empty
    # offline catalog, rather than duplicate its item-size rule.
    def native(root):
        p=subprocess.run([str(reader),str(root)],capture_output=True,check=False)
        if p.returncode:
            raise RuntimeError("native catalog rejected projection: "+p.stderr.decode("utf-8",errors="replace")[-2000:])
        result=json.loads(p.stdout)
        if (result["schema"]!=1 or result["native_content_validated"] is not True
                or result["server_started"] is not False):
            raise RuntimeError("unexpected native catalog response")
        return result
    with tempfile.TemporaryDirectory(prefix=".kos-modern-items-",dir=out.parent) as tmp:
        work=Path(tmp)/"projection"
        catalog=work/"offline-catalog"
        catalog.mkdir(parents=True)
        (catalog/"content.toml").write_text('format = 1\nname = "Offline modern item catalog"\n',encoding="utf-8")
        capacity=native(catalog)
        if capacity["template_value_capacity"]!=12 or capacity["template_socket_capacity"]!=7 or capacity["source_apply_kind_limit"]!=65535:
            raise RuntimeError("unexpected native template carrier")
        items=[]
        withheld=[]
        for v,fields in sorted(rows.items()):
            try:
                items.append(project(fields,encoding,capacity["item_size_limit"]))
            except (ValueError,UnicodeError) as err:
                withheld.append({"vnum":v,"reason":str(err)})
        if not items:
            raise ValueError("no representable source records")
        # No fabricated defaults for source fields in the projected subset.
        # This is an offline-only catalog with no maps or operator tables.
        raw="format = 1\n"
        for row in items:
            raw+="\n[[item]]\n"+"\n".join(k+" = "+toml_value(v) for k,v in row.items())+"\n"
        (catalog/"items.toml").write_text(raw,encoding="utf-8")
        if tomllib.loads(raw)["item"]!=items:
            raise RuntimeError("catalog serialization mismatch")
        observed=native_index(native(catalog)["items"])
        if set(observed)!={r["vnum"] for r in items}:
            raise RuntimeError("native item identity mismatch")
        evidence=[]
        for row in items:
            v=row["vnum"]
            n=observed[v]
            checked=compare_record("ItemTable",rows[v],n)
            if checked["different_fields"] or n["name"]!=row["name"]:
                raise RuntimeError(f"native source field mismatch for {v}")
            evidence.append({"vnum":v,"name":row["name"],**checked})
        shutil.copyfile(source,work/"source.clear")
        if digest(work/"source.clear")!=sha or digest(source)!=sha or digest(reader)!=reader_sha:
            raise RuntimeError("source or native reader changed")
        write_json(work/"projection.json",{"schema":1,"layout":layout,
            "source_sha256":sha,"reader_sha256":reader_sha,"encoding":encoding,
            "declared_provenance":provenance,"source_count":len(rows),
            "projected_count":len(items),"withheld":withheld,"matched":evidence,
            "native_catalog_validated":True,"all_records_projected":not withheld,
            "source_rights_verified":False,"reference_version_verified":False,
            "runtime_verified":False,"runtime_activation_authorized":False})
        if out.exists():
            raise FileExistsError(out)
        work.rename(out)
    return out/"projection.json"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("source","out","reader"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--layout",choices=[SCHEMA],required=True)
    p.add_argument("--encoding",required=True)
    p.add_argument("--provenance",required=True)
    a=p.parse_args()
    print("KOS_MODERN_ITEM_OFFLINE_PROJECTION_PASS",qualify(a.source,a.out,a.reader,a.layout,a.encoding,a.provenance))

if __name__=="__main__":
    main()
