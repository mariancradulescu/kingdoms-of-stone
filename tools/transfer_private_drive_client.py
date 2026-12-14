#!/usr/bin/env python3
"""Read one previously verified private Drive archive directly on the runner.

Only the five pinned originals are accepted. No game bytes, URLs, credentials
or file IDs in stdout, CI artifacts, caches, or repository. Keep the verified
archive in a private temporary directory for the duration of this job only.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request

SOURCES = {
    "ARMONIA2": ("Armonia2.rar", 2044740087, "38b4bae6c23d2756e86ea6bbf5e85a8abfe71e24ee19b6fc59a40766ca2979e8", "rar"),
    "REMASTERED": ("Metin2_Remastered_v2.0.zip", 7002177376, "fdcb62642fd079a70e5ad9f1f4e1d52e976d87df79ab053066f6207144bdc15f", "zip"),
    "GOODTIMES": ("GoodTimes-Evolution.rar", 4082932083, "011b848d640b873c87404c6b8168e28238b7627312076f02a5d0f6e4a23709f3", "rar"),
    "HYPERION2": ("Hyperion2_New_Official.rar", 5410518224, "24a8b7748256e98af94e828e66052165800dac8961d0c93169a71b1c09dbf26c", "rar"),
    "HARDCORE": ("HARDCORE.rar", 8272995505, "f3d0928d11f0e35d9dfb2dffecd320807763e104979c5f355302df2683f04520", "rar"),
}
CHUNK = 1024 * 1024
API = "https://www.googleapis.com/drive/v3/files/"

class TransferError(Exception):
    """Only fixed, non-sensitive failure descriptions."""

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def request(opener, url, token):
    try:
        response = opener.open(urllib.request.Request(url, headers={
            "Authorization": "Bearer " + token,
            "Accept-Encoding": "identity",
        }), timeout=60)
    except urllib.error.HTTPError as error:
        code = error.code
        error.close()
        raise TransferError(f"Drive HTTP {code}") from None
    except (OSError, ValueError):
        raise TransferError("Drive request failed") from None
    if response.status != 200 or response.geturl() != url:
        response.close()
        raise TransferError("unexpected response or redirect")
    if response.headers.get("Content-Encoding", "identity") != "identity":
        response.close()
        raise TransferError("unexpected content encoding")
    return response

def transfer(source, file_id, token, folder, opener=None):
    if source not in SOURCES:
        raise TransferError("unknown pinned source")
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", file_id or ""):
        raise TransferError("missing or invalid private file selector")
    if not token or any(ord(c) < 33 or ord(c) > 126 for c in token):
        raise TransferError("missing or invalid access credential")
    name, expected_size, expected_hash, kind = SOURCES[source]
    if shutil.disk_usage(folder).free < expected_size + 256 * CHUNK:
        raise TransferError("insufficient runner storage")
    opener = opener or urllib.request.build_opener(NoRedirect())
    endpoint = API + urllib.parse.quote(file_id, safe="")
    fields = "name,size,sha256Checksum,trashed,capabilities(canDownload)"
    with request(opener, endpoint + "?" + urllib.parse.urlencode({"fields": fields}), token) as r:
        raw = r.read(65537)
        if len(raw) > 65536:
            raise TransferError("metadata exceeds bound")
        try:
            meta = json.loads(raw)
        except (ValueError, UnicodeError):
            raise TransferError("invalid metadata") from None
    if not isinstance(meta, dict) or meta.get("name") != name or str(meta.get("size")) != str(expected_size):
        raise TransferError("metadata differs from pinned archive")
    if meta.get("trashed") is not False or meta.get("capabilities", {}).get("canDownload") is not True:
        raise TransferError("archive not available for authorized download")
    if meta.get("sha256Checksum") != expected_hash:
        raise TransferError("Drive checksum missing or differs from pinned original")
    print("KOS_DRIVE_METADATA_MATCH", flush=True)
    part = folder / "client.partial"
    result = folder / ("client." + kind)
    count = 0
    digest = hashlib.sha256()
    try:
        with request(opener, endpoint + "?alt=media", token) as r:
            length = r.headers.get("Content-Length")
            if length is not None and length != str(expected_size):
                raise TransferError("unexpected content length")
            with part.open("xb") as out:
                while data := r.read(CHUNK):
                    count += len(data)
                    if count > expected_size:
                        raise TransferError("response exceeds pinned size")
                    digest.update(data)
                    out.write(data)
        if count != expected_size or digest.hexdigest() != expected_hash:
            raise TransferError("download incomplete or checksum mismatch")
        with part.open("rb") as f:
            magic = f.read(8)
        signatures = (b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00") if kind == "rar" else (b"PK\x03\x04",)
        if not magic.startswith(signatures):
            raise TransferError("archive signature mismatch")
        # No overwrite and no path from remote metadata.
        if result.exists():
            raise TransferError("destination already exists")
        part.rename(result)
        return result, {"source": source, "bytes": count, "sha256": digest.hexdigest(),
                        "verified": True, "archive_kind": kind}
    finally:
        part.unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=sorted(SOURCES), required=True)
    parser.add_argument("--qualify", action="store_true", help="inspect verified outer archive before cleanup")
    args = parser.parse_args()
    # Read token solely from the current step environment, never command line.
    token = os.environ.pop("KOS_DRIVE_ACCESS_TOKEN", "")
    file_id = os.environ.pop("KOS_DRIVE_FILE_ID", "")
    runner = os.environ.get("RUNNER_TEMP")
    if not runner:
        print("KOS_DRIVE_TRANSFER_REFUSED: runner temporary directory required")
        return 1
    try:
        with tempfile.TemporaryDirectory(prefix="kos-private-drive-", dir=runner) as tmp:
            path, receipt = transfer(args.source, file_id, token, Path(tmp))
            print(json.dumps(receipt, sort_keys=True), flush=True)
            print("KOS_PRIVATE_DRIVE_ORIGINAL_BYTES_VERIFIED", flush=True)
            if args.qualify:
                # The verified original stays on this runner. Read its outer
                # index members only, not encrypted inner content.
                if __package__:
                    from .qualify_private_drive_archive import qualify
                else:
                    from tools.qualify_private_drive_archive import qualify
                report = qualify(path)
                print(json.dumps(report, sort_keys=True), flush=True)
                print("KOS_PRIVATE_DRIVE_ARCHIVE_QUALIFIED", flush=True)
        print("KOS_PRIVATE_DRIVE_RUNNER_TRANSFER_PASS temporary_bytes_removed=true", flush=True)
        return 0
    except TransferError as e:
        print("KOS_DRIVE_TRANSFER_REFUSED: " + str(e), flush=True)
        return 1
    except Exception:
        # Never print an exception containing a private URL or token.
        print("KOS_DRIVE_TRANSFER_REFUSED: unexpected transport or storage error", flush=True)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
