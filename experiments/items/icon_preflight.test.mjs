import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {createRequire} from "node:module";
import {preflight} from "./icon_preflight.mjs";
const upstream=path.resolve(process.argv[2]),root=path.resolve(process.argv[3]),out=path.resolve(process.argv[4]);
fs.mkdirSync(root,{recursive:true});fs.mkdirSync(out,{recursive:true});
const pack=path.join(root,"pack"),dir=path.join(pack,"archive/icon/item");
fs.mkdirSync(dir,{recursive:true});
const list=path.join(root,"item_list.txt");
const file=path.join(dir,"fixture.tga");
// Tiny four-pixel RGBA format test, not a game asset or product graphic.
// Use uncompressed top-left 32-bit TGA with explicit alpha.
const header=Buffer.alloc(18);header[2]=2;header.writeUInt16LE(2,12);header.writeUInt16LE(2,14);header[16]=32;header[17]=0x28;
const rgba=Buffer.from([255,0,0,255,0,255,0,128,0,0,255,255,50,80,100,64]);
const bgra=Buffer.from(rgba);for(let i=0;i<bgra.length;i+=4){[bgra[i],bgra[i+2]]=[bgra[i+2],bgra[i]]}
fs.writeFileSync(file,Buffer.concat([header,bgra]));
fs.writeFileSync(list,"1\tTEST\ticon/item/fixture.tga\n");
const report={scope:"local format fixture only; existing converter, no game resources",checks:[]};
function check(name,fn){fn();report.checks.push(name)}
const manifest=preflight(pack,list);
check("exact source path",()=>assert.equal(manifest[0].path.replaceAll("\\","/"),"archive/icon/item/fixture.tga"));
const result=spawnSync(process.execPath,[path.join(upstream,"scripts/convert-icons.mjs"),pack],{cwd:upstream,env:{...process.env,M2_ITEM_LIST:list},encoding:"utf8"});
fs.writeFileSync(path.join(out,"converter.log"),(result.stdout??"")+(result.stderr??""));
check("actual upstream converter successful",()=>{assert.equal(result.status,0);assert.match(result.stdout,/done: 1 ok, 0 no-file, 0 failed/)});
const sharp=createRequire(path.join(upstream,"package.json"))("sharp");
const image=await sharp(path.join(upstream,"public/icons/items/fixture.webp")).raw().ensureAlpha().toBuffer({resolveWithObject:true});
check("lossless pixel and alpha preservation",()=>{assert.equal(image.info.width,2);assert.equal(image.info.height,2);assert.deepEqual(image.data,rgba)});
const dup=path.join(pack,"patch/icon/item");
fs.mkdirSync(dup,{recursive:true});fs.copyFileSync(file,path.join(dup,"fixture.tga"));
check("reject duplicate basename",()=>assert.throws(()=>preflight(pack,list),/ambiguous/));
fs.rmSync(dup,{recursive:true});
fs.writeFileSync(list,"1\tTEST\ticon/weapon/fixture.tga\n");
check("reject incorrect source directory",()=>assert.throws(()=>preflight(pack,list),/path differs/));
fs.writeFileSync(list,"1\tTEST\ticon/item/missing.tga\n");
check("reject absent icon",()=>assert.throws(()=>preflight(pack,list),/missing/));
report.manifest=manifest;report.passed=report.checks.length;
fs.writeFileSync(path.join(out,"result.json"),JSON.stringify(report,null,2));console.log(JSON.stringify(report));
