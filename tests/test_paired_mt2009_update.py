from pathlib import Path
import tempfile
import unittest

from tools.export_mt2009_update import destination, export
from tools.assemble_reference_sources import game_name


class PairedMT2009Tests(unittest.TestCase):
    def test_existing_mount_conventions(self):
        for name, expected in [
            ('D:\\ymir work\\a.gr2', 'drive_d/ymir work/a.gr2'),
            ('Maps/Test/000000/Height.raw', 'relative/maps/test/000000/height.raw'),
        ]:
            canonical, path = destination(name)
            self.assertEqual(canonical, game_name(name))
            self.assertEqual(path.as_posix(), expected)

    def test_unmapped_path_is_preserved_in_identity(self):
        for name in ('property/rośliny/test.prt','../escape','d:/','x:y/test'):
            canonical, path = destination(name)
            self.assertIsNone(path)
            self.assertEqual(canonical, name.replace('\\','/').lower())

    def test_other_snapshot_not_executed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'a').write_bytes(b'not the client')
            (root/'b').write_bytes(b'not the server')
            with self.assertRaises(ValueError):
                export(root/'a',root/'b',root/'out')
            self.assertFalse((root/'out').exists())
