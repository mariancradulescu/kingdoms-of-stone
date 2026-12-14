#!/usr/bin/env python3
"""Read the actual Armonia2 EterPack snapshot with the documented standard profile.

Public interoperable profile only, no target-key discovery, guesses, game
binary execution or publication of source assets. Preserve every index row,
including duplicate names and unsuccessful entries, in private hashed output.
"""
import argparse
from collections import Counter
import ctypes as C
import ctypes.util
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import struct
import subprocess
import tempfile
import zipfile
import zlib

from .large_mirror_handoff import SOURCES, acquire, digest
from .rar_pack_reader import open_archive
from .qualify_private_drive_archive import safe_member
from .export_verified_loose_media import CERT, CERT_SHA, SLICE

# Standard EterPack profile, documented at
# https://metin2.dev/docs/pages/file-formats/crypted-object-r7/
# This profile is not a search over possible private configurations.
INDEX_KEY=bytes.fromhex("B99EB0026F69810563989B2879181A00")
ENTRY_KEY=bytes.fromhex("22B8B40464B26E1FAEEA1800A6F6FB1C")
MAX_FILE=256*1024**2
MAX_INDEX=64*1024**2
MAX_PARTS=80
CHUNK=1024**2
EXPECTED_PACKS=47
EXPECTED_ROWS=96479

C_IMPL=r"""
#include <stdint.h>
#include <stddef.h>
#include <string.h>
void decode_blocks(unsigned char *p, size_t n, const uint32_t *k) {
 for(size_t i=0;i+8<=n;i+=8){
  uint32_t a,b,s=0x9e3779b9u*32u;
  memcpy(&a,p+i,4); memcpy(&b,p+i+4,4);
  for(int j=0;j<32;j++){
   b-=(((a<<4)^(a>>5))+a)^(s+k[(s>>11)&3]);
   s-=0x9e3779b9u;
   a-=(((b<<4)^(b>>5))+b)^(s+k[s&3]);
  }
  memcpy(p+i,&a,4); memcpy(p+i+4,&b,4);
 }
}
"""

class Decoder:
    def __init__(self, work):
        source=work/"xtea.c"
        library=work/"xtea.so"
        source.write_text(C_IMPL,encoding="utf-8")
        subprocess.run(["cc","-O3","-shared","-fPIC",str(source),"-o",str(library)],check=True)
        self.xtea=C.CDLL(str(library))
        self.xtea.decode_blocks.argtypes=[C.c_void_p,C.c_size_t,C.POINTER(C.c_uint32)]
        self.xtea.decode_blocks.restype=None
        self.lzo=C.CDLL(ctypes.util.find_library("lzo2") or "liblzo2.so.2")
        self.lzo.lzo1x_decompress_safe.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.POINTER(C.c_size_t),C.c_void_p]
        self.lzo.lzo1x_decompress_safe.restype=C.c_int

    def decode(self, raw, key, limit, required_encryption=None):
        if len(raw)<20:
            raise ValueError("truncated container")
        magic,enc,compressed,real=struct.unpack_from("<4sIII",raw)
        if magic!=b"MCOZ" or real>limit or not compressed or compressed>MAX_FILE:
            raise ValueError("unsupported container")
        if required_encryption is not None and bool(enc)!=required_encryption:
            raise ValueError("container encryption kind mismatch")
        if enc:
            if enc%8 or not 4+compressed<=enc<=len(raw)-16:
                raise ValueError("encrypted container bounds")
            payload=C.create_string_buffer(raw[16:16+enc],enc)
            words=(C.c_uint32*4)(*struct.unpack("<4I",key))
            self.xtea.decode_blocks(payload,enc,words)
        else:
            if 20+compressed>len(raw):
                raise ValueError("clear container bounds")
            payload=C.create_string_buffer(raw[16:20+compressed],4+compressed)
        if payload.raw[:4]!=b"MCOZ":
            raise ValueError("standard profile not compatible")
        output=C.create_string_buffer(max(1,real))
        n=C.c_size_t(real)
        rc=self.lzo.lzo1x_decompress_safe(C.byref(payload,4),compressed,output,C.byref(n),None)
        if rc or n.value!=real:
            raise ValueError("LZO exact length verification failed")
        return output.raw[:real]

def read_member(archive, member, output):
    if not safe_member(member):
        raise ValueError("unqualified outer member")
    h=hashlib.sha256()
    n=0
    with archive.open(member) as f, output.open("xb") as w:
        while block:=f.read(CHUNK):
            n+=len(block)
            if n>member.file_size:
                raise ValueError("outer member exceeds declared size")
            h.update(block)
            w.write(block)
    if n!=member.file_size:
        raise ValueError("outer member length mismatch")
    return h.hexdigest()

def parse_index(decoder, data, data_size):
    plain=decoder.decode(data,INDEX_KEY,MAX_INDEX,True)
    if len(plain)<12:
        raise ValueError("truncated EPKD")
    magic,version,count=struct.unpack_from("<4sII",plain)
    if (magic,version)!=(b"EPKD",2) or count>300000 or len(plain)!=12+192*count:
        raise ValueError("unexpected EPKD structure")
    rows=[]
    for i in range(count):
        raw=plain[12+192*i:12+192*(i+1)]
        name=raw[4:165].split(b"\0",1)[0]
        crc,a,b,data_crc,offset=struct.unpack_from("<5I",raw,168)
        kind=raw[188]
        if not name or zlib.crc32(name)!=crc or offset+min(a,b)>data_size:
            raise ValueError("index identity or referenced bounds mismatch")
        rows.append({"ordinal":i,"id":struct.unpack_from("<I",raw)[0],
            "name_hex":name.hex(),"name_display":name.decode("ascii","backslashreplace"),
            "name_crc":crc,"size_a":a,"size_b":b,"data_crc":data_crc,"offset":offset,"kind":kind})
    return rows,hashlib.sha256(plain).hexdigest()

def read_at(stream, offset, length, size):
    if not 0<=length<=MAX_FILE or offset+length>size:
        raise ValueError("data extent out of bounds")
    stream.seek(offset)
    data=stream.read(length)
    if len(data)!=length:
        raise ValueError("short data extent")
    return data

def extract_entry(decoder, stream, r, size):
    offset=r["offset"]
    listed=min(r["size_a"],r["size_b"])
    stored=read_at(stream,offset,listed,size)
    # Index CRC is an independent observation, not guaranteed by all EterPack
    # writers. Retain mismatches explicitly instead of claiming verification.
    crc_ok=zlib.crc32(stored)==r["data_crc"]
    if r["kind"]==0:
        data=stored
    elif r["kind"] in (1,2):
        header=read_at(stream,offset,16,size)
        magic,enc,compressed,real=struct.unpack("<4sIII",header)
        if magic!=b"MCOZ" or real>MAX_FILE:
            raise ValueError("unsupported entry container")
        length=16+enc if enc else 20+compressed
        actual=read_at(stream,offset,length,size)
        data=decoder.decode(actual,ENTRY_KEY,MAX_FILE,r["kind"]==2)
    else:
        raise ValueError("unsupported entry kind")
    return data,crc_ok

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    s=SOURCES["ARMONIA2"]
    receipt={"source":"ARMONIA2","archive_sha256":s["sha256"],"archive_bytes":s["bytes"],
             "source_verified":False,"completed":False,"full_decode":False,"parts":[]}
    try:
        if digest(CERT)!=CERT_SHA:
            raise ValueError("public recipient certificate mismatch")
        with tempfile.TemporaryDirectory(prefix="kos-armonia-",dir=out.parent) as temp:
            work=Path(temp)
            decoder=Decoder(work)
            original=work/s["file"]
            receipt["stage"]="acquisition"
            acquire("ARMONIA2",original)
            receipt["source_verified"]=True
            bundle=work/"result.zip"
            counts=Counter()
            kinds=Counter()
            errors=Counter()
            seen={}
            packs=[]
            receipt["stage"]="export"
            with open_archive(original) as a, zipfile.ZipFile(bundle,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
                members={m.filename.replace("\\","/"):m for m in a.infolist() if not m.is_dir()}
                indexes=sorted(p for p in members if PurePosixPath(p).parent.name.lower()=="pack" and p.lower().endswith(".eix"))
                if len(indexes)!=EXPECTED_PACKS:
                    raise ValueError("unexpected original pack population")
                for i,name in enumerate(indexes):
                    im=members[name]
                    dm=members[name[:-4]+".epk"]
                    if im.file_size>MAX_INDEX or dm.file_size+MAX_FILE*2>shutil.disk_usage(work).free:
                        raise ValueError("insufficient staging capacity")
                    ip=work/"current.eix"
                    ep=work/"current.epk"
                    row={"name":name,"index_bytes":im.file_size,"data_bytes":dm.file_size}
                    try:
                        row["index_sha256"]=read_member(a,im,ip)
                        row["data_sha256"]=read_member(a,dm,ep)
                        rows,row["decoded_index_sha256"]=parse_index(decoder,ip.read_bytes(),dm.file_size)
                        counts["indexes_decoded"]+=1
                        counts["rows"]+=len(rows)
                        with ep.open("rb") as stream:
                            for r in rows:
                                kinds[r["kind"]]+=1
                                try:
                                    data,crc_ok=extract_entry(decoder,stream,r,dm.file_size)
                                    sha=hashlib.sha256(data).hexdigest()
                                    payload="payload/"+sha
                                    if sha not in seen:
                                        z.writestr(payload,data)
                                        seen[sha]=len(data)
                                    elif seen[sha]!=len(data):
                                        raise ValueError("content identity size collision")
                                    r.update({"status":"decoded","bytes":len(data),"sha256":sha,
                                              "payload":payload,"stored_crc_matches":crc_ok})
                                    counts["decoded"]+=1
                                    counts["decoded_bytes"]+=len(data)
                                    counts["stored_crc_matches"]+=crc_ok
                                    counts["stored_crc_mismatches"]+=not crc_ok
                                except Exception as exc:
                                    r["status"]="not_decoded"
                                    # The exception text is generated by our reader, no game path or key.
                                    r["reason"]=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
                                    errors[r["reason"]]+=1
                        row["rows"]=len(rows)
                        row["decoded"]=sum(r["status"]=="decoded" for r in rows)
                        row["manifest"]=f"indexes/{i:03}.json"
                        encoded=json.dumps(rows,ensure_ascii=True,sort_keys=True,separators=(",",":")).encode()
                        row["manifest_sha256"]=hashlib.sha256(encoded).hexdigest()
                        z.writestr(row["manifest"],encoded)
                        packs.append(row)
                        print("KOS_ARMONIA_PACK",i,row["rows"],row["decoded"],flush=True)
                    finally:
                        ip.unlink(missing_ok=True)
                        ep.unlink(missing_ok=True)
                if counts["rows"]!=EXPECTED_ROWS or counts["decoded"]+sum(errors.values())!=counts["rows"]:
                    raise ValueError("index population conservation failed")
                manifest={"schema":1,"source":"ARMONIA2","packs":packs,
                          "counts":dict(counts),"entry_kinds":dict(kinds),"errors":dict(errors)}
                encoded=json.dumps(manifest,sort_keys=True,indent=2).encode()+b"\n"
                z.writestr("manifest.json",encoded)
            receipt["stage"]="readback"
            with zipfile.ZipFile(bundle) as z:
                if z.read("manifest.json")!=encoded:
                    raise ValueError("manifest mismatch")
                expected={"manifest.json"}
                for row in packs:
                    data=z.read(row["manifest"])
                    if hashlib.sha256(data).hexdigest()!=row["manifest_sha256"]:
                        raise ValueError("pack manifest mismatch")
                    expected.add(row["manifest"])
                for sha,length in seen.items():
                    name="payload/"+sha
                    h=hashlib.sha256()
                    n=0
                    with z.open(name) as f:
                        while block:=f.read(CHUNK):
                            h.update(block)
                            n+=len(block)
                    if n!=length or h.hexdigest()!=sha:
                        raise ValueError("payload readback mismatch")
                    expected.add(name)
                if len(z.namelist())!=len(expected) or set(z.namelist())!=expected:
                    raise ValueError("unexpected private output")
            receipt.update(dict(counts))
            receipt.update({"entry_kinds":dict(kinds),"errors":dict(errors),
                "unique_payloads":len(seen),"unique_payload_bytes":sum(seen.values()),
                "payload_readback_verified":len(seen),"bundle_sha256":digest(bundle),
                "bundle_bytes":bundle.stat().st_size,"manifest_sha256":hashlib.sha256(encoded).hexdigest(),
                "rights_verified":False,"native_import_completed":False})
            # Release the original only after verifying it again. The verified
            # copy remains in Drive; do not hold two extra multi-GB copies.
            if digest(original)!=s["sha256"]:
                raise ValueError("original changed")
            original.unlink()
            receipt["stage"]="handoff"
            size=bundle.stat().st_size
            count=(size+SLICE-1)//SLICE
            if not 1<=count<=MAX_PARTS or size+SLICE+CHUNK>shutil.disk_usage(work).free:
                raise ValueError("private handoff capacity")
            with bundle.open("rb") as f:
                for i in range(count):
                    raw=work/"slice.bin"
                    with raw.open("xb") as w:
                        remaining=min(SLICE,size-i*SLICE)
                        while remaining:
                            block=f.read(min(CHUNK,remaining))
                            if not block:
                                raise ValueError("short result")
                            w.write(block)
                            remaining-=len(block)
                    enc=out/f"part-{i:03}.cms"
                    subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-gcm","-in",str(raw),
                        "-outform","DER","-out",str(enc),str(CERT)],check=True)
                    receipt["parts"].append({"index":i,"bytes":raw.stat().st_size,"sha256":digest(raw),
                        "encrypted_sha256":digest(enc)})
                    raw.unlink()
            receipt["completed"]=True
            receipt["full_decode"]=counts["decoded"]==counts["rows"] and counts["indexes_decoded"]==EXPECTED_PACKS
            receipt["stage"]="complete"
    except Exception as e:
        receipt["failure_type"]=type(e).__name__
        raise RuntimeError("actual Armonia2 export failed; see stage receipt") from None
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print("KOS_ARMONIA_STANDARD_RESULT",json.dumps(receipt,sort_keys=True),flush=True)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:
            f.write(f"parts={len(receipt['parts'])}\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.out)
