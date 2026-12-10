"""Preserve RGBA bytes in the original ThinBoard assembly.
Keep existing TGA decoding, source filenames and exact placement table.
"""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"scripts/build-board.mjs"
s=p.read_text()
old="return sharp(Buffer.from(t.pixels), { raw: { width: t.width, height: t.height, channels: 4 } }).png().toBuffer()"
new="""if (t.width !== 16 || t.height !== 16 || t.pixels.length !== 16*16*4)
        throw new Error("unexpected ThinBoard source dimensions: "+name)
    return Buffer.from(t.pixels)"""
assert s.count(old)==1
s=s.replace(old,new,1)
a=s.index("await sharp({ create:")
b=s.index("\nconsole.log(",a)
part=s[a:b]
start=part.index(".composite([")+len(".composite(")
end=part.index("])",start)+1
placement=part[start:end]
replacement="""const placements = """+placement+"""
const pixels = Buffer.alloc(48*48*4)
const occupied = new Set()
for (const {input,left,top} of placements) {
    for (let y=0;y<16;y++) for (let x=0;x<16;x++) {
        const pos=(top+y)*48+left+x
        if (pos<0 || pos>=48*48 || occupied.has(pos)) throw new Error("invalid overlapping placement")
        occupied.add(pos)
        const src=(y*16+x)*4
        input.copy(pixels,pos*4,src,src+4)
    }
}
await sharp(pixels,{raw:{width:48,height:48,channels:4}})
    .webp({lossless:true,exact:true})
    .toFile(`${OUT}/board.webp`)
"""
p.write_text(s[:a]+replacement+s[b:])
