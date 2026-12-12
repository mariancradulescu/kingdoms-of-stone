import tempfile
import unittest
import zipfile
from pathlib import Path
from tools.stage_reference_zip import stage
from tools.prepare_reference_corpus import digest

class LocalZipTests(unittest.TestCase):
    def make(self,root,entries):
        p=root/"source.zip"
        with zipfile.ZipFile(p,"w") as z:
            for name,data in entries:
                z.writestr(name,data)
        return p
    def test_exact_pack_bytes_only(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            p=self.make(root,[("client/pack/world.eix",b"index"),("client/pack/world.epk",b"payload"),("client/launcher.exe",b"never execute")])
            client=stage(p,root/"out",digest(p),"authored test fixture")
            self.assertEqual((client/"pack/world.eix").read_bytes(),b"index")
            self.assertEqual((client/"pack/world.epk").read_bytes(),b"payload")
            self.assertFalse((client/"launcher.exe").exists())
            self.assertTrue((root/"out/manifest.json").is_file())
    def test_reject_unsafe_ambiguous_incomplete_or_wrong_hash(self):
        for entries in [[("../pack/a.eix",b"a"),("../pack/a.epk",b"b")],
                        [("pack/a.eix",b"a")],
                        [("pack/a.eix",b"a"),("pack/a.epk",b"b"),("pack/A.EPK",b"c")],
                        [("one/pack/a.eix",b"a"),("two/pack/a.epk",b"b")]]:
            with tempfile.TemporaryDirectory() as t:
                root=Path(t)
                p=self.make(root,entries)
                with self.assertRaises(ValueError):
                    stage(p,root/"out",digest(p),"test")
                self.assertFalse((root/"out").exists())
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            p=self.make(root,[("pack/a.eix",b"a"),("pack/a.epk",b"b")])
            with self.assertRaises(ValueError):
                stage(p,root/"out","0"*64,"test")
            with self.assertRaises(ValueError):
                stage(p,root/"out",digest(p),"test",limit=1)
            self.assertFalse((root/"out").exists())
