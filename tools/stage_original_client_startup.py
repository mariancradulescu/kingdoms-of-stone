#!/usr/bin/env python3
"""Stage the exact publisher-supplied portable client, without touching inner packs."""
import json
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath
import rarfile
from tools.large_mirror_handoff import SOURCES, acquire, digest

CLIENTS = {
    "HARDCORE": ("HARDCORE", {
        "HARDCORE/Patcher - Start.exe": 136475449,
        "HARDCORE/app/hardcoreapp.exe": 6522880,
        "HARDCORE/app/config.exe": 460800,
    }),
    "REMASTERED": ("Metin2 Remastered", {
        "Metin2 Remastered/AutoPatcher.exe": 1360384,
        "Metin2 Remastered/Metin2Distribute.exe": 3139584,
        "Metin2 Remastered/config.exe": 251904,
    }),
    "HYPERION2": ("Hyperion2_New_Official", {
        "Hyperion2_New_Official/Hyperion2-AutoPatcher.exe": 2380800,
        "Hyperion2_New_Official/Hyperion2.exe": 4969472,
        "Hyperion2_New_Official/config.exe": 3758592,
    }),
}
def safe_name(name,root):
    parts=PurePosixPath(name.replace("\\","/")).parts
    if not parts or parts[0]!=root or any(
        p in (".","..") or p.endswith((" ",".")) or
        any(c in p for c in ':<>|?*"') or any(ord(c)<32 for c in p)
        for p in parts):
        raise ValueError("unqualified outer member path")
    return "/".join(parts)

def main(out,source):
    root,expected=CLIENTS[source]
    out.mkdir(parents=True,exist_ok=False)
    receipt={"source":source,"stage":"acquisition","decoded_inner_packs":0,
             "client_staged":False,"archive_verified":False}
    result=out/"stage.json"
    try:
        original=out/SOURCES[source]["file"]
        acquire(source,original)
        receipt["archive_verified"]=True
        receipt["archive_sha256"]=digest(original)
        receipt["stage"]="outer_inventory"
        rows={}
        if zipfile.is_zipfile(original):
            with zipfile.ZipFile(original) as a:
                for m in a.infolist():
                    name=safe_name(m.filename,root)
                    if m.is_dir(): continue
                    if m.flag_bits&1 or stat.S_IFMT(m.external_attr>>16) not in (0,stat.S_IFREG):
                        raise ValueError("unexpected encrypted or special outer member")
                    if name.casefold() in rows: raise ValueError("duplicate path")
                    rows[name.casefold()]=(name,m.file_size)
        else:
            with rarfile.RarFile(original,crc_check=True,errors="strict") as a:
                if a.needs_password() or len(a.volumelist())!=1:
                    raise ValueError("unexpected outer protection")
                for m in a.infolist():
                    name=safe_name(m.filename,root)
                    if m.is_dir(): continue
                    if not m.is_file() or m.is_symlink() or m.file_redir or m.needs_password():
                        raise ValueError("unexpected special outer member")
                    if name.casefold() in rows: raise ValueError("duplicate path")
                    rows[name.casefold()]=(name,m.file_size)
        for name,size in expected.items():
            if rows.get(name.casefold())!=(name,size):
                raise ValueError("original executable identity differs")
        total=sum(v[1] for v in rows.values())
        if total+512*1024**2>shutil.disk_usage(out).free:
            raise ValueError("insufficient runner storage")
        receipt.update({"regular_members":len(rows),"expanded_bytes":total,"stage":"ordinary_outer_extract"})
        seven=shutil.which("7z.exe") or r"C:\Program Files\7-Zip\7z.exe"
        stage=out/"client"
        stage.mkdir()
        proc=subprocess.run([seven,"x","-y","-bb0","-bd",f"-o{stage}",str(original)],
                            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=1200)
        if proc.returncode:
            raise ValueError("ordinary outer extraction failed")
        actual={}
        for p in stage.rglob("*"):
            if p.is_symlink(): raise ValueError("unexpected staged link")
            if p.is_file(): actual[p.relative_to(stage).as_posix().casefold()]=p.stat().st_size
        if actual!={k:v[1] for k,v in rows.items()}:
            raise ValueError("staged files differ from original outer archive")
        receipt["executables"]=[{"path":name,"bytes":size,"sha256":digest(stage/name)}
                                for name,size in expected.items()]
        receipt["client_staged"]=True
        receipt["stage"]="ready_for_normal_startup"
        original.unlink()
        print("KOS_ORIGINAL_PORTABLE_CLIENT_STAGED_PASS",flush=True)
    finally:
        result.write_text(json.dumps(receipt,indent=2)+"\n")
if __name__=="__main__":
    main(Path(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else 'HARDCORE')
