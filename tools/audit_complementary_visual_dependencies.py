#!/usr/bin/env python3
"""Find missing visual dependencies in selected complementary Metin2 sources.

Reuse the exact independent MIT dependency extractor. Static declared
references only; do not treat a heuristic or a matching path as proof of
runtime behavior, asset rights, or full version parity.
"""
import argparse
from collections import Counter, defaultdict
import importlib
import hashlib
import json
from pathlib import Path
import subprocess
import sys

if __package__:
    from .assemble_reference_sources import scan, source_path, game_name, unique_object
else:
    from assemble_reference_sources import scan, source_path, game_name, digest, unique_object

REV="078d39a41a3ef17c9e09fb9807956cb1a2f16641"
BLOBS={
    "LICENSE":"cf0c5a4e2dd969881c61718c1def6cb6ef4a59bf",
    "tools/audit_sources.py":"c66a74719c0897f5596b4e3c334ca85309d1bd04",
    "tools/audit_city_asset_dependencies.py":"58ad44199b1e3322a6bac022891fc2d2bf7a0524",
    "tools/tests/test_asset_dependencies.py":"07c0226f2df803c7b45c17a06e1ce26505eabe17",
}
SCAN_EXT={".mse",".mde",".spt",".ifl",".mss"}
IMAGE_AUDIO={".dds",".tga",".png",".jpg",".jpeg",".wav",".mp3"}
MAX_SCAN=8*1024*1024
MAX_EDGES=500000

def oracle_module(root):
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
    if git("rev-parse","HEAD")!=REV or git("status","--porcelain","--untracked-files=all"):
        raise ValueError("independent oracle revision/cleanliness mismatch")
    for path,blob in BLOBS.items():
        if (root/path).is_symlink() or git("hash-object",path)!=blob:
            raise ValueError("independent oracle blob mismatch: "+path)
    modules=("audit_city_asset_dependencies","audit_sources")
    if any(n in sys.modules for n in modules):
        raise ValueError("oracle modules already loaded")
    sys.path.insert(0,str(root/"tools"))
    prior=sys.dont_write_bytecode
    sys.dont_write_bytecode=True
    try:
        mod=importlib.import_module(modules[0])
        for n in modules:
            if Path(sys.modules[n].__file__).resolve()!=root/"tools"/(n+".py"):
                raise ValueError("unexpected independent module path")
        return mod
    finally:
        sys.dont_write_bytecode=prior
        sys.path.pop(0)

def references(oracle,path,data):
    # The independent extractor strips drive prefixes. Keep that identity
    # only as a comparison key; actual source names remain intact below.
    normalized=oracle.normalize_resource_reference(path)
    ext=Path(normalized).suffix
    if ext==".mse":
        for ref in oracle.extract_quoted_references(data):
            yield ref,oracle.normalize_dependency(normalized,ref),"effect_declared","declared"
    elif ext==".mde":
        for ref in oracle.extract_mde_texture_references(data):
            yield ref,oracle.normalize_dependency(normalized,ref),"effect_mesh_texture","binary_string_candidate"
    elif ext==".spt":
        selected,_=oracle.extract_spt_runtime_textures(data)
        for ref in selected:
            target=(Path(normalized).parent/(Path(ref).stem+".dds")).as_posix()
            yield ref,oracle.normalize_resource_reference(target),"speedtree_runtime_texture","classic_wrapper_candidate"
    elif ext in {".ifl",".mss"}:
        for line in oracle.decode_legacy_text(data).splitlines():
            ref=line.strip().strip('"')
            if ref and not ref.startswith(("#","//")) and Path(ref.replace("\\","/")).suffix.casefold() in IMAGE_AUDIO:
                yield ref,oracle.normalize_dependency(normalized,ref),"script_declared","declared"

def audit(manifest_path,oracle):
    if manifest_path.is_symlink() or not manifest_path.is_file() or manifest_path.stat().st_size>64*1024*1024:
        raise ValueError("expected bounded local manifest")
    raw=manifest_path.read_bytes()
    manifest=json.loads(raw,object_pairs_hook=unique_object)
    roots,selection=scan(manifest,manifest_path.parent)
    index=defaultdict(list)
    for row in selection["selected"]:
        index[oracle.normalize_resource_reference(row["game_path"])].append(row)
    edges=[]
    counts=Counter()
    blocked=[]
    unscanned_gr2=[]
    sources=Counter()
    for row in selection["selected"]:
        path=row["game_path"]
        ext=Path(path).suffix
        if ext==".gr2":
            unscanned_gr2.append(path)
        if ext not in SCAN_EXT:
            continue
        if row["bytes"]>MAX_SCAN:
            blocked.append({"game_path":path,"reason":"bounded scanner size"})
            continue
        p=source_path(roots[row["source"]],row["path"])
        data=p.read_bytes()
        if len(data)!=row["bytes"] or hashlib.sha256(data).hexdigest()!=row["sha256"]:
            raise RuntimeError("source changed during scan")
        unique=set()
        sources[ext]+=1
        for ref,target,relation,confidence in references(oracle,path,data):
            key=(ref,target,relation)
            if key in unique:
                continue
            unique.add(key)
            if len(edges)>=MAX_EDGES:
                raise ValueError("dependency edge limit exceeded")
            # No path traversal, implicit alias rewrite, or fallback by basename.
            try:
                if game_name(target)!=target:
                    raise ValueError("noncanonical target")
                candidates=index.get(target,[])
                status=("missing" if not candidates else
                        "ambiguous_normalized_identity" if len(candidates)>1 else
                        "candidate_resolved")
            except ValueError:
                candidates=[]
                status="unsupported_reference"
            counts[status]+=1
            edges.append({"from":path,"from_source":row["source"],"reference":ref,
                          "normalized_target":target,"relation":relation,"confidence":confidence,
                          "status":status,"candidates":[{"game_path":c["game_path"],"source":c["source"],
                              "sha256":c["sha256"]} for c in candidates]})
    roots_after,selection_after=scan(manifest,manifest_path.parent)
    if roots_after!=roots or selection_after!=selection or manifest_path.read_bytes()!=raw:
        raise RuntimeError("source selection changed during audit")
    return {"schema":1,"oracle_revision":REV,"oracle_blobs":BLOBS,
            "source_selection_count":len(selection["selected"]),"source_count":len(roots),
            "scanned_files":dict(sorted(sources.items())),"counts":dict(sorted(counts.items())),
            "edges":edges,"unscanned_gr2":unscanned_gr2,"blocked":blocked,
            "source_unchanged":True,"static_scan_completed":True,
            "complete_dependency_graph_verified":False,"runtime_verified":False,
            "reference_fidelity_verified":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--oracle",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    oracle=oracle_module(a.oracle.resolve(strict=True))
    report=audit(a.manifest.resolve(strict=True),oracle)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")
    print("KOS_COMPLEMENTARY_VISUAL_DEPENDENCY_SCAN_PASS")
if __name__=="__main__":
    main()
