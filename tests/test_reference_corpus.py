import tempfile
from pathlib import Path
import unittest
from tools.prepare_reference_corpus import reconcile,inventory,map_key

class ReferenceCorpusTests(unittest.TestCase):
    def reports(self):
        return (
            {"schema":1,"import_revision":10010,"scope":"all_discovered",
             "player_races":[{"race":0,"imported":True},{"race":8,"imported":False}],
             "npc":{"imported_actor_ids":[1001]},"missing_reference_count":5,"conversion_failure_count":1},
            {"schema":1,"content_import_revision":10002,"converted":{
             "races":[{"race":0,"run_speed":4.5},{"race":8,"run_speed":5.0}],
             "monster_ids":[1001,1002],"item_ids":[2001,2002],"skill_ids":[1],
             "maps":[{"name":"test_map","base":[100,200],"size":[512,256],"walk_mask":True,"water_mask":False}]},
             "conversion_losses":{"clamped":1},"spawn_conversion":{},"operator_only_tables_not_imported":["drops.toml"]}
        )
    def assets(self,root):
        (root/"test_map").mkdir()
        (root/"test_map/map.toml").write_text("format=1\nsize=[2,1]\ncell=2.0\n")
        (root/"items.toml").write_text("format=1\n[[item]]\nvnum=2001\n")
        (root/"skills.toml").write_text("format=1\n[[skill]]\nvnum=1\n")
        (root/"assets.toml").write_text("""format=1
import=10010
items="items.toml"
skills="skills.toml"
[[player]]
race=0
actor="a.actor.toml"
[[monster]]
vnum=1001
actor="m.actor.toml"
[[map]]
map="test_map/map.toml"
at=[100,200]
""")
    def test_exact_alignment_and_missing_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.assets(root)
            a,b=self.reports()
            r=reconcile(root,a,b)
            self.assertEqual(r["maps"][0]["state"],"aligned")
            self.assertEqual(r["item_ids"]["server_only"],[2002])
            self.assertEqual(r["monster_actor_ids"]["server_only"],[1002])
            self.assertEqual(r["races"]["server_only"],[8])
            self.assertEqual(r["classic_races_without_actor"],list(range(1,9)))
            b["converted"]["maps"][0]["size"]=[513,256]
            self.assertEqual(reconcile(root,a,b)["maps"][0]["state"],"ambiguous_or_mismatched")
            b["converted"]["maps"][0]["name"]="elsewhere"
            self.assertEqual(reconcile(root,a,b)["maps"][0]["state"],"missing_client_map")
    def test_refuse_wrong_revision_and_report_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.assets(root);a,b=self.reports()
            a["scope"]="selected"
            with self.assertRaises(ValueError): reconcile(root,a,b)
            a,b=self.reports();a["npc"]["imported_actor_ids"]=[]
            with self.assertRaises(ValueError): reconcile(root,a,b)
    def test_inventory_and_unsafe_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/"data";p.write_bytes(b"abc")
            before=inventory(root);p.write_bytes(b"abd")
            self.assertNotEqual(before,inventory(root))
            (root/"link").symlink_to(p)
            with self.assertRaises(ValueError): inventory(root)
        for name in ("../escape","/absolute"):
            with self.assertRaises(ValueError): map_key(name)
