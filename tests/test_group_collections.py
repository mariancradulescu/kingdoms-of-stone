from pathlib import Path
import tempfile
import unittest

from tools.convert_group_collections import parse_collections, convert, POLICY

class GroupCollectionTests(unittest.TestCase):
    def test_exact_weight_order_and_separate_namespaces(self):
        raw = b"Group a\n{\nVnum 7\n1 7 3\n2 8 2\n3 7 1\n}\n"
        self.assertEqual(parse_collections(raw,{7,8},POLICY),[
            {"number":7,"policy":POLICY,"choices":[{"pack":7,"weight":3},
            {"pack":8,"weight":2},{"pack":7,"weight":1}]}])

    def test_ambiguous_and_invalid_inputs_fail_closed(self):
        raw = b"Group a\n{\nVnum 7\n1 7 3\n2 8 2\n}\n"
        for bad in (b"",raw[:-2],raw+raw,
                    raw.replace(b"1 7 3",b"1 7"),
                    raw.replace(b"1 7 3",b"1 9 3"),
                    raw.replace(b"1 7 3",b"1 7 0"),
                    raw.replace(b"1 7 3",b"1 7 4294967295"),
                    raw.replace(b"2 8 2",b"3 8 2"),
                    raw.replace(b"Vnum 7",b"Vnum 0"),
                    raw.replace(b"Vnum 7",b"Vnum 7\nVnum 8")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_collections(bad,{7,8},POLICY)
        with self.assertRaises(ValueError): parse_collections(raw,{7,8},"unknown")

    def test_files_are_local_and_digest_conserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            groups=root/"group.txt"
            raw=root/"group_group.txt"
            groups.write_bytes(b"Group a\n{\nVnum 7\nLeader a 1001\n}\n")
            raw.write_bytes(b"Group a\n{\nVnum 7\n1 7 1\n}\n")
            original=(groups.read_bytes(),raw.read_bytes())
            out=root/"out"
            convert(groups,raw,out,POLICY,"utf-8-sig")
            self.assertEqual((groups.read_bytes(),raw.read_bytes()),original)
            import json,hashlib
            report=json.loads((out/"result.json").read_text())
            self.assertEqual(report["group_group_txt_sha256"],hashlib.sha256(original[1]).hexdigest())
            self.assertTrue(report["raw_weights_preserved"])
            self.assertFalse(report["official_fidelity_verified"])
            self.assertFalse(report["runtime_verified"])
            with self.assertRaises(FileExistsError): convert(groups,raw,out,POLICY,"utf-8-sig")


    def test_mt2009_loader_profile_keeps_first_and_uses_effective_uniform_weights(self):
        from tools.prepare_reference_corpus import group_packs, MT2009_GROUP_PROFILE
        profile = MT2009_GROUP_PROFILE
        raw = (b"Group a\n{\nVnum 7\nLeader a 1001\n}\n"
               b"Group b\n{\nVnum 7\nLeader b 1002\n}\n"
               b"Group c\n{\nVnum 8\nLeader c 1003\n}\n")
        with self.assertRaises(ValueError):
            group_packs(raw)
        audit = {}
        _, packs = group_packs(raw, source_profile=profile, audit=audit)
        self.assertEqual([x["leader"] for x in packs], [1001,1003])
        self.assertEqual(audit["shadowed_groups"][0]["leader"],1002)
        collections = (b"Group a\n{\nVnum 7\n1 7 6\n2 8 4\n}\n"
                       b"Group b\n{\nVnum 7\n1 8 2\n}\n")
        with self.assertRaises(ValueError):
            parse_collections(collections,{7,8},POLICY)
        audit = {}
        groups = parse_collections(collections,{7,8},POLICY,source_profile=profile,audit=audit)
        self.assertEqual(groups,[{"number":7,"policy":POLICY,
                                  "choices":[{"pack":7,"weight":1},{"pack":8,"weight":1}]}])
        self.assertEqual(audit["shadowed_collection_ids"],[7])
        self.assertEqual(audit["raw_collections"][0]["choices"][0]["weight"],6)
        self.assertEqual(audit["raw_collections"][1]["choices"][0]["weight"],2)
        with tempfile.TemporaryDirectory() as tmp:
            import json,tomllib
            root=Path(tmp)
            (root/"group.txt").write_bytes(raw)
            (root/"group_group.txt").write_bytes(collections)
            convert(root/"group.txt",root/"group_group.txt",root/"out",POLICY,"latin1",profile)
            self.assertEqual(len(tomllib.loads((root/"out/packs.toml").read_text())["pack"]),2)
            result=json.loads((root/"out/result.json").read_text())
            self.assertEqual(result["source_profile"],profile)
            self.assertFalse(result["effective_weights_equal_raw"])
            self.assertTrue(result["raw_weights_preserved"])
