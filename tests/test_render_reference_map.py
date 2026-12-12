import struct
import tempfile
import unittest
from pathlib import Path
import zlib

from tools.render_reference_map import check_png, render

def chunk(kind,payload):
    return struct.pack(">I",len(payload))+kind+payload+struct.pack(">I",zlib.crc32(kind+payload))

def png():
    # A tiny integrity-test image, never reference game art.
    return (b"\x89PNG\r\n\x1a\n"+
            chunk(b"IHDR",struct.pack(">IIBBBBB",2,1,8,2,0,0,0))+
            chunk(b"IDAT",zlib.compress(b"\0\xff\0\0\0\xff\0"))+
            chunk(b"IEND",b""))

class SourceMapRenderTests(unittest.TestCase):
    def test_png_integrity_and_exact_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"frame.png"
            p.write_bytes(png())
            self.assertEqual(check_png(p,2,1)["bytes"],len(png()))
            with self.assertRaises(ValueError):
                check_png(p,1,2)
            for raw in (png()[:-1],png()+b"x",png()[:25]+b"\xff"+png()[26:]):
                p.write_bytes(raw)
                with self.assertRaises(ValueError):
                    check_png(p,2,1)

    def test_missing_source_and_unsafe_identity_do_not_create_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            client=root/"client"
            (client/"pack").mkdir(parents=True)
            binary=root/"native"
            binary.write_bytes(b"not run")
            out=root/"render"
            (client/"pack/test.eix").write_bytes(b"unpaired")
            with self.assertRaisesRegex(ValueError,"archive pair"):
                render(client,binary,out,"metin2_map_c1","internal_fixture_only","test","test")
            self.assertFalse(out.exists())
            with self.assertRaises(ValueError):
                render(client,binary,out,"../escape","internal_fixture_only","test","test")
            self.assertFalse(out.exists())
            with self.assertRaises(ValueError):
                render(client,binary,client/"render","metin2_map_c1","internal_fixture_only","test","test")
            self.assertFalse((client/"render").exists())

if __name__=="__main__":
    unittest.main()
