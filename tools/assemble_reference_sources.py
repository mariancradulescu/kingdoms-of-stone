#!/usr/bin/env python3
"""Assemble eligible, already accessible Metin2 files from complementary sources.

This is local-only, deterministic and uses the existing native EterPack writer.
It does not download archives, acquire rights, run game scripts or establish
cross-version behavioral equivalence. Explicit choices resolve differing bytes.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile

MAX_FILE=64*1024*1024
MAX_BATCH=64*1024*1024
MAX_BATCH_ROWS=4096
MAX_FILES=300000

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def write_json(path,value):
    with path.open("x",encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")

def game_name(name):
    if not isinstance(name,str) or not name.isascii() or len(name.encode())>160:
        raise ValueError("unsupported game path width or encoding")
    name=name.replace("\\","/").lower()
    rest=name[3:] if name.startswith("d:/") else name
    parts=rest.split("/")
    if not rest or any(p in ("",".","..") for p in parts) or any(
        ord(c)<32 or ord(c)>126 or c in ':*?"<>|' for c in rest):
        raise ValueError("unsafe or unsupported game path")
    return name

def keys(obj,expected):
    if not isinstance(obj,dict) or set(obj)!=set(expected):
        raise ValueError("invalid or unexpected manifest fields")

def unique_object(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError("duplicate JSON field")
        result[k]=v
    return result

def source_path(root,rel):
    if not isinstance(rel,str) or "\\" in rel or ":" in rel:
        raise ValueError("invalid relative source path")
    path=PurePosixPath(rel)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("source path escapes root")
    p=root
    for part in path.parts:
        p=p/part
        if p.is_symlink():
            raise ValueError("symbolic link in source")
    return p

def scan_music(config,roots,packed):
    keys(config,["mounts","choices","archive_overrides"])
    if not isinstance(config["mounts"],list) or not isinstance(config["choices"],dict):
        raise ValueError("invalid music selection")
    records={}
    seen=set()
    mounted=set()
    total=0
    for mount in config["mounts"]:
        keys(mount,["source","directory"])
        sid=mount["source"]
        if sid not in roots or sid in mounted:
            raise ValueError("unknown or repeated music source")
        mounted.add(sid)
        folder=source_path(roots[sid],mount["directory"])
        if not folder.is_dir():
            raise ValueError("missing loose music directory")
        for p in sorted(folder.iterdir()):
            if p.suffix.lower()!=".mp3":
                continue
            if p.is_symlink() or not p.is_file() or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*",p.name):
                raise ValueError("unsafe loose music member")
            name=p.name.lower()
            if (sid,name) in seen:
                raise ValueError("ambiguous loose music name within source")
            seen.add((sid,name))
            size=p.stat().st_size
            total+=size
            if not 0<size<=MAX_FILE or total>12*1024**3 or len(seen)>MAX_FILES:
                raise ValueError("loose music inventory exceeds limits")
            records.setdefault(name,[]).append({"source":sid,
                "path":p.relative_to(roots[sid]).as_posix(),"name":name,
                "bytes":size,"sha256":digest(p)})
    selected=[]
    used=set()
    overrides=set()
    packed={r["game_path"]:r for r in packed}
    for name,candidates in sorted(records.items()):
        different=len({(c["bytes"],c["sha256"]) for c in candidates})>1
        if different:
            matches=[c for c in candidates if c["source"]==config["choices"].get(name)]
            if len(matches)!=1:
                raise ValueError("unresolved loose music conflict: "+name)
            row=matches[0]
            used.add(name)
        else:
            row=min(candidates,key=lambda c:c["source"])
        archive=packed.get("bgm/"+name)
        if archive and (archive["bytes"],archive["sha256"])!=(row["bytes"],row["sha256"]):
            overrides.add(name)
        selected.append({**row,"alternatives":candidates,"packed_alternative":archive})
    if set(config["choices"])!=used:
        raise ValueError("unused or unnecessary music choice")
    declared=config["archive_overrides"]
    if not isinstance(declared,list) or any(not isinstance(n,str) for n in declared) or len(set(declared))!=len(declared) or set(declared)!=overrides:
        raise ValueError("explicit loose-over-packed music override required for differing bytes")
    return selected

def scan(manifest,base):
    schema=manifest.get("schema")
    keys(manifest,["schema","sources","choices","locale"]+(["music"] if schema==2 else []))
    if schema not in (1,2) or not isinstance(manifest["sources"],list) or not manifest["sources"]:
        raise ValueError("invalid manifest schema or no sources")
    records,roots,metadata={}, {}, {}
    total=0
    for src in manifest["sources"]:
        keys(src,["id","root","version","provenance","permission","mounts"])
        sid=src["id"]
        if not isinstance(sid,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",sid) or sid in roots:
            raise ValueError("invalid or duplicate source ID")
        for field in ("version","provenance","permission"):
            if not isinstance(src[field],str) or not src[field].strip():
                raise ValueError("missing source provenance declaration")
        root=base/Path(src["root"])
        if root.is_symlink() or not root.is_dir():
            raise ValueError("expected local source directory")
        root=root.resolve(strict=True)
        if any(root==r or root.is_relative_to(r) or r.is_relative_to(root) for r in roots.values()):
            raise ValueError("source roots must be distinct and nonoverlapping")
        roots[sid]=root
        metadata[sid]={k:src[k] for k in ("id","version","provenance","permission","mounts")}
        if not isinstance(src["mounts"],list) or not src["mounts"]:
            raise ValueError("source requires explicit mount mappings")
        seen=set()
        for mount in src["mounts"]:
            keys(mount,["directory","prefix"])
            folder=source_path(root,mount["directory"])
            if not folder.is_dir():
                raise ValueError("missing mount directory")
            prefix=mount["prefix"]
            if not isinstance(prefix,str) or prefix.endswith("/"):
                raise ValueError("mount prefix must not end with slash")
            for p in sorted(folder.rglob("*")):
                if p.is_symlink():
                    raise ValueError("symbolic link in mount")
                if p.is_dir():
                    continue
                if not p.is_file():
                    raise ValueError("nonregular source file")
                rel=p.relative_to(folder).as_posix()
                name=game_name(prefix+"/"+rel if prefix else rel)
                if name in seen:
                    raise ValueError("ambiguous game identity within one source")
                seen.add(name)
                size=p.stat().st_size
                if size>MAX_FILE:
                    raise ValueError("source file exceeds native assembly limit")
                total+=1
                if total>MAX_FILES:
                    raise ValueError("source inventory limit exceeded")
                row={"source":sid,"path":p.relative_to(root).as_posix(),
                     "game_path":name,"bytes":size,"sha256":digest(p)}
                records.setdefault(name,[]).append(row)
    if not records:
        raise ValueError("empty source inventory")
    choices=manifest["choices"]
    if not isinstance(choices,dict) or any(game_name(n)!=n for n in choices):
        raise ValueError("choices must be keyed by canonical game path")
    selected,conflicts,used=[],[],set()
    for name,candidates in sorted(records.items()):
        different=len({(c["bytes"],c["sha256"]) for c in candidates})>1
        if different:
            chosen=choices.get(name)
            matches=[c for c in candidates if c["source"]==chosen]
            if len(matches)!=1:
                raise ValueError(f"unresolved differing source files: {name}")
            row=matches[0]
            used.add(name)
            conflicts.append({"game_path":name,"selected_source":chosen,"alternatives":candidates})
        else:
            row=min(candidates,key=lambda c:c["source"])
        selected.append({**row,"alternatives":candidates})
    if set(choices)!=used:
        raise ValueError("unused or unnecessary conflict choice")
    loc=manifest["locale"]
    keys(loc,["source","path"])
    if loc["source"] not in roots:
        raise ValueError("unknown locale source")
    path=source_path(roots[loc["source"]],loc["path"])
    if not path.is_file() or path.stat().st_size>65536:
        raise ValueError("missing or oversized locale.cfg")
    locale={"source":loc["source"],"path":loc["path"],"bytes":path.stat().st_size,"sha256":digest(path)}
    music=scan_music(manifest["music"],roots,selected) if schema==2 else []
    return roots,{"schema":schema,"sources":metadata,"selected":selected,"conflicts":conflicts,
                  "music":music,
                  "locale":locale,"source_candidates":total,
                  "permission_declarations_independently_verified":False,
                  "reference_compatibility_verified":False}

def batches(rows):
    batch=[]
    size=0
    for row in rows:
        if batch and (size+row["bytes"]>MAX_BATCH or len(batch)>=MAX_BATCH_ROWS):
            yield batch
            batch=[]
            size=0
        batch.append(row)
        size+=row["bytes"]
    if batch:
        yield batch

def assemble(manifest_path,out,packer):
    manifest_path=manifest_path.resolve(strict=True)
    packer=packer.resolve(strict=True)
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"),object_pairs_hook=unique_object)
    input_hash=digest(manifest_path)
    packer_hash=digest(packer)
    roots,selection=scan(manifest,manifest_path.parent)
    out=out.resolve()
    if out.exists() or any(out.is_relative_to(r) or r.is_relative_to(out) for r in roots.values()):
        raise ValueError("output must be new and outside source roots")
    out.mkdir()
    client=out/"client"
    pack=client/"pack"
    pack.mkdir(parents=True)
    write_json(out/"selection.json",selection)
    report={"schema":1,"complete":False,"manifest_sha256":input_hash,"packer_sha256":packer_hash,
            "selected_files":len(selection["selected"]),"source_count":len(roots),
            "conflicts_resolved":len(selection["conflicts"]),"archives":[],
            "music_files":[],
            "reference_fidelity_verified":False,"runtime_verified":False,
            "actual_game_data_verified":False}
    try:
        locale=selection["locale"]
        shutil.copyfile(source_path(roots[locale["source"]],locale["path"]),client/"locale.cfg")
        if digest(client/"locale.cfg")!=locale["sha256"]:
            raise RuntimeError("locale changed during assembly")
        if selection["music"]:
            bgm=client/"BGM"
            bgm.mkdir()
            for row in selection["music"]:
                target=bgm/row["name"]
                shutil.copyfile(source_path(roots[row["source"]],row["path"]),target)
                if target.stat().st_size!=row["bytes"] or digest(target)!=row["sha256"]:
                    raise RuntimeError("loose music changed during assembly")
                report["music_files"].append({"name":row["name"],"source":row["source"],"sha256":row["sha256"]})
        with tempfile.TemporaryDirectory() as tmp:
            for index,batch in enumerate(batches(selection["selected"])):
                plan=Path(tmp)/f"{index}.json"
                rows=[{"name":r["game_path"],"path":str(source_path(roots[r["source"]],r["path"])),
                       "bytes":r["bytes"]} for r in batch]
                write_json(plan,rows)
                stem=pack/f"kos_{index:05d}"
                # Native writer reads the same bytes back via actual Archive reader.
                result=subprocess.run([str(packer),str(plan),str(stem)],capture_output=True,text=True,check=False)
                if result.returncode or result.stdout.strip()!=f"KOS_NATIVE_PACK_READBACK_PASS {len(batch)}":
                    raise RuntimeError("native archive writer/readback failed: "+result.stderr[-1000:])
                archive={ext:digest(stem.with_suffix(ext)) for ext in (".eix",".epk")}
                report["archives"].append({"name":stem.name,"files":len(batch),"sha256":archive})
        roots_after,selection_after=scan(manifest,manifest_path.parent)
        if roots_after!=roots or selection_after!=selection or digest(manifest_path)!=input_hash or digest(packer)!=packer_hash:
            raise RuntimeError("source or tool changed during assembly")
        report["source_unchanged"]=True
        report["native_archive_readback"]=True
        report["complete"]=True
        return report
    except Exception as e:
        report["error"]=str(e)
        raise
    finally:
        write_json(out/"result.json",report)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--packer",type=Path,required=True)
    args=parser.parse_args()
    assemble(args.manifest,args.out,args.packer)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
