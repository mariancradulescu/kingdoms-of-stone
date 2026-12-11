#!/usr/bin/env python3
"""Compare exported GLB metadata with actual alternative engine import.

This runs only on existing CI regression assets, not a new game scene.
"""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inventory(root):
    rows=[]
    for p in sorted(root.rglob("*.glb")):
        data=p.read_bytes()
        if len(data)<20:
            raise ValueError("short GLB")
        magic,version,length,n,kind=struct.unpack_from("<4sIIII",data)
        if (magic,version,length,kind)!=(b"glTF",2,len(data),0x4e4f534a) or 20+n>len(data):
            raise ValueError("invalid GLB envelope")
        obj=json.loads(data[20:20+n])
        counts={k:len(obj.get(k,[])) for k in ("meshes","skins","animations","images","materials")}
        rows.append({"name":p.relative_to(root).as_posix(),"path":str(p),
                     "sha256":sha(p),"expected":counts})
    if not rows or not all(any(r["expected"][k] for r in rows) for k in ("meshes","skins","animations","images","materials")):
        raise ValueError("existing export does not exercise all required categories")
    return rows

def main(root,godot,evidence,probe):
    before=inventory(root)
    evidence.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        project=Path(tmp)
        (project/"project.godot").write_text(
            'config_version=5\n[application]\nconfig/name="KOS import qualification"\n'
            '[rendering]\nrenderer/rendering_method="gl_compatibility"\n')
        script=project/"probe.gd"
        script.write_bytes(probe.read_bytes())
        plan=project/"plan.json"
        plan.write_text(json.dumps(before))
        run=subprocess.run([str(godot),"--headless","--path",str(project),"--script",str(script),
                            "--",str(plan),str(evidence/"godot-result.json")],
                           capture_output=True,text=True,timeout=180)
        (evidence/"godot.log").write_text(run.stdout+run.stderr)
    after=inventory(root)
    if after!=before:
        raise RuntimeError("native source assets changed")
    (evidence/"input-inventory.json").write_text(json.dumps(
        [{k:v for k,v in row.items() if k!="path"} for row in before],indent=2))
    if run.returncode:
        raise RuntimeError("alternative engine import failed; see retained evidence")
    result=json.loads((evidence/"godot-result.json").read_text())
    assert result["engine"]["major"]==4 and result["engine"]["minor"]==8
    assert result["failures"]==0 and len(result["files"])==len(before)
    assert all(r["passed"] and r["scene_created"] for r in result["files"])
    print("KOS_GODOT_4_8_EXISTING_NATIVE_GLB_IMPORT_PASS")

if __name__=="__main__":
    main(*(Path(x).resolve() for x in sys.argv[1:]))
