#!/usr/bin/env python3
"""Try the remaining actual single-file pack families with standard archive readers.
No protected archive access, key extraction, password guesses or game execution.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zipfile
import os

from .large_mirror_handoff import SOURCES, acquire, digest
from .rar_pack_reader import open_archive
from .qualify_private_drive_archive import safe_member
from .export_verified_loose_media import CERT, CERT_SHA, SLICE, MAX_PARTS

MAX_FILE=64*1024**2
MAX_TOTAL=SLICE*(MAX_PARTS-2)
CHUNK=1024**2

def selected(name,source):
    p=PurePosixPath(name.replace("\\","/"))
    if p.parent.name.lower()!="pack":
        return False
    if source=="HARDCORE":
        return p.suffix.lower()==".devilay"
    return not p.suffix and p.name.lower()!="index" and not p.name.startswith("_")

def format_hint(head):
    if head.startswith((b"PK\x03\x04",b"PK\x05\x06",b"PK\x07\x08")): return "zip"
    if head.startswith(b"7z\xbc\xaf\x27\x1c"): return "7z"
    if head.startswith(b"Rar!\x1a\x07"): return "rar"
    if head.startswith(b"\x1f\x8b"): return "gzip"
    if head.startswith(b"BZh"): return "bzip2"
    if head.startswith(b"\xfd7zXZ\x00"): return "xz"
    if len(head)>=262 and head[257:262]==b"ustar": return "tar"
    return "unrecognized"

def valid_name(name):
    p=PurePosixPath(name.replace("\\","/"))
    return not p.is_absolute() and not any(x in (".","..") for x in p.parts) and "\x00" not in name

def export_standard(path,bundle,ordinal,remaining):
    # A ZIP may have a leading stub; actual central directory parsing, not
    # a guessed name or signature, is the acceptance criterion.
    rows=[]
    seen=set()
    n=0
    def add(name,size,stream):
        nonlocal n
        if not valid_name(name) or name in seen or not 0<=size<=MAX_FILE or n+size>remaining:
            raise ValueError("unqualified standard member or export bound")
        data=stream.read(size+1)
        if len(data)!=size:
            raise ValueError("standard member length mismatch")
        sha=hashlib.sha256(data).hexdigest()
        target=f"payload/{ordinal}/{len(rows):06}.bin"
        bundle.writestr(target,data)
        rows.append({"name":name,"bytes":size,"sha256":sha,"payload":target})
        seen.add(name)
        n+=size
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as a:
            infos=[m for m in a.infolist() if not m.is_dir()]
            if len(infos)>300000 or sum(m.file_size for m in infos)>remaining or any(
                m.flag_bits&1 or not valid_name(m.filename) or m.file_size>MAX_FILE
                or stat.S_IFMT(m.external_attr>>16) not in (0,stat.S_IFREG) for m in infos):
                return "zip_unqualified",[],0
            for m in infos:
                with a.open(m) as f:
                    add(m.filename,m.file_size,f)
        return "zip",rows,n
    # Only ordinary tar or recognized compression envelopes are attempted.
    with path.open("rb") as f: hint=format_hint(f.read(512))
    if hint not in ("tar","gzip","bzip2","xz"):
        return hint,[],0
    try:
        a=tarfile.open(path,"r:*")
    except tarfile.TarError:
        return "unsupported_compressed_container",[],0
    with a:
        infos=[m for m in a.getmembers() if not m.isdir()]
        if len(infos)>300000 or sum(m.size for m in infos)>remaining or any(
            not m.isfile() or not valid_name(m.name) or m.size>MAX_FILE for m in infos):
            return "tar_unqualified",[],0
        for m in infos:
            with a.extractfile(m) as f:
                add(m.name,m.size,f)
    return "tar",rows,n

def run(source,out):
    out.mkdir(parents=True,exist_ok=False)
    s=SOURCES[source]
    receipt={"source":source,"archive_sha256":s["sha256"],"archive_bytes":s["bytes"],
             "source_verified":False,"completed":False,"parts":[]}
    try:
        if digest(CERT)!=CERT_SHA: raise ValueError("recipient certificate mismatch")
        with tempfile.TemporaryDirectory(prefix="kos-inner-",dir=out.parent) as temp:
            work=Path(temp)
            original=work/"original"
            acquire(source,original)
            receipt["source_verified"]=True
            bundle=work/"result.zip"
            rows=[]
            total=0
            with open_archive(original) as a, zipfile.ZipFile(bundle,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
                for i,m in enumerate(a.infolist()):
                    if m.is_dir() or not selected(m.filename,source):
                        continue
                    r={"ordinal":i,"name":m.filename,"bytes":m.file_size,"status":"unqualified"}
                    rows.append(r)
                    if not safe_member(m) or m.file_size+MAX_TOTAL+CHUNK>shutil.disk_usage(work).free:
                        continue
                    p=work/"pack.bin"
                    h=hashlib.sha256()
                    n=0
                    try:
                        with a.open(m) as f,p.open("xb") as w:
                            while b:=f.read(CHUNK):
                                n+=len(b)
                                if n>m.file_size: raise ValueError("outer size mismatch")
                                h.update(b);w.write(b)
                        if n!=m.file_size: raise ValueError("outer size mismatch")
                        r["sha256"]=h.hexdigest()
                        with p.open("rb") as f: head=f.read(512)
                        r["header_sha256"]=hashlib.sha256(head).hexdigest()
                        kind,entries,size=export_standard(p,z,i,MAX_TOTAL-total)
                        r.update({"format":kind,"entries":entries,"status":"decoded" if entries else "no_supported_clear_export"})
                        total+=size
                    finally:
                        p.unlink(missing_ok=True)
                manifest=json.dumps({"schema":1,"source":source,"packs":rows},sort_keys=True,indent=2).encode()+b"\n"
                z.writestr("manifest.json",manifest)
            with zipfile.ZipFile(bundle) as z:
                if z.read("manifest.json")!=manifest: raise ValueError("manifest mismatch")
                expected={"manifest.json"}
                for r in rows:
                    for e in r.get("entries",[]):
                        data=z.read(e["payload"])
                        if len(data)!=e["bytes"] or hashlib.sha256(data).hexdigest()!=e["sha256"]: raise ValueError("export mismatch")
                        expected.add(e["payload"])
                if set(z.namelist())!=expected: raise ValueError("unexpected private output")
            receipt.update({"pack_candidates":len(rows),"pack_members_verified":sum("sha256" in r for r in rows),
                "formats":dict(Counter(r.get("format","unqualified") for r in rows)),
                "decoded_packs":sum(r["status"]=="decoded" for r in rows),
                "decoded_files":sum(len(r.get("entries",[])) for r in rows),"decoded_bytes":total,
                "manifest_sha256":hashlib.sha256(manifest).hexdigest(),"bundle_sha256":digest(bundle),
                "bundle_bytes":bundle.stat().st_size,"rights_verified":False,"native_import_completed":False})
            size=bundle.stat().st_size
            count=(size+SLICE-1)//SLICE
            if not 1<=count<=MAX_PARTS: raise ValueError("private result exceeds handoff bound")
            with bundle.open("rb") as f:
                for i in range(count):
                    raw=work/"slice.bin"
                    with raw.open("xb") as w:
                        remaining=min(SLICE,size-i*SLICE)
                        while remaining:
                            b=f.read(min(CHUNK,remaining))
                            if not b: raise ValueError("short result")
                            w.write(b);remaining-=len(b)
                    enc=out/f"part-{i:03}.cms"
                    subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-gcm","-in",str(raw),
                         "-outform","DER","-out",str(enc),str(CERT)],check=True)
                    receipt["parts"].append({"index":i,"bytes":raw.stat().st_size,"sha256":digest(raw),
                        "encrypted_sha256":digest(enc)})
                    raw.unlink()
            if digest(original)!=s["sha256"]: raise ValueError("original changed")
            receipt["completed"]=True
    except Exception as e:
        receipt["failure_type"]=type(e).__name__
        raise RuntimeError("actual standard reader stage failed; see aggregate receipt") from None
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print("KOS_INNER_STANDARD_RESULT",json.dumps(receipt,sort_keys=True),flush=True)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as f: f.write(f"parts={len(receipt['parts'])}\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",choices=["REMASTERED","HARDCORE"],required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.source,a.out)
