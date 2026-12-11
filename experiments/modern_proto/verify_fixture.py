"""Cross-language qualification using actual upstream C++ header layout."""
from pathlib import Path
import json
import sys
import hashlib
from tools.prepare_modern_proto import prepare,verify_compiled_layout,SCHEMA

def main(root):
    assert verify_compiled_layout(root/"layout.tsv")
    report=prepare(root/"item.clear",root/"mob.clear",root/"decoded",SCHEMA)
    def row(name):
        return json.loads((root/"decoded"/name).read_text(encoding="utf-8").strip())
    item=row("items.jsonl")
    mob=row("mobs.jsonl")
    i=item["typed"];m=mob["typed"]
    assert i["vnum"]==70001 and i["vnum_range"]==4
    assert i["applies"][3]==[321,-123]
    assert i["values"]==list(range(100,112))
    assert i["sockets"]==[-10-x for x in range(7)]
    assert i["material67"]==90001 and i["mask_type"]==3 and i["mask_subtype"]==4
    assert item["fields"]["locale_name"].startswith("e9")
    assert m["vnum"]==80001 and m["scale"]==125 and m["sungma_exp"]==987654
    assert m["ai_flags_words"]==[1,0x80000000]
    assert m["sungma"]==[31,32,33,34]
    assert m["hit_range"]==100000 and m["unknown_data2"]==0xaabbccdd
    assert m["resists"][0]==-7 and m["elements"][5]==12 and m["skills"][4]==[300,21]
    assert mob["fields"]["damage_multiply"]=="0000a03f"
    assert all(t["byte_exact_readback"] for t in report["tables"].values())
    assert not report["reference_version_verified"] and not report["runtime_verified"]
    print("KOS_MODERN_PROTO_26_2_9_ABI_AND_EXACT_READBACK_PASS")

if __name__=="__main__":
    main(Path(sys.argv[1]))
