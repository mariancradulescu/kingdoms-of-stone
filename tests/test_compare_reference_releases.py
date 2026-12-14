from pathlib import Path
import tempfile
import unittest
from tools.assemble_reference_sources import scan
from tools.compare_reference_releases import compare, revision, select

class ReferenceReleaseDeltaTests(unittest.TestCase):
    def manifest(self,root,version,entries,source="base"):
        root.mkdir()
        (root/source/"data").mkdir(parents=True)
        (root/source/"locale.cfg").write_bytes(b"10002 1252 xx")
        for path,data in entries.items():
            dest=root/source/"data"/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
        return scan({"schema":1,"sources":[{
            "id":source,"root":source,"version":version,
            "permission":"authored test fixture","provenance":"local test fixture",
            "mounts":[{"directory":"data","prefix":""}]
        }],"choices":{},"locale":{"source":source,"path":"locale.cfg"}},root)[1]

    def test_actual_assembly_manifest_deltas(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=self.manifest(root/"old","26.2.9",{
                "locale/xx/mob_proto":b"old","map/height.raw":b"same",
                "map/regen.txt":b"missing"})
            new=self.manifest(root/"new","26.2.10",{
                "locale/xx/mob_proto":b"new","map/height.raw":b"same",
                "map/stone.txt":b"new placement"})
            result=compare(old,new,"26.2.9","26.2.10")
            self.assertEqual(result["counts"],{
                "added":1,"absent_in_new_selection":1,"bytes_changed":1,"provenance_changed":1})
            self.assertEqual(result["domains"]["gameplay_tables"],{"bytes_changed":1})
            self.assertEqual(result["domains"]["world_maps"],{"provenance_changed":1})
            self.assertEqual(result["locale"]["state"],"provenance_changed")
            self.assertTrue(result["absence_is_not_confirmed_official_removal"])
            self.assertFalse(result["official_version_verified"])
            self.assertFalse(result["runtime_verified"])
            self.assertFalse(result["reference_fidelity_verified"])
            with self.assertRaises(ValueError): compare(old,new,"26.2.10","26.2.9")

    def test_unchanged_sources_and_distinct_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=self.manifest(root/"old","26.2.9",{"a.dds":b"x"})
            new=self.manifest(root/"new","26.2.9",{"a.dds":b"x"})
            self.assertEqual(compare(old,new,"26.2.9","26.2.10")["counts"],{"unchanged":1})
            new["sources"]["base"]["permission"]="different evidence"
            self.assertEqual(compare(old,new,"26.2.9","26.2.10")["counts"],{"provenance_changed":1})

    def test_reject_invalid_or_ambiguous_manifests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data=self.manifest(root/"old","26.2.9",{"a.dds":b"x"})
            row=data["selected"][0]
            data["selected"].append(row)
            with self.assertRaises(ValueError): select(data)
            data["selected"].pop()
            row["alternatives"]=[]
            with self.assertRaises(ValueError): select(data)
            for version in ("latest","26.2","26.02.9","26.2.9.1",""):
                with self.assertRaises(ValueError): revision(version)
            self.assertGreater(revision("26.2.10"),revision("26.2.9"))

    def test_same_reference_can_refresh_when_new_sources_arrive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=self.manifest(root/"old","26.2.10",{"a.dds":b"x"})
            new=self.manifest(root/"new","26.2.10",{"a.dds":b"y","map/regen.txt":b"z"})
            with self.assertRaises(ValueError): compare(old,new,"26.2.10","26.2.10")
            result=compare(old,new,"26.2.10","26.2.10",True)
            self.assertTrue(result["same_reference_refresh"])
            self.assertEqual(result["counts"],{"added":1,"bytes_changed":1})
            self.assertFalse(result["runtime_verified"])
            with self.assertRaises(ValueError): compare(old,new,"26.2.10","26.2.9",True)
