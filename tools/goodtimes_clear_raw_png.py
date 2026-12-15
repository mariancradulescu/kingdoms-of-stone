#!/usr/bin/env python3
"""Read only intact, clear PNG files at documented EterPack allocation boundaries.
No protected container processing, index recovery, keys or client execution.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
import mmap
from pathlib import Path
import struct
import subprocess
import tempfile
import zipfile
import zlib
from PIL import Image

from .export_clear_aligned_records import is_data,stage,BLOCK
from .large_mirror_handoff import SOURCES,acquire,digest
from .rar_pack_reader import open_archive
from .export_verified_loose_media import CERT,CERT_SHA

SIGN=b"\x89PNG\r\n\x1a\n"
LIMIT=16*1024**2
BUDGET=64*1024**2
MAX_PIXELS=16*1024**2

def parse(data,start):
    pos=start+8; first=True; has_data=False
    while pos+12<=min(len(data),start+LIMIT):
        n,kind=struct.unpack_from(">I4s",data,pos)
        end=pos+12+n
        if n>LIMIT or end>min(len(data),start+LIMIT):
            raise ValueError("chunk extent")
        if not all(65<=b<=90 or 97<=b<=122 for b in kind):
            raise ValueError("chunk name")
        chunk=data[pos+8:pos+8+n]
        if zlib.crc32(chunk,zlib.crc32(kind))!=struct.unpack_from(">I",data,pos+8+n)[0]:
            raise ValueError("CRC mismatch")
        if first:
            if kind!=b"IHDR" or n!=13:
                raise ValueError("IHDR")
            w,h=struct.unpack_from(">II",chunk)
            if not w or not h or w*h>MAX_PIXELS: raise ValueError("image bound")
            first=False
        elif kind==b"IHDR": raise ValueError("duplicate IHDR")
        if kind==b"IDAT": has_data=True
        if kind==b"IEND":
            if n or not has_data: raise ValueError("invalid IEND")
            raw=data[start:end]
            with Image.open(io.BytesIO(raw)) as im:
                if im.format!="PNG" or im.width*im.height>MAX_PIXELS:
                    raise ValueError("image format or bounds")
                im.verify()
            with Image.open(io.BytesIO(raw)) as im: im.load()
            return raw
        pos=end
    raise ValueError("no complete PNG")

def self_test():
    f=io.BytesIO();Image.new("RGB",(2,2),(4,5,6)).save(f,format="PNG")
    raw=f.getvalue()
    assert parse(raw+b"padding",0)==raw
    bad=bytearray(raw);bad[-1]^=1
    try: parse(bad,0)
    except ValueError: pass
    else: raise AssertionError("corrupt PNG accepted")
    print("KOS_CLEAR_PNG_POSITIVE_NEGATIVE_PASS",flush=True)

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    self_test()
    s=SOURCES["GOODTIMES"]
    receipt={"source":"GOODTIMES","source_verified":False,"completed":False,"full_pack_decode":False,"identity_from_index":False}
    try:
        if digest(CERT)!=CERT_SHA: raise ValueError("certificate mismatch")
        with tempfile.TemporaryDirectory(prefix="goodtimes-raw-",dir=out.parent) as temp:
            work=Path(temp);original=work/s["file"];bundle=work/"result.zip"
            receipt["stage"]="acquisition"
            acquire("GOODTIMES",original);receipt["source_verified"]=True
            seen={};total=0;counts=Counter();rows=[]
            receipt["stage"]="clear_decode"
            with open_archive(original) as a,zipfile.ZipFile(bundle,"x",compression=zipfile.ZIP_DEFLATED) as z:
                members=[m for m in a.infolist() if not m.is_dir() and is_data(m.filename,"GOODTIMES")]
                if len(members)!=49: raise ValueError("wrong pack population")
                for m in members:
                    p=work/"data.bin";c=Counter();records=[]
                    try:
                        sha=stage(a,m,p)
                        if p.stat().st_size:
                            with p.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
                                pos=0
                                while True:
                                    off=data.find(SIGN,pos)
                                    if off<0: break
                                    pos=off+8
                                    if off%BLOCK: continue
                                    c["aligned_clear_png_signatures"]+=1
                                    try: raw=parse(data,off)
                                    except (ValueError,OSError,SyntaxError,Image.DecompressionBombError):
                                        c["rejected"]+=1
                                        continue
                                    h=hashlib.sha256(raw).hexdigest()
                                    c["validated_pngs"]+=1
                                    c["validated_bytes"]+=len(raw)
                                    if h not in seen:
                                        if total+len(raw)>BUDGET:
                                            c["not_retained_budget"]+=1;continue
                                        z.writestr("payload/"+h,raw);seen[h]=len(raw);total+=len(raw)
                                    records.append({"offset":off,"bytes":len(raw),"sha256":h})
                                    pos=off+len(raw)
                        rows.append({"pack":m.filename,"source_sha256":sha,"counts":dict(c),"records":records})
                        counts.update(c)
                    finally: p.unlink(missing_ok=True)
                manifest=json.dumps({"source":"GOODTIMES","identity_from_index":False,"packs":rows},sort_keys=True).encode()
                z.writestr("manifest.json",manifest)
            with zipfile.ZipFile(bundle) as z:
                if z.read("manifest.json")!=manifest: raise ValueError("manifest mismatch")
                for h,n in seen.items():
                    raw=z.read("payload/"+h)
                    if len(raw)!=n or hashlib.sha256(raw).hexdigest()!=h: raise ValueError("readback")
            receipt.update(dict(counts));receipt.update({"pack_members_verified":len(rows),"unique_payloads":len(seen),"retained_bytes":total,"manifest_sha256":hashlib.sha256(manifest).hexdigest()})
            if seen:
                target=out/"result.cms"
                subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-gcm","-in",str(bundle),"-outform","DER","-out",str(target),str(CERT)],check=True)
                receipt["encrypted_sha256"]=digest(target)
            receipt["completed"]=True;receipt["stage"]="complete"
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print("KOS_GOODTIMES_CLEAR_RAW_PNG",json.dumps(receipt,sort_keys=True),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args().out)
