"""Qualify existing historical art assets, not a KOS art decision.
Fetch exact immutable dataset revision and retain source attribution.
No dataset code or model import scripts are executed.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import sys
import urllib.parse
import urllib.request
from PIL import Image

client,out=map(lambda p:Path(p).resolve(),sys.argv[1:])
out.mkdir(parents=True,exist_ok=True)
root=out.parent/"candidate-art"
root.mkdir()
repo="rxr1/0ad-art-glb"
base="https://huggingface.co"
def get(url,limit):
    req=urllib.request.Request(url,headers={"User-Agent":"KOS-visual-qualification/1.0"})
    with urllib.request.urlopen(req,timeout=60) as f:
        data=f.read(limit+1)
    if len(data)>limit: raise ValueError(f"size limit: {url}")
    return data
rev="5e3acf0c239070b5fb82317dab0f60dbc71ed0a4"
meta=json.loads(get(f"{base}/api/datasets/{repo}/revision/{rev}",10_000_000))
assert meta["sha"]==rev
assert re.fullmatch(r"[a-f0-9]{40,64}",rev)
assert meta.get("cardData",{}).get("license")=="cc-by-sa-3.0",meta.get("cardData")
(out/"dataset-metadata.json").write_text(json.dumps(meta,indent=2))
readme=get(f"{base}/datasets/{repo}/resolve/{rev}/README.md",2_000_000)
(out/"dataset-README.md").write_bytes(readme)
assert b"Wildfire Games" in readme and b"CC BY-SA 3.0" in readme
# Select actual catalog paths: known card examples and discovered Han unit paths.
known=["structures-han-house","fauna-horse-cherrybay","flora-trees-cypress-large-branches",
       "units-macedonians-hero-infantry-swordsman-alexander"]
paths={s["rfilename"] for s in meta.get("siblings",[]) if "rfilename" in s}
han=sorted(p for p in paths if re.fullmatch(r"engine/units-han-[^/]+/[^/]+\.glb",p))
# Prefer armed humanoid models, not siege machines, where the actual catalog provides them.
han=[p for p in han if any(x in p for x in ("swordsman","spearman","archer","hero")) and not any(x in p for x in ("cavalry","chariot","horse"))]
chosen=[f"engine/{x}/{x}.glb" for x in known]
chosen+=han[:6]
assert len(chosen)>=4
manifest=[]
env=dict(os.environ,WGPU_BACKEND="gl",LIBGL_ALWAYS_SOFTWARE="1")
for i,path in enumerate(dict.fromkeys(chosen)):
    rec={"path":path,"revision":rev,"license":"CC BY-SA 3.0","original_author":"Wildfire Games","author_url":"https://www.wildfiregames.com/","license_url":"https://creativecommons.org/licenses/by-sa/3.0/","source_project":"https://play0ad.com/","conversion":"rxr1/0ad-art-glb"}
    try:
        data=get(f"{base}/datasets/{repo}/resolve/{rev}/{urllib.parse.quote(path)}",25_000_000)
        assert data[:4]==b"glTF" and struct.unpack_from("<I",data,4)[0]==2
        n,t=struct.unpack_from("<II",data,12)
        assert t==0x4e4f534a and n<=len(data)-20
        gltf=json.loads(data[20:20+n])
        rec.update(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),animations=[a.get("name","") for a in gltf.get("animations",[])],skins=len(gltf.get("skins",[])),required_extensions=gltf.get("extensionsRequired",[]))
        p=root/Path(path).name
        p.write_bytes(data)
        pic=out/f"{i:02}-{p.stem}.png"
        result=sp.run([str(client),"view","model",str(p),"--software","--size","768x768","--screenshot",str(pic)],env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=90)
        (out/f"{i:02}-{p.stem}.log").write_text(result.stdout)
        rec["returncode"]=result.returncode
        rec["rendered"]=False
        if result.returncode==0 and pic.is_file():
            with Image.open(pic) as im:
                rec["colors"]=len(im.convert("RGB").getcolors(im.width*im.height) or [])
                rec["rendered"]=rec["colors"]>16
        rec["screenshot"]=pic.name if pic.is_file() else None
    except Exception as e:
        rec["rendered"]=False
        rec["error"]=str(e)
    manifest.append(rec)
    (out/"qualification.json").write_text(json.dumps(manifest,indent=2))
    print(json.dumps(rec),flush=True)
(out/"ATTRIBUTION.txt").write_text("0 A.D. art by Wildfire Games (https://www.wildfiregames.com/). CC BY-SA 3.0 https://creativecommons.org/licenses/by-sa/3.0/. GLB conversion by rxr1, https://huggingface.co/datasets/rxr1/0ad-art-glb, exact revision "+rev+". Rendered screenshots are qualification derivatives under CC BY-SA 3.0. No claim of ownership.\n")
passed=sum(x["rendered"] for x in manifest)
print(f"KOS_HISTORICAL_ART_RENDER {passed}/{len(manifest)}")
assert passed==len(manifest),"Some actual assets did not qualify; inspect logs"
