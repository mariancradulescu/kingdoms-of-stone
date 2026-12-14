from pathlib import Path
import tempfile
import unittest
import zipfile
from tools.stage_server_map_updates import stage, partition_spawn_rows, source_seconds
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

    def test_schedule_partition_keeps_exact_originals(self):
        ordinary=b"g 1 2 3 4 0 0 28m 100 1 99\r\n"
        interval=b"g 1 2 3 4 0 0 28m-32m 100 1 99\n"
        high=b"mh 1 2 3 4 0 0 55m-85mm 100 1 99\r\n"
        delayed=b"gd 1 2 3 4 0 0 3m-7m 100 1 99"
        raw=b"// test\n"+ordinary+interval+high+delayed
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a=self.make(root/"a.zip",[("map/test/regen.txt",raw)])
            out=root/"out"
            r=stage([a],out,True)
            summary=r["source_schedule_partition"]
            self.assertEqual(summary["ordinary_rows"],1)
            self.assertEqual(summary["deferred_count"],3)
            self.assertTrue(summary["exact_reconstruction_verified"])
            self.assertTrue(summary["candidate_is_not_complete_runtime_content"])
            self.assertFalse(r["runtime_verified"])
            self.assertEqual((out/"maps/test/regen.txt").read_bytes(),raw)
            self.assertEqual((out/"maps_ordinary_candidate/test/regen.txt").read_bytes(),
                             b"// test\n"+ordinary)
            rows=r["files"][0]["deferred_rows"]
            self.assertEqual([x["line"] for x in rows],[3,4,5])
            self.assertEqual([x["upper_seconds"] for x in rows],[1920,5100,420])
            self.assertEqual([x["schedule_flag"] for x in rows],
                             [None,"high_traffic_hours","delayed_first_spawn"])
            self.assertEqual(bytes.fromhex(rows[2]["original_hex"]),delayed)
            plain=stage([a],root/"plain")
            self.assertNotIn("source_schedule_partition",plain)
            self.assertFalse((root/"plain/maps_ordinary_candidate").exists())
            self.assertEqual((root/"plain/maps/test/regen.txt").read_bytes(),raw)

    def test_source_timer_and_unrecognized_rows(self):
        self.assertEqual(source_seconds(b"1h2m3s"),3723)
        self.assertEqual(source_seconds(b"85mm"),5100)
        for token in (b"garbage",b"m",b"99999999999h"):
            with self.assertRaises(ValueError):
                source_seconds(token)
        with self.assertRaises(ValueError):
            partition_spawn_rows(b"q 1 2 3 4 0 0 1m 100 1 99\n")

    def test_native_single_interval_candidate_is_explicit_and_lossless(self):
        fixed=b"m 1 2 3 4 0 0 2m 100 1 99\r\n"
        eligible=b"m 1 2 3 4 0 0 2m-4m 100 1 99\n"
        other=[b"m 1 2 3 4 0 0 2m-4m 100 2 99\n",
               b"g 1 2 3 4 0 0 2m-4m 100 1 99\n",
               b"mh 1 2 3 4 0 0 2m-4m 100 1 99\n",
               b"m 1 2 3 4 0 0 4m-2m 100 1 99\n",
               b"m 1 2 3 4 0 0 2m-85mm 100 1 99\n"]
        raw=fixed+eligible+b"".join(other)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a=self.make(root/"a.zip",[("map/test/regen.txt",raw)])
            with self.assertRaises(ValueError):
                stage([a],root/"invalid",False,True)
            out=root/"out"
            r=stage([a],out,True,True)
            summary=r["source_schedule_partition"]
            self.assertEqual(summary["ordinary_rows"],1)
            self.assertEqual(summary["single_interval_rows"],1)
            self.assertEqual(summary["deferred_count"],len(other))
            self.assertTrue(summary["requires_native_source_single_intervals"])
            self.assertTrue(summary["exact_reconstruction_verified"])
            self.assertFalse(r["runtime_verified"])
            self.assertEqual((out/"maps/test/regen.txt").read_bytes(),raw)
            self.assertEqual((out/"maps_single_interval_candidate/test/regen.txt").read_bytes(),fixed+eligible)
            self.assertEqual([bytes.fromhex(x["original_hex"]) for x in r["files"][0]["deferred_rows"]],other)

    def test_world_interval_rows_and_special_schedules_stay_separate(self):
        fixed=b"m 1 2 3 4 0 0 2m 100 1 99\n"
        eligible=[b"m 1 2 3 4 0 0 2m-4m 100 2 99\n",
                  b"ga 1 2 3 4 0 0 2m-4m 100 2 7\n",
                  b"r 1 2 3 4 0 0 2m-4m 100 3 9\n"]
        other=[b"mh 1 2 3 4 0 0 2m-4m 100 1 99\n",
               b"gd 1 2 3 4 0 0 2m-4m 100 1 7\n",
               b"g 1 2 0 0 0 0 2m-4m 100 1 7\n"]
        raw=fixed+b"".join(eligible+other)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a=self.make(root/"a.zip",[("map/test/regen.txt",raw)])
            out=root/"out"
            r=stage([a],out,True,False,True)
            summary=r["source_schedule_partition"]
            self.assertEqual(summary["ordinary_rows"],1)
            self.assertEqual(summary["world_interval_rows"],3)
            self.assertEqual(summary["deferred_count"],3)
            self.assertTrue(summary["exact_reconstruction_verified"])
            self.assertTrue(summary["requires_native_source_world_intervals"])
            self.assertEqual((out/"maps/test/regen.txt").read_bytes(),raw)
            self.assertEqual((out/"maps_world_interval_candidate/test/regen.txt").read_bytes(),
                             fixed+b"".join(eligible))
            self.assertEqual([bytes.fromhex(x["original_hex"]) for x in r["files"][0]["deferred_rows"]],other)
            with self.assertRaises(ValueError):
                stage([a],root/"invalid",True,True,True)

    def test_special_schedule_rows_keep_original_source_tokens(self):
        fixed=b"m 1 2 3 4 0 0 2m 100 1 99\n"
        world=b"g 1 2 3 4 0 0 2m-4m 100 1 7\n"
        special=b"mh 1 2 3 4 0 0 2m-4m 100 1 99\r\ngd 1 2 3 4 0 0 55m-85mm 100 1 7\n"
        excluded=b"md 1 2 3 4 0 0 2m-4m 100 1 99\n"
        raw=fixed+world+special+excluded
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a=self.make(root/"a.zip",[("map/test/regen.txt",raw)])
            out=root/"out"
            r=stage([a],out,True,False,True,True)
            summary=r["source_schedule_partition"]
            self.assertEqual(summary["ordinary_rows"],1)
            self.assertEqual(summary["world_interval_rows"],1)
            self.assertEqual(summary["special_schedule_rows"],2)
            self.assertEqual(summary["deferred_count"],1)
            self.assertTrue(summary["exact_reconstruction_verified"])
            self.assertEqual((out/"maps/test/regen.txt").read_bytes(),raw)
            self.assertEqual((out/"maps_special_schedule_candidate/test/regen.txt").read_bytes(),fixed+world+special)
            self.assertEqual(bytes.fromhex(r["files"][0]["deferred_rows"][0]["original_hex"]),excluded)
            with self.assertRaises(ValueError):
                stage([a],root/"invalid",True,False,False,True)
