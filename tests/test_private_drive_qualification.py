import io
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from tools.qualify_private_drive_archive import qualify, index_header

class QualificationTests(unittest.TestCase):
    def archive(self, root, entries):
        path = Path(root) / "fixture.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for name, body in entries:
                z.writestr(name, body)
        return path

    def test_complete_clear_and_protected_indexes(self):
        clear = b"EPKD" + struct.pack("<II", 2, 1) + bytes(192)
        protected = b"MCOZ" + struct.pack("<III", 8, 8, 12) + bytes(8)
        with tempfile.TemporaryDirectory() as d:
            p = self.archive(d, [("pack/root.eix",clear),("pack/root.epk",b"fixture"),
                ("pack/pc.eix",protected),("pack/pc.epk",b"not decoded"),
                ("models/lycan.gr2",b"fixture"),("bin/unknown.exe",b"not executed")])
            r = qualify(p)
            self.assertEqual(r["complete_pack_pairs"],2)
            self.assertEqual(r["outer_index_members_verified"],2)
            self.assertEqual(r["index_header_classes"],{"plain_candidate":1,"protected":1})
            self.assertEqual(r["loose_gr2_candidates"],1)
            self.assertEqual(r["loose_lycan_named_candidates"],1)
            self.assertFalse(r["candidate_for_existing_clear_pack_stager"])
            self.assertFalse(r["inner_content_decoded"])
            self.assertFalse(r["scene_imported"])
            self.assertEqual(set(Path(d).iterdir()),{p})

    def test_clear_candidate_and_incomplete_layout(self):
        clear=b"EPKD"+struct.pack("<II",2,0)
        with tempfile.TemporaryDirectory() as d:
            p=self.archive(d,[("pack/root.eix",clear),("pack/root.epk",b"")])
            self.assertTrue(qualify(p)["candidate_for_existing_clear_pack_stager"])
            p.unlink()
            p=self.archive(d,[("pack/root.eix",clear),("pack/root.epk",b""),("pack/pc.epk",b"")])
            self.assertFalse(qualify(p)["candidate_for_existing_clear_pack_stager"])
            self.assertEqual(qualify(p)["unpaired_pack_stems"],1)

    def test_header_bounds_and_unsafe_names(self):
        self.assertEqual(index_header(b"MCOZ",4),"truncated")
        self.assertEqual(index_header(b"EPKD"+struct.pack("<II",2,4),12),"invalid_plain")
        self.assertEqual(index_header(b"MCSP"+struct.pack("<III",0,4,12),24),"clear_container_candidate")
        self.assertEqual(index_header(b"MCOZ"+struct.pack("<III",0,4,2**31),24),"invalid_container")
        self.assertEqual(index_header(b"xxxx"+bytes(12),16),"unknown")
        with tempfile.TemporaryDirectory() as d:
            p=self.archive(d,[("../unsafe.gr2",b"fixture"),("pack/root.eix",b"EPKD"+struct.pack("<II",2,0)),
                ("pack/root.epk",b"")])
            r=qualify(p)
            self.assertEqual(r["unqualified_members"],1)
            self.assertFalse(r["candidate_for_existing_clear_pack_stager"])
        print("KOS_PRIVATE_ARCHIVE_QUALIFICATION_FIXTURE_PASS",flush=True)

    def test_duplicate_and_budget(self):
        with tempfile.TemporaryDirectory() as d:
            p=self.archive(d,[("pack/root.eix",b"EPKD"+struct.pack("<II",2,0)),("pack/root.epk",b""),
                ("pack/ROOT.EIX",b"EPKD"+struct.pack("<II",2,0))])
            with self.assertRaises(ValueError): qualify(p)
            p.unlink()
            p=self.archive(d,[("pack/root.eix",b"EPKD"+struct.pack("<II",2,0)),("pack/root.epk",b"")])
            with patch("tools.qualify_private_drive_archive.MAX_INDEX_TOTAL",8):
                r=qualify(p)
                self.assertEqual(r["index_header_classes"],{"unqualified_size":1})
                self.assertEqual(r["outer_index_members_verified"],0)

    def test_alternate_pack_layout_and_no_cross_family_pairing(self):
        clear=b"EPKD"+struct.pack("<II",2,0)
        protected=b"MCOZ"+struct.pack("<III",8,8,12)+bytes(8)
        with tempfile.TemporaryDirectory() as d:
            p=self.archive(d,[("pack/root.index",protected),("pack/root.data",b"fixture"),
                              ("pack/base.eix",clear),("pack/base.epk",b""),
                              ("pack/mixed.index",clear),("pack/mixed.epk",b"")])
            r=qualify(p)
            self.assertEqual(r["complete_pack_pairs"],2)
            self.assertEqual(r["unpaired_pack_stems"],2)
            self.assertEqual(r["outer_index_members_verified"],2)
            self.assertEqual(r["pack_layouts"]["index_data"],
                             {"complete":1,"unpaired":1,"index_header_classes":{"protected":1}})
            self.assertFalse(r["candidate_for_existing_clear_pack_stager"])
            self.assertFalse(r["inner_content_decoded"])
            p.unlink()
            p=self.archive(d,[("pack/root.index",clear),("pack/root.data",b"")])
            r=qualify(p)
            self.assertEqual(r["index_header_classes"],{"plain_candidate":1})
            self.assertFalse(r["candidate_for_existing_clear_pack_stager"])

if __name__=="__main__":
    unittest.main()
