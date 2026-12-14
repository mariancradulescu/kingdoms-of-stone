import tempfile
import json
import unittest
from pathlib import Path
from tools.qualify_operator_content import operator_file, checked_inventory, separate, copy_verified, reconcile_transitions

class OperatorContentTests(unittest.TestCase):
    def test_operator_namespace(self):
        for name in ("levels.toml","drops.toml","packs.toml","spawns/field_1.toml"):
            self.assertTrue(operator_file(name),name)
        for name in ("content.toml","maps.toml","spawns/imported.toml",
                     "spawns/IMPORTED.toml","spawns/../map.toml","walk/a.png",
                     "spawns/a/b.toml","spawns/.toml","skills.toml"):
            self.assertFalse(operator_file(name),name)

    def test_disjoint_and_case_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with self.assertRaises(ValueError): separate(root,root/"nested")
            separate(root/"a",root/"b")
            (root/"a.toml").write_text("a")
            (root/"A.toml").write_text("b")
            with self.assertRaises(ValueError): checked_inventory(root)

    def test_copy_does_not_overwrite_or_accept_changed_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/"src";dest=root/"dest"
            src.mkdir();dest.mkdir()
            p=src/"levels.toml";p.write_text("format = 1\n")
            rows=checked_inventory(src)
            copy_verified(src,dest,rows)
            self.assertEqual(p.read_bytes(),(dest/p.name).read_bytes())
            with self.assertRaises(FileExistsError): copy_verified(src,dest,rows)
            (dest/p.name).unlink();p.write_text("format = 2\n")
            with self.assertRaises(ValueError): copy_verified(src,dest,rows)

    def test_refinement_reconciliation_exact_and_shared_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"items.toml").write_text("format = 1\n[[item]]\nvnum = 10\nupgrade = 11\nupgrade_set = 2\n[[item]]\nvnum = 11\n")
            (root/"upgrades.toml").write_text("format = 1\n[[set]]\nset = 2\n")
            source = root/"transitions.json"
            source.write_text(json.dumps([{"item":10,"target":11,"set":2}]))
            self.assertTrue(reconcile_transitions(root, source)["matched"])
            source.write_text(json.dumps([{"item":10,"target":11,"set":3}]))
            self.assertFalse(reconcile_transitions(root, source)["matched"])
            source.write_text(json.dumps([{"item":10,"target":11,"set":2}]))
            with (root/"items.toml").open("a") as f:
                f.write("[[item]]\nvnum = 12\nupgrade = 11\nupgrade_set = 2\n")
            report = reconcile_transitions(root, source)
            self.assertFalse(report["matched"])
            self.assertEqual(report["unexpected_shared_set_items"], [12])
            source.write_text(json.dumps([{"item":10,"target":11,"set":2}]*2))
            with self.assertRaises(ValueError):
                reconcile_transitions(root, source)
