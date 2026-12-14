#!/usr/bin/env python3
"""Recover documented clear MCOZ records at EterPack allocation boundaries.
No protected record decoding, index reconstruction, guessed keys, or executable launch.
Recovered records retain exact source pack and offsets, not invented virtual paths.
"""
import argparse
from collections import Counter
import ctypes as C
import ctypes.util
import hashlib
import json
import mmap
import os
from pathlib import Path, PurePosixPath
import struct
import subprocess
import tempfile
import zipfile

from .large_mirror_handoff import SOURCES,acquire,digest
from .rar_pack_reader import open_archive
from .qualify_private_drive_archive import safe_member
from .export_verified_loose_media import CERT,CERT_SHA,SLICE

BLOCK=256
LIMIT=64*1024**2
BUDGET=512*1024**2
CHUNK=1024**2
MAX_PARTS=8
EXPECTED={"GOODTIMES":49,"HYPERION2":48}

def is_data(name,source):
    p=PurePosixPath(name.replace("\\","/"))
    if p.parent.name.lower()!="pack": return False
    return p.suffix.lower() in ({".pack"} if source=="GOODTIMES" else {".com",".data"})

def stage(a,m,p):
    if not safe_member(m): raise ValueError("unqualified archive member")
    h=hashlib.sha256(); n=0
    with a.open(m) as f,p.open("xb") as w:
        while b:=f.read(CHUNK):
            n+=len(b)
            if n>m.file_size: raise ValueError("source extent mismatch")
            h.update(b);w.write(b)
    if n!=m.file_size: raise ValueError("source size mismatch")
    return h.hexdigest()

def reader():
    lib=C.CDLL(ctypes.util.find_library("lzo2") or "liblzo2.so.2")
    fn=lib.lzo1x_decompress_safe
    fn.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.POINTER(C.c_size_t),C.c_void_p]
    fn.restype=C.c_int
    return fn

def consume(p,z,fn,seen,total):
    counts=Counter(); rows=[]; size=p.stat().st_size
    if not size: return rows,counts,total
    with p.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        pos=0
        while True:
            pos=data.find(b"MCOZ",pos)
            if pos<0: break
            offset=pos;pos+=4
            if offset%BLOCK or offset+20>size: continue
            counts["aligned_headers"]+=1
            _,enc,comp,real=struct.unpack_from("<4sIII",data,offset)
            if enc:
                counts["protected_skipped"]+=1; continue
            if data[offset+16:offset+20]!=b"MCOZ" or not 0<comp<=LIMIT or not 0<real<=LIMIT or offset+20+comp>size:
                counts["invalid_clear_header"]+=1;continue
            counts["clear_candidates"]+=1
            if total+real>BUDGET:
                counts["budget_deferred"]+=1;continue
            buf=C.create_string_buffer(real); n=C.c_size_t(real)
            raw=data[offset+20:offset+20+comp]
            if fn(raw,comp,buf,C.byref(n),None)!=0 or n.value!=real:
                counts["decode_rejected"]+=1;continue
            decoded=buf.raw
            h=hashlib.sha256(decoded).hexdigest(); name="payload/"+h
            if h not in seen:
                z.writestr(name,decoded); seen[h]=real; total+=real
            elif seen[h]!=real: raise ValueError("hash size conflict")
            rows.append({"offset":offset,"stored_bytes":20+comp,"decoded_bytes":real,"sha256":h,"payload":name})
            counts["decoded_records"]+=1;counts["decoded_bytes"]+=real
            pos=offset+20+comp
    return rows,counts,total

def run(source,out):
    out.mkdir(parents=True,exist_ok=False)
    s=SOURCES[source]
    receipt={"source":source,"archive_sha256":s["sha256"],"source_verified":False,"completed":False,"full_pack_decode":False,"parts":[]}
    try:
        if digest(CERT)!=CERT_SHA: raise ValueError("public certificate mismatch")
        with tempfile.TemporaryDirectory(prefix="kos-clear-data-",dir=out.parent) as temp:
            work=Path(temp);original=work/s["file"]
            receipt["stage"]="acquisition";acquire(source,original);receipt["source_verified"]=True
            bundle=work/"result.zip"; counts=Counter(); seen={}; packs=[]; total=0;fn=reader()
            receipt["stage"]="export"
            with open_archive(original) as a,zipfile.ZipFile(bundle,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
                members=[m for m in a.infolist() if not m.is_dir() and is_data(m.filename,source)]
                if len(members)!=EXPECTED[source]: raise ValueError("source pack count mismatch")
                for i,m in enumerate(members):
                    p=work/"data.bin"
                    try:
                        sha=stage(a,m,p); rows,c,total=consume(p,z,fn,seen,total)
                        counts.update(c)
                        packs.append({"name":m.filename,"bytes":m.file_size,"sha256":sha,"counts":dict(c),"records":rows})
                        print("KOS_CLEAR_PACK",i,c["decoded_records"],flush=True)
                    finally: p.unlink(missing_ok=True)
                encoded=json.dumps({"schema":1,"source":source,"identity_from_index":False,"packs":packs,"counts":dict(counts)},sort_keys=True,separators=(",",":")).encode()
                z.writestr("manifest.json",encoded)
            receipt["stage"]="readback"
            with zipfile.ZipFile(bundle) as z:
                if z.read("manifest.json")!=encoded: raise ValueError("manifest mismatch")
                for h,n in seen.items():
                    data=z.read("payload/"+h)
                    if len(data)!=n or hashlib.sha256(data).hexdigest()!=h: raise ValueError("payload mismatch")
                if len(z.namelist())!=1+len(seen): raise ValueError("unexpected result")
            receipt.update(dict(counts));receipt.update({"pack_members_verified":len(packs),"unique_payloads":len(seen),"unique_payload_bytes":total,"bundle_bytes":bundle.stat().st_size,"bundle_sha256":digest(bundle),"manifest_sha256":hashlib.sha256(encoded).hexdigest(),"identity_from_index":False})
            receipt["stage"]="handoff"
            size=bundle.stat().st_size; count=(size+SLICE-1)//SLICE
            if not 1<=count<=MAX_PARTS: raise ValueError("private handoff bound")
            with bundle.open("rb") as f:
                for i in range(count):
                    raw=work/"slice.bin"; remaining=min(SLICE,size-i*SLICE)
                    with raw.open("xb") as w:
                        while remaining:
                            b=f.read(min(CHUNK,remaining))
                            if not b: raise ValueError("short result")
                            w.write(b);remaining-=len(b)
                    enc=out/f"part-{i:03}.cms"
                    subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-gcm","-in",str(raw),"-outform","DER","-out",str(enc),str(CERT)],check=True)
                    receipt["parts"].append({"index":i,"bytes":raw.stat().st_size,"sha256":digest(raw),"encrypted_sha256":digest(enc)})
                    raw.unlink()
            if digest(original)!=s["sha256"]: raise ValueError("original altered")
            receipt["completed"]=True;receipt["stage"]="complete"
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print("KOS_CLEAR_RECORD_EXPORT",json.dumps(receipt,sort_keys=True),flush=True)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write(f"parts={len(receipt['parts'])}\n")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",choices=EXPECTED,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.source,a.out)
