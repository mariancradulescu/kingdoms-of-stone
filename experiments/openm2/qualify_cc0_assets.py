"""Inspect and render already published CC0 GLB files through OpenM2, unchanged."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess as sp
import sys
import zipfile
from PIL import Image

archive, client, output = map(lambda x:Path(x).resolve(),sys.argv[1:])
output.mkdir(parents=True,exist_ok=True)
root=output.parent/"source-pack"
root.mkdir()
with zipfile.ZipFile(archive) as z:
    assert sum(i.file_size for i in z.infolist())<200_000_000
    for i in z.infolist():
        p=PurePosixPath(i.filename)
        assert not p.is_absolute() and ".." not in p.parts and "\\" not in i.filename
        assert (i.external_attr>>16)&0o170000 != 0o120000
    z.extractall(root)
licenses=[p for p in root.rglob("*") if p.is_file() and "license" in p.name.lower() and p.suffix.lower() in (".txt",".md","")]
assert licenses,"No license text included"
license_text="\n".join(p.read_text(errors="replace") for p in licenses)
(output/"license.txt").write_text(license_text)
assert "CC0" in license_text or "Creative Commons Zero" in license_text, "No CC0 notice in delivered archive"
models=sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower()==".glb")
assert models,"No GLB assets in archive"
assert len(models)<=100
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
report={"source":"https://kenney.nl/assets/mini-dungeon","archive_sha256":digest(archive),"files":[],"models":[]}
report["files"]=[{"path":str(p.relative_to(root)),"sha256":digest(p),"bytes":p.stat().st_size} for p in sorted(root.rglob("*")) if p.is_file()]
env=dict(os.environ,WGPU_BACKEND="gl",LIBGL_ALWAYS_SOFTWARE="1")
for i,p in enumerate(models):
    # Existing view CLI handles GLB, materials, and textures.
    pic=output/f"model-{i:03}.png"
    log=output/f"model-{i:03}.log"
    try:
        proc=sp.run([str(client),"view","model",str(p),"--software","--size","512x512","--screenshot",str(pic)],cwd=p.parent,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=45)
        log.write_text(proc.stdout)
        ok=proc.returncode==0 and pic.is_file()
        colors=0
        if ok:
            with Image.open(pic) as im:
                colors=len(im.convert("RGB").getcolors(512*512) or [])
                ok=im.size==(512,512) and colors>1
        report["models"].append({"path":str(p.relative_to(root)),"returncode":proc.returncode,"rendered_nonuniform":ok,"distinct_colors":colors,"image":pic.name if pic.is_file() else None})
    except sp.TimeoutExpired:
        report["models"].append({"path":str(p.relative_to(root)),"rendered_nonuniform":False,"error":"timeout"})
    (output/"result.json").write_text(json.dumps(report,indent=2))
    print(report["models"][-1],flush=True)
passed=sum(m["rendered_nonuniform"] for m in report["models"])
print(f"KOS_CC0_RENDER_RESULT {passed}/{len(models)}",flush=True)
assert passed==len(models),"Some models failed; inspect actual evidence before adapting"
