#!/usr/bin/env python3
"""Qualify actual outer archive and unprotected index candidates on the runner.

Aggregate evidence only. No protected payload decoding, no game executable,
no archive-member paths in logs, no writes into an original archive.
"""
import argparse
import json
from collections import Counter
from pathlib import Path, PurePosixPath
import re
import stat
import struct
from .rar_pack_reader import open_archive

MAX_INDEX = 64 * 1024**2
MAX_INDEX_TOTAL = 512 * 1024**2
MAX_MEMBERS = 300000
CHUNK = 1024 * 1024

def safe_member(member):
    name = member.filename.replace("\\", "/")
    parts = name.split("/")
    return (not any(p in ("", ".", "..") for p in parts)
            and all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*", p) for p in parts)
            and stat.S_IFMT(member.external_attr >> 16) in (0, stat.S_IFREG)
            and not member.flag_bits & 1)

def index_header(header, size):
    if len(header) < 12:
        return "truncated"
    if header[:4] == b"EPKD":
        version, count = struct.unpack_from("<II", header, 4)
        return ("plain_candidate" if version == 2 and 12 + count*192 == size
                else "invalid_plain")
    if header[:4] in (b"MCOZ", b"MCSP"):
        if len(header) < 16:
            return "truncated"
        encrypted, compressed, real = struct.unpack_from("<III", header, 4)
        if encrypted:
            return "protected"
        if not (0 < real <= MAX_INDEX and 0 < compressed <= size - 20):
            return "invalid_container"
        return "clear_container_candidate"
    return "unknown"

def qualify(path):
    counts = Counter()
    headers = Counter()
    pairs = {}
    layouts = Counter()
    layout_headers = {"eix_epk": Counter(), "index_data": Counter()}
    seen = set()
    budget = 0
    with open_archive(path) as archive:
        members = archive.infolist()
        if not 0 < len(members) <= MAX_MEMBERS:
            raise ValueError("archive member count out of bounds")
        for member in members:
            if member.is_dir():
                continue
            counts["files"] += 1
            if not safe_member(member):
                counts["unqualified_members"] += 1
                continue
            p = PurePosixPath(member.filename.replace("\\", "/"))
            key = str(p).casefold()
            if key in seen:
                raise ValueError("duplicate or case-conflicting archive member")
            seen.add(key)
            ext = p.suffix.lower()
            if ext in {".dds",".tga",".png",".jpg",".jpeg",".gr2",".msa",".msm",".mse",".mp3",".wav"}:
                counts["loose_media_candidates"] += 1
            if ext == ".gr2":
                counts["loose_gr2_candidates"] += 1
            if any(k in key for k in ("lycan","lykan","wolfman")):
                counts["loose_lycan_named_candidates"] += 1
            # Pair within the same naming family, never across families.
            # Alternate suffixes do not establish native decoding support.
            if p.parent.name.lower() != "pack" or ext not in (".eix",".epk",".index",".data"):
                continue
            layout = "eix_epk" if ext in (".eix",".epk") else "index_data"
            stem = str(p.parent/p.stem).casefold()
            row = pairs.setdefault((layout,stem), {})
            if ext in row:
                raise ValueError("ambiguous pack member")
            row[ext] = member
        for (layout,_stem), row in sorted(pairs.items()):
            index_ext,data_ext = (".eix",".epk") if layout == "eix_epk" else (".index",".data")
            if set(row) != {index_ext,data_ext}:
                counts["unpaired_pack_stems"] += 1
                layouts[layout+"_unpaired"] += 1
                continue
            counts["complete_pack_pairs"] += 1
            layouts[layout+"_complete"] += 1
            m = row[index_ext]
            if not 0 < m.file_size <= MAX_INDEX or budget + m.file_size > MAX_INDEX_TOTAL:
                headers["unqualified_size"] += 1
                layout_headers[layout]["unqualified_size"] += 1
                continue
            budget += m.file_size
            header = bytearray()
            length = 0
            # Consume entire OUTER index member for archive CRC verification.
            # Do not decrypt the inner index, or open its corresponding EPK.
            with archive.open(m) as stream:
                while data := stream.read(CHUNK):
                    length += len(data)
                    if length > m.file_size:
                        raise ValueError("index exceeds declared size")
                    if len(header) < 16:
                        header.extend(data[:16-len(header)])
            if length != m.file_size:
                raise ValueError("index size mismatch")
            kind = index_header(header, length)
            headers[kind] += 1
            layout_headers[layout][kind] += 1
    complete = counts["complete_pack_pairs"]
    candidates = headers["plain_candidate"] + headers["clear_container_candidate"]
    ready = bool(complete and complete == candidates
                 and layouts["index_data_complete"] == 0
                 and not counts["unpaired_pack_stems"]
                 and not counts["unqualified_members"])
    return {
        "outer_directory_inspected": True,
        "outer_index_members_verified": sum(headers.values())-headers["unqualified_size"],
        "outer_index_bytes_read": budget,
        "files": counts["files"],
        "unqualified_members": counts["unqualified_members"],
        "complete_pack_pairs": complete,
        "unpaired_pack_stems": counts["unpaired_pack_stems"],
        "index_header_classes": dict(sorted(headers.items())),
        "pack_layouts": {name:{"complete":layouts[name+"_complete"],
                               "unpaired":layouts[name+"_unpaired"],
                               "index_header_classes":dict(sorted(layout_headers[name].items()))}
                         for name in sorted(layout_headers)},
        "loose_media_candidates": counts["loose_media_candidates"],
        "loose_gr2_candidates": counts["loose_gr2_candidates"],
        "loose_lycan_named_candidates": counts["loose_lycan_named_candidates"],
        "candidate_for_existing_clear_pack_stager": ready,
        "inner_content_decoded": False,
        "rights_verified": False,
        "scene_imported": False,
    }


def main():
    parser = argparse.ArgumentParser(description="Inspect an existing local client archive without downloading or extracting assets.")
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(qualify(args.archive),sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
