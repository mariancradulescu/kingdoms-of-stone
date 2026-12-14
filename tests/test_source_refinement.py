import tempfile
from pathlib import Path
import tomllib
import unittest
import zipfile

from tools.convert_source_refinement import convert, run
from tests.test_source_shops import table


def source():
    return b"".join([
        table("refine_proto",["id","cost","prob","src_vnum","result_vnum"]+
              [v for i in range(5) for v in (f"vnum{i}",f"count{i}")],
              [(1,600,90,0,0,100,2,0,0,0,0,0,0,0,0),
               (2,1000,30,0,0,0,0,100,1,0,0,0,0,0,0)]),
        table("item_proto",["vnum","flag","stack","refined_vnum","refine_set"],
              [(100,4,200,0,0),(200,0,1,201,1),(201,0,1,202,99),
               (202,0,1,203,2),(203,0,1,0,0),(204,0,1,203,0)]),
    ])


class SourceRefinementTests(unittest.TestCase):
    def test_exact_cost_probability_materials_and_missing_set(self):
        recipes,transitions,r=convert(source())
        self.assertEqual(recipes,[{"set":1,"chance":90,"gold":600,"items":[{"item":100,"count":2}]}])
        self.assertEqual(transitions,[{"item":200,"target":201,"set":1}])
        self.assertEqual(r["deferred_recipes"],[{"set":2,"reasons":["material_after_terminator"]}])
        self.assertEqual(r["transition_reason_counts"],{"missing_set":1,"deferred_set":1,"no_set":1})
        self.assertFalse(r["native_runtime_verified"])

    def test_native_candidate_namespace(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            archive=root/"source.zip"
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr("source/dumps/world.sql",source())
            before=archive.read_bytes()
            r=run(archive,root/"out")
            self.assertEqual(archive.read_bytes(),before)
            content=tomllib.loads((root/"out/operator/upgrades.toml").read_text())
            self.assertEqual(content["format"],1)
            self.assertEqual(content["set"][0]["chance"],90)
            self.assertEqual(content["set"][0]["items"],[{"item":100,"count":2}])
            self.assertEqual(sorted(p.name for p in (root/"out/operator").iterdir()),["upgrades.toml"])
            self.assertEqual(r["candidate_recipes"],1)
            with self.assertRaises(FileExistsError):
                run(archive,root/"out")
