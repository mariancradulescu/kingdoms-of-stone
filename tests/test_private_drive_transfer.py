"""Fixture-only qualification. Never contacts Google or reads user files."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
from tools import transfer_private_drive_client as drive

class Response(io.BytesIO):
    def __init__(self, url, data, headers=None):
        super().__init__(data)
        self.url = url
        self.status = 200
        self.headers = headers or {}
    def geturl(self):
        return self.url

class GeneratedResponse:
    """A stream larger than the connector limit, with bounded memory."""
    status = 200
    headers = {}
    def __init__(self, url, chunk, size):
        self.url = url
        self.chunk = chunk
        self.remaining = size
    def geturl(self):
        return self.url
    def read(self, n):
        assert 0 < n <= drive.CHUNK
        take = min(n, self.remaining)
        self.remaining -= take
        return self.chunk[:take]
    def close(self):
        pass
    def __enter__(self):
        return self
    def __exit__(self, *exc):
        self.close()

class Opener:
    def __init__(self, meta, body, *, redirect=False, denied=False, large=False):
        self.meta = meta
        self.body = body
        self.redirect = redirect
        self.denied = denied
        self.large = large
        self.calls = 0
    def open(self, request, timeout):
        self.calls += 1
        assert request.full_url.startswith(drive.API)
        assert request.get_header("Authorization") == "Bearer fixture-token"
        if self.denied:
            raise urllib.error.HTTPError(request.full_url, 403, "denied", {}, io.BytesIO(b"private"))
        if request.full_url.endswith("?alt=media"):
            if self.large:
                return GeneratedResponse(request.full_url, self.body, int(self.meta["size"]))
            return Response(request.full_url, self.body)
        return Response("https://example.invalid/" if self.redirect else request.full_url,
                        json.dumps(self.meta).encode())

class TransferTest(unittest.TestCase):
    def meta(self, size, digest):
        return dict(name="fixture.zip",size=str(size),sha256Checksum=digest,
                    trashed=False,capabilities={"canDownload":True})

    def test_exact_and_reject_wrong_checksum_short_oversize_redirect_denial(self):
        payload=b"PK\x03\x04"+b"fixture only"*20
        sha=hashlib.sha256(payload).hexdigest()
        meta=self.meta(len(payload),sha)
        with patch.dict(drive.SOURCES, {"FIXTURE":("fixture.zip",len(payload),sha,"zip")}), tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            p, receipt=drive.transfer("FIXTURE","fixture-file-id","fixture-token",folder,Opener(meta,payload))
            self.assertEqual(p.read_bytes(),payload)
            self.assertTrue(receipt["verified"])
            p.unlink()
            for opener in [
                Opener(meta,payload[:-1]),
                Opener(meta,payload+b"x"),
                Opener(meta,payload[:-1]+b"x"),
                Opener({**meta,"sha256Checksum":"0"*64},payload),
                Opener({**meta,"capabilities":{"canDownload":False}},payload),
                Opener(meta,payload,redirect=True),
                Opener(meta,payload,denied=True),
            ]:
                with self.assertRaises(drive.TransferError):
                    drive.transfer("FIXTURE","fixture-file-id","fixture-token",folder,opener)
                self.assertEqual(list(folder.iterdir()),[])
            with self.assertRaises(drive.TransferError):
                drive.transfer("FIXTURE","fixture-file-id","",folder,Opener(meta,payload))
            with self.assertRaises(drive.TransferError):
                drive.transfer("UNKNOWN","fixture-file-id","fixture-token",folder,Opener(meta,payload))

    def test_stream_above_connector_limit(self):
        chunk=b"PK\x03\x04"+b"\x00"*(drive.CHUNK-4)
        n=257
        h=hashlib.sha256()
        for _ in range(n):
            h.update(chunk)
        size=n*len(chunk)
        sha=h.hexdigest()
        meta=self.meta(size,sha)
        with patch.dict(drive.SOURCES,{"FIXTURE":("fixture.zip",size,sha,"zip")}),tempfile.TemporaryDirectory() as d:
            p,receipt=drive.transfer("FIXTURE","fixture-file-id","fixture-token",Path(d),Opener(meta,chunk,large=True))
            self.assertEqual(p.stat().st_size,size)
            with p.open("rb") as f:
                self.assertEqual(hashlib.file_digest(f,"sha256").hexdigest(),sha)
            self.assertEqual(receipt["bytes"],269484032)
        print("KOS_RUNNER_STREAM_ABOVE_256_MIB_FIXTURE_PASS",flush=True)

if __name__=="__main__":
    unittest.main()
