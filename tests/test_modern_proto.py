from pathlib import Path
import tempfile
import unittest
import json
import hashlib
from tools.prepare_modern_proto import (
    SCHEMA,STRIDES,layout,split_record,join_record,typed,prepare,verify_compiled_layout
)

def record(table,vnum):
    raw=bytearray(STRIDES[table])
    raw[:4]=vnum.to_bytes(4,"little")
    return raw

class ModernProtoTests(unittest.TestCase):
    def test_roundtrip_all_bytes_and_modern_fields(self):
        for table in STRIDES:
            data=bytes(i%256 for i in range(STRIDES[table]))
            self.assertEqual(join_record(table,split_record(table,data)),data)
            self.assertEqual(sum(w for _,_,w in layout(table)),STRIDES[table])
            with self.assertRaises(ValueError): split_record(table,data[:-1])
            fields=split_record(table,data)
            fields.pop("vnum")
            with self.assertRaises(ValueError): join_record(table,fields)

    def test_local_stream_readback_and_range_accounting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            item,mob=root/"item.clear",root/"mob.clear"
            a=record("ItemTable",70001)
            a[4:8]=(4).to_bytes(4,"little")
            item.write_bytes(a+record("ItemTable",70003))
            mob.write_bytes(record("MobTable",80001))
            out=root/"out"
            report=prepare(item,mob,out,SCHEMA)
            self.assertTrue(report["complete"])
            self.assertEqual(report["tables"]["ItemTable"]["range_overlaps"],[70003])
            self.assertEqual(report["tables"]["ItemTable"]["ids_above_legacy_u16"],2)
            self.assertEqual(report["tables"]["MobTable"]["source_sha256"],hashlib.sha256(mob.read_bytes()).hexdigest())
            self.assertFalse(report["reference_version_verified"])
            self.assertFalse(report["runtime_verified"])
            with self.assertRaises(FileExistsError): prepare(item,mob,out,SCHEMA)
            with self.assertRaises(ValueError): prepare(item,mob,root/"wrong","26.2.10")

    def test_reject_duplicate_and_unaligned_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);item,mob=root/"item",root/"mob"
            mob.write_bytes(record("MobTable",1))
            item.write_bytes(record("ItemTable",2)*2)
            out=root/"duplicate"
            with self.assertRaises(ValueError): prepare(item,mob,out,SCHEMA)
            self.assertFalse(json.loads((out/"result.json").read_text())["complete"])
            item.write_bytes(b"incorrect")
            with self.assertRaises(ValueError): prepare(item,mob,root/"bad",SCHEMA)
            self.assertFalse((root/"bad").exists())

    def test_compiler_layout_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"layout.tsv"
            p.write_text("schema\t26.2.9\t1.4.6\n")
            with self.assertRaises(ValueError): verify_compiled_layout(p)
