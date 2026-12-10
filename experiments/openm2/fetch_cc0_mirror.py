"""Fetch pinned CC0-derived mirror without running third-party scripts."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys
import urllib.request
import zipfile

REV="910146fb1a9e598f9eafd3bf0fa6ef8294d5f693"
BASE=f"https://raw.githubusercontent.com/Hidencod/tge-assets/{REV}/"
out,evidence=map(Path,sys.argv[1:])
def fetch(path,maximum):
    req=urllib.request.Request(BASE+path,headers={"User-Agent":"KOS-qualification/1"})
    with urllib.request.urlopen(req,timeout=40) as f:
        data=f.read(maximum+1)
    assert len(data)<=maximum,path
    return data
def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
catalog=fetch("catalog.json",15_000_000)
license=fetch("LICENSE",10000)
assert git_blob(catalog)=="3c87083d966ee92b73bec0a6604deb5ec194e5b2"
assert git_blob(license)=="87fde4aced091c6e191fc86388dc59d570e2562d"
pack=next(p for p in json.loads(catalog)["packs"] if p["id"]=="mini-dungeon")
assert len(pack["models"])==30
manifest=[]
with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
    z.writestr("LICENSE.txt",license)
    for model in pack["models"]:
        name=model["file"]
        assert name.startswith("packs/mini-dungeon/") and name.endswith(".glb")
        assert ".." not in PurePosixPath(name).parts
        data=fetch(name,10_000_000)
        assert len(data)==model["size"] and data[:4]==b"glTF",name
        z.writestr(name,data)
        manifest.append({"path":name,"size":len(data),"sha256":hashlib.sha256(data).hexdigest(),"git_blob":git_blob(data)})
(evidence/"source-manifest.json").write_text(json.dumps({"repository":"https://github.com/Hidencod/tge-assets","revision":REV,"original_author":"Kenney","original_url":"https://kenney.nl/assets/mini-dungeon","catalog_blob":git_blob(catalog),"license_blob":git_blob(license),"files":manifest},indent=2))
print(f"Verified mirror catalog and fetched {len(manifest)} GLB files")
