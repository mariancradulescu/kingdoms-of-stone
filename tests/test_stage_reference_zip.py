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


    def test_preserve_exact_locale_from_same_client_root(self):
        import json
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            raw=b"10002 1252 en\r\n"
            p=self.make(root,[("Client/pack/a.eix",b"a"),("Client/pack/a.epk",b"b"),
                ("Client/LOCALE.CFG",raw),("Other/locale.cfg",b"unrelated"),
                ("Client/launcher.exe",b"never extract")])
            client=stage(p,root/"out",digest(p),"test-only")
            self.assertEqual((client/"locale.cfg").read_bytes(),raw)
            self.assertFalse((client/"launcher.exe").exists())
            m=json.loads((root/"out/manifest.json").read_text())
            self.assertEqual(m["locale_cfg"]["sha256"],digest(client/"locale.cfg"))
            self.assertEqual(m["locale_cfg_original_member"],"Client/LOCALE.CFG")
            self.assertEqual(len(m["pack_files"]),2)

    def test_reject_ambiguous_or_oversized_locale(self):
        for entries in [[("Client/locale.cfg",b"a"),("client/LOCALE.CFG",b"b")],
                        [("Client/locale.cfg",b"x"*4097)],
                        [("Client/locale.cfg",b"")]]:
            with tempfile.TemporaryDirectory() as t:
                root=Path(t)
                p=self.make(root,[("Client/pack/a.eix",b"a"),("Client/pack/a.epk",b"b")]+entries)
                with self.assertRaises(ValueError):
                    stage(p,root/"out",digest(p),"test-only")
                self.assertFalse((root/"out").exists())


    def test_preserve_bgm_from_selected_root(self):
        import json
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            p=self.make(root,[("Client/pack/a.eix",b"a"),("Client/pack/a.epk",b"b"),
                ("Client/BGM/M2BG.MP3",b"loose m2bg"),
                ("Client/bgm/desert.mp3",b"loose desert"),
                ("Other/BGM/m2bg.mp3",b"unrelated"),
                ("Client/BGM/launcher.exe",b"never extract")])
            client=stage(p,root/"out",digest(p),"test-only")
            self.assertEqual((client/"BGM/m2bg.mp3").read_bytes(),b"loose m2bg")
            self.assertEqual((client/"BGM/desert.mp3").read_bytes(),b"loose desert")
            self.assertFalse((client/"BGM/launcher.exe").exists())
            m=json.loads((root/"out/manifest.json").read_text())
            self.assertEqual(len(m["music_files"]),2)
            for row in m["music_files"]:
                self.assertEqual(row["sha256"],digest(client/row["path"]))
            self.assertEqual(len(m["pack_files"]),2)

    def test_refuse_ambiguous_bgm(self):
        for entries in [[("Client/BGM/m2bg.mp3",b"a"),("client/bgm/M2BG.MP3",b"b")],
                        [("Client/BGM/.hidden.mp3",b"x")],
                        [("Client/BGM/m2bg.mp3",b"")]]:
            with tempfile.TemporaryDirectory() as t:
                root=Path(t)
                p=self.make(root,[("Client/pack/a.eix",b"a"),("Client/pack/a.epk",b"b")]+entries)
                with self.assertRaises(ValueError):
                    stage(p,root/"out",digest(p),"test-only")
                self.assertFalse((root/"out").exists())


    def test_preserve_pack_index(self):
        import json
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            raw=b"PACK\r\n*\r\na\r\n"
            p=self.make(root,[("Client/pack/a.eix",b"a"),("Client/pack/a.epk",b"b"),
                ("Client/PACK/INDEX",raw),("Other/pack/Index",b"unrelated")])
            client=stage(p,root/"out",digest(p),"test-only")
            self.assertEqual((client/"pack/Index").read_bytes(),raw)
            m=json.loads((root/"out/manifest.json").read_text())
            self.assertEqual(m["pack_index"]["sha256"],digest(client/"pack/Index"))
            self.assertEqual(m["pack_index_original_member"],"Client/PACK/INDEX")
            self.assertEqual(len(m["pack_files"]),2)

    def test_reject_ambiguous_pack_index(self):
        for entries in [[("Client/pack/Index",b"a"),("Client/PACK/INDEX",b"b")],
                        [("Client/pack/Index",b"x"*65537)],
                        [("Client/pack/Index",b"")]]:
            with tempfile.TemporaryDirectory() as t:
                root=Path(t)
                p=self.make(root,[("Client/pack/a.eix",b"a"),("Client/pack/a.epk",b"b")]+entries)
                with self.assertRaises(ValueError):
                    stage(p,root/"out",digest(p),"test-only")
                self.assertFalse((root/"out").exists())
