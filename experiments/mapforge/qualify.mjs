// Evaluate only the pinned MapForge parser/serializer method block.
// No remote page, UI runtime, game data, or network is invoked.
import fs from "node:fs";
import assert from "node:assert/strict";
import vm from "node:vm";
const html=fs.readFileSync(process.argv[2],"utf8");
const out=process.argv[3];
const begin=html.indexOf("  parseSetting(txt){");
const end=html.indexOf("  // ================= sector layer bitmaps",begin);
assert(begin>=0 && end>begin);
const parser=vm.runInNewContext("(new (class {"+html.slice(begin,end)+"})())",Object.create(null),{timeout:1000});
const report={scope:"pinned MapForge parser and serializer, internal format fixtures only",checks:[],limitations:[]};
function check(name,condition){report.checks.push({name,pass:!!condition});assert(condition,name);}
const setting=parser.parseSetting('MapSize 2 3\nBasePosition 960000 270000\nCellScale 200\nTextureSet "textureset/test.txt"\n');
check("map dimensions",setting.mapSizeX===2&&setting.mapSizeY===3);
check("map origin preserved",setting.baseX===960000&&setting.baseY===270000);
check("texture reference",setting.textureSet==="textureset/test.txt");
const rows=parser.parseRegen('m 10 20 3 4 0 2 5m 37 2 123\nr 5 6 1 1 0 0 2m 23 1 456\ne 11 12 3 4 0\n');
check("spawn types parsed",rows.length===3&&rows[1].type==="r"&&rows[2].type==="e");
check("probability and time retained",rows[0].perc==="37"&&rows[0].resp==="5m"&&rows[1].perc==="23");
const reread=parser.parseRegen(parser.serializeRegen(rows));
check("spawn semantics roundtrip",JSON.stringify(rows)===JSON.stringify(reread));
const obj=parser.parseAreadata('AreaDataFile\nStart Object000\n10 20 30\n123456\n12#34#56\n7\n8 9\nEnd Object\nObjectCount 1\n');
check("objects coordinates and CRC",obj.length===1&&obj[0].crc===123456&&obj[0].x===10&&obj[0].y===20&&obj[0].z===30);
check("orientation, bias and portals",obj[0].yaw===12&&obj[0].pitch===34&&obj[0].roll===56&&obj[0].bias===7&&obj[0].portals.join(",")==="8,9");
check("object roundtrip",JSON.stringify(obj)===JSON.stringify(parser.parseAreadata(parser.serializeAreadata(obj))));
const lost=parser.parseRegen('m 10 20 3 4 9 2 5m 37 2 123\n');
const words=parser.serializeRegen(lost).trim().split("\n").at(-1).split(/\s+/);
report.limitations.push({name:"nonzero z field",source:9,exported:Number(words[5]),loss:Number(words[5])!==9});
const zero=parser.parseRegen('m 10 20 3 4 0 2 5m 37 0 123\n');
report.limitations.push({name:"zero count",source:0,parsed:zero[0].count,loss:zero[0].count!==0});
report.production_approved=false;
fs.writeFileSync(out,JSON.stringify(report,null,2));
console.log(JSON.stringify(report));
assert(report.limitations.every(x=>x.loss),"expected pinned-source limitations changed; review");
