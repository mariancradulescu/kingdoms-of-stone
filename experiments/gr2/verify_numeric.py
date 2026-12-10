"""Read back actual packed buffers against the pinned author's GR2 generator.
No reconstructed product asset; numeric oracle is the author's existing build().
"""
import json, math, struct, runpy, sys
from pathlib import Path
src, glb, out=map(Path,sys.argv[1:])
source=runpy.run_path(str(src))["build"]()
data=glb.read_bytes()
n,kind=struct.unpack_from("<II",data,12)
assert kind==0x4e4f534a
j=json.loads(data[20:20+n])
bn,bkind=struct.unpack_from("<II",data,20+n)
assert bkind==0x004e4942
buf=data[28+n:28+n+bn]
def read(i):
    a=j["accessors"][i]; v=j["bufferViews"][a["bufferView"]]
    code={5121:"B",5123:"H",5125:"I",5126:"f"}[a["componentType"]]
    count={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}[a["type"]]
    fmt="<"+code*count
    stride=v.get("byteStride",struct.calcsize(fmt))
    start=v.get("byteOffset",0)+a.get("byteOffset",0)
    assert v["buffer"]==0 and "sparse" not in a
    return [struct.unpack_from(fmt,buf,start+k*stride) for k in range(a["count"])]
report={"scope":"actual binary readback against exact author's fixture, no real game art","checks":{}}
def compare(name,got,want,tol=1e-6):
    assert len(got)==len(want),(name,len(got),len(want))
    assert all(len(a)==len(b) for a,b in zip(got,want))
    errors=[abs(a-b) for x,y in zip(got,want) for a,b in zip(x,y)]
    report["checks"][name]={"rows":len(got),"components":len(errors),"max_abs_error":max(errors,default=0),"tolerance":tol,"pass":all(math.isfinite(e) and e<=tol for e in errors)}
mesh=j["meshes"][0]; p=mesh["primitives"][0]; attrs=p["attributes"]
verts=source["VertexDatas"][0]["Vertices"][1]
for sem,field in [("POSITION","Position"),("NORMAL","Normal"),("TEXCOORD_0","TextureCoordinates0")]:
    compare(sem,read(attrs[sem]),[v[field] for v in verts])
compare("indices",read(p["indices"]),[(i,) for i in source["TriTopologies"][0]["Indices"]],0)
# Compare joint contributions rather than unused zero-weight slots.
def influences(ids,weights):
    result=[0.0]*6
    for i,w in zip(ids,weights):
        assert 0<=i<6
        result[i]+=w
    return result
compare("skin_weights_by_joint",[influences(a,b) for a,b in zip(read(attrs["JOINTS_0"]),read(attrs["WEIGHTS_0"]))],
        [influences(v["BoneIndices"],[w/255 for w in v["BoneWeights"]]) for v in verts])
skin=j["skins"][0]
bones=source["Skeletons"][0]["Bones"]
assert [j["nodes"][i]["name"] for i in skin["joints"]]==[b["Name"] for b in bones]
compare("inverse_bind_matrices",read(skin["inverseBindMatrices"]),[b["InverseWorldTransform"] for b in bones])
parents={child:i for i,node in enumerate(j["nodes"]) for child in node.get("children",[])}
for i,node in enumerate(skin["joints"]):
    if i: assert parents[node]==skin["joints"][bones[i]["ParentIndex"]]
a=j["animations"][0]; tracks={t["Name"]:t["OrientationCurve"] for t in source["TrackGroups"][0]["TransformTracks"]}
seen=set()
for c in a["channels"]:
    assert c["target"]["path"]=="rotation"
    name=j["nodes"][c["target"]["node"]]["name"]
    assert name not in seen; seen.add(name)
    t=tracks[name]; s=a["samplers"][c["sampler"]]
    assert s.get("interpolation","LINEAR")=="LINEAR"
    compare(name+"_time",read(s["input"]),[(k,) for k in t["Knots"]])
    want=[tuple(t["Controls"][i:i+4]) for i in range(0,len(t["Controls"]),4)]
    got=read(s["output"])
    # q and -q denote the same orientation.
    got=[tuple(-v for v in q) if sum(x*y for x,y in zip(q,w))<0 else q for q,w in zip(got,want)]
    compare(name+"_rotation",got,want)
assert seen==set(tracks)
report["pass"]=all(c["pass"] for c in report["checks"].values())
out.write_text(json.dumps(report,indent=2))
print(json.dumps(report))
assert report["pass"],"Numeric mismatch, not accepted as faithful"
