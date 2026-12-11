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
            {"schema":1,"content_import_revision":10003,"converted":{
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
        for name in ("../escape","/absolute",r"\absolute",r"C:\absolute","bad\x00name"):
            with self.assertRaises(ValueError): map_key(name)

    def test_duplicates_and_invalid_report_ids_are_not_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.assets(root)
            for field in ("monster_ids","item_ids","skill_ids"):
                for bad in (True,-1,"1",None):
                    a,b=self.reports();b["converted"][field].append(bad)
                    with self.subTest(field=field,bad=bad), self.assertRaises(ValueError):
                        reconcile(root,a,b)
                a,b=self.reports()
                b["converted"][field].append(b["converted"][field][0])
                with self.subTest(field=field), self.assertRaises(ValueError): reconcile(root,a,b)
            a,b=self.reports();b["converted"]["races"].append({"race":8,"run_speed":None})
            with self.assertRaises(ValueError): reconcile(root,a,b)
            a,b=self.reports();a["player_races"].append(a["player_races"][0])
            with self.assertRaises(ValueError): reconcile(root,a,b)
            a,b=self.reports();a["npc"]["imported_actor_ids"].append(1001)
            with self.assertRaises(ValueError): reconcile(root,a,b)

    def test_unplaced_maps_and_missing_motion_remain_distinct(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.assets(root)
            p=root/"assets.toml";p.write_text(p.read_text().replace("at=[100,200]",""))
            a,b=self.reports();b["converted"]["races"][1]["run_speed"]=None
            r=reconcile(root,a,b)
            self.assertEqual(r["maps"][0]["state"],"unplaced_client_map")
            self.assertEqual(r["server_races_without_run_speed"],[8])

    def test_invalid_geometry_and_motion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.assets(root)
            for key,values in (("base",[True,200]),("base",[float("nan"),200]),
                               ("size",[0,256]),("size",[512,float("inf")])):
                a,b=self.reports();b["converted"]["maps"][0][key]=values
                with self.subTest(key=key,values=values),self.assertRaises(ValueError): reconcile(root,a,b)
            a,b=self.reports();b["converted"]["races"][1]["run_speed"]=float("nan")
            with self.assertRaises(ValueError): reconcile(root,a,b)


class ServerGroupTests(unittest.TestCase):
    def test_exact_order_and_duplicate_members(self):
        from tools.prepare_reference_corpus import group_packs
        source = b'# comment\r\nGroup "test group" {\r\nLeader head 1001\r\nVnum 7\r\n1 a 1004\r\n2 b 1001\r\n3 c 1004\r\n}\r\nGroup other\n{\nVnum 8\nLeader x 1004\n}\n'
        text, groups = group_packs(source)
        self.assertEqual(groups, [{"number":7,"leader":1001,"members":[1004,1001,1004]},
                                  {"number":8,"leader":1004,"members":[]}])
        import tomllib
        self.assertEqual([x["monster"] for x in tomllib.loads(text)["pack"][0]["members"]],
                         [1004,1001,1004])

    def test_strict_source_encoding(self):
        from tools.prepare_reference_corpus import group_packs
        raw = "Group \uac00\n{\nVnum 7\nLeader \uac00 1001\n}\n".encode("cp949")
        self.assertEqual(group_packs(raw,"cp949")[1][0]["leader"],1001)
        with self.assertRaises(UnicodeError): group_packs(raw)

    def test_reject_ambiguous_or_unrepresentable_rows(self):
        from tools.prepare_reference_corpus import group_packs
        valid = b"Group a\n{\nVnum 7\nLeader a 1001\n1 a 1004\n}\n"
        for bad in (b"", valid[:-2], valid+valid,
                    valid.replace(b"Vnum 7",b"Vnum 0"),
                    valid.replace(b"Vnum 7",b"Vnum 4294967296"),
                    valid.replace(b"Leader a 1001",b"Leader a 65536"),
                    valid.replace(b"Leader a 1001",b"Leader a 0"),
                    valid.replace(b"Leader a 1001",b""),
                    valid.replace(b"Vnum 7",b"Vnum 7\nVnum 8"),
                    valid.replace(b"1 a 1004",b"2 a 1004"),
                    valid.replace(b"1 a 1004",b"1 a 1004 50"),
                    b"Group Weighted\n{\nVnum 7\n1 8 50\n}\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                group_packs(bad)


class ServerMapSourceTests(unittest.TestCase):
    def test_select_known_files_without_touching_other_data(self):
        from tools.prepare_reference_corpus import server_spawn_inputs
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            mapdir=root/"map_a"
            mapdir.mkdir()
            (mapdir/"regen.txt").write_bytes(b"")
            (mapdir/"stone.txt").write_bytes(b"m 1 2 0 0 0 1 60s 100 1 1\n")
            (mapdir/"server_attr").write_bytes(b"unrelated")
            manifest,rows,missing=server_spawn_inputs(root)
            self.assertEqual(manifest,[{"map":"map_a","files":[str(mapdir/"regen.txt"),str(mapdir/"stone.txt")]}])
            self.assertEqual([r["file"] for r in rows],["regen.txt","stone.txt"])
            self.assertEqual(missing,[{"map":"map_a","missing_files":["npc.txt","boss.txt"]}])
            before=rows
            (mapdir/"stone.txt").write_bytes(b"changed")
            self.assertNotEqual(server_spawn_inputs(root)[1],before)

    def test_reject_unsafe_and_conflicting_sources(self):
        from tools.prepare_reference_corpus import server_spawn_inputs
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with self.assertRaises(ValueError): server_spawn_inputs(root)
            (root/"regen.txt").write_bytes(b"")
            with self.assertRaises(ValueError): server_spawn_inputs(root)
            (root/"regen.txt").unlink()
            for name in ("Map","map"):
                p=root/name;p.mkdir();(p/"regen.txt").write_bytes(b"")
            with self.assertRaises(ValueError): server_spawn_inputs(root)
            (root/"Map/regen.txt").unlink();(root/"Map").rmdir()
            (root/"map/npc.txt").symlink_to(root/"map/regen.txt")
            with self.assertRaises(ValueError): server_spawn_inputs(root)
