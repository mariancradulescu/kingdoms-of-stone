#!/usr/bin/env python3
"""Actual GoodTimes clear MCSP intake, complementary to PR143 MCOZ.
Only documented clear framing; never process protected entries.
"""
import argparse
from collections import Counter
import ctypes as C
import ctypes.util
import hashlib
import json
import mmap
from pathlib import Path
import struct
import subprocess
import tempfile
import zipfile

from .export_clear_aligned_records import is_data, stage, BLOCK
from .large_mirror_handoff import SOURCES, acquire, digest
from .rar_pack_reader import open_archive
from .export_verified_loose_media import CERT,CERT_SHA

LIMIT=64*1024**2
BUDGET=64*1024**2

def reader():
    lib=C.CDLL(ctypes.util.find_library("snappy") or "libsnappy.so.1")
    length=lib.snappy_uncompressed_length
    length.argtypes=[C.c_void_p,C.c_size_t,C.POINTER(C.c_size_t)]
    length.restype=C.c_int
    valid=lib.snappy_validate_compressed_buffer
    valid.argtypes=[C.c_void_p,C.c_size_t]
    valid.restype=C.c_int
    dec=lib.snappy_uncompress
    dec.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.POINTER(C.c_size_t)]
    dec.restype=C.c_int
    def read(raw,real):
        n=C.c_size_t()
        if length(raw,len(raw),C.byref(n)) or n.value!=real or valid(raw,len(raw)):
            raise ValueError("invalid Snappy stream")
        out=C.create_string_buffer(real)
        if dec(raw,len(raw),out,C.byref(n)) or n.value!=real:
            raise ValueError("Snappy length mismatch")
        return out.raw
    return read

def scan(data,read,emit,counts):
    pos=0
    while True:
        off=data.find(b"MCSP",pos)
        if off<0: return
        pos=off+4
        if off%BLOCK or off+20>len(data): continue
        _,enc,comp,real=struct.unpack_from("<4sIII",data,off)
        if enc:
            counts["protected_skipped"]+=1
            continue
        if data[off+16:off+20]!=b"MCSP" or not 0<comp<=LIMIT or not 0<real<=LIMIT or off+20+comp>len(data):
            counts["invalid_clear_header"]+=1
            continue
        counts["clear_candidates"]+=1
        try:
            raw=read(data[off+20:off+20+comp],real)
        except ValueError:
            counts["decode_rejected"]+=1
            continue
        emit(off,20+comp,raw)
        counts["decoded_records"]+=1
        counts["decoded_bytes"]+=real
        pos=off+20+comp

def self_test(read):
    payload=b"hello"
    frame=b"MCSP"+struct.pack("<III",0,7,5)+b"MCSP"+b"\x05\x10hello"
    protected=b"MCSP"+struct.pack("<III",8,7,5)+b"MCSP"+b"\x05\x10hello"
    invalid=b"MCSP"+struct.pack("<III",0,7,6)+b"MCSP"+b"\x05\x10hello"
    rows=[]; counts=Counter()
    scan(frame.ljust(BLOCK,b"\0")+protected.ljust(BLOCK,b"\0")+invalid,read,lambda o,s,b:rows.append((o,s,b)),counts)
    if rows!=[(0,len(frame),payload)] or counts["protected_skipped"]!=1 or counts["decode_rejected"]!=1:
        raise AssertionError("MCSP canonical and negative test")
    print("KOS_MCSP_CANONICAL_NEGATIVE_PASS",flush=True)

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    read=reader(); self_test(read)
    source="GOODTIMES"; s=SOURCES[source]
    receipt={"source":source,"archive_sha256":s["sha256"],"source_verified":False,"completed":False,"full_pack_decode":False}
    try:
        if digest(CERT)!=CERT_SHA: raise ValueError("certificate mismatch")
        with tempfile.TemporaryDirectory(prefix="goodtimes-mcsp-",dir=out.parent) as temp:
            work=Path(temp); original=work/s["file"]; bundle=work/"result.zip"
            receipt["stage"]="acquisition"
            acquire(source,original);receipt["source_verified"]=True
            counts=Counter(); seen={}; rows=[]; total=0
            receipt["stage"]="decode"
            with open_archive(original) as a,zipfile.ZipFile(bundle,"x",compression=zipfile.ZIP_DEFLATED) as z:
                members=[m for m in a.infolist() if not m.is_dir() and is_data(m.filename,source)]
                if len(members)!=49: raise ValueError("wrong source population")
                for m in members:
                    p=work/"data.bin"; c=Counter(); records=[]
                    try:
                        sha=stage(a,m,p)
                        def emit(off,stored,raw):
                            nonlocal total
                            h=hashlib.sha256(raw).hexdigest()
                            if h not in seen:
                                if total+len(raw)>BUDGET:
                                    c["decoded_not_retained"]+=1
                                    return
                                z.writestr("payload/"+h,raw);seen[h]=len(raw);total+=len(raw)
                            records.append({"offset":off,"stored_bytes":stored,"decoded_bytes":len(raw),"sha256":h})
                        if p.stat().st_size:
                            with p.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
                                scan(data,read,emit,c)
                        rows.append({"pack":m.filename,"source_sha256":sha,"counts":dict(c),"records":records})
                        counts.update(c)
                    finally: p.unlink(missing_ok=True)
                manifest=json.dumps({"source":source,"identity_from_index":False,"packs":rows},sort_keys=True).encode()
                z.writestr("manifest.json",manifest)
            with zipfile.ZipFile(bundle) as z:
                if z.read("manifest.json")!=manifest: raise ValueError("manifest mismatch")
                for h,n in seen.items():
                    raw=z.read("payload/"+h)
                    if len(raw)!=n or hashlib.sha256(raw).hexdigest()!=h: raise ValueError("payload readback mismatch")
            receipt.update(dict(counts));receipt.update({"pack_members_verified":len(rows),"unique_payloads":len(seen),"retained_bytes":total,"identity_from_index":False,"manifest_sha256":hashlib.sha256(manifest).hexdigest()})
            if seen:
                target=out/"result.cms"
                subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-gcm","-in",str(bundle),"-outform","DER","-out",str(target),str(CERT)],check=True)
                receipt["encrypted_sha256"]=digest(target)
            receipt["completed"]=True;receipt["stage"]="complete"
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print("KOS_GOODTIMES_CLEAR_MCSP",json.dumps(receipt,sort_keys=True),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args().out)
