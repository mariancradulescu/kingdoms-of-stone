#!/usr/bin/env python3
"""Read only sequential clear MCOZ records at the start of environment.data.
No protected index use, key recovery, scanning for hidden records or game execution.
"""
import argparse
import ctypes
import ctypes.util
import hashlib
import json
from pathlib import Path, PurePosixPath
import struct
import subprocess
import tempfile
import zipfile

from .large_mirror_handoff import SOURCES, acquire, digest
from .rar_pack_reader import open_archive
from .qualify_private_drive_archive import safe_member
from .export_verified_loose_media import CERT,CERT_SHA,SLICE

LIMIT=64*1024**2
CHUNK=1024**2

def acquire_exact_hyperion(dest):
    """Retry the existing exact mirror, then the publisher's advertised link.

    Source acquisition only. Never accept a replacement build and never
    publish private Drive IDs or decoded files. No third-party communication.
    """
    import time
    from html.parser import HTMLParser
    from urllib.parse import urljoin,urlsplit,parse_qs
    from urllib.request import Request,urlopen

    source=SOURCES["HYPERION2"]
    for attempt in range(2):
        try:
            acquire("HYPERION2",dest)
            return "existing_verified_mirror"
        except (ValueError,subprocess.CalledProcessError):
            dest.unlink(missing_ok=True)
            if attempt==0: time.sleep(8)
    pages=("https://hyperion2.ro/download","https://www.hyperion2.ro/download")
    official={"hyperion2.ro","www.hyperion2.ro"}
    class Links(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.links=[]
        def handle_starttag(self,tag,attrs):
            if tag=="a":
                a=dict(attrs)
                if a.get("href"): self.links.append(a["href"])
    candidates=[]
    page_errors=[]
    for page in pages:
        try:
            with urlopen(Request(page,headers={"User-Agent":"KOS-source-verification/1.0"}),timeout=30) as response:
                if urlsplit(response.geturl()).hostname not in official:
                    raise ValueError("publisher page redirected outside official domain")
                base=response.geturl()
                html=response.read(2*1024**2+1)
                if len(html)>2*1024**2:
                    raise ValueError("publisher page exceeds bounded read")
        except (OSError,ValueError) as e:
            page_errors.append(type(e).__name__)
            continue
        parser=Links(); parser.feed(html.decode("utf-8",errors="replace"))
        for href in parser.links:
            url=urljoin(base,href)
            p=urlsplit(url)
            if p.scheme!="https" or p.username or p.password: continue
            if p.hostname in official and (p.path.lower().endswith((".rar",".zip",".7z")) or
                (p.path.rstrip("/")!="/download" and p.path.lower().startswith(("/download/","/downloads/","/client/")))):
                candidates.append(("direct",url))
            elif p.hostname=="drive.google.com":
                m=__import__("re").fullmatch(r"/file/d/([A-Za-z0-9_-]+)/view/?",p.path)
                ids=parse_qs(p.query).get("id",[])
                ident=m.group(1) if m else ids[0] if p.path in ("/uc","/open") and len(ids)==1 else ""
                if __import__("re").fullmatch(r"[A-Za-z0-9_-]{20,100}",ident):
                    candidates.append(("drive",ident))
            elif p.path.lower().endswith((".rar",".zip",".7z")) and p.hostname and not p.port:
                # The official page may advertise a direct CDN link.
                # No credentials are sent; exact original size and SHA required.
                candidates.append(("direct",url))
    print("KOS_HYPERION_PUBLIC_SOURCE_ROUTES",len(candidates),"page_errors",",".join(page_errors),flush=True)
    candidates=list(dict.fromkeys(candidates))
    if not candidates or len(candidates)>6:
        raise ValueError("no unambiguous publisher download candidates")
    for mode,value in candidates:
        try:
            if mode=="drive":
                subprocess.run(["gdown",value,"-O",str(dest),"--quiet"],check=True,timeout=1500,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            else:
                subprocess.run(["curl","--fail","--silent","--location","--proto","=https","--proto-redir","=https",
                    "--max-filesize",str(source["bytes"]),"--max-time","1500","--output",str(dest),value],check=True,
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if dest.stat().st_size==source["bytes"] and digest(dest)==source["sha256"]:
                print("KOS_FULL_ARCHIVE_SHA256_PASS HYPERION2",source["bytes"],flush=True)
                return "publisher_advertised_exact_copy"
        except (OSError,subprocess.SubprocessError):
            pass
        dest.unlink(missing_ok=True)
    raise ValueError("publisher downloads did not yield the exact archived snapshot")

def clear_records(path,z):
    # Reconcile the one budget-deferred record, not the 424 previously exported.
    expected_sha="305eae71956891d4a3cfb43c25f883dab529aa2e94d8f0eb82f1c272ed91bcbe"
    previous_offsets_sha="9c597736e4ff44b0da4f05d63536b303de477c1850512b4a3090b94b7e1f7ee1"
    if digest(path)!=expected_sha:
        raise ValueError("environment.data identity changed")
    import mmap
    with path.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        candidates=[]
        pos=0
        while True:
            pos=data.find(b"MCOZ",pos)
            if pos<0:
                break
            offset=pos
            pos+=4
            if offset%256 or offset+20>len(data):
                continue
            _,enc,comp,real=struct.unpack_from("<4sIII",data,offset)
            if enc or data[offset+16:offset+20]!=b"MCOZ" or not 0<comp<=LIMIT or not 0<real<=LIMIT or offset+20+comp>len(data):
                continue
            candidates.append((offset,comp,real))
        if len(candidates)!=425:
            raise ValueError("clear candidate population differs from verified prior export")
        matches=[]
        for i,row in enumerate(candidates):
            others=b"".join(struct.pack("<Q",x[0]) for j,x in enumerate(candidates) if i!=j)
            if hashlib.sha256(others).hexdigest()==previous_offsets_sha:
                matches.append(row)
        if len(matches)!=1:
            raise ValueError("cannot uniquely reconcile previously exported offsets")
        offset,comp,real=matches[0]
        lib=ctypes.CDLL(ctypes.util.find_library("lzo2") or "liblzo2.so.2")
        fn=lib.lzo1x_decompress_safe
        fn.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.POINTER(ctypes.c_size_t),ctypes.c_void_p]
        fn.restype=ctypes.c_int
        out=ctypes.create_string_buffer(real)
        n=ctypes.c_size_t(real)
        if fn(data[offset+20:offset+20+comp],comp,out,ctypes.byref(n),None)!=0 or n.value!=real:
            raise ValueError("deferred clear record decode rejected")
        raw=out.raw
        sha=hashlib.sha256(raw).hexdigest()
        target="records/000000.bin"
        z.writestr(target,raw)
        return [{"offset":offset,"stored_bytes":20+comp,"decoded_bytes":real,"sha256":sha,"payload":target}],"all_425_clear_candidates_accounted_for"

def run(out,member=None):
    out.mkdir(parents=True,exist_ok=False)
    s=SOURCES["HYPERION2"]
    receipt={"source":"HYPERION2","archive_sha256":s["sha256"],"source_verified":False,"complete":False,"full_pack_decoded":False,"parts":[]}
    try:
        if digest(CERT)!=CERT_SHA: raise ValueError("certificate mismatch")
        with tempfile.TemporaryDirectory(prefix="hyperion-clear-",dir=out.parent) as t:
            work=Path(t)
            if member is not None:
                staged=member
                receipt["stage"]="member_verification"
                receipt["acquisition_route"]="previously_verified_exact_member"
            else:
                original=work/s["file"]
                receipt["stage"]="acquisition"
                receipt["acquisition_route"]=acquire_exact_hyperion(original)
                receipt["source_verified"]=True
                receipt["stage"]="clear_record_reconciliation"
                staged=work/"environment.data"
                with open_archive(original) as a:
                    candidates=[m for m in a.infolist() if not m.is_dir() and PurePosixPath(m.filename.replace("\\","/")).name.lower()=="environment.data" and PurePosixPath(m.filename.replace("\\","/")).parent.name.lower()=="pack"]
                    if len(candidates)!=1 or not safe_member(candidates[0]): raise ValueError("exact environment member unavailable")
                    m=candidates[0]
                    with a.open(m) as f, staged.open("xb") as w:
                        while block:=f.read(CHUNK):
                            w.write(block)
                    if staged.stat().st_size!=m.file_size: raise ValueError("member size mismatch")
            if not staged.is_file() or staged.stat().st_size!=118506496 or digest(staged)!="305eae71956891d4a3cfb43c25f883dab529aa2e94d8f0eb82f1c272ed91bcbe":
                raise ValueError("exact environment.data member required")
            receipt["source_member_verified"]=True
            receipt["stage"]="clear_record_reconciliation"
            bundle=work/"result.zip"
            with zipfile.ZipFile(bundle,"x",compression=zipfile.ZIP_DEFLATED) as z:
                rows,reason=clear_records(staged,z)
                manifest={"source_member_sha256":digest(staged),"source_member_bytes":staged.stat().st_size,"records":rows,"stop":reason,"identity_from_index":False}
                encoded=json.dumps(manifest,sort_keys=True,indent=2).encode()+b"\n"
                z.writestr("manifest.json",encoded)
            with zipfile.ZipFile(bundle) as z:
                if z.read("manifest.json")!=encoded: raise ValueError("manifest mismatch")
                for r in rows:
                    data=z.read(r["payload"])
                    if len(data)!=r["decoded_bytes"] or hashlib.sha256(data).hexdigest()!=r["sha256"]: raise ValueError("record mismatch")
            receipt.update({"clear_records":len(rows),"decoded_bytes":sum(r["decoded_bytes"] for r in rows),"stop":reason,"source_member_bytes":staged.stat().st_size,"source_member_sha256":digest(staged),"manifest_sha256":hashlib.sha256(encoded).hexdigest(),"bundle_bytes":bundle.stat().st_size,"bundle_sha256":digest(bundle)})
            if bundle.stat().st_size>SLICE: raise ValueError("bounded transfer exceeded")
            enc=out/"result.cms"
            subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-gcm","-in",str(bundle),"-outform","DER","-out",str(enc),str(CERT)],check=True)
            receipt["encrypted_sha256"]=digest(enc)
            receipt["complete"]=True
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print("KOS_HYPERION_CLEAR_RESULT",json.dumps(receipt,sort_keys=True),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--member",type=Path,help="Exact previously verified environment.data, not a replacement build")
    args=p.parse_args()
    run(args.out,args.member)
