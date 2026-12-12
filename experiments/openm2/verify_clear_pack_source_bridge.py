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
        # Extend the same two-source native archive round trip with separate
        # loose music. Byte fixtures only; not decoder or soundtrack tests.
        for sid in ("a","b"):
            (root/sid/"BGM").mkdir()
        (root/"a/BGM/M2BG.mp3").write_bytes(b"first-track")
        (root/"b/BGM/m2bg.mp3").write_bytes(b"chosen-track")
        (root/"a/BGM/login_window.mp3").write_bytes(b"login-track")
        (root/"b/BGM/desert.mp3").write_bytes(b"desert-track")
        (root/"a/relative/bgm").mkdir()
        (root/"a/relative/bgm/m2bg.mp3").write_bytes(b"packed-alternative")
        manifest["schema"]=2
        manifest["music"]={"mounts":[{"source":s,"directory":"BGM"} for s in ("a","b")],
                           "choices":{"m2bg.mp3":"b"},"archive_overrides":[]}
        path.write_text(json.dumps(manifest))
        run(sys.executable,assembler,"--manifest",path,"--out",root/"unresolved-music","--packer",packer,ok=False)
        assert not (root/"unresolved-music").exists()
        manifest["music"]["archive_overrides"]=["m2bg.mp3"]
        path.write_text(json.dumps(manifest))
        music_out=root/"assembled-music"
        run(sys.executable,assembler,"--manifest",path,"--out",music_out,"--packer",packer)
        r=json.loads((music_out/"result.json").read_text())
        assert r["complete"] and r["native_archive_readback"] and r["selected_files"]==5
        assert len(r["music_files"])==3
        assert {p.name:p.read_bytes() for p in (music_out/"client/BGM").iterdir()}=={
            "m2bg.mp3":b"chosen-track","login_window.mp3":b"login-track","desert.mp3":b"desert-track"}
        assert (root/"a/BGM/M2BG.mp3").read_bytes()==b"first-track"
        assert (root/"b/BGM/m2bg.mp3").read_bytes()==b"chosen-track"
        print("KOS_COMPLEMENTARY_BGM_ASSEMBLY_PASS tracks=3 packed_override=1")
        # Exercise the actual native mount-order parser, not a second
        # implementation of the priority rules. Names are authored fixtures.
        import zipfile
        import hashlib
        priority=root/"priority-client"
        pack=priority/"pack"
        pack.mkdir(parents=True)
        for stem,items in (
            ("a_base",{"shared.txt":b"base","base-only.txt":b"base-only"}),
            ("z_patch",{"shared.txt":b"patch","patch-only.txt":b"patch-only"})):
            rows=[]
            for n,(name,payload) in enumerate(items.items()):
                data=root/f"{stem}-{n}.dat"
                data.write_bytes(payload)
                rows.append({"name":name,"path":str(data),"bytes":len(payload)})
            plan=root/f"{stem}.json"
            plan.write_text(json.dumps(rows))
            run(packer,plan,pack/stem)
        plain=root/"without-index"
        run(exporter,"--client",priority,plain)
        assert (plain/"relative/shared.txt").read_bytes()==b"base"
        index=b"PACK\r\n*\r\nz_patch\r\n*\r\na_base\r\n"
        (pack/"Index").write_bytes(index)
        direct=root/"direct-priority"
        run(exporter,"--client",priority,direct)
        archive=root/"priority.zip"
        with zipfile.ZipFile(archive,"x") as z:
            for p in pack.iterdir():
                z.write(p,"Client/pack/"+p.name)
        staged=root/"staged-priority"
        stage_tool=Path(assembler).with_name("stage_reference_zip.py")
        run(sys.executable,stage_tool,"--archive",archive,"--out",staged,
            "--sha256",hashlib.sha256(archive.read_bytes()).hexdigest(),
            "--provenance","authored priority fixture")
        assert (staged/"client/pack/Index").read_bytes()==index
        sm=json.loads((staged/"manifest.json").read_text())
        assert sm["pack_index"]["sha256"]==hashlib.sha256(index).hexdigest()
        assert len(sm["pack_files"])==4
        recovered=root/"recovered-priority"
        run(exporter,"--client",staged/"client",recovered)
        for out in (direct,recovered):
            assert (out/"relative/shared.txt").read_bytes()==b"patch"
            assert (out/"relative/base-only.txt").read_bytes()==b"base-only"
            assert (out/"relative/patch-only.txt").read_bytes()==b"patch-only"
            report=json.loads((out/"pack-export.json").read_text())
            assert report["mode"]=="client_native_vfs" and report["written"]==3 and report["skipped"]==0
            assert len(report["shadowed"])==1
            assert report["shadowed"][0]["used"]=="z_patch.eix"
            assert report["shadowed"][0]["ignored"]=="a_base.eix"
            assert next(r for r in report["entries"] if r["game_path"]=="shared.txt")["source_archive"]=="z_patch.eix"
        assert (direct/"pack-export.json").read_bytes()==(recovered/"pack-export.json").read_bytes()
        print("KOS_NATIVE_CLIENT_PACK_PRIORITY_PASS effective=3 shadowed=1")



if __name__=="__main__":
    main(*sys.argv[1:])
