import concurrent.futures
import sqlite3
import tempfile
import unittest
from pathlib import Path
from kos_model.encounter import connect
from kos_model.combat import attack
from kos_model.movement import initialize_movement, move


class MovementTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"world.db"
        self.db=connect(self.path)
        self.addCleanup(self.db.close)
        initialize_movement(self.db)
        self.db.execute("INSERT INTO wallets VALUES ('a',0)")
        self.db.execute("INSERT INTO combat_actors(id,x,z) VALUES ('a',0,0)")
        self.db.execute("INSERT INTO stones VALUES ('s',25,100)")
        self.db.execute("INSERT INTO combat_targets VALUES ('s',3500,0)")

    def snapshot(self):
        return tuple(self.db.execute(sql).fetchall() for sql in [
            "SELECT * FROM combat_actors", "SELECT * FROM movement_state",
            "SELECT * FROM movement_receipts"])

    def test_move_then_attack_uses_authoritative_position(self):
        with self.assertRaises(ValueError):
            attack(self.db,"a","attack","s","strike",0)
        self.assertEqual(move(self.db,"a","move",500,0,0),(500,0))
        self.assertEqual(attack(self.db,"a","attack","s","strike",0),(0,100))

    def test_diagonal_and_tick_limits(self):
        before=self.snapshot()
        for dx,dz,tick in [(500,500,0),(501,0,0),(0,0,0),(True,0,0),(1,0,-1)]:
            with self.assertRaises(ValueError):
                move(self.db,"a","m",dx,dz,tick)
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(move(self.db,"a","m",300,400,1),(300,400))
        before=self.snapshot()
        for tick in (0,1):
            with self.assertRaises(ValueError):
                move(self.db,"a","m2",1,0,tick)
        self.assertEqual(self.snapshot(),before)

    def test_reconnect_receipt_and_conflict(self):
        move(self.db,"a","m",500,0,1)
        move(self.db,"a","n",500,0,2)
        before=self.snapshot()
        db=connect(self.path)
        try:
            self.assertEqual(move(db,"a","m",500,0,10),(500,0))
            with self.assertRaises(ValueError):
                move(db,"a","m",499,0,10)
        finally:
            db.close()
        self.assertEqual(self.snapshot(),before)

    def test_boundary_and_unknown_actor(self):
        self.db.execute("UPDATE combat_actors SET x=10000")
        before=self.snapshot()
        for actor in ("a","ghost"):
            with self.assertRaises(ValueError):
                move(self.db,actor,"m",1,0,0)
        self.assertEqual(self.snapshot(),before)

    def test_concurrent_intents_same_tick(self):
        def attempt(command):
            db=connect(self.path)
            try:
                return move(db,"a",command,500,0,0)
            except ValueError:
                return None
            finally:
                db.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(attempt,["one","two"]))
        self.assertEqual(result.count((500,0)),1)
        self.assertEqual(result.count(None),1)
        self.assertEqual(self.db.execute("SELECT x,z FROM combat_actors").fetchone(),(500,0))

    def test_rollback(self):
        self.db.execute("CREATE TRIGGER reject_move BEFORE INSERT ON movement_receipts BEGIN SELECT RAISE(ABORT,'failure'); END")
        before=self.snapshot()
        with self.assertRaises(sqlite3.IntegrityError):
            move(self.db,"a","m",500,0,0)
        self.assertEqual(self.snapshot(),before)
