// Preserve fields lost by the exact MIT-licensed MapForge regen parser.
// This adapter operates on canonical documented rows, not server behavior.
// Reject unknown syntax instead of silently normalizing or guessing.
import assert from "node:assert/strict";
import vm from "node:vm";

function one(s,a,b) {
    assert.equal(s.split(a).length,2,"pinned source boundary changed");
    return s.replace(a,b);
}

export function mapforgeRegenAdapter(html) {
    const begin=html.indexOf("  parseRegen(txt){");
    const end=html.indexOf("  parseBlocks(txt){",begin);
    assert(begin>=0 && end>begin);
    let code=html.slice(begin,end);
    const original=vm.runInNewContext("(new (class {"+code+"})())",Object.create(null),{timeout:1000});
    code=one(code,"sy:+p[4]||0,dir:0","sy:+p[4]||0,z:+p[5],dir:0");
    code=one(code,"dir:+p[6]||0, resp:p[7]","z:+p[5], dir:+p[6]||0, resp:p[7]");
    code=one(code,"count:+p[9]||1","count:+p[9]");
    code=one(code,"int(r.sx),int(r.sy),0].join","int(r.sx),int(r.sy),int(r.z)].join");
    code=one(code,"int(r.sx),int(r.sy),0,int(r.dir)","int(r.sx),int(r.sy),int(r.z),int(r.dir)");
    const patched=vm.runInNewContext("(new (class {"+code+"})())",Object.create(null),{timeout:1000});

    // Scope deliberately restricted to canonical rows from server-regen.md.
    // Unknown, malformed, quoted or ambiguous rows fail closed. No defaults.
    function canonical(text) {
        const rows=[];
        for(const [index,line] of text.split(/\r?\n/).entries()){
            const t=line.trim();
            if(!t||t.startsWith("#")||t.startsWith("//"))continue;
            const p=t.split("//",1)[0].trim().split(/[ \t]+/);
            const label="line "+(index+1);
            assert(["m","g","ga","r","s","e"].includes(p[0]),label+": unsupported type");
            assert.equal(p.length,p[0]==="e"?6:11,label+": wrong column count");
            const ints=p[0]==="e"?[1,2,3,4,5]:[1,2,3,4,5,6,8,9,10];
            for(const i of ints){
                assert(/^[+-]?\d+$/.test(p[i])&&Number.isSafeInteger(Number(p[i])),label+": invalid integer at column "+i);
            }
            assert(Number(p[5])>=0&&Number(p[5])<=255,label+": z outside byte");
            if(p[0]!=="e"){
                assert(Number(p[6])>=0&&Number(p[6])<=255,label+": direction outside byte");
                assert(/^(?:\d+[hms])+$/.test(p[7]),label+": unsupported time syntax");
                assert(Number(p[9])>=0,label+": negative count");
            }
            rows.push(p);
        }
        return rows;
    }
    function parse(text){
        const tokens=canonical(text);
        const rows=patched.parseRegen(text);
        assert.equal(rows.length,tokens.length);
        for(let i=0;i<rows.length;i++){
            const row=rows[i],p=tokens[i];
            assert.equal(row.type,p[0]);
            for(const [key,col] of [["x",1],["y",2],["sx",3],["sy",4],["z",5]])assert.equal(row[key],Number(p[col]));
            if(row.type!=="e"){
                for(const [key,col] of [["dir",6],["count",9],["vnum",10]])assert.equal(row[key],Number(p[col]));
                assert.equal(row.resp,p[7]);
                assert.equal(row.perc,p[8]);
            }
        }
        return rows;
    }
    function serialize(rows){
        const text=patched.serializeRegen(rows);
        const readback=parse(text);
        // Full semantic equality over represented fields, including z and 0.
        assert.equal(JSON.stringify(readback),JSON.stringify(rows),"loss during serialization");
        return text;
    }
    return {parse,serialize,original};
}
