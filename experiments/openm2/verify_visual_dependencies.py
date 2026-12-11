#!/usr/bin/env python3
"""Exercise original independent extractor against actual assembly scan."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

def main(oracle,out,tool):
    out.mkdir()
    a=out/"a";b=out/"b";c=out/"c"
    for root in (a,b,c):
        root.mkdir()
    (a/"locale.cfg").write_bytes(b"10002 1252 xx")
    def put(root,path,data):
        dest=root/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
    # Authored regression bytes; never claim these are original effects.
    put(a,"data/effect/gate.mse",b'List TextureFiles { "spark.dds" "missing.dds" "dupe.dds" "mesh.mde" }')
    put(a,"data/effect/mesh.mde",b"EffectData\0D:\\Ymir Work\\effect\\spark.dds\0")
    put(a,"data/tree/oak.spt",b"__IdvSpt_02_\0TreeBark.tga\0TreeLeaves_1.tga\0CompositeShadowMapB1.tga\0CompositeMapB1\0")
    put(a,"data/actor/wolf.gr2",b"opaque fixture")
    put(b,"data/effect/spark.dds",b"candidate bytes")
    put(b,"data/effect/dupe.dds",b"variant one")
    put(c,"data/effect/dupe.dds",b"variant two")
    for name in ("treebark","compositeshadowmapb1","compositemapb1"):
        put(b,f"data/tree/{name}.dds",b"candidate texture bytes")
    def source(sid,prefix):
        return {"id":sid,"root":sid,"version":"authored fixture","provenance":"local test only",
                "permission":"authored fixture","mounts":[{"directory":"data","prefix":prefix}]}
    manifest={"schema":1,"sources":[source("a","d:/ymir work"),source("b","d:/ymir work"),
                                  source("c","ymir work")],"choices":{},
              "locale":{"source":"a","path":"locale.cfg"}}
    p=out/"manifest.json";p.write_text(json.dumps(manifest))
    report=out/"report.json"
    run=subprocess.run([sys.executable,tool,"--manifest",str(p),"--oracle",oracle,"--out",str(report)],
                       capture_output=True,text=True)
    assert run.returncode==0,run.stdout+run.stderr
    result=json.loads(report.read_text())
    assert result["source_count"]==3 and result["source_unchanged"]
    assert result["scanned_files"]=={".mde":1,".mse":1,".spt":1}
    edges=result["edges"]
    def get(path,ref):
        return next(e for e in edges if e["from"].endswith(path) and e["reference"]==ref)
    spark=get("gate.mse","spark.dds")
    assert spark["status"]=="candidate_resolved" and spark["candidates"][0]["source"]=="b"
    assert spark["candidates"][0]["sha256"]==hashlib.sha256(b"candidate bytes").hexdigest()
    assert get("gate.mse","missing.dds")["status"]=="missing"
    dupe=get("gate.mse","dupe.dds")
    assert dupe["status"]=="ambiguous_normalized_identity" and len(dupe["candidates"])==2
    assert get("gate.mse","mesh.mde")["status"]=="candidate_resolved"
    assert get("mesh.mde",r"D:\Ymir Work\effect\spark.dds")["status"]=="candidate_resolved"
    assert len([e for e in edges if e["relation"]=="speedtree_runtime_texture"])==3
    assert all(e["status"]=="candidate_resolved" for e in edges if e["relation"]=="speedtree_runtime_texture")
    assert result["unscanned_gr2"]==["d:/ymir work/actor/wolf.gr2"]
    assert not result["complete_dependency_graph_verified"] and not result["runtime_verified"]
    # No automatic completeness claim; the source actually lacks one declared texture.
    assert result["counts"]["missing"]==1
    assert result["counts"]["ambiguous_normalized_identity"]==1
    print("KOS_COMPLEMENTARY_VISUAL_DEPENDENCY_CROSS_SOURCE_PASS")

if __name__=="__main__":
    main(sys.argv[1],Path(sys.argv[2]),sys.argv[3])
