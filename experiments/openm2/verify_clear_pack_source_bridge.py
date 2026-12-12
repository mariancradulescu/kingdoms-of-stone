#!/usr/bin/env python3
"""Exercise real native readers/writers on authored byte fixtures only."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

def run(*args,ok=True):
    p=sp.run([str(x) for x in args],capture_output=True,text=True)
    if ok and p.returncode:
        raise RuntimeError(p.stdout+p.stderr)
    if not ok and not p.returncode:
        raise AssertionError("expected refusal")
    return p.stdout

def main(packer,exporter,assembler):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        payloads={
            "a":{"d:/ymir work/map.txt":b"original-a",
                 "ymir work/map.txt":b"distinct-relative",
                 "common.dat":b"same"},
            "b":{"d:/ymir work/map.txt":b"alternative-b",
                 "common.dat":b"same","extra.dat":b"complement"}}
        for source,files in payloads.items():
            inp=root/(source+"-inputs")
            inp.mkdir()
            rows=[]
            for n,(name,data) in enumerate(files.items()):
                p=inp/str(n)
                p.write_bytes(data)
                rows.append({"name":name,"path":str(p),"bytes":len(data)})
            plan=inp/"plan.json"
            plan.write_text(json.dumps(rows))
            stem=inp/"source"
            assert "KOS_NATIVE_PACK_READBACK_PASS" in run(packer,plan,stem)
            assert "KOS_CLEAR_PACK_SOURCE_EXPORT_PASS" in run(exporter,stem.with_suffix(".eix"),root/source)
            report=json.loads((root/source/"pack-export.json").read_text())
            assert report["written"]==len(files) and report["skipped"]==0
            assert not report["source_rights_verified"]
            for row in report["entries"]:
                assert (root/source/row["relative_path"]).read_bytes()==files[row["game_path"]]
        (root/"a/locale.cfg").write_bytes(b"fixture-only")
        sources=[{"id":s,"root":s,"version":"test-only","provenance":"authored byte fixture",
                  "permission":"test-only","mounts":[{"directory":"relative","prefix":""},
                  {"directory":"drive_d","prefix":"d:"}]} for s in ("a","b")]
        manifest={"schema":1,"sources":sources,"choices":{},
                  "locale":{"source":"a","path":"locale.cfg"}}
        path=root/"manifest.json"
        path.write_text(json.dumps(manifest))
        run(sys.executable,assembler,"--manifest",path,"--out",root/"unresolved","--packer",packer,ok=False)
        assert not (root/"unresolved").exists()
        manifest["choices"]={"d:/ymir work/map.txt":"b"}
        path.write_text(json.dumps(manifest))
        out=root/"assembled"
        run(sys.executable,assembler,"--manifest",path,"--out",out,"--packer",packer)
        r=json.loads((out/"result.json").read_text())
        assert r["complete"] and r["native_archive_readback"] and r["selected_files"]==4
        recovered={}
        for i,index in enumerate(sorted((out/"client/pack").glob("*.eix"))):
            restored=root/f"restored-{i}"
            run(exporter,index,restored)
            for row in json.loads((restored/"pack-export.json").read_text())["entries"]:
                assert row["game_path"] not in recovered
                recovered[row["game_path"]]=(restored/row["relative_path"]).read_bytes()
        assert recovered=={"d:/ymir work/map.txt":b"alternative-b",
                          "ymir work/map.txt":b"distinct-relative",
                          "common.dat":b"same","extra.dat":b"complement"}
        # Reject an existing destination before writing.
        run(exporter,root/"a-inputs/source.eix",root/"a",ok=False)
        print("KOS_NATIVE_COMPLEMENTARY_PACK_BRIDGE_PASS sources=2 selected=4 conflicts=1")

if __name__=="__main__":
    main(*sys.argv[1:])
