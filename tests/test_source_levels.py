import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path

from tools.convert_source_levels import convert, run


def sql(rows):
    return (b'CREATE TABLE \x60exp_table\x60 (\n'
            b'  \x60level\x60 int unsigned NOT NULL,\n'
            b'  \x60exp\x60 int unsigned NOT NULL\n'
            b') ENGINE=InnoDB;\nINSERT INTO \x60exp_table\x60 VALUES\n' +
            b','.join(f'({a},{b})'.encode() for a,b in rows) + b';\n')


class SourceLevelsTests(unittest.TestCase):
    def test_exact_cap_and_unsigned_values(self):
        text, report, values = convert(sql([(1,23),(2,3000000001),(3,7)]),
                                       [b'MAX_LEVEL: 3\n', b'MAX_LEVEL: 3\n'])
        self.assertEqual(tomllib.loads(text)['level'],
                         [{'level':1,'experience':23},{'level':2,'experience':3000000001}])
        self.assertEqual(values[3], 7)
        self.assertEqual(report['deferred_at_or_above_cap'], [3])
        self.assertEqual(report['candidate_above_signed_32bit'], 1)

    def test_missing_duplicate_conflict_invalid(self):
        for rows, configs in [
            ([(1,100)], [b'MAX_LEVEL: 3']),
            ([(1,100),(1,100)], [b'MAX_LEVEL: 2']),
            ([(1,0)], [b'MAX_LEVEL: 2']),
            ([(1,4294967296)], [b'MAX_LEVEL: 2']),
            ([(1,100),(2,200)], [b'MAX_LEVEL: 2',b'MAX_LEVEL: 3']),
            ([(1,100)], [b'NO_CAP: 2']),
        ]:
            with self.subTest(rows=rows,configs=configs), self.assertRaises(ValueError):
                convert(sql(rows), configs)

    def test_archive_roundtrip_and_panel_disagreement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root/'fixture.zip'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('x/dumps/common.sql',sql([(1,17),(2,31),(3,47)]))
                z.writestr('x/src/serverfiles/chs/ch01/CONFIG','MAX_LEVEL: 3\n')
                z.writestr('x/static/exp_levels.json','[0,17,99,47]')
            report = run(archive,root/'out')
            self.assertEqual(report['panel_differing_rows'],1)
            self.assertEqual(report['candidate_levels'],2)
            self.assertFalse(report['runtime_verified'])
            self.assertEqual(tomllib.loads((root/'out/operator/levels.toml').read_text())['level'][1]['experience'],31)
