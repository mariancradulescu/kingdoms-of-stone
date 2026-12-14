import tomllib
import unittest
from tools.convert_source_drops import groups, convert

WORLD = b"""CREATE TABLE \x60item_proto\x60 (
  \x60vnum\x60 int,
  \x60flag\x60 int,
  \x60stack\x60 int
) ENGINE=InnoDB;
INSERT INTO \x60item_proto\x60 VALUES (200,4,200);
CREATE TABLE \x60mob_proto\x60 (
  \x60vnum\x60 int,
  \x60type\x60 int
) ENGINE=InnoDB;
INSERT INTO \x60mob_proto\x60 VALUES (300,0);
"""

class SourceDropTests(unittest.TestCase):
    def test_exact_neutral_and_deferred_rows(self):
        data = b"""Group test
{
Mob 300
Type drop
1 200 2 4
2 200 1 0.0001
3 s200 1 1
}
Group kill
{
Mob 300
Type kill
Kill_drop 10
1 200 1 20 1
}
Group broken
{
Mob 300
Type drop
1 200 1 4
1 200 1 4
}
"""
        text, report = convert(data, WORLD)
        self.assertEqual(tomllib.loads(text)['drop'],
                         [{'monster':300,'item':200,'count':2,'chance':1}])
        self.assertEqual(report['source_rows'],6)
        self.assertEqual(report['candidate_rows'],1)
        self.assertEqual(report['deferred_counts'],
                         {'probability_not_exact_native_ppm':1,
                          'special_group_or_non_numeric_item':1,
                          'non_independent_kill':1,'ambiguous_source_numbering':2})
        self.assertFalse(report['runtime_verified'])

    def test_unknown_syntax_refused(self):
        for data in (b'Group x\n{\n',b'Group x\n{\nBogus 1\n}\n'):
            with self.assertRaises(ValueError):
                groups(data)

    def test_limit_has_distinct_denominator_and_threshold(self):
        data = b"""Group limit
{
Mob 300
Type limit
Level_limit 75
1 200 1 4
2 200 2 100
}
Group duplicate
{
Mob 300
Type limit
Level_limit 85
1 200 1 4
}
"""
        text, report = convert(data, WORLD)
        self.assertEqual(tomllib.loads(text)['drop'], [
            {'monster':300,'item':200,'count':1,'chance':4,'min_killer_level':75},
            {'monster':300,'item':200,'count':2,'chance':100,'min_killer_level':75}])
        self.assertEqual(report['level_limited_candidate_rows'],2)
        self.assertEqual(report['deferred_counts'], {'duplicate_limit_group':1})
