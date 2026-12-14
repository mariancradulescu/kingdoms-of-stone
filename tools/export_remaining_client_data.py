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
from pathlib import Path, PurePosixPath
import struct
import subprocess
import tempfile
import zipfile

from .large_mirror_handoff import SOURCES, acquire, digest
from .qualify_private_drive_archive import safe_member, index_header
from .rar_pack_reader import open_archive
from .export_verified_loose_media import CERT, CERT_SHA, MEDIA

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
            receipt["bundle_bytes"]=bundle.stat().st_size
            receipt["bundle_sha256"]=digest(bundle)
            encrypted=out/"result.cms"
            subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-gcm","-in",str(bundle),
                            "-outform","DER","-out",str(encrypted),str(CERT)],check=True)
            receipt["encrypted_sha256"]=digest(encrypted)
            receipt["completed"]=True
    except Exception as exc:
        receipt["failure_type"]=type(exc).__name__
        raise RuntimeError("remaining client data stage failed; see aggregate receipt") from None
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print("KOS_CLIENT_DECLARATIONS_RECEIPT",json.dumps(receipt,sort_keys=True),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",choices=SOURCES,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.source,a.out)
