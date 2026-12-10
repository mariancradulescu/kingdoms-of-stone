// Strict qualification adapter around the existing MIT icon converter.
// Only checks its known basename-based resolution; does not replace conversion.
// Local authorized pack input only, no game downloads or generated product art.
import {readdirSync, readFileSync, statSync} from "node:fs";
import {join,basename} from "node:path";
import {createHash} from "node:crypto";
import assert from "node:assert/strict";

export function preflight(pack,list){
    const norm=s=>s.replaceAll("\\","/").toLowerCase();
    const candidates=new Map();
    for(const entry of readdirSync(pack,{recursive:true})){
        const key=norm(String(entry));
        if(!/(^|\/)icon\/.*\.tga$/.test(key)||!statSync(join(pack,entry)).isFile())continue;
        const name=basename(key);
        if(!candidates.has(name))candidates.set(name,[]);
        candidates.get(name).push({relative:entry,normalized:key});
    }
    const rows=[];
    for(const [i,line] of readFileSync(list,"utf8").split(/\r?\n/).entries()){
        if(!line.trim()||line.trim().startsWith("#"))continue;
        const fields=line.split("\t");
        assert(fields.length>=3&&/^\d+$/.test(fields[0]),"invalid row "+(i+1));
        const ref=norm(fields[2].trim());
        assert(ref.endsWith(".tga")&&!ref.split("/").includes(".."),"unsupported icon path "+ref);
        const found=candidates.get(basename(ref))??[];
        // Upstream converter uses a flat basename output. Ambiguous names
        // cannot be faithfully represented by it; reject rather than guess.
        assert.equal(found.length,1,"missing or ambiguous icon "+ref);
        const f=found[0];
        assert(f.normalized===ref||f.normalized.endsWith("/"+ref),"basename matches but path differs "+ref);
        const bytes=readFileSync(join(pack,f.relative));
        rows.push({vnum:fields[0],source_ref:ref,path:f.relative,sha256:createHash("sha256").update(bytes).digest("hex")});
    }
    assert(rows.length,"empty item list");
    return rows;
}
