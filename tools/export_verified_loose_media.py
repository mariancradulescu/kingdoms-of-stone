#!/usr/bin/env python3
"""Actual loose media extraction from verified client archives.
Only source media accessible through the existing archive reader. No inner
protection bypass, game execution, or public plaintext artifacts.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
import zipfile

from .large_mirror_handoff import SOURCES, acquire, digest
from .qualify_private_drive_archive import safe_member
from .rar_pack_reader import open_archive

CERT = Path(__file__).with_name("corpus-result-certificate.pem")
CERT_SHA = "3ab5df114584c46fd55ca3941f89961e21be2d27d982b60972c83c9b2bf069f5"
SLICE = 96 * 1024**2
MAX_PARTS = 12
MEDIA = set(".dds .tga .png .jpg .jpeg .bmp .gr2 .msa .msm .msf .mse .mde .msk .sub .raw .atr .wtr .spt .mp3 .wav .ogg .flac .cso .psc .vsc".split())


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def export_loose(original, work):
    bundle = work / "result.zip"
    rows, excluded, other = [], Counter(), Counter()
    seen, names = set(), Counter()
    with open_archive(original) as archive, zipfile.ZipFile(bundle, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as output:
        members = archive.infolist()
        selected = [m for m in members if not m.is_dir() and PurePosixPath(m.filename.replace("\\", "/")).suffix.lower() in MEDIA]
        required = sum(m.file_size for m in selected if safe_member(m))
        if required * 2 + 256 * 1024**2 > shutil.disk_usage(work).free:
            raise RuntimeError("insufficient disk for private media result")
        for ordinal, member in enumerate(members):
            if member.is_dir():
                continue
            name = member.filename.replace("\\", "/")
            ext = PurePosixPath(name).suffix.lower()
            if ext not in MEDIA:
                other[ext or "(no extension)"] += 1
                continue
            if not safe_member(member):
                excluded["unqualified_member"] += 1
                continue
            tmp = work / "entry.tmp"
            h = hashlib.sha256()
            length = 0
            try:
                with archive.open(member) as src, tmp.open("xb") as dst:
                    while block := src.read(1024 * 1024):
                        length += len(block)
                        if length > member.file_size:
                            raise ValueError("member exceeds declared size")
                        h.update(block)
                        dst.write(block)
                if length != member.file_size:
                    raise ValueError("member size mismatch")
            except Exception as exc:
                tmp.unlink(missing_ok=True)
                excluded[type(exc).__name__] += 1
                continue
            value = h.hexdigest()
            target = "payload/" + value
            if value not in seen:
                output.write(tmp,target)
                seen.add(value)
            tmp.unlink()
            names[name.casefold()] += 1
            rows.append({"ordinal":ordinal,"path":name,"extension":ext,"bytes":length,
                         "sha256":value,"payload":target})
        if len(rows) + sum(excluded.values()) != len(selected):
            raise RuntimeError("selected member conservation failed")
        private = {"schema":1,"entries":rows,"excluded":dict(excluded),
                   "other_outer_extensions":dict(other),"duplicate_paths":sum(v-1 for v in names.values() if v>1)}
        manifest = json.dumps(private,ensure_ascii=False,sort_keys=True,indent=2).encode("utf-8")+b"\n"
        output.writestr("manifest.json",manifest)
    with zipfile.ZipFile(bundle) as z:
        if z.read("manifest.json") != manifest:
            raise ValueError("private manifest readback failed")
        for value in seen:
            h = hashlib.sha256()
            with z.open("payload/"+value) as f:
                while block := f.read(1024*1024):
                    h.update(block)
            if h.hexdigest()!=value:
                raise ValueError("private payload readback failed")
    return {"selected":len(selected),"exported":len(rows),"excluded":dict(excluded),
            "decoded_outer_media_bytes":sum(r["bytes"] for r in rows),"unique_payloads":len(seen),
            "extensions":dict(Counter(r["extension"] for r in rows)),"other_outer_files":sum(other.values()),
            "manifest_sha256":hashlib.sha256(manifest).hexdigest(),
            "inner_packs_decoded":False,"native_import_completed":False,"rights_verified":False}


def run(source, output, archive_path=None):
    if digest(CERT) != CERT_SHA:
        raise ValueError("unexpected public recipient certificate")
    output.mkdir(parents=True, exist_ok=False)
    src = SOURCES[source]
    receipt = {"schema":1,"source":source,"archive_bytes":src["bytes"],
               "archive_sha256":src["sha256"],"source_verified":False,
               "private_export_completed":False,"native_import_completed":False,
               "raw_uploaded":False,"parts":[]}
    try:
        with tempfile.TemporaryDirectory(prefix="kos-loose-original-",dir=output.parent) as temp:
            work = Path(temp)
            original = Path(archive_path) if archive_path else work / "original"
            if archive_path:
                if original.stat().st_size != src["bytes"] or digest(original) != src["sha256"]:
                    raise ValueError("local original identity mismatch")
            else:
                if shutil.disk_usage(work).free < src["bytes"] + 2 * 1024**3:
                    raise RuntimeError("insufficient disk for source")
                acquire(source, original)
            receipt["source_verified"] = True
            result = export_loose(original,work)
            receipt["media"] = result
            bundle = work/"result.zip"
            size = bundle.stat().st_size
            count = (size + SLICE-1)//SLICE
            if not 1<=count<=MAX_PARTS:
                raise RuntimeError("result exceeds bounded connector handoff; retain source")
            receipt["bundle_bytes"] = size
            receipt["bundle_sha256"] = digest(bundle)
            with bundle.open("rb") as f:
                for i in range(count):
                    raw = work/"slice.bin"
                    with raw.open("xb") as w:
                        remaining = min(SLICE, size-i*SLICE)
                        while remaining:
                            block = f.read(min(1024*1024,remaining))
                            if not block:
                                raise ValueError("short private result")
                            w.write(block)
                            remaining -= len(block)
                    encrypted=output/f"part-{i:03}.cms"
                    subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-gcm","-in",str(raw),
                                    "-outform","DER","-out",str(encrypted),str(CERT)],check=True)
                    receipt["parts"].append({"index":i,"bytes":raw.stat().st_size,"sha256":digest(raw),
                                             "encrypted_bytes":encrypted.stat().st_size,"encrypted_sha256":digest(encrypted)})
                    raw.unlink()
            if digest(original) != src["sha256"]:
                raise ValueError("original changed")
            receipt["private_export_completed"] = True
            receipt["complete_selected_media"] = not result["excluded"]
    except Exception as exc:
        receipt["failure_type"] = type(exc).__name__
        raise RuntimeError("private media stage failed; see aggregate receipt") from None
    finally:
        write_json(output/"receipt.json",receipt)
        print("KOS_LOOSE_MEDIA_RECEIPT",json.dumps(receipt,sort_keys=True),flush=True)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as out:
            out.write(f"parts={len(receipt['parts'])}\n")
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",choices=SOURCES,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--archive",type=Path)
    args=parser.parse_args()
    run(args.source,args.out,args.archive)


if __name__=="__main__":
    main()
