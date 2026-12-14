from pathlib import Path
import tempfile
import tomllib
import unittest
import zipfile

from tools.convert_source_refinement import run
from tools.convert_source_shops import rows, indexed
from tools.refine_overlay import apply_overlay, RECIPE_COLS
from tests.test_source_refinement import source


def overlay():
    return (("INSERT INTO world.refine_proto ("+",".join(RECIPE_COLS)+") VALUES\n"
        "(40000,100,2,0,0,0,0,0,0,0,0,1200,0,0,75)\n"
        "ON DUPLICATE KEY UPDATE cost=VALUES(cost);\n"
        "INSERT INTO tmp_refine_global (src,res,rid,tr) VALUES\n"
        "(200,201,40000,0),(203,200,40000,1),(204,202,40000,0),(999,201,40000,0);\n"
        "INSERT IGNORE INTO tmp_refine_global_mat (rid,vnum) VALUES\n(40000,100);\n").encode())


class RefinementOverlayTests(unittest.TestCase):
    def test_explicit_overlay_guards_and_baseline_conservation(self):
        raw=source()
        recipes=indexed(rows(raw,'refine_proto'),'id')
        items=indexed(rows(raw,'item_proto'),'vnum')
        rr,ii,r=apply_overlay(overlay(),recipes,items)
        self.assertEqual(len(rr),3)
        self.assertEqual(items[200]['refine_set'],b'1')
        self.assertEqual(ii[200]['refine_set'],b'40000')
        self.assertEqual(ii[203]['refined_vnum'],b'200')
        self.assertEqual(ii[204],items[204])
        self.assertEqual(r['selected_steps'],2)
        self.assertEqual(r['deferred_reason_counts'],{'target_guard':1,'missing_source':1})
        self.assertNotIn(40000,recipes)
        with self.assertRaises(ValueError):
            apply_overlay(overlay().replace(b'(40000,100);',b'(40000,101);'),recipes,items)
        with self.assertRaises(ValueError):
            apply_overlay(overlay().replace(b'(999,201,40000,0)',b'(200,201,40000,0)'),recipes,items)
        with self.assertRaises(ValueError):
            apply_overlay(overlay().replace(b'(200,201,40000,0)',b'(200,201,40000,NOW())'),recipes,items)

    def test_opt_in_native_candidate_and_no_base_replacement(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            archive=root/'base.zip'; update=root/'update.zip'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('source/dumps/world.sql',source())
            with zipfile.ZipFile(update,'w') as z:
                z.writestr('update/refine_global_2x.sql',overlay())
            baseline=run(archive,root/'baseline')
            result=run(archive,root/'global',update)
            self.assertTrue(baseline['base_recipes_only'])
            self.assertFalse(result['base_recipes_only'])
            self.assertEqual(result['global_overlay']['native_candidate_steps'],2)
            self.assertEqual(result['candidate_recipes'],2)
            self.assertEqual(baseline['candidate_recipes'],1)
            self.assertFalse(result['native_runtime_verified'])
            out=tomllib.loads((root/'global/operator/upgrades.toml').read_text())
            self.assertEqual(out['set'][-1],{'set':40000,'chance':75,'gold':1200,'items':[{'item':100,'count':2}]})
