#!/usr/bin/env python3
"""Inspect a publicly offered client archive distribution without executing or retaining it.
Use ordinary HTTPS GET, no account, cookies, redirect, or protection bypass.
Report aggregate metadata only, not the archive or individual game files.
"""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
import urllib.request

URL="https://armonia2.ro/downloads/Armonia2.rar"
MAX_BYTES=3*1024**3

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def inspect(url=URL,opener=None,max_bytes=MAX_BYTES,kind="rar",expected_md5=None):
    if kind not in ("zip","rar"):
        raise ValueError("unsupported public archive kind")
    if opener is None:
        opener=urllib.request.build_opener(NoRedirect())
    with tempfile.TemporaryDirectory(prefix="kos-public-client-") as tmp:
        path=Path(tmp)/("client."+kind)
        with opener.open(urllib.request.Request(url,headers={"Accept-Encoding":"identity"}),timeout=45) as r:
            if r.status!=200 or r.geturl()!=url:
                raise ValueError("unexpected distribution response")
            length=r.headers.get("Content-Length")
            if length is not None and not 0<int(length)<=max_bytes:
                raise ValueError("declared archive exceeds transfer limit")
            if r.headers.get("Content-Encoding","identity")!="identity":
                raise ValueError("unexpected transfer encoding")
            h=hashlib.sha256()
            md5=hashlib.md5(usedforsecurity=False) if expected_md5 is not None else None
            count=0
            with path.open("xb") as f:
                while chunk:=r.read(1024*1024):
                    count+=len(chunk)
                    if count>max_bytes:
                        raise ValueError("download exceeds transfer limit")
                    h.update(chunk)
                    if md5 is not None:
                        md5.update(chunk)
                    f.write(chunk)
            if not count or length is not None and count!=int(length):
                raise ValueError("incomplete download")
        with path.open("rb") as f:
            magic=f.read(8)
        signatures=(b"Rar!\x1a\x07\x00",b"Rar!\x1a\x07\x01\x00") if kind=="rar" else (b"PK\x03\x04",)
        if not magic.startswith(signatures):
            raise ValueError("response was not the declared archive type")
        if md5 is not None and md5.hexdigest()!=expected_md5:
            raise ValueError("publisher MD5 mismatch")
        print(json.dumps({"download_completed":True,"downloaded_bytes":count,
                          "sha256":h.hexdigest(),"archive_kind":kind,"publisher_hash_verified":False,
                          "publisher_md5_matched":md5 is not None}),flush=True)
        # Listing only; no extraction, executable launch, or passwords.
        listing=Path(tmp)/"listing.txt"
        with listing.open("xb") as out:
            p=subprocess.run(["7z","l","-slt","-ba","-p-",str(path)],stdout=out,
                             stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,timeout=90)
        if p.returncode or listing.stat().st_size>64*1024**2:
            raise RuntimeError("archive directory unavailable or too large")
        pairs={}
        extensions={}
        files=0
        encrypted=0
        unsafe=0
        locale=0
        music=0
        order=0
        rows=re.split(r"\r?\n\r?\n",listing.read_text(encoding="utf-8",errors="strict").strip())
        for row in rows:
            fields=dict(line.split(" = ",1) for line in row.splitlines() if " = " in line)
            if "Path" not in fields or fields.get("Folder")=="+" or fields.get("Attributes","").startswith("D"):
                continue
            p=PurePosixPath(fields["Path"].replace("\\","/"))
            files+=1
            if p.is_absolute() or ".." in p.parts or ":" in str(p):
                unsafe+=1
            if fields.get("Encrypted")== "+":
                encrypted+=1
            ext=p.suffix.lower()
            extensions[ext]=extensions.get(ext,0)+1
            if p.parent.name.lower()=="pack":
                if ext in (".eix",".epk"):
                    pairs.setdefault(str(p.parent/p.stem).casefold(),set()).add(ext)
                if p.name.lower()=="index":
                    order+=1
            if p.name.lower()=="locale.cfg":
                locale+=1
            if p.parent.name.lower()=="bgm" and ext==".mp3":
                music+=1
        print(json.dumps({"directory_listed":True,"files":files,
             "complete_pack_pairs":sum(v=={".eix",".epk"} for v in pairs.values()),
             "unpaired_pack_stems":sum(len(v)!=2 for v in pairs.values()),
             "pack_indexes":order,"locale_configs":locale,"loose_music":music,
             "encrypted_members":encrypted,"unsafe_paths":unsafe,
             "extensions":dict(sorted(extensions.items(),key=lambda x:-x[1])[:20]),
             "source_rights_verified":False,"payload_extracted":False,"runtime_verified":False,
             "archive_retained":False},sort_keys=True),flush=True)

if __name__=="__main__":
    inspect()
