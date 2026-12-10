"""Build a historical-art visual fixture from actual existing files.
The map placement is test-only; no new KOS world, game rules, or art style approved.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess as sp
import sys
import urllib.request
from PIL import Image

assets, texture_repo, evidence, client = map(lambda p:Path(p).resolve(),sys.argv[1:])
rev="5e3acf0c239070b5fb82317dab0f60dbc71ed0a4"
base=f"https://huggingface.co/datasets/rxr1/0ad-art-glb/resolve/{rev}/engine/"
sources={
 "units-han-hero-infantry-han-xin":"b6af65e52236f00a85ae2d66636ae89f70d4ef205635f813262a9cb593e2bc6d",
 "structures-han-house":"50b8abb2b2fffeb4b23290427254c6693b4e370ff083498fa61c2885f96a308c",
 "flora-trees-cypress-large-branches":"e91eda546478a00152eb450826c16bf4744bf38a7c5bdb9db16e255fb66e1574",
 "fauna-wolf":None,
}
manifest=[]
def sha(data):return hashlib.sha256(data).hexdigest()
for name,expected in sources.items():
    url=base+name+"/"+name+".glb"
    req=urllib.request.Request(url,headers={"User-Agent":"KOS-visual-qualification/1"})
    with urllib.request.urlopen(req,timeout=60) as f:data=f.read(25_000_001)
    assert len(data)<=25_000_000 and data[:4]==b"glTF"
    assert expected is None or sha(data)==expected
    (assets/"models"/(name+".glb")).write_bytes(data)
    n,t=struct.unpack_from("<II",data,12)
    assert t==0x4e4f534a
    j=json.loads(data[20:20+n])
    manifest.append({"url":url,"sha256":sha(data),"bytes":len(data),"animations":[a.get("name") for a in j.get("animations",[])],"skins":len(j.get("skins",[])),"license":"CC BY-SA 3.0"})
# Actual texture files discovered from the pinned original-art mirror, not invented.
paths=sp.check_output(["git","-C",str(texture_repo),"ls-tree","-r","--name-only","HEAD"],text=True).splitlines()
(evidence/"texture-inventory.txt").write_text("\n".join(paths))
candidate=[p for p in paths if p.lower().startswith("textures/") and "grass" in Path(p).name.lower() and Path(p).suffix.lower() in (".png",".jpg",".dds",".tga") and not any(x in Path(p).stem.lower() for x in ("normal","norm","spec","mask","alpha"))]
assert candidate,"No actual grass texture path found"
# Prefer a terrain source, then deterministic path ordering.
candidate.sort(key=lambda p:("terrain" not in p.lower(),p))
texture=None
for path in candidate[:12]:
    data=sp.check_output(["git","-C",str(texture_repo),"show","HEAD:"+path])
    import io
    try:
        with Image.open(io.BytesIO(data)) as im:
            if min(im.size)<64:continue
            rgb=im.convert("RGB")
            rgb.save(assets/"m/ground.png")
            texture={"path":path,"source_sha256":sha(data),"source_dimensions":im.size,"png_sha256":sha((assets/"m/ground.png").read_bytes())}
            break
    except Exception:continue
assert texture,"No usable existing texture"
manifest.append({"repository":"https://github.com/Calinou/0ad-assets","revision":"dc94c7e4d6fc08130a5f13fdf616801c1943cb27","license":"CC BY-SA 3.0",**texture})
(assets/"models/character-human.actor.toml").write_text('format = 1\nmodel = "units-han-hero-infantry-han-xin.glb"\n')
(assets/"models/character-orc.actor.toml").write_text('format = 1\nmodel = "fauna-wolf.glb"\n')
# The existing model includes its own baked gear. Do not attach the test sword twice.
p=assets/"items.toml"
p.write_text(p.read_text().replace('model = "models/weapon-sword.glb"\n',''))
# Existing game fixture enters around x34, y82. Map axes x east, y north (negative south).
(assets/"m/000000/area.toml").write_text('format = 1\n[[object]]\nmodel = "/models/structures-han-house.glb"\nat = [38.0,-90.0,0.0]\n[[object]]\nmodel = "/models/flora-trees-cypress-large-branches.glb"\nat = [27.0,-86.0,0.0]\n[[object]]\nmodel = "/models/flora-trees-cypress-large-branches.glb"\nat = [43.0,-85.0,0.0]\n')
(evidence/"source-manifest-historical.json").write_text(json.dumps(manifest,indent=2))
(evidence/"ATTRIBUTION.txt").write_text("Historical assets: 0 A.D. art by Wildfire Games https://www.wildfiregames.com/ ; CC BY-SA 3.0 https://creativecommons.org/licenses/by-sa/3.0/ . Converted GLBs rxr1/0ad-art-glb "+rev+"; textures via Calinou/0ad-assets dc94c7e4d6fc08130a5f13fdf616801c1943cb27. Existing CC0 Kenney fixture parts remain under CC0. Output historical screenshots under CC BY-SA 3.0. No final art selection.\n")
# Isolate map-only renderer from the game interface, then the actual animation path.
env=dict(os.environ,WGPU_BACKEND="gl",LIBGL_ALWAYS_SOFTWARE="1")
cmds={
 "map-only":["view","map","m","--assets",str(assets),"--at","36,82","--distance","15","--pitch","35","--software","--size","960x540"],
 "map-top":["view","map","m","--assets",str(assets),"--at","36,82","--distance","30","--pitch","89","--software","--size","960x540"],
 "animated-actor":["view","model",str(assets/"models/units-han-hero-infantry-han-xin.glb"),"--anim",str(assets/"models/units-han-hero-infantry-han-xin.glb"),"--frames","4","--software","--size","384x384"],
 "wolf":["view","model",str(assets/"models/fauna-wolf.glb"),"--software","--size","512x512"]
}
report={}
for name,args in cmds.items():
    p=evidence/(name+".png")
    proc=sp.run([str(client),*args,"--screenshot",str(p)],env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=120)
    (evidence/(name+".log")).write_text(proc.stdout)
    result={"returncode":proc.returncode,"image":p.name if p.exists() else None}
    if p.exists():
        with Image.open(p) as im:
            rgb=im.convert("RGB")
            colors=rgb.getcolors(rgb.width*rgb.height) or []
            result["distinct_colors"]=len(colors)
            result["black_fraction"]=sum(n for n,c in colors if max(c)<=5)/(rgb.width*rgb.height)
    report[name]=result
    print(name,result,flush=True)
(evidence/"map-diagnostics.json").write_text(json.dumps(report,indent=2))
# No forced success: all failures recorded and later game scene still attempted.
assert all(x["returncode"]==0 and x.get("distinct_colors",0)>16 and x.get("black_fraction",1)<0.85 for x in report.values()),report
