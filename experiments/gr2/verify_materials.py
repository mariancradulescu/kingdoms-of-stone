"""Read actual exported and packed metadata and mesh material assignments."""
import json,struct,sys
from pathlib import Path
src,packed,out=map(Path,sys.argv[1:4])
extension=sys.argv[4] if len(sys.argv)==5 else 'tga'
assert extension in ('tga','jpg','jpeg')
gltf=json.loads(src.read_text())
b=packed.read_bytes()
assert b[:4]==b"glTF"
n,t=struct.unpack_from("<II",b,12)
assert t==0x4e4f534a
glb=json.loads(b[20:20+n])
def check(j):
    graph=j["extras"]["kosGr2MaterialGraph"]
    assert graph["schema"]==1
    mat=graph["materials"]
    tex=graph["textures"]
    assert len(mat)==3 and len(tex)==2
    assert [m["id"] for m in mat]==[0,1,2]
    assert [m["name"] for m in mat]==["same","same","nested"]
    assert [m["texture"] for m in mat]==[0,None,1]
    assert mat[1]["maps"]==[{"usage":"Diffuse Color","material":2}]
    assert mat[2]["maps"]==[{"usage":"fixture-cycle","material":1}]
    assert [t["path"] for t in tex]==[r"D:\ymir work\test\a.dds",r"D:\ymir work\test\b."+extension]
    assert [(t["width"],t["height"],t["subFormat"]) for t in tex]==[(32,16,1),(16,32,2)]
    assert mat[0]["maps"]==[]
    # Default-valued metadata is source information too, not an absent field.
    assert [(t["textureType"],t["encoding"]) for t in tex]==[(0,0),(0,0)]
    assert [t["layout"] for t in tex]==[
        {"bytesPerPixel":4,"shiftForComponent":[16,8,0,24],"bitsForComponent":[8,8,8,8]},
        {"bytesPerPixel":0,"shiftForComponent":[0,0,0,0],"bitsForComponent":[0,0,0,0]}
    ]
    assert len(j["materials"])==2
    ids=[m["extras"]["kosGr2MaterialId"] for m in j["materials"]]
    assert ids==[0,1]
    p=j["meshes"][0]["primitives"]
    assert [ids[x["material"]] for x in p]==[0,1]
    assert [j["accessors"][x["indices"]]["count"] for x in p]==[3,3453]
    return graph
a=check(gltf);c=check(glb)
assert a==c
report={"pass":True,"recognized_materials":3,"distinct_exported_materials":2,"texture_references":2,"original_usage_and_cycle_preserved":True,"primitive_assignments_preserved":True,"gltf_glb_metadata_equal":True,"texture_pixels_or_shader_validated":False}
out.write_text(json.dumps(report,indent=2))
print(json.dumps(report))
