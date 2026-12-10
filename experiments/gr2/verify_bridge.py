"""Measure the existing GR2->glTF->GLB path without modifying the model.

Expected structural values come from the original author-generated GR2 input
and independent OpenGr2ndma readback, not a game's asset or guessed rules.
"""
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

gltf,glb,out=map(Path,sys.argv[1:])
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def structure(j):
    acc=j["accessors"]
    meshes=j.get("meshes",[])
    # Count unique position accessors in each mesh, not per material group.
    vertices=sum(sum(acc[i]["count"] for i in {p["attributes"]["POSITION"] for p in mesh["primitives"]}) for mesh in meshes)
    triangles=0
    for mesh in meshes:
        for p in mesh["primitives"]:
            assert p.get("mode",4)==4,"not triangle topology"
            count=acc[p["indices"]]["count"] if "indices" in p else acc[p["attributes"]["POSITION"]]["count"]
            assert count%3==0
            triangles+=count//3
    skins=j.get("skins",[])
    animations=j.get("animations",[])
    intervals=[]
    for a in animations:
        times=[acc[s["input"]] for s in a["samplers"]]
        assert times and all(t.get("min") and t.get("max") for t in times),"missing input time bounds"
        intervals.append(max(t["max"][0] for t in times)-min(t["min"][0] for t in times))
    return {"vertices":vertices,"triangles":triangles,"skin_joint_counts":[len(s["joints"]) for s in skins],
            "animation_count":len(animations),"animation_durations":intervals,
            "animation_channels":[len(a["channels"]) for a in animations],
            "mesh_count":len(meshes),"material_count":len(j.get("materials",[]))}
raw=json.loads(gltf.read_text())
data=glb.read_bytes()
magic,version,size=struct.unpack_from("<4sII",data)
assert magic==b"glTF" and version==2 and size==len(data)
n,kind=struct.unpack_from("<II",data,12)
assert kind==0x4e4f534a and n<=len(data)-20
packed=json.loads(data[20:20+n])
assert not any("uri" in b for b in packed["buffers"]),"GLB buffer not embedded"
source=structure(raw)
result=structure(packed)
expected={"vertices":629,"triangles":1152,"skin_joint_counts":[6],"animation_count":1,"duration_seconds":2.0}
checks={"pack_structure_equal":source==result,
        "vertices":result["vertices"]==expected["vertices"],
        "triangles":result["triangles"]==expected["triangles"],
        "skin":result["skin_joint_counts"]==expected["skin_joint_counts"],
        "animation_count":result["animation_count"]==expected["animation_count"],
        "duration":len(result["animation_durations"])==1 and math.isclose(result["animation_durations"][0],2.0,abs_tol=1e-4),
        "animation_channels":bool(result["animation_channels"]) and all(n>0 for n in result["animation_channels"])}
report={"scope":"structural preservation only, not vertex positions, curves, materials or reference parity",
        "gltf_sha256":digest(gltf),"glb_sha256":digest(glb),"source":source,"packed":result,"expected":expected,"checks":checks}
out.write_text(json.dumps(report,indent=2))
print(json.dumps(report))
assert all(checks.values()),"conversion changes observed structure; preserve evidence"
