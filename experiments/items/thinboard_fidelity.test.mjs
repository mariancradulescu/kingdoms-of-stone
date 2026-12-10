// Verify the existing MIT ThinBoard assembler against the actual source cells.
// Data-only binary fixture, no alternative product art.
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {createRequire} from "node:module";
const upstream=path.resolve(process.argv[2]),root=path.resolve(process.argv[3]),out=path.resolve(process.argv[4]);
const pack=path.join(root,"pack"),dir=path.join(pack,"ETC/ymir work/ui/pattern");
fs.mkdirSync(dir,{recursive:true});fs.mkdirSync(out,{recursive:true});
const names=["corner_lefttop","line_top","corner_righttop","line_left",null,"line_right","corner_leftbottom","line_bottom","corner_rightbottom"];
const expected=Buffer.alloc(48*48*4);
const hashes=[];
const {createHash}=await import("node:crypto");
for(const [i,name] of names.entries()){
    if(!name)continue;
    const rgba=Buffer.alloc(16*16*4);
    // Each tile carries position-specific pixels and alpha.
    for(let y=0;y<16;y++)for(let x=0;x<16;x++){
        const p=(y*16+x)*4;
        const alpha=(x+y)%2===0?255:128;
        rgba.set([i*16+x,y*16, (i+1)*20,alpha],p);
        const dst=((Math.floor(i/3)*16+y)*48+(i%3)*16+x)*4;
        expected.set(rgba.subarray(p,p+4),dst);
    }
    const header=Buffer.alloc(18);
    header[2]=2;header.writeUInt16LE(16,12);header.writeUInt16LE(16,14);header[16]=32;header[17]=0x28;
    const bgra=Buffer.from(rgba);for(let p=0;p<bgra.length;p+=4)[bgra[p],bgra[p+2]]=[bgra[p+2],bgra[p]];
    const data=Buffer.concat([header,bgra]);
    const file="thinboard_"+name+".tga";
    fs.writeFileSync(path.join(dir,file),data);
    hashes.push({file,sha256:createHash("sha256").update(data).digest("hex")});
}
const run=()=>spawnSync(process.execPath,[path.join(upstream,"scripts/build-board.mjs"),pack],{cwd:upstream,encoding:"utf8"});
const p=run();
fs.writeFileSync(path.join(out,"assemble.log"),(p.stdout??"")+(p.stderr??""));
assert.equal(p.status,0);
const sharp=createRequire(path.join(upstream,"package.json"))("sharp");
const dest=path.join(upstream,"public/ui/board.webp");
const img=await sharp(dest).ensureAlpha().raw().toBuffer({resolveWithObject:true});
assert.equal(img.info.width,48);assert.equal(img.info.height,48);assert.equal(img.info.channels,4);
let alphaMismatches=0,rgbMismatches=0,centerNonzero=0,maxRgb=0;
for(let y=0;y<48;y++)for(let x=0;x<48;x++){
    let i=(y*48+x)*4;
    if(img.data[i+3]!==expected[i+3])alphaMismatches++;
    if(x>=16&&x<32&&y>=16&&y<32&&img.data.subarray(i,i+4).some(v=>v!==0))centerNonzero++;
    for(let k=0;k<3;k++){
        const err=Math.abs(img.data[i+k]-expected[i+k]);
        if(err)rgbMismatches++;
        maxRgb=Math.max(maxRgb,err);
    }
}
const report={scope:"actual existing ThinBoard assembler, generated binary test only",tiles:8,pixels:2304,alphaMismatches,rgbMismatches,maxRgb,centerNonzero,hashes};
fs.rmSync(path.join(dir,"thinboard_line_bottom.tga"));
fs.rmSync(dest);
const missing=run();
fs.writeFileSync(path.join(out,"missing.log"),(missing.stdout??"")+(missing.stderr??""));
report.missingRejected=missing.status!==0&&!fs.existsSync(dest);
report.pass=alphaMismatches===0&&rgbMismatches===0&&centerNonzero===0&&report.missingRejected;
fs.writeFileSync(path.join(out,"result.json"),JSON.stringify(report,null,2));
console.log(JSON.stringify(report));
assert(report.pass,"preserve exact pixels; no tolerance relaxation");
