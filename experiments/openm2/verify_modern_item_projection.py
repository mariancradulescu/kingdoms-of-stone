#!/usr/bin/env python3
"""Exercise the actual adapted native catalog reader on authored records only."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

def main(tool,reader):
    sys.path.insert(0,str(Path(tool).parent))
    from prepare_modern_proto import layout, STRIDES
    from prepare_reference_corpus import digest
    offsets={n:(o,w) for n,o,w in layout("ItemTable")}
    def record(vnum,size,name,empty_bad=False):
        data=bytearray(STRIDES["ItemTable"])
        def put(key,raw):
            o,w=offsets[key]
            assert len(raw)<=w
            data[o:o+len(raw)]=raw
        def num(key,v):
            put(key,v.to_bytes(offsets[key][1],"little"))
        num("vnum",vnum)
        num("vnum_range",2)
        put("locale_name",name)
        num("size",size)
        num("type",1)
        num("shop_buy_price",120)
        num("shop_sell_price",20)
        num("wear_flags",16)
        num("refined_vnum",2002)
        num("refine_set",5)
        num("material67",1234)
        num("mask_type",9)
        put("limits",struct.pack("<BiBi",1,3,0,1 if empty_bad else 0))
        put("applies",struct.pack("<HiHiHiHi",65535,-45,7,10,0,0,0,0))
        put("values",struct.pack("<12i",0,0,0,5,9,1,77,-4,0,0,0,-2147483648))
        put("sockets",struct.pack("<7i",0,0,0,-9,0,42,2147483647))
        return bytes(data)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        source=root/"items.clear"
        data=record(2001,2,b"Caf\xe9")+record(2002,0,b"Invalid size")+record(2003,1,b"Bad empty slot",True)
        source.write_bytes(data)
        out=root/"projection"
        def execute(source,out):
            return subprocess.run([sys.executable,tool,"--source",str(source),"--out",str(out),
                "--reader",reader,"--layout","26.2.9","--encoding","cp1252",
                "--provenance","authored test records"],capture_output=True,text=True)
        p=execute(source,out)
        assert p.returncode==0,p.stdout+p.stderr
        r=json.loads((out/"projection.json").read_text())
        assert r["source_count"]==3 and r["projected_count"]==1
        assert [x["vnum"] for x in r["withheld"]]==[2002,2003]
        assert not r["all_records_projected"] and not r["runtime_activation_authorized"]
        m=r["matched"][0]
        assert m["name"]=="Café" and m["different_fields"]==[]
        assert m["extended_or_unqualified_values"]["material67"]==1234
        assert m["extended_or_unqualified_values"]["declared_vnum_range"]==2
        assert m["field_comparison"]["values_full"]["equal"]
        assert m["field_comparison"]["sockets_full"]["equal"]
        assert (out/"source.clear").read_bytes()==source.read_bytes()==data
        assert r["source_sha256"]==digest(source)
        # Native readback shows the existing runtime blockers remain active.
        n=subprocess.run([reader,str(out/"offline-catalog")],capture_output=True,text=True,check=True)
        observed=json.loads(n.stdout)
        assert observed["runtime_wide_apply_blocker"]==[2001,65535]
        assert observed["runtime_extended_template_blocker"]==2001
        assert observed["items"][0]["sockets"][-1]==2147483647
        assert observed["items"][0]["values"][-1]==-2147483648
        source.write_bytes(data+data[:STRIDES["ItemTable"]])
        p=execute(source,root/"duplicate")
        assert p.returncode!=0 and not (root/"duplicate").exists()
        print("KOS_MODERN_ITEM_NATIVE_PROJECTION_PASS source=3 projected=1 withheld=2")

if __name__=="__main__":
    main(*sys.argv[1:])
