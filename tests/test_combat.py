import concurrent.futures
import sqlite3
import tempfile
import unittest
from pathlib import Path
from kos_model.encounter import connect
from kos_model.combat import initialize_combat, attack, MAX_BALANCE


class CombatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "combat.db"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        initialize_combat(self.db)
        self.db.executemany("INSERT INTO wallets VALUES (?,?)", [("a",0),("b",0)])
        self.db.executemany("INSERT INTO combat_actors(id,x,z) VALUES (?,?,?)",
                            [("a",0,0),("b",0,0)])
        self.db.execute("INSERT INTO stones VALUES ('s',50,100)")
        self.db.execute("INSERT INTO combat_targets VALUES ('s',3000,0)")

    def snapshot(self):
        return tuple(self.db.execute(sql).fetchall() for sql in [
            "SELECT * FROM stones ORDER BY id",
            "SELECT * FROM wallets ORDER BY id",
            "SELECT * FROM combat_actors ORDER BY id",
            "SELECT * FROM combat_receipts ORDER BY actor,command"])

    def test_range_boundary_and_cooldown(self):
        self.assertEqual(attack(self.db,"a","1","s","strike",0),(25,0))
        before = self.snapshot()
        with self.assertRaises(ValueError):
            attack(self.db,"a","2","s","strike",4)
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(attack(self.db,"a","2","s","strike",5),(0,100))
        self.assertEqual(self.db.execute("SELECT balance FROM wallets WHERE id='a'").fetchone(),(100,))

    def test_distance_and_skill(self):
        self.db.execute("UPDATE combat_targets SET z=1")
        before = self.snapshot()
        for skill in ["strike","fake"]:
            with self.assertRaises(ValueError):
                attack(self.db,"a","1","s",skill,0)
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(attack(self.db,"a","1","s","bolt",0),(35,0))

    def test_replay_after_reconnect_and_conflict(self):
        attack(self.db,"a","1","s","strike",0)
        before = self.snapshot()
        other = connect(self.path)
        try:
            self.assertEqual(attack(other,"a","1","s","strike",99),(25,0))
            with self.assertRaises(ValueError):
                attack(other,"a","1","s","bolt",99)
        finally:
            other.close()
        self.assertEqual(self.snapshot(),before)

    def test_invalid_identity_and_time(self):
        before = self.snapshot()
        for actor,tick in [("ghost",0),("a",-1),("a",True),("a",2**63)]:
            with self.assertRaises(ValueError):
                attack(self.db,actor,"1","s","strike",tick)
        self.assertEqual(self.snapshot(),before)

    def test_concurrent_final_hit(self):
        self.db.execute("UPDATE stones SET hp=25")
        def attempt(actor):
            db = connect(self.path)
            try:
                return attack(db,actor,"1","s","strike",0)
            except ValueError:
                return None
            finally:
                db.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt,["a","b"]))
        self.assertEqual(outcomes.count((0,100)),1)
        self.assertEqual(outcomes.count(None),1)
        self.assertEqual(self.db.execute("SELECT sum(balance) FROM wallets").fetchone(),(100,))

    def test_rollback_on_receipt_failure(self):
        self.db.execute("CREATE TRIGGER reject_receipt BEFORE INSERT ON combat_receipts "
                        "BEGIN SELECT RAISE(ABORT,'failure'); END")
        before = self.snapshot()
        with self.assertRaises(sqlite3.IntegrityError):
            attack(self.db,"a","1","s","strike",0)
        self.assertEqual(self.snapshot(),before)

    def test_reward_cap_and_dead_target(self):
        self.db.execute("UPDATE stones SET hp=25")
        self.db.execute("UPDATE wallets SET balance=? WHERE id='a'",(MAX_BALANCE-99,))
        before = self.snapshot()
        with self.assertRaises(ValueError):
            attack(self.db,"a","1","s","strike",0)
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(attack(self.db,"b","1","s","strike",0),(0,100))
        before = self.snapshot()
        with self.assertRaises(ValueError):
            attack(self.db,"a","2","s","strike",9)
        self.assertEqual(self.snapshot(),before)
