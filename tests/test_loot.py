import concurrent.futures
import sqlite3
import tempfile
import unittest
from pathlib import Path
from kos_model.encounter import connect
from kos_model.characters import initialize_characters,create_character
from kos_model.combat import attack
from kos_model.loot import claim,inventory,CAPACITY
from kos_model.loadouts import equip
from kos_model.market import buy


class LootTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"loot.db"
        self.db=connect(self.path)
        self.addCleanup(self.db.close)
        initialize_characters(self.db)
        self.db.executemany("INSERT INTO accounts VALUES (?)",[("a",),("b",)])
        self.a=create_character(self.db,"a","one","Alden","k1","warrior")["id"]
        self.b=create_character(self.db,"b","one","Beren","k1","warrior")["id"]
        self.db.executemany("INSERT INTO stones VALUES (?,?,?)",[("s",25,100),("s2",100,100)])
        self.db.executemany("INSERT INTO combat_targets VALUES (?,-6000,0)",[("s",),("s2",)])
        self.db.execute("INSERT INTO loot_targets VALUES ('s','iron_blade')")
        self.db.execute("INSERT INTO xp_targets VALUES ('s',100,'equal')")

    def kill(self):
        attack(self.db,self.a,"hit","s","strike",0)
        return self.db.execute("SELECT id FROM loot_drops").fetchone()[0]

    def fill(self,actor):
        self.db.executemany("INSERT INTO items VALUES (?,?)",[(f"fill{i}",actor) for i in range(CAPACITY)])

    def test_kill_claim_equip_and_attack(self):
        drop=self.kill()
        self.assertEqual(inventory(self.db,self.a),[])
        item=claim(self.db,self.a,"claim",drop)
        self.assertEqual(inventory(self.db,self.a),[(item,"iron_blade")])
        equip(self.db,self.a,"equip",item)
        self.assertEqual(attack(self.db,self.a,"next","s2","cleave",5),(57,0))

    def test_replay_and_ownership(self):
        drop=self.kill()
        with self.assertRaises(ValueError):
            claim(self.db,self.b,"claim",drop)
        item=claim(self.db,self.a,"claim",drop)
        self.assertEqual(claim(self.db,self.a,"claim",drop),item)
        with self.assertRaises(ValueError):
            claim(self.db,self.a,"new",drop)
        with self.assertRaises(ValueError):
            claim(self.db,self.a,"claim","other")
        attack(self.db,self.a,"hit","s","strike",10)
        self.assertEqual(self.db.execute("SELECT count(*) FROM loot_drops").fetchone(),(1,))

    def test_full_inventory_retains_drop_and_market_rejects(self):
        self.fill(self.a)
        drop=self.kill()
        with self.assertRaises(ValueError):
            claim(self.db,self.a,"claim",drop)
        self.assertEqual(self.db.execute("SELECT claimed_item FROM loot_drops").fetchone(),(None,))
        self.db.execute("INSERT INTO items VALUES ('offeritem',?)",(self.b,))
        self.db.execute("INSERT INTO listings VALUES ('offer','offeritem',?,1,100,'open')",(self.b,))
        with self.assertRaises(ValueError):
            buy(self.db,self.a,"buy","offer",1,1)
        self.assertEqual(self.db.execute("SELECT owner FROM items WHERE id='offeritem'").fetchone(),(self.b,))

    def test_drop_failure_rolls_back_kill_and_xp(self):
        self.db.execute("CREATE TRIGGER reject_drop BEFORE INSERT ON loot_drops BEGIN SELECT RAISE(ABORT,'failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.kill()
        self.assertEqual(self.db.execute("SELECT hp FROM stones WHERE id='s'").fetchone(),(25,))
        self.assertEqual(self.db.execute("SELECT sum(xp) FROM progression").fetchone(),(0,))
        self.assertEqual(self.db.execute("SELECT sum(balance) FROM wallets").fetchone(),(0,))

    def test_concurrent_claim_single_item(self):
        drop=self.kill()
        def attempt(command):
            db=connect(self.path)
            try:
                return claim(db,self.a,command,drop)
            except ValueError:
                return None
            finally:
                db.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(attempt,["one","two"]))
        self.assertEqual(sum(v is not None for v in outcomes),1)
        self.assertEqual(len(inventory(self.db,self.a)),1)

    def test_claim_failure_rolls_back_item(self):
        drop=self.kill()
        self.db.execute("CREATE TRIGGER reject_claim BEFORE INSERT ON loot_claims BEGIN SELECT RAISE(ABORT,'failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            claim(self.db,self.a,"claim",drop)
        self.assertEqual(inventory(self.db,self.a),[])
        self.assertEqual(self.db.execute("SELECT claimed_item FROM loot_drops").fetchone(),(None,))
