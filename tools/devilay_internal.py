#!/usr/bin/env python3
"""Read the actual DEVILAY pack framing. Decode only documented clear codec frames.
Do not attempt cryptographic key recovery or execute client binaries.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import struct
import subprocess
import tempfile
import zlib

from .large_mirror_handoff import SOURCES, acquire, digest
from .rar_pack_reader import open_archive
from .qualify_private_drive_archive import safe_member

CHUNK=1024**2
ROOT="HARDCORE/app/pack/"
MAX_OUT=16*1024**3

def entropy(data):
    n=len(data)
    return round(-sum((v/n)*math.log2(v/n) for v in Counter(data).values()),4) if n else 0

def codec_at_zero(h):
    if h.startswith(b"\x28\xb5\x2f\xfd"): return "zstd"
    if h.startswith(b"\x04\x22\x4d\x18"): return "lz4"
    if h.startswith(b"\x02\x21\x4c\x18"): return "lz4-legacy"
    if h.startswith(b"\xff\x06\x00\x00sNaPpY"): return "snappy-framed"
    # RFC 1950, reject streams requesting a preset dictionary.
    if len(h)>=2 and h[0]&15==8 and h[0]>>4<=7 and ((h[0]<<8)|h[1])%31==0 and not h[1]&32:
        return "zlib-candidate"
    return None

def stream_clear(path,codec):
    """Fully validate an identified clear codec, count decoded bytes and hash.
    No publication of decoded content. No arbitrary offsets or cipher attempts.
    """
    h=hashlib.sha256(); n=0
    def add(data):
        nonlocal n
        n+=len(data)
        if n>MAX_OUT: raise ValueError("decoded stream exceeds bound")
        h.update(data)
    if codec=="zlib-candidate":
        d=zlib.decompressobj()
        with path.open("rb") as f:
            while b:=f.read(64*1024):
                while b:
                    add(d.decompress(b,CHUNK))
                    if d.unused_data: raise ValueError("trailing bytes in zlib frame")
                    b=d.unconsumed_tail
        if not d.eof: raise ValueError("incomplete zlib stream")
        add(d.flush())
    elif codec=="snappy-framed":
        import snappy
        with path.open("rb") as f:
            if f.read(10)!=b"\xff\x06\x00\x00sNaPpY": raise ValueError("missing framed header")
            # Library validates the standard framed stream's checksums.
            f.seek(0)
            d=snappy.StreamDecompressor()
            while b:=f.read(64*1024): add(d.decompress(b))
            add(d.flush())
    else:
        cmd=["zstd","-q","-d","-c","--",str(path)] if codec=="zstd" else ["lz4","-q","-d","-c",str(path)]
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as p:
            try:
                while b:=p.stdout.read(CHUNK): add(b)
            except BaseException:
                p.kill()
                raise
            if p.wait()!=0: raise ValueError("standard codec rejected stream")
    return {"decoded_bytes":n,"decoded_sha256":h.hexdigest()}

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    receipt={"source":"HARDCORE","source_verified":False,"completed":False,"packs":[],"decoded_packs":0,"clear_codec_streams_verified":0}
    try:
        with tempfile.TemporaryDirectory(prefix="devilay-",dir=out.parent) as temp:
            work=Path(temp); original=work/"original.rar"
            acquire("HARDCORE",original);receipt["source_verified"]=True
            with open_archive(original) as a:
                members={m.filename.replace("\\","/"):m for m in a.infolist() if not m.is_dir()}
                index=members[ROOT+"Index"]
                if not safe_member(index): raise ValueError("unqualified index")
                with a.open(index) as f: lines=f.read(65536).decode("ascii").splitlines()
                if lines[:2]!=["DEVILAY_INDEX_V1","PACK"]: raise ValueError("different index revision")
                rows=[l.split("\t") for l in lines[2:] if l.strip()]
                if len(rows)!=10 or any(len(r)!=7 for r in rows): raise ValueError("different manifest population")
                if len({r[1] for r in rows})!=10: raise ValueError("duplicate pack")
                # Do not publish unknown declaration fields or raw binary header bytes.
                receipt["declaration_field_widths"]=[sorted(set(len(r[i]) for r in rows)) for i in range(3,7)]
                receipt["declaration_field_cardinality"]=[len(set(r[i] for r in rows)) for i in range(3,7)]
                heads=[]
                for name,filename,size,*fields in sorted(rows,key=lambda r:int(r[2])):
                    if not re.fullmatch(r"[a-z0-9_]+\.devilay",filename): raise ValueError("invalid pack path")
                    member=members[ROOT+filename]
                    if not safe_member(member) or member.file_size!=int(size): raise ValueError("pack member mismatch")
                    path=work/"pack.bin"
                    try:
                        with a.open(member) as f,path.open("xb") as w:
                            while b:=f.read(CHUNK): w.write(b)
                        if path.stat().st_size!=int(size) or digest(path)!=fields[-1]: raise ValueError("original declared digest mismatch")
                        with path.open("rb") as f:
                            head=f.read(4096);heads.append(head)
                            n=path.stat().st_size
                            f.seek(max(0,n//2-2048));middle=f.read(4096)
                            f.seek(max(0,n-4096));tail=f.read(4096)
                        codec=codec_at_zero(head)
                        row={"pack":name,"bytes":n,"declared_sha256_verified":True,
                             "head_sha256":hashlib.sha256(head).hexdigest(),
                             "entropy_bits_per_byte":{"head":entropy(head),"middle":entropy(middle),"tail":entropy(tail)},
                             "clear_frame_at_zero":codec,"status":"no_recognized_clear_frame"}
                        if codec:
                            try:
                                row.update(stream_clear(path,codec))
                                row["status"]="clear_codec_stream_verified"
                                receipt["clear_codec_streams_verified"]+=1
                            except (OSError,ValueError,zlib.error) as e:
                                row["status"]="clear_codec_rejected";row["error_type"]=type(e).__name__
                        # The previous actual ten-pack run established a
                        # 24-byte shared prefix. Test the hypothesis of a clear
                        # standard frame immediately following that prefix.
                        # Only recognized codec signatures are accepted.
                        post=codec_at_zero(head[24:])
                        row["clear_frame_after_common_prefix"]=post
                        if post:
                            clear=work/"post-prefix.bin"
                            try:
                                with path.open("rb") as src,clear.open("xb") as dst:
                                    src.seek(24)
                                    while b:=src.read(CHUNK): dst.write(b)
                                row["post_prefix_result"]=stream_clear(clear,post)
                                row["post_prefix_status"]="clear_codec_stream_verified"
                                receipt["clear_codec_streams_verified"]+=1
                            except (OSError,ValueError,zlib.error) as e:
                                row["post_prefix_status"]="clear_codec_rejected"
                                row["post_prefix_error_type"]=type(e).__name__
                            finally:
                                clear.unlink(missing_ok=True)
                        else:
                            row["post_prefix_status"]="no_recognized_clear_frame"
                        receipt["packs"].append(row)
                    finally: path.unlink(missing_ok=True)
                # Compare common framing without exposing raw proprietary bytes.
                common=0
                for column in zip(*heads):
                    if len(set(column))!=1: break
                    common+=1
                if common!=24: raise ValueError("previous common prefix not reproduced")
                receipt["common_prefix_bytes_all_packs"]=common
                receipt["post_prefix_clear_streams_verified"]=sum(r.get("post_prefix_status")=="clear_codec_stream_verified" for r in receipt["packs"])
                receipt["same_first_4_byte_signature_groups"]=len(set(h[:4] for h in heads))
                receipt["same_first_16_byte_signature_groups"]=len(set(h[:16] for h in heads))
                receipt["verified_pack_count"]=len(receipt["packs"])
                receipt["completed"]=True
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print("KOS_DEVILAY_INTERNAL",json.dumps(receipt,sort_keys=True),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args().out)
