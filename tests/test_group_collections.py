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
