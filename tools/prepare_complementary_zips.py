#!/usr/bin/env python3
"""Stage multiple eligible local ZIPs or qualified RARs, export effective native archive content,
and produce a source-selection draft with all byte conflicts visible.
No download, game executable launch, rights grant, or automatic conflict choice.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

if __package__:
    from .stage_reference_zip import stage
    from .assemble_reference_sources import keys, unique_object, game_name
    from .prepare_reference_corpus import digest, inventory, write_json
else:
    from stage_reference_zip import stage
    from assemble_reference_sources import keys, unique_object, game_name
    from prepare_reference_corpus import digest, inventory, write_json

def conflicts(records):
    return [{"name":name,"candidates":rows} for name,rows in sorted(records.items())
            if len({(r["bytes"],r["sha256"]) for r in rows})>1]

def prepare(plan,out,exporter):
    plan=Path(plan).resolve(strict=True)
    exporter=Path(exporter).resolve(strict=True)
    out=Path(out)
    if out.exists() or out.is_symlink():
        raise ValueError("new output required")
    out=out.resolve()
    ph=digest(plan)
    eh=digest(exporter)
    cfg=json.loads(plan.read_text(encoding="utf-8"),object_pairs_hook=unique_object)
    keys(cfg,["schema","sources","locale_source"])
    if cfg["schema"]!=1 or not isinstance(cfg["sources"],list) or not 1<=len(cfg["sources"])<=16:
        raise ValueError("expected 1–16 declared local archive sources")
    ids=set()
    archives=set()
    inputs=[]
    for src in cfg["sources"]:
        keys(src,["id","archive","sha256","version","provenance","permission"])
        sid=src["id"]
        if not isinstance(sid,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",sid) or sid.casefold() in ids:
            raise ValueError("invalid or duplicate source ID")
        ids.add(sid.casefold())
        if any(not isinstance(src[k],str) or not src[k].strip() for k in ("version","provenance","permission")):
            raise ValueError("explicit source declarations required")
        p=plan.parent/Path(src["archive"])
        if p.is_symlink() or not p.is_file():
            raise ValueError("expected eligible local regular archive")
        p=p.resolve(strict=True)
        if p in archives or p.is_relative_to(out):
            raise ValueError("duplicate archive or overlapping output")
        archives.add(p)
        inputs.append((src,p))
    if cfg["locale_source"] not in [s["id"] for s,_ in inputs]:
        raise ValueError("explicit locale source required")
    with tempfile.TemporaryDirectory(prefix=".kos-corpus-",dir=out.parent) as tmp:
        temp=Path(tmp)
        work=temp/"prepared"
        work.mkdir()
        (work/"sources").mkdir()
        (work/"evidence").mkdir()
        manifest={"schema":2,"sources":[],"choices":{},
                  "locale":{"source":cfg["locale_source"],"path":"locale.cfg"},
                  "music":{"mounts":[],"choices":{},"archive_overrides":[]}}
        packed={}
        music={}
        evidence=[]
        for i,(src,archive) in enumerate(inputs):
            sid=src["id"]
            staged=temp/f"stage-{i}"
            client=stage(archive,staged,src["sha256"],src["provenance"])
            before=inventory(client)
            decoded=work/"sources"/sid
            proc=subprocess.run([str(exporter),"--client",str(client),str(decoded)],
                                capture_output=True,text=True,check=False)
            if proc.returncode:
                raise RuntimeError(f"native export failed for {sid}: "+proc.stderr[-1000:])
            report=json.loads((decoded/"pack-export.json").read_text(encoding="utf-8"))
            if (report.get("mode")!="client_native_vfs" or report.get("skipped")!=0
                    or not report.get("written") or report["written"]!=len(report["entries"])):
                raise ValueError(f"incomplete clear native source: {sid}")
            exported={}
            for row in report["entries"]:
                name=game_name(row["game_path"])
                rel=("drive_d/"+name[3:] if name.startswith("d:/") else "relative/"+name)
                if name in exported or row["status"]!="written" or row["relative_path"]!=rel:
                    raise ValueError("ambiguous native export report")
                path=decoded/rel
                if path.is_symlink() or not path.is_file() or path.stat().st_size!=row["bytes"]:
                    raise ValueError("native export payload mismatch")
                exported[name]=rel
                packed.setdefault(name,[]).append({"source":sid,"path":rel,
                    "archive":row["source_archive"],"bytes":row["bytes"],"sha256":digest(path)})
            payloads={r["path"] for r in inventory(decoded) if r["path"]!="pack-export.json"}
            if payloads!=set(exported.values()):
                raise ValueError("unaccounted native export payloads")
            if (client/"locale.cfg").is_file():
                shutil.copyfile(client/"locale.cfg",decoded/"locale.cfg")
            if (client/"BGM").is_dir():
                shutil.copytree(client/"BGM",decoded/"BGM")
                manifest["music"]["mounts"].append({"source":sid,"directory":"BGM"})
                for p in sorted((decoded/"BGM").iterdir()):
                    music.setdefault(p.name,[]).append({"source":sid,"path":"BGM/"+p.name,
                        "bytes":p.stat().st_size,"sha256":digest(p)})
            if inventory(client)!=before or digest(archive)!=src["sha256"]:
                raise RuntimeError("original source changed during export")
            shutil.copyfile(staged/"manifest.json",work/"evidence"/(sid+"-stage.json"))
            evidence.append({"id":sid,"archive_sha256":src["sha256"],
                "stage_report_sha256":digest(work/"evidence"/(sid+"-stage.json")),
                "native_report_sha256":digest(decoded/"pack-export.json"),
                "effective_files":report["written"],"shadowed":len(report["shadowed"])})
            manifest["sources"].append({k:src[k] for k in ("id","version","provenance","permission")}
                |{"root":"sources/"+sid,"mounts":[{"directory":"relative","prefix":""},
                  {"directory":"drive_d","prefix":"d:"}]})
            shutil.rmtree(staged)
        if not (work/"sources"/cfg["locale_source"]/"locale.cfg").is_file():
            raise ValueError("chosen locale source has no original locale.cfg")
        # Show all possible loose-versus-packed overlaps before selection.
        overlaps=[{"name":name,"loose":rows,"packed":packed["bgm/"+name]}
                  for name,rows in sorted(music.items()) if "bgm/"+name in packed]
        if digest(plan)!=ph or digest(exporter)!=eh:
            raise RuntimeError("plan or exporter changed")
        write_json(work/"assembly.json",manifest)
        write_json(work/"qualification.json",{"schema":1,"plan_sha256":ph,
            "exporter_sha256":eh,"sources":evidence,"packed_conflicts":conflicts(packed),
            "music_conflicts":conflicts(music),"music_archive_overlaps":overlaps,
            "selection_finalized":False,"rights_verified":False,"runtime_verified":False})
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        work.rename(out)
    return out/"assembly.json"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","out","exporter"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    print("KOS_LOCAL_ZIP_SOURCE_DRAFT_PASS",prepare(a.plan,a.out,a.exporter))

if __name__=="__main__":
    main()
