#!/usr/bin/env python3
"""Import and render one actual map from a supplied local Metin2 client.

Use the existing native importer and renderer, not generated scenery.
Keep all source bytes, imported assets and captured frames local. A
successful capture is not official version, rights or visual parity proof.
"""
import argparse
import json
import math
from pathlib import Path
import re
import struct
import subprocess as sp
import zlib

if __package__:
    from .prepare_reference_corpus import ASSET_REVISION, digest, inventory, write_json, read_toml
else:
    from prepare_reference_corpus import ASSET_REVISION, digest, inventory, write_json, read_toml

def check_png(path,width,height):
    # Check the whole PNG envelope, chunk checksums and exact dimensions.
    # This is integrity, not a visual fidelity score.
    if path.is_symlink() or not path.is_file() or path.stat().st_size>64*1024*1024:
        raise ValueError("expected bounded renderer PNG")
    data=path.read_bytes()
    if data[:8]!=b"\x89PNG\r\n\x1a\n":
        raise ValueError("invalid PNG signature")
    pos=8
    seen_header=False
    seen_pixels=False
    while pos+12<=len(data):
        size,kind=struct.unpack_from(">I4s",data,pos)
        end=pos+12+size
        if end>len(data):
            raise ValueError("truncated PNG chunk")
        payload=data[pos+8:end-4]
        if zlib.crc32(kind+payload)!=struct.unpack_from(">I",data,end-4)[0]:
            raise ValueError("PNG chunk checksum mismatch")
        if not seen_header:
            if kind!=b"IHDR" or size!=13 or struct.unpack_from(">II",payload)!=(width,height):
                raise ValueError("PNG dimensions or first chunk mismatch")
            seen_header=True
        elif kind==b"IHDR":
            raise ValueError("duplicate PNG header")
        if kind==b"IDAT" and size:
            seen_pixels=True
        if kind==b"IEND":
            if size or end!=len(data) or not seen_pixels:
                raise ValueError("incomplete PNG or trailing bytes")
            return {"width":width,"height":height,"bytes":len(data),"sha256":digest(path)}
        pos=end
    raise ValueError("PNG has no complete end marker")

def render(client,binary,out,map_name,source_kind,version,provenance,
           size=(1280,720),at=None,distance=None,yaw=0,pitch=50,software=False,terrain_quality="balanced"):
    if terrain_quality not in {"economy","balanced","high"}:
        raise ValueError("unsupported terrain quality")
    if source_kind not in {"local_reference_declared","internal_fixture_only"}:
        raise ValueError("explicit source classification required")
    if not version.strip() or not provenance.strip():
        raise ValueError("explicit version and provenance declaration required")
    if not re.fullmatch(r"[a-z0-9_-]+(?:/[a-z0-9_-]+)*",map_name):
        raise ValueError("exact canonical map identity required")
    if any(p.is_symlink() for p in (client,binary,out)):
        raise ValueError("symbolic link input or output")
    client=client.resolve(strict=True)
    binary=binary.resolve(strict=True)
    out=out.resolve()
    if not binary.is_file() or not (client/"pack").is_dir():
        raise ValueError("expected local client pack directory and native executable")
    if out.exists() or out.is_relative_to(client) or client.is_relative_to(out) or binary.is_relative_to(out):
        raise ValueError("new output separate from original source and native executable required")
    width,height=size
    if not all(type(v) is int and 1<=v<=4096 for v in size):
        raise ValueError("invalid render dimensions")
    if not all(math.isfinite(x) for x in (yaw,pitch)) or not -90<=pitch<=90:
        raise ValueError("invalid camera angles")
    if distance is not None and (not math.isfinite(distance) or distance<=0):
        raise ValueError("invalid camera distance")
    if at is not None and (len(at)!=2 or not all(math.isfinite(v) and v>=0 for v in at)):
        raise ValueError("invalid camera focus")
    before=inventory(client)
    names={r["path"] for r in before}
    if not any(n.startswith("pack/") and n.endswith(".eix") and n[:-4]+".epk" in names for n in names):
        raise ValueError("no complete supported source archive pair")
    executable=digest(binary)
    out.mkdir()
    write_json(out/"source-manifest.json",before)
    report={"schema":1,"source_kind":source_kind,"declared_reference_version":version,
            "declared_provenance":provenance,"source_files":len(before),
            "source_manifest_sha256":digest(out/"source-manifest.json"),
            "native_executable_sha256":executable,"map":map_name,"steps":{},
            "camera":{"size":list(size),"at":at,"distance":distance,"yaw":yaw,
                      "pitch":pitch,"software":software,"terrain_quality":terrain_quality},
            "source_rights_verified":False,"reference_version_verified":False,
            "official_fidelity_verified":False,"android_render_verified":False,
            "playability_verified":False,"render_completed":False}
    def run(label,cmd):
        with (out/(label+".log")).open("xb") as log:
            result=sp.run([str(x) for x in cmd],stdout=log,stderr=sp.STDOUT,check=False)
        report["steps"][label]=result.returncode
        if result.returncode:
            raise RuntimeError(label+" failed; see retained log")
    assets=out/"assets"
    try:
        # Import this exact map and every dependency the native importer finds.
        # No authored scene, geometry substitution or classic catalog fallback.
        run("native-import",[binary,"assets","import","--client",client,"--out",assets,
              "--map",map_name,"--preserve-effect-sources","--coverage-report",out/"graphics.json"])
        coverage=json.loads((out/"graphics.json").read_text(encoding="utf-8"))
        if (coverage["schema"],coverage["import_revision"],coverage["scope"])!=(1,ASSET_REVISION,"selected"):
            raise ValueError("unexpected native map import report")
        if coverage["maps"]["requested"]!=[map_name] or coverage["maps"]["converted_unique"]!=1:
            raise RuntimeError("native importer did not convert the exact requested map")
        manifest=read_toml(assets,"assets.toml")
        if manifest["import"]!=ASSET_REVISION or not any(
            row["map"]==map_name+"/map.toml" for row in manifest.get("map",[])):
            raise RuntimeError("requested map absent from actual native asset manifest")
        read_toml(assets,map_name+"/map.toml")
        run("native-current",[binary,"assets","current",assets])
        run("native-check",[binary,"assets","check",assets])
        imported=inventory(assets)
        write_json(out/"imported-manifest.json",imported)
        report["imported_manifest_sha256"]=digest(out/"imported-manifest.json")
        report["coverage_sha256"]=digest(out/"graphics.json")
        report["conversion_summary"]={"maps":coverage["maps"],"resources":coverage["resources"],
            "missing_reference_count":coverage["missing_reference_count"],
            "conversion_failure_count":coverage["conversion_failure_count"]}
        command=[binary,"view","map",map_name,"--assets",assets,
                 "--screenshot",out/"frame.png","--size",f"{width}x{height}",
                 "--yaw",str(yaw),"--pitch",str(pitch),"--fog","--terrain-quality",terrain_quality]
        if at is not None:
            command.extend(["--at",",".join(str(x) for x in at)])
        if distance is not None:
            command.extend(["--distance",str(distance)])
        if software:
            command.append("--software")
        run("native-render",command)
        report["frame"]=check_png(out/"frame.png",width,height)
        report["source_unchanged"]=before==inventory(client)
        report["imported_assets_unchanged"]=imported==inventory(assets)
        report["executable_unchanged"]=executable==digest(binary)
        if not all(report[k] for k in ("source_unchanged","imported_assets_unchanged","executable_unchanged")):
            raise RuntimeError("source, imported assets or executable changed during render")
        report["render_completed"]=True
        return report
    except Exception as e:
        report["error"]=str(e)
        raise
    finally:
        write_json(out/"result.json",report)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("client","openm2","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--map",required=True)
    p.add_argument("--source-kind",choices=["local_reference_declared","internal_fixture_only"],required=True)
    p.add_argument("--reference-version",required=True)
    p.add_argument("--provenance",required=True)
    p.add_argument("--size",default="1280x720")
    p.add_argument("--at",nargs=2,type=float)
    p.add_argument("--distance",type=float)
    p.add_argument("--yaw",type=float,default=0)
    p.add_argument("--pitch",type=float,default=50)
    p.add_argument("--software",action="store_true")
    p.add_argument("--terrain-quality",choices=["economy","balanced","high"],default="balanced")
    a=p.parse_args()
    render(a.client,a.openm2,a.out,a.map,a.source_kind,a.reference_version,a.provenance,
           tuple(int(v) for v in a.size.lower().split("x")),a.at,a.distance,a.yaw,a.pitch,a.software,a.terrain_quality)
    print("KOS_NATIVE_SOURCE_BOUND_MAP_RENDER_PASS "+a.source_kind)

if __name__=="__main__":
    main()
