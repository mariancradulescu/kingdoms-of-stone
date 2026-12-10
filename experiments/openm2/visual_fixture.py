"""Assemble a visual qualification fixture, not a game content/rules implementation.
All monster, item, and world coordinates are read from the exact upstream
server fixture. CC0 models are copied unchanged; the flat ground is only a
test raster using the existing documented assets format.
"""
import json
from pathlib import Path
import sys
import tomllib
import zipfile
from PIL import Image

archive,content,out=map(Path,sys.argv[1:])
out.mkdir(parents=True,exist_ok=True)
models=out/"models"
models.mkdir()
maps=tomllib.loads((content/"maps.toml").read_text())["map"]
monsters=tomllib.loads((content/"monsters.toml").read_text())["monster"]
items=tomllib.loads((content/"items.toml").read_text())["item"]
assert len(maps)==1 and len(monsters)==1 and len(items)==2
m=maps[0]
assert m["size"]==[256,256]
assert monsters[0]["vnum"]==1001 and {i["vnum"] for i in items}=={3001,3004}
model_names=["character-human","character-orc","weapon-sword","potion"]
with zipfile.ZipFile(archive) as z:
    for name in model_names:
        (models/(name+".glb")).write_bytes(z.read("packs/mini-dungeon/"+name+".glb"))
    (out/"SOURCE-LICENSE.txt").write_bytes(z.read("LICENSE.txt"))
for name in model_names[:2]:
    (models/(name+".actor.toml")).write_text(f'format = 1\nmodel = "{name}.glb"\n')
def q(x):return json.dumps(x)
lines=['format = 1','name = "KOS visual qualification fixture"','items = "items.toml"']
# The requested scenario is the existing upstream warrior fixture, race 0.
lines+=['[[player]]','race = 0','actor = "models/character-human.actor.toml"']
lines+=['[[monster]]',f'vnum = {monsters[0]["vnum"]}',f'name = {q(monsters[0]["name"])}','actor = "models/character-orc.actor.toml"']
lines+=['[[map]]','map = "m/map.toml"',f'at = {q(m["base"])}','size = [1,1]']
(out/"assets.toml").write_text("\n".join(lines)+"\n")
lines=['format = 1']
for i in items:
    lines+=['[[item]]',f'vnum = {i["vnum"]}',f'name = {q(i["name"])}',f'kind = {i["kind"]}',f'size = {i.get("size",1)}']
    for key in ("subtype","wear_flags","buy_price","sell_price"):
        if key in i: lines.append(f'{key} = {i[key]}')
    model="weapon-sword" if i["vnum"]==3001 else "potion"
    lines.append(f'model = "models/{model}.glb"')
(out/"items.toml").write_text("\n".join(lines)+"\n")
area=out/"m/000000"
area.mkdir(parents=True)
(out/"m/map.toml").write_text('format = 1\nsize = [1,1]\ncell = 2.0\nheight_step = 0.005\n[[texture]]\nnumber = 1\nfile = "ground.png"\nrepeat = [4.0,4.0]\n')
# Flat coloured surface deliberately used only for the rendering fixture.
Image.new("RGB",(16,16),(70,100,60)).save(out/"m/ground.png")
Image.new("I;16",(131,131),0).save(area/"heights.png")
Image.new("L",(258,258),1).save(area/"tiles.png")
Image.new("L",(256,256),0).save(area/"attributes.png")
print("Existing CC0 assets and exact upstream content mapping assembled; no new gameplay rules")
