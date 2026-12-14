#!/usr/bin/env python3
"""Verify the sole Armonia2 CRC-discrepant pack against its exact original.

Reuses the already confirmed standard reader only for the existing index.
Independently reads each clear LZO extent and checks writer/reader CRC scopes.
Does not change expected CRCs or export/republish resources.
"""
import argparse
from collections import Counter
import ctypes as C
import ctypes.util
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import zlib

ap=argparse.ArgumentParser()
ap.add_argument("--reader-root",type=Path,required=True)
ap.add_argument("--receipt",type=Path,required=True)
args=ap.parse_args()
sys.path.insert(0,str(args.reader_root.resolve()))
from tools.export_armonia_standard import Decoder,read_member,parse_index
from tools.large_mirror_handoff import SOURCES,acquire,digest
from tools.rar_pack_reader import open_archive

INDEX="Armonia2/pack/metin2_patch_nemere_and_radazor.eix"
INDEX_SHA="3f93ec58cc626f9dc2b35f30ee364f45930b01de05f2ff3182bb4dd80d2dcbe6"
DATA_SHA="5a9bb6fd99263c5647e25e319478a24cd4da4b194fb950abd49e4b7ba3a99c45"
OLD_BAD_SHA="a92c1bfadf473af1bf8ec47868f905ab0e5976058269477ca61170ba2e2ab22b"
MAX_FILE=64*1024**2
receipt={"source":"ARMONIA2","scope":"single CRC-discrepant pack","source_verified":False,"completed":False,"original_crc_discrepancies_resolved":False}
try:
    with tempfile.TemporaryDirectory(prefix="armonia-crc-") as temp:
        work=Path(temp)
        original=work/SOURCES["ARMONIA2"]["file"]
        acquire("ARMONIA2",original)
        receipt["source_verified"]=True
        ip=work/"original.eix"; ep=work/"original.epk"
        with open_archive(original) as a:
            members={m.filename.replace("\\","/"):m for m in a.infolist() if not m.is_dir()}
            if read_member(a,members[INDEX],ip)!=INDEX_SHA or read_member(a,members[INDEX[:-4]+".epk"],ep)!=DATA_SHA:
                raise ValueError("exact original pair mismatch")
        dec=Decoder(work)
        rows,idxsha=parse_index(dec,ip.read_bytes(),ep.stat().st_size)
        if len(rows)!=1160: raise ValueError("original index population mismatch")
        counts=Counter()
        old_bad=[]
        old_bad_match=Counter()
        lzo=C.CDLL(ctypes.util.find_library("lzo2") or "liblzo2.so.2")
        fn=lzo.lzo1x_decompress_safe
        fn.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.POINTER(C.c_size_t),C.c_void_p]
        fn.restype=C.c_int
        size=ep.stat().st_size
        with ep.open("rb") as f:
            for r in rows:
                if r["kind"]!=1:
                    counts["other_kind"]+=1
                    continue
                counts["type1"]+=1
                offset=r["offset"]; listed=min(r["size_a"],r["size_b"]); expected=r["data_crc"]
                if not 20<=listed<=MAX_FILE or offset+listed>size: raise ValueError("listed extent")
                f.seek(offset); indexed=f.read(listed)
                magic,enc,compressed,real=struct.unpack_from("<4sIII",indexed)
                if magic!=b"MCOZ" or enc or indexed[16:20]!=b"MCOZ" or not 0<compressed<=MAX_FILE or not 0<real<=MAX_FILE:
                    raise ValueError("clear container structure")
                # CLZObject::GetSize() in the reference implementation:
                # sizeof(THeader) + sizeof(DWORD) + compressed_size.
                length=20+compressed
                if offset+length>size: raise ValueError("serialized extent")
                f.seek(offset); serialized=f.read(length)
                raw=serialized[20:]
                out=C.create_string_buffer(real); n=C.c_size_t(real)
                if fn(raw,len(raw),out,C.byref(n),None)!=0 or n.value!=real: raise ValueError("LZO independent exact length failure")
                decoded=out.raw
                counts["decoded"]+=1
                counts["indexed_equals_serialized"]+=listed==length
                scopes={"indexed_extent":indexed,"writer_serialized_extent":serialized,"compressed_payload":raw,"decoded_payload":decoded}
                for name,payload in scopes.items(): counts[name+"_crc_matches"]+=zlib.crc32(payload)==expected
                if zlib.crc32(indexed)!=expected:
                    old_bad.append(struct.pack("<I",r["ordinal"])+hashlib.sha256(decoded).digest())
                    for name,payload in scopes.items(): old_bad_match[name]+=zlib.crc32(payload)==expected
                    old_bad_match["indexed_equals_serialized"]+=listed==length
        previous=hashlib.sha256(b"".join(old_bad)).hexdigest()
        if len(old_bad)!=1027 or previous!=OLD_BAD_SHA:
            raise ValueError("prior 1027 decoded payload identity mismatch")
        receipt.update({"counts":dict(counts),"previous_discrepancy_rows":len(old_bad),"previous_payload_identity_sha256":previous,
            "previous_payload_identity_reproduced":True,"previous_discrepancies_by_scope":dict(old_bad_match),
            "index_sha256":INDEX_SHA,"data_sha256":DATA_SHA,
            "original_crc_discrepancies_resolved":old_bad_match["writer_serialized_extent"]==1027,
            "completed":True})
finally:
    args.receipt.parent.mkdir(parents=True,exist_ok=True)
    args.receipt.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print("KOS_ARMONIA_CRC_RECONCILE",json.dumps(receipt,sort_keys=True),flush=True)
