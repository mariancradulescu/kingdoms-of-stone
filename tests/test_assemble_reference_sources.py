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
