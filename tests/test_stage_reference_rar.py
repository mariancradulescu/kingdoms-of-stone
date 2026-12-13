import json
from importlib.metadata import PackageNotFoundError, version
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from tools.stage_reference_zip import stage
from tools.prepare_reference_corpus import digest

# Author tiny, ordinary uncompressed RAR3 archives for deterministic parser
# tests. These are not game assets or redistributions of private clients.
def header(body):
    return struct.pack("<H",zlib.crc32(body)&0xffff)+body

def make(path,entries):
    raw=bytearray(b"Rar!\x1a\x07\x00")
    raw+=header(struct.pack("<BHHHI",0x73,0,13,0,0))
    for name,data in entries:
        name=name.encode("ascii")
        raw+=header(struct.pack("<BHHIIBIIBBHI",0x74,0x8000,32+len(name),
            len(data),len(data),3,zlib.crc32(data),0,20,0x30,len(name),0o100644)+name)
        raw+=data
    raw+=header(struct.pack("<BHH",0x7b,0,7))
    path.write_bytes(raw)

def pinned_reader_available():
    try:
        return version("rarfile")=="4.5"
    except PackageNotFoundError:
        return False

@unittest.skipUnless(pinned_reader_available(),"RAR tests require pinned decoder; dedicated workflow requires proof marker")
class RarStageTests(unittest.TestCase):
    def test_exact_selected_members(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            p=root/"source.rar"
            entries=[("Client/pack/a.eix",b"index"),("Client/pack/a.epk",b"payload"),
              ("Client/pack/Index",b"PACK\r\n*\r\na\r\n"),
              ("Client/locale.cfg",b"10002 1252 en\r\n"),
              ("Client/BGM/M2BG.mp3",b"audio fixture"),
              ("Client/launcher.exe",b"never extract")]
            make(p,entries)
            sha=digest(p)
            client=stage(p,root/"out",sha,"authored RAR fixture")
            expected={"pack/a.eix":b"index","pack/a.epk":b"payload",
                      "pack/Index":entries[2][1],"locale.cfg":entries[3][1],
                      "BGM/m2bg.mp3":entries[4][1]}
            self.assertEqual({f.relative_to(client).as_posix():f.read_bytes()
                              for f in client.rglob("*") if f.is_file()},expected)
            m=json.loads((root/"out/manifest.json").read_text())
            self.assertEqual(m["archive_format"],"rar")
            self.assertEqual(m["archive_sha256"],sha)
            self.assertEqual(m["pack_original_members"]["a.epk"],"Client/pack/a.epk")
            self.assertEqual(digest(p),sha)
            print("KOS_RAR_LOCAL_STAGE_BYTE_PARITY_PASS files=5")
    def test_refusals(self):
        for entries in [
            [("Client/pack/a.eix",b"a")],
            [("Client/pack/a.eix",b"a"),("Client/pack/a.epk",b"b"),("Client/pack/A.EPK",b"c")],
            [("../pack/a.eix",b"a"),("../pack/a.epk",b"b")],
            [("-Client/pack/a.eix",b"a"),("-Client/pack/a.epk",b"b")],
        ]:
            with tempfile.TemporaryDirectory() as t:
                root=Path(t)
                p=root/"source.rar"
                make(p,entries)
                with self.assertRaises(ValueError):
                    stage(p,root/"out",digest(p),"test")
                self.assertFalse((root/"out").exists())
    def test_crc_and_size_refusal(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            p=root/"source.rar"
            make(p,[("Client/pack/a.eix",b"INDEX_BODY"),("Client/pack/a.epk",b"payload")])
            with self.assertRaises(ValueError):
                stage(p,root/"out",digest(p),"test",limit=1)
            raw=p.read_bytes().replace(b"INDEX_BODY",b"INDEX_BODX")
            p.write_bytes(raw)
            import rarfile
            with self.assertRaises((ValueError,rarfile.Error)):
                stage(p,root/"out",digest(p),"test")
            self.assertFalse((root/"out").exists())
