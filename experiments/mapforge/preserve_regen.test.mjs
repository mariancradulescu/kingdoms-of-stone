import fs from "node:fs";
import assert from "node:assert/strict";
import {mapforgeRegenAdapter} from "./preserve_regen.mjs";
const adapter=mapforgeRegenAdapter(fs.readFileSync(process.argv[2],"utf8"));
const report={scope:"canonical regen file field conservation; no game behavior asserted",checks:[]};
function check(name,fn){fn();report.checks.push(name);}
const source=[
 "m 10 20 0 0 9 2 5m 37 0 123",
 "g 50 60 4 5 7 0 1h30m 100 2 456",
 "ga 30 40 1 1 3 8 0s 0 1 457",
 "r 10 20 3 4 255 0 2m 23 1 789",
 "s 0 0 0 0 0 0 15s 100 3 912",
 "e 11 12 3 4 4"
].join("\n");
const rows=adapter.parse(source);
check("six documented types",()=>assert.equal(rows.map(r=>r.type).join(","),"m,g,ga,r,s,e"));
check("z field including exception and byte boundary",()=>assert.equal(rows.map(r=>r.z).join(","),"9,7,3,255,0,4"));
check("zero count retained",()=>assert.equal(rows[0].count,0));
check("time tokens retained including zero",()=>assert.equal(rows.slice(0,5).map(r=>r.resp).join(","),"5m,1h30m,0s,2m,15s"));
check("percentage tokens retained, no behavior inferred",()=>assert.equal(rows.slice(0,5).map(r=>r.perc).join(","),"37,100,0,23,100"));
const serialized=adapter.serialize(rows);
check("all fields roundtrip",()=>assert.equal(serialized.trim().split("\n").slice(1).map(l=>l.trim().split(/\s+/).join(" ")).join("\n"),source));
check("prior parser loses zero count and z",()=>{
  const old=adapter.original.parseRegen(source);
  assert.equal(old[0].count,1);
  assert.equal(old[0].z,undefined);
});
for(const [name,input] of [
 ["unknown type","x 10 20 0 0 9 2 5m 37 0 123"],
 ["missing field","m 10 20 0 0 9 2 5m 37 0"],
 ["bad z","m 10 20 0 0 256 2 5m 37 0 123"],
 ["negative count","m 10 20 0 0 9 2 5m 37 -1 123"],
 ["unsupported duration","m 10 20 0 0 9 2 5 37 0 123"],
 ["invalid coordinate","m x 20 0 0 9 2 5m 37 0 123"],
 ["malformed exception","e 11 12 3 4"]
])check("reject "+name,()=>assert.throws(()=>adapter.parse(input)));
check("changed row rejected rather than silently defaulted",()=>assert.throws(()=>adapter.serialize([{...rows[0],z:undefined}])));
report.passed=report.checks.length;
fs.writeFileSync(process.argv[3],JSON.stringify(report,null,2));
console.log(JSON.stringify(report));
