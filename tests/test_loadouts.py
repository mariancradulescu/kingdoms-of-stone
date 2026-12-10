import sqlite3
import tempfile
import unittest
from pathlib import Path
from kos_model.encounter import connect
from kos_model.characters import initialize_characters,create_character
from kos_model.combat import attack
from kos_model.loadouts import equip,CLASS_SKILLS,GEAR
from kos_model.market import buy


class LoadoutTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=connect(Path(tmp.name)/"gear.db")
        self.addCleanup(self.db.close)
        initialize_characters(self.db)
        self.db.executemany("INSERT INTO accounts VALUES (?)", [("a",),("b",)])
        self.a=create_character(self.db,"a","one","Alden","k1","warrior")["id"]
        self.b=create_character(self.db,"b","one","Beren","k1","mage")["id"]
        self.db.execute("INSERT INTO stones VALUES ('s',200,100)")
        self.db.execute("INSERT INTO combat_targets VALUES ('s',-6000,0)")
        for item,owner,kind in [("blade",self.a,"iron_blade"),("staff",self.a,"ash_staff"),("higher",self.a,"tempered_blade"),("other",self.b,"iron_blade")]:
            self.db.execute("INSERT INTO items VALUES (?,?)",(item,owner))
            self.db.execute("INSERT INTO gear_traits VALUES (?,?)",(item,kind))

    def test_class_and_level_restrictions(self):
        for skill in ("arc","valor","bolt"):
            with self.assertRaises(ValueError):
                attack(self.db,self.a,"one","s",skill,0)
        self.assertEqual(attack(self.db,self.a,"one","s","cleave",0),(165,0))
        self.db.execute("UPDATE progression SET xp=400 WHERE actor=?",(self.a,))
        self.assertEqual(attack(self.db,self.a,"two","s","valor",6),(115,0))

    def test_equip_checks_ownership_level_and_class(self):
        for item in ("staff","higher","other"):
            with self.assertRaises(ValueError):
                equip(self.db,self.a,"e",item)
        self.assertEqual(equip(self.db,self.a,"e","blade"),"blade")
        self.assertEqual(attack(self.db,self.a,"hit","s","cleave",0),(157,0))
        self.assertEqual(equip(self.db,self.a,"e","blade"),"blade")
        with self.assertRaises(ValueError):
            equip(self.db,self.a,"e","higher")

    def test_sale_removes_equipped_bonus_atomically(self):
        equip(self.db,self.a,"e","blade")
        self.db.execute("UPDATE wallets SET balance=100 WHERE id=?",(self.b,))
        self.db.execute("INSERT INTO listings VALUES ('offer','blade',?,40,100,'open')",(self.a,))
        self.assertEqual(buy(self.db,self.b,"buy","offer",40,1),("blade",40))
        self.assertIsNone(self.db.execute("SELECT item FROM equipped_weapon WHERE actor=?",(self.a,)).fetchone())
        self.assertEqual(attack(self.db,self.a,"hit","s","cleave",0),(165,0))
        with self.assertRaises(ValueError):
            equip(self.db,self.b,"e","blade")

    def test_listed_item_and_failed_sale(self):
        self.db.execute("INSERT INTO listings VALUES ('offer','blade',?,40,100,'open')",(self.a,))
        with self.assertRaises(ValueError):
            equip(self.db,self.a,"e","blade")
        self.db.execute("DELETE FROM listings")
        equip(self.db,self.a,"e","blade")
        self.db.execute("INSERT INTO listings VALUES ('offer','blade',?,40,100,'open')",(self.a,))
        self.db.execute("UPDATE wallets SET balance=100 WHERE id=?",(self.b,))
        self.db.execute("CREATE TRIGGER fail_purchase BEFORE INSERT ON purchases BEGIN SELECT RAISE(ABORT,'failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            buy(self.db,self.b,"buy","offer",40,1)
        self.assertEqual(self.db.execute("SELECT item FROM equipped_weapon WHERE actor=?",(self.a,)).fetchone(),("blade",))
        self.assertEqual(self.db.execute("SELECT owner FROM items WHERE id='blade'").fetchone(),(self.a,))

    def test_all_five_classes_have_distinct_starting_skills(self):
        start={r[0]:r[2:] for r in CLASS_SKILLS.values() if r[1]==1}
        self.assertEqual(len(start),5)
        self.assertEqual(len(set(start.values())),5)
        self.assertEqual({r[0] for r in GEAR.values() if r[1]==1},set(start))

    def test_attack_replay_unchanged_after_equipping(self):
        first=attack(self.db,self.a,"hit","s","cleave",0)
        equip(self.db,self.a,"e","blade")
        self.assertEqual(attack(self.db,self.a,"hit","s","cleave",9),first)
        self.assertEqual(self.db.execute("SELECT hp FROM stones").fetchone(),(165,))
