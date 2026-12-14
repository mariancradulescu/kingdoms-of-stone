#!/usr/bin/env python3
"""Read remaining client metadata from already verified source snapshots.

Export only recognized clear resource declarations, never execute a game file,
read a private key, or try to unlock a protected pack. Preserve exact member
identities privately; report aggregate counts in CI.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
import shutil
from pathlib import Path, PurePosixPath
import struct
import subprocess
import tempfile
import zipfile

from .large_mirror_handoff import SOURCES, acquire, digest
from .qualify_private_drive_archive import safe_member, index_header
from .rar_pack_reader import open_archive
from .export_verified_loose_media import CERT, CERT_SHA, MEDIA, SLICE, MAX_PARTS

# Actual client declarations needed by the existing assembler and renderer.
DECLARATIONS = {
    "locale.cfg", "atlasinfo.txt", "mapindex.txt", "mapproperty.txt",
    "item_list.txt", "itemdesc.txt", "item_names.txt", "mob_names.txt",
    "skilldesc.txt", "skilltable.txt", "npclist.txt", "motlist.txt",
    "textureset.txt", "texturelist.txt", "propertylist.txt",
}
INDEX_EXT = {".eix", ".dict", ".index", ".hyp2", ".idx"}
PACK_EXT = INDEX_EXT | {".epk", ".pack", ".data", ".com", ".devilay", ".ecpk"}
MAX_DECLARATION = 8*1024**2
MAX_TOTAL_DECLARATIONS = 64*1024**2
MAX_INDEX = 16*1024**2
MAX_INDEX_TOTAL = 512*1024**2


def declaration(path):
    name = path.name.lower()
    return name in DECLARATIONS or (name == "index" and path.parent.name.lower()=="pack")


def inspect(original, output):
    rows, selected, excluded, headers = [], [], Counter(), Counter()
    budget = 0
    data_bytes = 0
    with open_archive(original) as archive, zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as out:
        for i, member in enumerate(archive.infolist()):
            if member.is_dir():
                continue
            path = PurePosixPath(member.filename.replace("\\","/"))
            ext = path.suffix.lower()
            row = {"ordinal":i,"path":str(path),"bytes":member.file_size,
                   "extension":ext,"classification":"other"}
            rows.append(row)
            if ext in MEDIA:
                row["classification"]="previous_media_stage"
            elif path.parent.name.lower()=="pack" and (ext in PACK_EXT or (not ext and not declaration(path) and not path.name.startswith("_"))):
                row["classification"]="pack_candidate"
                # Read full bounded index members only, not large data packs.
                # A signature is a format observation, not proof of decoding.
                if (ext in INDEX_EXT and safe_member(member)
                        and 0<member.file_size<=MAX_INDEX
                        and budget+member.file_size<=MAX_INDEX_TOTAL):
                    budget += member.file_size
                    data=bytearray()
                    length=0
                    try:
                        with archive.open(member) as f:
                            while block:=f.read(1024**2):
                                data.extend(block)
                                length+=len(block)
                                if length>member.file_size:
                                    raise ValueError("index exceeds declared size")
                        if length!=member.file_size:
                            raise ValueError("index length mismatch")
                        kind=index_header(data[:16],length)
                        target="original-indexes/"+str(i)+".bin"
                        out.writestr(target,data)
                        row["index_payload"]=target
                        row["index_sha256"]=hashlib.sha256(data).hexdigest()
                        row["index_class"]=kind
                        row["index_header_verified"]=True
                        headers[kind]+=1
                    except Exception as exc:
                        row["index_class"]="unreadable"
                        headers["unreadable"]+=1
                else:
                    row["index_class"]="not_read"
            elif declaration(path):
                row["classification"]="client_declaration"
                if not safe_member(member) or not 0<member.file_size<=MAX_DECLARATION or data_bytes+member.file_size>MAX_TOTAL_DECLARATIONS:
                    excluded["unsupported_member_or_size"]+=1
                    continue
                try:
                    data=bytearray()
                    with archive.open(member) as f:
                        while block:=f.read(1024**2):
                            data.extend(block)
                            if len(data)>member.file_size:
                                raise ValueError("oversized member")
                    if len(data)!=member.file_size:
                        raise ValueError("short member")
                    if b"\x00" in data:
                        excluded["non_text_declaration"]+=1
                        continue
                    value=hashlib.sha256(data).hexdigest()
                    target="declarations/"+str(i)+".bin"
                    out.writestr(target,data)
                    selected.append({**row,"payload":target,"sha256":value})
                    data_bytes+=len(data)
                except Exception as exc:
                    excluded[type(exc).__name__]+=1
        counts=Counter(r["classification"] for r in rows)
        manifest={"schema":1,"entries":rows,"declarations":selected,"excluded":dict(excluded)}
        encoded=json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2).encode()+b"\n"
        out.writestr("manifest.json",encoded)
    with zipfile.ZipFile(output) as out:
        if out.read("manifest.json")!=encoded or out.testzip() is not None:
            raise ValueError("private report readback failed")
        for r in rows:
            if "index_payload" in r:
                data=out.read(r["index_payload"])
                if len(data)!=r["bytes"] or hashlib.sha256(data).hexdigest()!=r["index_sha256"]:
                    raise ValueError("original index readback failed")
        for r in selected:
            data=out.read(r["payload"])
            if len(data)!=r["bytes"] or hashlib.sha256(data).hexdigest()!=r["sha256"]:
                raise ValueError("private declaration readback failed")
    return {"outer_files":len(rows),"classes":dict(counts),
            "declarations_exported":len(selected),"declaration_bytes":data_bytes,
            "locale_cfg_exported":sum(PurePosixPath(r["path"]).name.lower()=="locale.cfg" for r in selected),
            "pack_index_exported":sum(PurePosixPath(r["path"]).name.lower()=="index" for r in selected),
            "excluded_declarations":dict(excluded),"bounded_index_header_classes":dict(headers),
            "index_bytes_read":budget,"original_indexes_preserved":sum("index_payload" in r for r in rows),
            "manifest_sha256":hashlib.sha256(encoded).hexdigest(),
            "inner_packs_decoded":False,"rights_verified":False,"runtime_verified":False}



def native_clear_hyperion(original, bundle, work):
    """Reuse the pinned native reader only for demonstrably clear index pairs."""
    with zipfile.ZipFile(bundle) as z:
        manifest=json.loads(z.read("manifest.json"))
        candidates=[r for r in manifest["entries"]
                    if r.get("index_class") in ("plain_candidate","clear_container_candidate")
                    and r["extension"] in (".hyp2",".idx")]
    result={"eligible_clear_indexes":len(candidates),"native_files_exported":0,
            "native_entries_skipped":0,"native_pairs_exported":0,
            "native_pairs_deferred":0,"native_bytes":0}
    if not candidates:
        return result
    project=Path(__file__).resolve().parents[1]
    engine=work/"openm2"
    engine.mkdir()
    build_env=dict(os.environ,CARGO_PROFILE_DEV_DEBUG="0",CARGO_PROFILE_DEV_STRIP="symbols")
    try:
        # Use the exact same common adapters and native export example as the
        # already validated same-source corpus workflow.
        for command in [
            ["git","init","-q",str(engine)],
            ["git","-C",str(engine),"fetch","--depth=1","https://github.com/OpenM2-dev/openm2.git","6f6e5710d56439c2212725105d856aef410d007b"],
            ["git","-C",str(engine),"checkout","--detach","FETCH_HEAD"],
            ["python3",str(project/"experiments/openm2/prepare_common_source.py"),str(engine),str(work/"common-source.json")],
            ["sudo","apt-get","install","-y","--no-install-recommends","libasound2-dev","pkg-config"],
            ["rustup","toolchain","install","1.99.1","--profile","minimal"],
        ]:
            subprocess.run(command,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=build_env)
        example=engine/"crates/m2-cli/examples/kos_export_clear_pack.rs"
        example.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(project/"experiments/openm2/export_clear_pack_source.rs",example)
        subprocess.run(["cargo","+1.99.1","build","--locked","-p","m2-cli","--example","kos_export_clear_pack"],
                       cwd=engine,env=build_env,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        binary=engine/"target/debug/examples/kos_export_clear_pack"
    except Exception as exc:
        result["native_build_failure"]=type(exc).__name__
        result["native_pairs_deferred"]=len(candidates)
        return result
    with open_archive(original) as archive, zipfile.ZipFile(bundle,"a",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        members={m.filename.replace("\\","/"):m for m in archive.infolist() if not m.is_dir()}
        for row in candidates:
            # Suffix adaptation is permitted only after clear header qualification;
            # never substitute or try a protected key.
            stem=PurePosixPath(row["path"])
            companion=str(stem.with_suffix(".com" if row["extension"]==".hyp2" else ".data"))
            member=members.get(companion)
            if member is None or not safe_member(member):
                result["native_pairs_deferred"]+=1
                continue
            with tempfile.TemporaryDirectory(prefix="native-clear-",dir=work) as t:
                temp=Path(t)
                try:
                    if member.file_size+2*1024**3>shutil.disk_usage(temp).free:
                        raise ValueError("insufficient pair staging disk")
                    ix=temp/"pair.eix"
                    ix.write_bytes(z.read(row["index_payload"]))
                    if digest(ix)!=row["index_sha256"]:
                        raise ValueError("source index mismatch")
                    epk=temp/"pair.epk"
                    size=0
                    with archive.open(member) as f, epk.open("xb") as o:
                        while block:=f.read(1024**2):
                            size+=len(block)
                            if size>member.file_size:
                                raise ValueError("companion size mismatch")
                            o.write(block)
                    if size!=member.file_size:
                        raise ValueError("companion size mismatch")
                    out=temp/"decoded"
                    subprocess.run([str(binary),str(ix),str(out)],check=True,
                                   stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                    export=json.loads((out/"pack-export.json").read_text())
                    files=[x for x in out.rglob("*") if x.is_file()]
                    total=sum(x.stat().st_size for x in files)
                    if result["native_bytes"]+total>SLICE*(MAX_PARTS-2):
                        # Keep the qualified index and source original; do not silently
                        # pretend the bounded handoff carried an oversized export.
                        result["native_pairs_deferred"]+=1
                        continue
                    rows=[]
                    for file in sorted(files):
                        if file.is_symlink():
                            raise ValueError("unexpected native symlink")
                        name=f"native/{row['ordinal']}/"+file.relative_to(out).as_posix()
                        rows.append({"path":name,"bytes":file.stat().st_size,"sha256":digest(file)})
                    for file,r in zip(sorted(files),rows):
                        z.write(file,r["path"])
                    z.writestr(f"native/{row['ordinal']}/readback.json",
                               json.dumps(rows,sort_keys=True)+"\n")
                    result["native_files_exported"]+=export["written"]
                    result["native_entries_skipped"]+=export["skipped"]
                    result["native_pairs_exported"]+=1
                    result["native_bytes"]+=total
                except Exception:
                    result["native_pairs_deferred"]+=1
    # Verify every output member from the final bundle, not just its ZIP CRC.
    with zipfile.ZipFile(bundle) as z:
        for name in z.namelist():
            if name.startswith("native/") and name.endswith("/readback.json"):
                for r in json.loads(z.read(name)):
                    h=hashlib.sha256()
                    n=0
                    with z.open(r["path"]) as f:
                        while block:=f.read(1024**2):
                            h.update(block)
                            n+=len(block)
                    if n!=r["bytes"] or h.hexdigest()!=r["sha256"]:
                        raise ValueError("native output readback mismatch")
    return result

def run(source,out):
    out.mkdir(parents=True,exist_ok=False)
    s=SOURCES[source]
    receipt={"source":source,"archive_sha256":s["sha256"],"archive_bytes":s["bytes"],
             "source_verified":False,"completed":False,"original_uploaded":False}
    try:
        if digest(CERT)!=CERT_SHA:
            raise ValueError("recipient certificate mismatch")
        with tempfile.TemporaryDirectory(prefix="kos-client-declarations-",dir=out.parent) as temp:
            work=Path(temp)
            original=work/"original"
            acquire(source,original)
            receipt["source_verified"]=True
            bundle=work/"result.zip"
            receipt.update(inspect(original,bundle))
            if source=="HYPERION2":
                receipt["native_clear_export"]=native_clear_hyperion(original,bundle,work)
            receipt["bundle_bytes"]=bundle.stat().st_size
            receipt["bundle_sha256"]=digest(bundle)
            size=bundle.stat().st_size
            count=(size+SLICE-1)//SLICE
            if not 1<=count<=MAX_PARTS:
                raise RuntimeError("private result exceeds bounded handoff")
            receipt["parts"]=[]
            with bundle.open("rb") as f:
                for i in range(count):
                    raw=work/"slice.bin"
                    with raw.open("xb") as w:
                        remaining=min(SLICE,size-i*SLICE)
                        while remaining:
                            block=f.read(min(1024**2,remaining))
                            if not block:
                                raise ValueError("short result")
                            w.write(block)
                            remaining-=len(block)
                    encrypted=out/f"part-{i:03}.cms"
                    subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-gcm","-in",str(raw),
                                    "-outform","DER","-out",str(encrypted),str(CERT)],check=True)
                    receipt["parts"].append({"index":i,"bytes":raw.stat().st_size,"sha256":digest(raw),
                                             "encrypted_bytes":encrypted.stat().st_size,"encrypted_sha256":digest(encrypted)})
                    raw.unlink()
            if digest(original)!=s["sha256"]:
                raise ValueError("original archive changed")
            receipt["completed"]=True
    except Exception as exc:
        receipt["failure_type"]=type(exc).__name__
        raise RuntimeError("remaining client data stage failed; see aggregate receipt") from None
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print("KOS_CLIENT_DECLARATIONS_RECEIPT",json.dumps(receipt,sort_keys=True),flush=True)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as output:
            output.write(f"parts={len(receipt['parts'])}\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",choices=SOURCES,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.source,a.out)
