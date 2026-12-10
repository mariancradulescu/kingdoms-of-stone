import concurrent.futures
import sqlite3
import tempfile
import unittest
from pathlib import Path
from kos_model.encounter import connect
from kos_model.characters import create_character, initialize_characters, list_characters, KINGDOMS, CLASSES, MAX_SLOTS


class CharacterTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"characters.db"
        self.db=connect(self.path)
        self.addCleanup(self.db.close)
        initialize_characters(self.db)
        self.db.executemany("INSERT INTO accounts VALUES (?)",[("a",),("b",)])

    def test_creation_initializes_all_authoritative_state(self):
        c=create_character(self.db,"a","one","Alden","k2","warrior")
        who=c["id"]
        self.assertEqual(self.db.execute("SELECT balance FROM wallets WHERE id=?",(who,)).fetchone(),(0,))
        self.assertEqual(self.db.execute("SELECT xp FROM progression WHERE actor=?",(who,)).fetchone(),(0,))
        self.assertEqual(self.db.execute("SELECT x,z,next_tick FROM combat_actors WHERE id=?",(who,)).fetchone(),(*KINGDOMS["k2"],0))
        self.assertEqual(list_characters(self.db,"a"),[c])
        self.assertEqual(list_characters(self.db,"b"),[])

    def test_replay_after_reconnect_and_conflict(self):
        c=create_character(self.db,"a","one","Alden","k1","rogue")
        other=connect(self.path)
        try:
            self.assertEqual(create_character(other,"a","one","Alden","k1","rogue"),c)
            with self.assertRaises(ValueError):
                create_character(other,"a","one","Alden","k2","rogue")
            self.assertEqual(list_characters(other,"a"),[c])
        finally:
            other.close()

    def test_all_kingdoms_and_classes_available(self):
        for i,k in enumerate(KINGDOMS):
            self.db.execute("INSERT INTO accounts VALUES (?)",(f"test{i}",))
            for j,cls in enumerate(sorted(CLASSES)):
                account=f"test{i}-{j}"
                self.db.execute("INSERT INTO accounts VALUES (?)",(account,))
                c=create_character(self.db,account,"one",f"Hero{i}{j}",k,cls)
                self.assertEqual((c["kingdom"],c["class"]),(k,cls))

    def test_slot_limit_and_invalid_inputs(self):
        for j in range(MAX_SLOTS):
            create_character(self.db,"a",str(j),f"Hero{j}","k1","mage")
        with self.assertRaises(ValueError):
            create_character(self.db,"a","new","Other","k1","mage")
        for a,name,k,c in [("ghost","Other","k1","mage"),("b","!bad","k1","mage"),("b","Other","none","mage"),("b","Other","k1","none")]:
            with self.assertRaises(ValueError):
                create_character(self.db,a,"x",name,k,c)
        self.assertEqual(list_characters(self.db,"b"),[])

    def test_case_insensitive_concurrent_unique_names(self):
        def attempt(args):
            account,name=args
            db=connect(self.path)
            try:
                return create_character(db,account,"one",name,"k1","warden")
            except ValueError:
                return None
            finally:
                db.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(attempt,[("a","Alden"),("b","ALDEN")]))
        self.assertEqual(sum(v is not None for v in outcomes),1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM wallets").fetchone(),(1,))

    def test_failure_rolls_back_all_state(self):
        self.db.execute("CREATE TRIGGER reject_receipt BEFORE INSERT ON character_requests BEGIN SELECT RAISE(ABORT,'failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            create_character(self.db,"a","one","Alden","k1","shaman")
        for table in ("wallets","progression","combat_actors","characters","character_requests"):
            self.assertEqual(self.db.execute("SELECT count(*) FROM "+table).fetchone(),(0,))
