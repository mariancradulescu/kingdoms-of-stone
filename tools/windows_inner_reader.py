#!/usr/bin/env python3
"""Windows 7-Zip adapter for actual, readable, ordinary inner archives.

Only recognized unencrypted archive formats are eligible. No game binaries,
password attempts, or protected-format bypass. Public logs contain counts only.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
import zipfile

from .large_mirror_handoff import SOURCES, acquire, digest
from .export_verified_loose_media import CERT, CERT_SHA, SLICE, MAX_PARTS

MAX_FILE=64*1024**2
MAX_TOTAL=SLICE*(MAX_PARTS-2)
MAX_ENTRIES=300000
CHUNK=1024**2
FORMATS={"7z","rar","rar5","zip","tar","gzip","bzip2","xz","cab","arj","lzh","lzma","zstd"}
# Original verified whole-pack digests, independently reconciled against
# the published outer archive's DEVILAY_INDEX_V1 declaration.
HARDCORE_DIGESTS={
 "etc.devilay":"4052a0997ac0c9aeedc302a7d2dcb01190ad5d6799c42932ae8f316bfc9693b6",
 "hardcore.devilay":"c5e1656e7481e6aec1db4ac9790edbd90471da7c48836df6b564c9215700bc07",
 "icon.devilay":"d41136f9e21d79c8dad2448118d3b6cd4313e488e1c9506edaf1f94d489dc0cd",
 "locale.devilay":"78ba029ed3e777cc185648715e8a635dcc409826d0c3fea869f5f73b313812ab",
 "maps.devilay":"ab9615268ea1f45684aac940acbd6b01671994f6171586faed4bba0ae4f27049",
 "monster.devilay":"89720b906f8fcaa801127dd4d0c363c5f4f3146b8100438f07d3df2a16ebb867",
 "npc.devilay":"f8cdf236397076bc9fa8c17c9cffa96a156a8820b9832be2705d11fd1cb024b1",
 "oldschool.devilay":"c4b56fdc9efcdeab2987e093c70564c41fcd00876af2a524a9144284060012a3",
 "pc.devilay":"a3cb81c4fc1234f57c6585149cc404d272115457bebf21133a631d4b10fcda4c",
 "sound.devilay":"c73931bdbf35542ba45d3c6ca0d43ae6424cedde23db6136708564a685df9aa0"
}

def find_tool(name, fallback):
    p=shutil.which(name)
    if p:
        return p
    if fallback.is_file():
        return str(fallback)
    raise RuntimeError("required Windows archive utility unavailable")

def listing(tool,path):
    # Non-interactive listing; never supply a password. Timeout also covers
    # readers waiting for an interactive prompt.
    try:
        p=subprocess.run([tool,"l","-slt","-sccUTF-8","--",str(path)],
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
    except subprocess.TimeoutExpired:
        return "unreadable_or_protected",[]
    if p.returncode!=0:
        return "unrecognized_or_protected",[]
    raw=p.stdout.decode("utf-8","strict").replace("\r\n","\n")
    head,sep,tail=raw.partition("\n----------\n")
    if not sep:
        return "unrecognized_or_protected",[]
    types=re.findall(r"^Type = (.+)$",head,re.M)
    if not types or types[-1].lower() not in FORMATS:
        return "unsupported_format",[]
    rows=[]
    for block in tail.strip().split("\n\n"):
        row={}
        for line in block.splitlines():
            if " = " in line:
                k,v=line.split(" = ",1)
                row[k]=v
        if row.get("Path"):
            rows.append(row)
    if len(rows)>MAX_ENTRIES:
        raise ValueError("archive member limit exceeded")
    return types[-1].lower(),rows

def regular(row):
    # A negative SLT flag is a literal "-", not a positive link/stream.
    return row.get("Folder","-")=="-" and not row.get("Attributes","").startswith("D") and row.get("Encrypted","-")=="-" and all(row.get(x,"") in ("","-") for x in ("Symbolic Link","Hard Link","Alternate Stream"))

def hardcore_outer(path):
    # Independently validate the original archive's regular unencrypted
    # member types instead of interpreting optional SLT display flags.
    import stat
    import rarfile
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as a:
            rows=[{"Path":m.filename,"Size":str(m.file_size)} for m in a.infolist()
                  if not m.is_dir() and not m.flag_bits&1 and
                  stat.S_IFMT(m.external_attr>>16) in (0,stat.S_IFREG)
                  and selected(m.filename,"HARDCORE")]
    else:
        with rarfile.RarFile(path,crc_check=True,errors="strict") as a:
            if a.needs_password() or len(a.volumelist())!=1:
                raise ValueError("unqualified outer archive")
            rows=[{"Path":m.filename,"Size":str(m.file_size)} for m in a.infolist()
                  if m.is_file() and not m.is_symlink() and m.file_redir is None
                  and not m.needs_password() and selected(m.filename,"HARDCORE")]
    paths=[r["Path"].replace("\\","/") for r in rows]
    if len(paths)!=10 or set(paths)!={"HARDCORE/app/pack/"+n for n in HARDCORE_DIGESTS}:
        raise ValueError("actual exact pack names or population differ")
    return rows

def safe(name):
    name=name.replace("\\","/")
    return all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*",part)
               and part not in (".","..") for part in name.split("/"))

def selected(name,source):
    p=PurePosixPath(name.replace("\\","/"))
    if p.parent.name.lower()!="pack":
        return False
    if source=="HARDCORE":
        return p.suffix.lower()==".devilay"
    return not p.suffix and p.name.lower()!="index" and not p.name.startswith("_")

def extract_to(tool,archive,row,out):
    name=row["Path"]
    size=int(row["Size"])
    if not regular(row) or not safe(name):
        raise ValueError("unsafe or protected member")
    # Use stdout only. The archive never controls a filesystem target.
    # -spd disables wildcard matching.
    with out.open("xb") as f:
        p=subprocess.run([tool,"x","-so","-spd","-bb0","-bd","--",str(archive),name],
            stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.PIPE,timeout=600)
    if p.returncode!=0 or out.stat().st_size!=size:
        raise ValueError("member decode or size check failed")
    return digest(out)

def run(source,out):
    out.mkdir(parents=True,exist_ok=False)
    s=SOURCES[source]
    receipt={"source":source,"archive_sha256":s["sha256"],"archive_bytes":s["bytes"],
             "source_verified":False,"completed":False,"decoded_files":0,"decoded_packs":0,"parts":[]}
    try:
        # Windows checkout may convert the public PEM's LF to CRLF.
        # Only accept the exact canonical public certificate, never a new key.
        receipt["stage"]="certificate"
        cert_bytes=CERT.read_bytes().replace(b"\r\n",b"\n")
        if hashlib.sha256(cert_bytes).hexdigest()!=CERT_SHA:
            raise ValueError("recipient certificate mismatch")
        receipt["certificate_verified"]=True
        receipt["stage"]="reader_discovery"
        seven=find_tool("7z.exe",Path(r"C:\Program Files\7-Zip\7z.exe"))
        ssl=find_tool("openssl.exe",Path(r"C:\Program Files\Git\usr\bin\openssl.exe"))
        receipt["reader"]="Windows 7-Zip"
        with tempfile.TemporaryDirectory(prefix="kos-win-inner-",dir=out.parent) as temp:
            work=Path(temp)
            original=work/s["file"]
            canonical_cert=work/"recipient-public.pem"
            canonical_cert.write_bytes(cert_bytes)
            receipt["stage"]="acquisition"
            acquire(source,original)
            receipt["source_verified"]=True
            receipt["stage"]="outer_listing"
            if source=="HARDCORE":
                candidates=hardcore_outer(original)
            else:
                _,outer=listing(seven,original)
                candidates=[r for r in outer if selected(r["Path"],source)]
            expected=128 if source=="REMASTERED" else 10
            if len(candidates)!=expected:
                raise ValueError("exact expected pack population not found")
            receipt["stage"]="inner_read"
            rows=[]
            total=0
            bundle=work/"result.zip"
            with zipfile.ZipFile(bundle,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
                for i,row in enumerate(candidates):
                    r={"ordinal":i,"path":row["Path"],"bytes":int(row["Size"]),"status":"unqualified","entries":[]}
                    rows.append(r)
                    if not regular(row) or not safe(row["Path"]):
                        r["status"]="unqualified_outer_member"
                        continue
                    if r["bytes"]+64*CHUNK>shutil.disk_usage(work).free:
                        r["status"]="insufficient_staging_space"
                        continue
                    inner=work/"inner.bin"
                    try:
                        r["sha256"]=extract_to(seven,original,row,inner)
                        if source=="HARDCORE" and r["sha256"]!=HARDCORE_DIGESTS[PurePosixPath(row["Path"].replace("\\","/")).name]:
                            raise ValueError("declared inner pack digest mismatch")
                        kind,entries=listing(seven,inner)
                        r["format"]=kind
                        if kind not in FORMATS:
                            r["status"]="no_supported_clear_export"
                            continue
                        files=[e for e in entries if e.get("Folder")!="+" and not e.get("Attributes","").startswith("D")]
                        if not files or any(not regular(e) or not safe(e["Path"]) or not 0<=int(e.get("Size","-1"))<=MAX_FILE for e in files):
                            r["status"]="unqualified_or_protected_members"
                            continue
                        if len({e["Path"].casefold() for e in files})!=len(files) or total+sum(int(e["Size"]) for e in files)>MAX_TOTAL:
                            r["status"]="ambiguous_or_bounded_export"
                            continue
                        if sum(int(e["Size"]) for e in files)*2+64*CHUNK>shutil.disk_usage(work).free:
                            r["status"]="insufficient_export_space"
                            continue
                        # Require successful archive integrity test before exporting.
                        result=subprocess.run([seven,"t","-bb0","-bd","--",str(inner)],stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=600)
                        if result.returncode:
                            r["status"]="integrity_or_protection_failure"
                            continue
                        with tempfile.TemporaryDirectory(prefix="decoded-",dir=work) as staged:
                            staged=Path(staged)
                            records=[]
                            for j,e in enumerate(files):
                                p=staged/f"{j:06}.bin"
                                sha=extract_to(seven,inner,e,p)
                                records.append({"name":e["Path"],"bytes":p.stat().st_size,
                                    "sha256":sha,"payload":f"payload/{i}/{j:06}.bin"})
                            for j,e in enumerate(records):
                                z.write(staged/f"{j:06}.bin",e["payload"])
                            r["entries"]=records
                            total+=sum(e["bytes"] for e in records)
                            r["status"]="decoded"
                    finally:
                        inner.unlink(missing_ok=True)
                manifest=json.dumps({"schema":1,"source":source,"packs":rows},sort_keys=True,indent=2).encode()+b"\n"
                z.writestr("manifest.json",manifest)
            if source=="HARDCORE" and sum("sha256" in r for r in rows)!=10:
                raise ValueError("not all ten exact packs were read; no successful coverage claim")
            receipt["stage"]="result_readback"
            with zipfile.ZipFile(bundle) as z:
                expected_members={"manifest.json"}
                if z.read("manifest.json")!=manifest:
                    raise ValueError("manifest readback mismatch")
                for r in rows:
                    for e in r["entries"]:
                        data=z.read(e["payload"])
                        if len(data)!=e["bytes"] or hashlib.sha256(data).hexdigest()!=e["sha256"]:
                            raise ValueError("decoded bytes mismatch")
                        expected_members.add(e["payload"])
                if set(z.namelist())!=expected_members:
                    raise ValueError("unexpected result member")
            receipt.update({"pack_candidates":len(rows),"pack_members_verified":sum("sha256" in r for r in rows),
                "formats":dict(Counter(r.get("format","unqualified") for r in rows)),
                "statuses":dict(Counter(r["status"] for r in rows)),
                "decoded_packs":sum(r["status"]=="decoded" for r in rows),
                "decoded_files":sum(len(r["entries"]) for r in rows),"decoded_bytes":total,
                "manifest_sha256":hashlib.sha256(manifest).hexdigest(),"bundle_sha256":digest(bundle),
                "bundle_bytes":bundle.stat().st_size,"rights_verified":False,"native_import_completed":False})
            receipt["stage"]="private_handoff"
            size=bundle.stat().st_size
            count=(size+SLICE-1)//SLICE
            if not 1<=count<=MAX_PARTS:
                raise ValueError("private result exceeds handoff bound")
            with bundle.open("rb") as f:
                for i in range(count):
                    raw=work/"slice.bin"
                    with raw.open("xb") as w:
                        remaining=min(SLICE,size-i*SLICE)
                        while remaining:
                            b=f.read(min(CHUNK,remaining))
                            if not b:
                                raise ValueError("short result")
                            w.write(b)
                            remaining-=len(b)
                    enc=out/f"part-{i:03}.cms"
                    subprocess.run([ssl,"cms","-encrypt","-binary","-aes-256-gcm","-in",str(raw),
                         "-outform","DER","-out",str(enc),str(canonical_cert)],check=True)
                    receipt["parts"].append({"index":i,"bytes":raw.stat().st_size,"sha256":digest(raw),
                        "encrypted_sha256":digest(enc)})
                    raw.unlink()
            if digest(original)!=s["sha256"]:
                raise ValueError("original changed")
            receipt["completed"]=True
            receipt["stage"]="complete"
    except Exception as e:
        receipt["failure_type"]=type(e).__name__
        raise RuntimeError("Windows reader stage failed; see aggregate receipt") from None
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print("KOS_WINDOWS_INNER_RESULT",json.dumps(receipt,sort_keys=True),flush=True)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:
            f.write(f"parts={len(receipt['parts'])}\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",choices=["REMASTERED","HARDCORE"],required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.source,a.out)
