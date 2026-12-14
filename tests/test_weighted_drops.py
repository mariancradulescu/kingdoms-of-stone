import tomllib
import unittest
from tools.convert_weighted_drops import convert, effective_rarity

WORLD = b'''CREATE TABLE `item_proto` (
  `vnum` int,
  `flag` int,
  `stack` int,
  `type` int,
  `subtype` int
) ENGINE=InnoDB;
INSERT INTO `item_proto` VALUES (200,4,200,0,0),(201,4,200,2,0);
CREATE TABLE `mob_proto` (
  `vnum` int,
  `type` int,
  `rank` int
) ENGINE=InnoDB;
INSERT INTO `mob_proto` VALUES (300,0,0),(301,0,0),(302,0,0),(303,0,0);
'''


def pool(mob, kills, entries):
    return (f'Group x\n{{\nMob {mob}\nType kill\nKill_drop {kills}\n'+entries+'\n}\n').encode()


class WeightedTests(unittest.TestCase):
    def test_exact_gate_weights_and_conservation(self):
        data = (pool(300, 3, '1 200 2 7 0\n2 201 1 11 0')
                + pool(301, 1, '1 200 1 3 0\n2 201 1 2 10')
                + pool(302, 0, '1 200 1 5 0')
                + pool(303, 1, '1 200 1 2147483647 0\n2 201 1 1 0'))
        result, receipt = convert(data, WORLD)
        self.assertEqual(tomllib.loads(result)['drop'], [
            {'monster':300, 'item':200, 'count':2, 'chance':0, 'kill_per_drop':3, 'kill_weight':7},
            {'monster':300, 'item':201, 'count':1, 'chance':0, 'kill_per_drop':3, 'kill_weight':11}])
        self.assertEqual(receipt['source_rows'], 7)
        self.assertEqual(receipt['candidate_rows'], 2)
        self.assertEqual(receipt['disabled_rows'], 1)
        self.assertEqual(receipt['deferred_rows'], 4)
        self.assertEqual(receipt['deferred_reasons'], {'effective_rarity_requires_native_support':1, 'weight_sum_overflow':1})

    def test_no_partial_pool_on_bad_item_or_duplicate(self):
        data = (pool(300, 1, '1 200 1 7 0\n2 999 1 11 0')
                + pool(301, 1, '1 200 1 1 0')
                + pool(301, 2, '1 201 1 2 0'))
        result, receipt = convert(data, WORLD)
        self.assertEqual(tomllib.loads(result).get('drop', []), [])
        self.assertEqual(receipt['deferred_rows'], 4)
        self.assertEqual(receipt['deferred_reasons'], {'missing_or_invalid_item':1, 'duplicate_mob_pool':2})

    def test_source_rarity_context_not_raw_field(self):
        monster = {'type': b'0', 'rank': b'0'}
        weapon = {'type': b'1', 'subtype': b'0'}
        armor = {'type': b'2', 'subtype': b'0'}
        self.assertEqual(effective_rarity(300, monster, weapon, 10), 0)
        self.assertEqual(effective_rarity(300, monster, armor, 10), 10)
        self.assertEqual(effective_rarity(300, {'type':b'2','rank':b'0'}, armor, 0), 24)
        self.assertEqual(effective_rarity(300, {'type':b'0','rank':b'4'}, weapon, 0), 100)
        self.assertEqual(effective_rarity(191, monster, weapon, 0), 25)
        self.assertEqual(effective_rarity(491, monster, armor, 0), 80)
