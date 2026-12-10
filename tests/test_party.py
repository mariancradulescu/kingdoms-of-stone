import itertools
import unittest
from kos_model.party import Member, allocate, MAX_XP


class PartyTests(unittest.TestCase):
    def test_equal_remainder_and_order_independence(self):
        members=[Member("c",9),Member("a",1),Member("b",5)]
        for order in itertools.permutations(members):
            self.assertEqual(allocate(10,order),{"a":(4,0),"b":(3,0),"c":(3,0)})

    def test_level_weighted(self):
        self.assertEqual(allocate(101,[Member("a",2),Member("b",3)],"level"),{"a":(40,0),"b":(61,0)})

    def test_ineligible_and_personal_bonus(self):
        m=[Member("a",1,True,5000),Member("b",1,True,0),Member("c",100,False,10000)]
        self.assertEqual(allocate(20,m,"level"),{"a":(10,5),"b":(10,0)})

    def test_conservation_over_many_cases(self):
        for pool in list(range(101))+[MAX_XP]:
            for mode in ("equal","level"):
                result=allocate(pool,[Member("a",1),Member("b",7),Member("c",13)],mode)
                self.assertEqual(sum(v[0] for v in result.values()),pool)
                self.assertTrue(all(v[0]>=0 for v in result.values()))

    def test_empty_and_invalid_input(self):
        self.assertEqual(allocate(0,[]),{})
        for pool,members,mode in [(1,[],"equal"),(-1,[],"equal"),(True,[],"equal"),(1,[Member("a",0)],"level"),(1,[Member("a",1),Member("a",2)],"equal"),(1,[Member("a",1)],"fake")]:
            with self.assertRaises(ValueError):
                allocate(pool,members,mode)
