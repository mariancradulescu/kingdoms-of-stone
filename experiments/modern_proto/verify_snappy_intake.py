#!/usr/bin/env python3
"""Independent Snappy C library encoder -> native decoder -> modern intake."""
import ctypes
import ctypes.util
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import sys
from tools.prepare_modern_proto import prepare, SCHEMA

def encode(raw):
    name=ctypes.util.find_library("snappy")
    if not name:
        raise RuntimeError("independent C Snappy library not available")
    lib=ctypes.CDLL(name)
    lib.snappy_max_compressed_length.argtypes=[ctypes.c_size_t]
    lib.snappy_max_compressed_length.restype=ctypes.c_size_t
    lib.snappy_compress.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.POINTER(ctypes.c_size_t)]
    lib.snappy_compress.restype=ctypes.c_int
    source=ctypes.create_string_buffer(raw)
    size=ctypes.c_size_t(lib.snappy_max_compressed_length(len(raw)))
    out=ctypes.create_string_buffer(size.value)
    if lib.snappy_compress(source,len(raw),out,ctypes.byref(size))!=0:
        raise RuntimeError("independent codec compression failed")
    stream=out.raw[:size.value]
    return b"MCSP"+struct.pack("<III",0,len(stream),len(raw))+b"MCSP"+stream

def main(binary,root):
    root.mkdir(exist_ok=True)
    # Authored test-only records with modern, nonlegacy stride and identities.
    fixtures={}
    for kind,stride in (("item",211),("mob",292)):
        records=[]
        for i in range(2):
            data=bytearray((j*7+i)%256 for j in range(stride))
            struct.pack_into("<I",data,0,70000+i*10)
            if kind=="item":
                struct.pack_into("<I",data,4,0)
            records.append(bytes(data))
        raw=b"".join(records)
        payload=encode(raw)
        header=(b"MIPX"+struct.pack("<IIII",1,stride,2,len(payload)) if kind=="item" else
                b"MMPT"+struct.pack("<II",2,len(payload)))
        source=root/(kind+"_proto")
        source.write_bytes(header+payload)
        clear=root/(kind+".clear")
        run=subprocess.run([binary,kind,str(source),str(clear)],capture_output=True,text=True,check=True)
        assert run.stdout.strip()=="KOS_MODERN_PROTO_CLEAR_PAYLOAD_PASS 2"
        assert clear.read_bytes()==raw
        fixtures[kind]={"encoded_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),
                        "clear_sha256":hashlib.sha256(raw).hexdigest(),"records":2}
        def rejects(label,content):
            path=root/f"{kind}-{label}"
            out=root/f"{kind}-{label}.clear"
            path.write_bytes(content)
            r=subprocess.run([binary,kind,str(path),str(out)],capture_output=True)
            assert r.returncode!=0 and not out.exists(),label
        rejects("truncated",header+payload[:-1])
        rejects("trailing",header+payload+b"\x00")
        broken=bytearray(header+payload)
        struct.pack_into("<I",broken,len(header)+4,8)
        rejects("protected",broken)
        broken=bytearray(header+payload)
        struct.pack_into("<I",broken,len(header)+12,1)
        rejects("wrong-size",broken)
        if kind=="item":
            broken=bytearray(header+payload)
            struct.pack_into("<I",broken,8,156)
            rejects("wrong-stride",broken)
    report=prepare(root/"item.clear",root/"mob.clear",root/"modern-records",SCHEMA)
    assert report["complete"]
    assert report["tables"]["ItemTable"]["source_sha256"]==fixtures["item"]["clear_sha256"]
    assert report["tables"]["MobTable"]["source_sha256"]==fixtures["mob"]["clear_sha256"]
    assert not report["reference_version_verified"] and not report["runtime_verified"]
    (root/"codec-evidence.json").write_text(json.dumps({"fixtures":fixtures,
        "independent_encoder":"system libsnappy C API","test_only":True,
        "protected_mcsp_supported":False},indent=2)+"\n")
    print("KOS_INDEPENDENT_SNAPPY_TO_MODERN_PROTO_READBACK_PASS")

if __name__=="__main__":
    main(sys.argv[1],Path(sys.argv[2]))
