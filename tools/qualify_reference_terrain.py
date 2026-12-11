#!/usr/bin/env python3
"""Qualify local Metin2 terrain using the existing native parser and MIT oracle.

This compares source geometry, not rendered screenshots or official version
parity. Strict seam rejection; never rewrites an inconsistent source.
"""
import argparse
import hashlib
import importlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

REV="078d39a41a3ef17c9e09fb9807956cb1a2f16641"
BLOBS={
    "LICENSE":"cf0c5a4e2dd969881c61718c1def6cb6ef4a59bf",
    "tools/convert_city_terrain.py":"ea80393f6db65dfe0027002f01ec56dabfcd78fc",
    "tools/audit_sources.py":"c66a74719c0897f5596b4e3c334ca85309d1bd04",
    "tools/tests/test_convert_city_terrain.py":"3def8187cd2c715a71a35763b7fb0c88b5b1c2da",
}
def sha(data):
    return hashlib.sha256(data).hexdigest()

def verified_oracle(root):
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
    if git("rev-parse","HEAD")!=REV:
        raise ValueError("unexpected independent oracle revision")
    if git("status","--porcelain","--untracked-files=all"):
        raise ValueError("independent oracle checkout must be clean")
    for path,blob in BLOBS.items():
        p=root/path
        if p.is_symlink() or git("hash-object",path)!=blob:
            raise ValueError("independent oracle source hash mismatch")
    sys.path.insert(0,str(root/"tools"))
    try:
        # Do not let a local module with the same name substitute for the
        # exact independently verified source.
        if any(n in sys.modules for n in ("convert_city_terrain","audit_sources")):
            raise ValueError("oracle modules already loaded")
        old=sys.dont_write_bytecode
        sys.dont_write_bytecode=True
        try:
            module=importlib.import_module("convert_city_terrain")
        finally:
            sys.dont_write_bytecode=old
        if Path(module.__file__).resolve()!=root/"tools/convert_city_terrain.py":
            raise ValueError("unexpected oracle module")
        return module
    finally:
        sys.path.pop(0)

def source_hashes(root,nx,ny):
    paths=["setting.txt"]+[f"{x:03}{y:03}/height.raw" for y in range(ny) for x in range(nx)]
    result={}
    for rel in paths:
        p=root/rel
        if p.is_symlink() or p.parent.is_symlink() or not p.is_file():
            raise ValueError("missing/unsafe terrain file: "+rel)
        maximum=65536 if rel=="setting.txt" else 131*131*2
        if p.stat().st_size>maximum:
            raise ValueError("terrain source too large")
        result[rel]=sha(p.read_bytes())
    return result

def qualify(root,out,native,oracle):
    if root.is_symlink():
        raise ValueError("map source is a symbolic link")
    root=root.resolve(strict=True)
    out=out.resolve()
    native=native.resolve(strict=True)
    oracle=oracle.resolve(strict=True)
    if out.exists() or out.is_relative_to(root) or out.is_relative_to(oracle):
        raise ValueError("output must be new and outside source/oracle")
    module=verified_oracle(oracle)
    setting=root/"setting.txt"
    if setting.is_symlink() or not setting.is_file() or setting.stat().st_size>65536:
        raise ValueError("invalid setting.txt")
    first=sha(setting.read_bytes())
    # Parse with the existing independent settings parser first, then compare
    # to native settings output. Never allocate a giant unbounded atlas.
    settings=module.setting_projection(module.parse_token_file(setting))
    size=settings.get("map_size")
    if not isinstance(size,list) or len(size)!=2 or any(type(n) is not int or not 1<=n<=32 for n in size) or size[0]*size[1]>128:
        raise ValueError("map exceeds bounded audit scope")
    nx,ny=size
    sources=source_hashes(root,nx,ny)
    if sources["setting.txt"]!=first:
        raise ValueError("settings changed during read")
    out.mkdir()
    report={"schema":1,"complete":False,"oracle_revision":REV,"oracle_blobs":BLOBS,
            "source_sha256":sources,"native_binary_sha256":sha(native.read_bytes()),
            "map_size":size,"reference_fidelity_verified":False,"runtime_verified":False,
            "authentic_game_source_verified":False}
    try:
        # Reuse actual oracle, not a local reimplementation of its seam rule.
        samples,dims,tiles=module.stitch_height_tiles(root,size,seam_policy="reject")
        report["oracle_dimensions"]=dims
        width,height=dims["width"],dims["height"]
        if (width,height)!=(nx*128+1,ny*128+1):
            raise RuntimeError("unexpected independent atlas size")
        atlas=bytearray(width*height*2)
        with tempfile.TemporaryDirectory() as temp:
            local=Path(temp)/"native"
            r=subprocess.run([str(native),str(root),str(local)],capture_output=True,text=True,check=True)
            observed=json.loads(r.stdout)
            if observed["map_size"]!=size or observed["native_png_readback"] is not True:
                raise RuntimeError("native setting/readback mismatch")
            for key in ("height_scale","cell_scale"):
                if not isinstance(settings.get(key),(int,float)) or abs(observed[key]-settings[key])>1e-6*max(1,abs(settings[key])):
                    raise RuntimeError("native scale mismatch: "+key)
            report["native_settings"]=observed
            for y in range(ny):
                for x in range(nx):
                    name=f"{x:03}{y:03}"
                    raw=(local/f"{name}.r16").read_bytes()
                    expected=module.read_height_core(root/name/"height.raw")
                    if raw!=struct.pack(f"<{len(expected)}H",*expected):
                        raise RuntimeError("native tile differs from independent core: "+name)
                    for row in range(129):
                        offset=((y*128+row)*width+x*128)*2
                        atlas[offset:offset+258]=raw[row*258:(row+1)*258]
        expected=struct.pack(f"<{len(samples)}H",*samples)
        if atlas!=expected or source_hashes(root,nx,ny)!=sources or sha(native.read_bytes())!=report["native_binary_sha256"]:
            raise RuntimeError("full atlas mismatch or changed source")
        # No terrain modification. Output only an independently reconciled
        # local geometry digest/report; never upload operator game data.
        report.update({"atlas_sha256":sha(atlas),"native_matches_independent_atlas":True,
                       "source_unchanged":True,"vertices":len(samples),
                       "tiles":len(tiles),"complete":True})
        return report
    except Exception as e:
        report["error"]=str(e)
        raise
    finally:
        (out/"result.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--map",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--native-reader",type=Path,required=True)
    p.add_argument("--oracle",type=Path,required=True)
    a=p.parse_args()
    qualify(a.map,a.out,a.native_reader,a.oracle)
    print("KOS_NATIVE_INDEPENDENT_TERRAIN_QUALIFICATION_PASS")

if __name__=="__main__":
    main()
