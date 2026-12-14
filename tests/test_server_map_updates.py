from pathlib import Path
import tempfile
import unittest
import zipfile
from tools.stage_server_map_updates import stage
from tools.prepare_reference_corpus import server_spawn_inputs

class ServerMapUpdateTests(unittest.TestCase):
    def make(self,p,rows):
        with zipfile.ZipFile(p,"w") as z:
            for k,v in rows:
                z.writestr(k,v)
        return p

    def test_partial_update_preserves_baseline_and_empty_overrides(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a=self.make(root/"a.zip",[("old/map/map_a/regen.txt",b"old"),
                ("old/map/map_a/npc.txt",b"npc"),("old/map/map_b/boss.txt",b"boss")])
            b=self.make(root/"b.zip",[("shard/map/map_a/regen.txt",b""),
                ("other/map/map_c/stone.txt",b"stone")])
            out=root/"out"
            r=stage([a,b],out)
            self.assertEqual(r["maps"],3)
            self.assertEqual(len(r["files"]),4)
            self.assertEqual(r["sources"][1]["changed"],1)
            self.assertEqual(r["sources"][1]["added"],1)
            self.assertEqual((out/"maps/map_a/regen.txt").read_bytes(),b"")
            self.assertEqual((out/"maps/map_a/npc.txt").read_bytes(),b"npc")
            self.assertEqual(len(server_spawn_inputs(out/"maps")[1]),4)
            self.assertFalse(r["runtime_verified"])

    def test_duplicate_and_case_conflicts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a=self.make(root/"a.zip",[("x/map/a/npc.txt",b"1"),("y/map/a/npc.txt",b"2")])
            with self.assertRaises(ValueError): stage([a],root/"out")
            b=self.make(root/"b.zip",[("x/map/A/npc.txt",b"1"),("x/map/a/regen.txt",b"2")])
            with self.assertRaises(ValueError): stage([b],root/"out")
            self.assertFalse((root/"out").exists())
