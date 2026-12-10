import concurrent.futures
import tempfile
import unittest
from pathlib import Path
from kos_model.encounter import connect, initialize, hit


class EncounterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "game.db"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        initialize(self.db)
        self.db.execute("INSERT INTO stones VALUES ('s',10,7)")
        self.db.executemany("INSERT INTO wallets VALUES (?,0)", [('a',), ('b',)])

    def total(self):
        return self.db.execute("SELECT SUM(balance) FROM wallets").fetchone()[0]

    def test_partial_and_destroy(self):
        self.assertEqual(hit(self.db,'a','1','s',4),(6,0))
        self.assertEqual(hit(self.db,'b','1','s',6),(0,7))
        self.assertEqual(self.total(),7)

    def test_replay_after_reconnect(self):
        self.assertEqual(hit(self.db,'a','1','s',10),(0,7))
        with connect(self.path) as db:
            try:
                self.assertEqual(hit(db,'a','1','s',10),(0,7))
            finally:
                db.close()
        self.assertEqual(self.total(),7)

    def test_reused_id_conflict(self):
        hit(self.db,'a','1','s',3)
        with self.assertRaises(ValueError):
            hit(self.db,'a','1','s',9)
        self.assertEqual(self.db.execute("SELECT hp FROM stones").fetchone()[0],7)

    def test_concurrent_killing_hits(self):
        def attack(player):
            db = connect(self.path)
            try:
                return hit(db,player,'1','s',10)
            finally:
                db.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(attack,['a','b']))
        self.assertEqual(sorted(r[1] for r in result),[0,7])
        self.assertEqual(self.total(),7)

    def test_atomic_rollback(self):
        self.db.execute("CREATE TRIGGER reject_receipt BEFORE INSERT ON commands BEGIN SELECT RAISE(ABORT,'test failure'); END")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            hit(self.db,'a','1','s',10)
        self.assertEqual(self.total(),0)
        self.assertEqual(self.db.execute("SELECT hp FROM stones").fetchone()[0],10)

    def test_invalid_identity_and_damage(self):
        for args in [('unknown','1','s',1),('a','1','missing',1),('a','1','s',True),('a','1','s',0)]:
            with self.assertRaises(ValueError):
                hit(self.db,*args)
        self.assertEqual(self.total(),0)
