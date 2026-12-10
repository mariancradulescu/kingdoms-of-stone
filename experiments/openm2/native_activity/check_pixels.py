"""Check visible synthetic upstream model and expected background, not just a changed screenshot."""
from PIL import Image
import sys

im = Image.open(sys.argv[1]).convert("RGB")
colors = {"blue": (0,0,255), "green": (0,255,0)}
bg = colors[sys.argv[2]]
model = (200,100,50)
def similar(pixel, rgb):
    return all(abs(a-b)<=15 for a,b in zip(pixel,rgb))
data = list(im.getdata())
bg_count = sum(similar(p,bg) for p in data)
model_count = sum(similar(p,model) for p in data)
print(f"{im.size}: background={bg_count}/{len(data)} model={model_count}/{len(data)}")
assert bg_count > len(data)*0.20 and model_count > len(data)*0.05
