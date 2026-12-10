import concurrent.futures
import sqlite3
import tempfile
import unittest
from pathlib import Path
from kos_model.encounter import connect
from kos_model.market import buy, initialize_market, MAX_BALANCE


class MarketTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"market.db"
        self.db=connect(self.path)
        self.addCleanup(self.db.close)
        initialize_market(self.db)
        self.db.executemany("INSERT INTO wallets VALUES (?,?)",[("seller",0),("a",100),("b",100)])
        self.db.execute("INSERT INTO items VALUES ('sword','seller')")
        self.db.execute("INSERT INTO listings VALUES ('offer','sword','seller',40,100,'open')")

    def snapshot(self):
        return (self.db.execute("SELECT id,balance FROM wallets ORDER BY id").fetchall(),
                self.db.execute("SELECT owner FROM items").fetchone()[0],
                self.db.execute("SELECT state FROM listings").fetchone()[0],
                self.db.execute("SELECT COUNT(*) FROM purchases").fetchone()[0])

    def test_purchase_replay(self):
        self.assertEqual(buy(self.db,'a','r','offer',40,1),('sword',40))
        saved=self.snapshot()
        self.assertEqual(buy(self.db,'a','r','offer',40,200),('sword',40))
        self.assertEqual(self.snapshot(),saved)
        self.assertEqual(saved,([('a',60),('b',100),('seller',40)],'a','sold',1))

    def test_competing_buyers(self):
        def purchase(p):
            db=connect(self.path)
            try:
                return buy(db,p,'r','offer',40,1)
            except ValueError:
                return None
            finally:
                db.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(purchase,['a','b']))
        self.assertEqual(outcomes.count(('sword',40)),1)
        self.assertEqual(outcomes.count(None),1)
        wallets,owner,state,count=self.snapshot()
        self.assertEqual(sum(v for _,v in wallets),200)
        self.assertIn(owner,['a','b'])
        self.assertEqual((state,count),('sold',1))
        self.assertEqual(dict(wallets)[owner],60)

    def test_stale_price_and_expiry(self):
        before=self.snapshot()
        for price,now in [(39,1),(40,100),(40,101)]:
            with self.assertRaises(ValueError):
                buy(self.db,'a','r','offer',price,now)
            self.assertEqual(self.snapshot(),before)

    def test_insufficient_balance_and_cap(self):
        self.db.execute("UPDATE wallets SET balance=39 WHERE id='a'")
        before=self.snapshot()
        with self.assertRaises(ValueError):
            buy(self.db,'a','r','offer',40,1)
        self.assertEqual(self.snapshot(),before)
        self.db.execute("UPDATE wallets SET balance=? WHERE id='seller'",(MAX_BALANCE-39,))
        before=self.snapshot()
        with self.assertRaises(ValueError):
            buy(self.db,'b','r','offer',40,1)
        self.assertEqual(self.snapshot(),before)

    def test_rollback(self):
        self.db.execute("CREATE TRIGGER reject_purchase BEFORE INSERT ON purchases BEGIN SELECT RAISE(ABORT,'failure'); END")
        before=self.snapshot()
        with self.assertRaises(sqlite3.IntegrityError):
            buy(self.db,'a','r','offer',40,1)
        self.assertEqual(self.snapshot(),before)

    def test_request_conflict(self):
        buy(self.db,'a','r','offer',40,1)
        before=self.snapshot()
        with self.assertRaises(ValueError):
            buy(self.db,'a','r','offer',41,2)
        self.assertEqual(self.snapshot(),before)

    def test_ownership_change(self):
        self.db.execute("UPDATE items SET owner='b' WHERE id='sword'")
        before=self.snapshot()
        with self.assertRaises(ValueError):
            buy(self.db,'a','r','offer',40,1)
        self.assertEqual(self.snapshot(),before)
