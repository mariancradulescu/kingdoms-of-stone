import concurrent.futures
import sqlite3
import tempfile
import unittest
from pathlib import Path
from kos_model.encounter import connect
from kos_model.combat import initialize_combat, attack
from kos_model.party import Member
from kos_model.progression import grant, level_for, MAX_TOTAL_XP


class ProgressionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"progression.db"
        self.db=connect(self.path)
        self.addCleanup(self.db.close)
        initialize_combat(self.db)
        self.db.executemany("INSERT INTO wallets VALUES (?,0)",[("a",),("b",),("c",)])
        self.db.executemany("INSERT INTO progression VALUES (?,0)",[("a",),("b",),("c",)])
        self.db.executemany("INSERT INTO combat_actors(id,x,z) VALUES (?,?,0)",[("a",0),("b",100),("c",9000)])
        self.db.execute("INSERT INTO stones VALUES ('s',25,100)")
        self.db.execute("INSERT INTO combat_targets VALUES ('s',0,0)")
        self.db.execute("INSERT INTO xp_targets VALUES ('s',200,'equal')")
        self.db.executemany("INSERT INTO xp_party_members VALUES (?,?,?)",[("a","p",0),("b","p",5000),("c","p",0)])

    def snapshot(self):
        return tuple(self.db.execute(sql).fetchall() for sql in [
            "SELECT * FROM progression ORDER BY actor","SELECT * FROM xp_events ORDER BY event",
            "SELECT * FROM stones ORDER BY id","SELECT * FROM wallets ORDER BY id",
            "SELECT * FROM combat_actors ORDER BY id","SELECT * FROM combat_receipts ORDER BY actor,command"])

    def test_level_boundaries(self):
        for xp,expected in [(0,1),(99,1),(100,2),(399,2),(400,3),(980100,100),(MAX_TOTAL_XP,100)]:
            self.assertEqual(level_for(xp),expected)

    def test_kill_awards_party_atomically_and_excludes_far_member(self):
        self.assertEqual(attack(self.db,"a","one","s","strike",0),(0,100))
        self.assertEqual(self.db.execute("SELECT actor,xp FROM progression ORDER BY actor").fetchall(),[("a",100),("b",150),("c",0)])
        before=self.snapshot()
        self.assertEqual(attack(self.db,"a","one","s","strike",20),(0,100))
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.db.execute("SELECT count(*) FROM xp_events").fetchone(),(1,))

    def test_xp_failure_rolls_back_kill_wallet_and_cooldown(self):
        self.db.execute("CREATE TRIGGER xp_fail BEFORE INSERT ON xp_events BEGIN SELECT RAISE(ABORT,'failure'); END")
        before=self.snapshot()
        with self.assertRaises(sqlite3.IntegrityError):
            attack(self.db,"a","one","s","strike",0)
        self.assertEqual(self.snapshot(),before)

    def test_competing_killers_single_event(self):
        def hit(actor):
            db=connect(self.path)
            try:
                return attack(db,actor,"one","s","strike",0)
            except ValueError:
                return None
            finally:
                db.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(hit,["a","b"]))
        self.assertEqual(outcomes.count((0,100)),1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM xp_events").fetchone(),(1,))
        self.assertEqual(self.db.execute("SELECT sum(xp) FROM progression").fetchone(),(250,))
        self.assertEqual(self.db.execute("SELECT sum(balance) FROM wallets").fetchone(),(100,))

    def test_durable_grant_replay_and_conflict(self):
        members=[Member("a",1),Member("b",1)]
        first=grant(self.db,"fixture:one",201,members)
        other=connect(self.path)
        try:
            self.assertEqual(grant(other,"fixture:one",201,list(reversed(members))),first)
            before=self.snapshot()
            with self.assertRaises(ValueError):
                grant(other,"fixture:one",202,members)
            self.assertEqual(self.snapshot(),before)
        finally:
            other.close()

    def test_cap_rollback_all_members(self):
        self.db.execute("UPDATE progression SET xp=? WHERE actor='b'",(MAX_TOTAL_XP,))
        before=self.snapshot()
        with self.assertRaises(ValueError):
            attack(self.db,"a","one","s","strike",0)
        self.assertEqual(self.snapshot(),before)

    def test_partial_hit_has_no_xp(self):
        self.db.execute("UPDATE stones SET hp=50")
        self.assertEqual(attack(self.db,"a","one","s","strike",0),(25,0))
        self.assertEqual(self.db.execute("SELECT sum(xp) FROM progression").fetchone(),(0,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM xp_events").fetchone(),(0,))
