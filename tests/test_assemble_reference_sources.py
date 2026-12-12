from pathlib import Path
import tempfile
import unittest
from tools.assemble_reference_sources import scan,game_name,batches,unique_object

class ComplementarySourceTests(unittest.TestCase):
    def fixtures(self,root):
        for sid in ("a","b"):
            (root/sid/"data").mkdir(parents=True)
        (root/"a/locale.cfg").write_bytes(b"fixture")
        (root/"a/data/Map.txt").write_bytes(b"original")
        (root/"b/data/map.txt").write_bytes(b"alternative")
        (root/"a/data/common").write_bytes(b"identical")
        (root/"b/data/common").write_bytes(b"identical")
        (root/"b/data/extra").write_bytes(b"complement")
        return {"schema":1,"sources":[
            {"id":sid,"root":sid,"version":"test-only","provenance":"authored fixture",
             "permission":"test-only","mounts":[{"directory":"data","prefix":"d:/ymir work"}]}
            for sid in ("a","b")],"choices":{"d:/ymir work/map.txt":"b"},
            "locale":{"source":"a","path":"locale.cfg"}}

    def test_complement_deduplicate_and_explicit_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); m=self.fixtures(root)
            roots,report=scan(m,root)
            self.assertEqual(len(report["selected"]),3)
            self.assertEqual(report["source_candidates"],5)
            self.assertEqual(len(report["conflicts"]),1)
            rows={r["game_path"]:r for r in report["selected"]}
            self.assertEqual(rows["d:/ymir work/map.txt"]["source"],"b")
            self.assertEqual(rows["d:/ymir work/extra"]["source"],"b")
            self.assertEqual(len(rows["d:/ymir work/common"]["alternatives"]),2)
            self.assertFalse(report["reference_compatibility_verified"])
            m["choices"]={}
            with self.assertRaises(ValueError): scan(m,root)

    def test_reject_case_collisions_and_unknown_choices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);m=self.fixtures(root)
            m["choices"]["d:/ymir work/common"]="a"
            with self.assertRaises(ValueError): scan(m,root)
            del m["choices"]["d:/ymir work/common"]
            (root/"a/data/map.txt").write_bytes(b"case duplicate")
            with self.assertRaises(ValueError): scan(m,root)

    def test_reject_symlink_and_path_escapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);m=self.fixtures(root)
            (root/"b/data/link").symlink_to(root/"a/data/Map.txt")
            with self.assertRaises(ValueError): scan(m,root)
        for name in ("../x","a/../x","/x","c:/x","a//x","a/","é","a\x00b","a"*161):
            with self.subTest(name=name),self.assertRaises(ValueError): game_name(name)
        with self.assertRaises(ValueError): unique_object([("a",1),("a",2)])

    def test_bounded_batches(self):
        rows=[{"bytes":32*1024*1024} for _ in range(5)]
        self.assertEqual([len(x) for x in batches(rows)],[2,2,1])


    def test_music_complement_and_explicit_archive_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); m=self.fixtures(root)
            for sid in ("a","b"):
                (root/sid/"BGM").mkdir()
            (root/"a/BGM/M2BG.mp3").write_bytes(b"first")
            (root/"b/BGM/m2bg.mp3").write_bytes(b"second")
            (root/"b/BGM/desert.mp3").write_bytes(b"complement")
            (root/"a/BGM/login_window.mp3").write_bytes(b"same")
            (root/"b/BGM/login_window.mp3").write_bytes(b"same")
            (root/"a/packed/bgm").mkdir(parents=True)
            (root/"a/packed/bgm/m2bg.mp3").write_bytes(b"packed")
            m["sources"][0]["mounts"].append({"directory":"packed","prefix":""})
            m["schema"]=2
            m["music"]={"mounts":[{"source":s,"directory":"BGM"} for s in ("a","b")],
                         "choices":{},"archive_overrides":[]}
            with self.assertRaises(ValueError): scan(m,root)
            m["music"]["choices"]={"m2bg.mp3":"b"}
            with self.assertRaises(ValueError): scan(m,root)
            m["music"]["archive_overrides"]=["m2bg.mp3"]
            _,report=scan(m,root)
            rows={r["name"]:r for r in report["music"]}
            self.assertEqual(len(rows),3)
            self.assertEqual(rows["m2bg.mp3"]["source"],"b")
            self.assertEqual(rows["m2bg.mp3"]["packed_alternative"]["source"],"a")
            self.assertEqual(len(rows["login_window.mp3"]["alternatives"]),2)
            self.assertEqual(rows["desert.mp3"]["source"],"b")
            m["music"]["archive_overrides"].append("desert.mp3")
            with self.assertRaises(ValueError): scan(m,root)

    def test_music_reject_case_collisions_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); m=self.fixtures(root)
            (root/"a/BGM").mkdir()
            (root/"a/BGM/m2bg.mp3").write_bytes(b"a")
            (root/"a/BGM/M2BG.MP3").write_bytes(b"b")
            m["schema"]=2
            m["music"]={"mounts":[{"source":"a","directory":"BGM"}],
                         "choices":{},"archive_overrides":[]}
            with self.assertRaises(ValueError): scan(m,root)
            (root/"a/BGM/M2BG.MP3").unlink()
            (root/"a/BGM/other.mp3").symlink_to(root/"a/BGM/m2bg.mp3")
            with self.assertRaises(ValueError): scan(m,root)
