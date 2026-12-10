"""Original character creation experiment; internal server account fixture only."""
import re
from uuid import uuid4
from .combat import initialize_combat

# Stable provisional identifiers, not final lore or balanced class definitions.
KINGDOMS={"k1":(-6000,0),"k2":(6000,0),"k3":(0,6000)}
CLASSES=frozenset(("warrior","rogue","mage","shaman","warden"))
MAX_SLOTS=4
SCHEMA="""
CREATE TABLE IF NOT EXISTS accounts (
 id TEXT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS characters (
 id TEXT PRIMARY KEY REFERENCES combat_actors(id),
 account TEXT NOT NULL REFERENCES accounts(id),
 name TEXT NOT NULL,
 name_key TEXT NOT NULL UNIQUE,
 kingdom TEXT NOT NULL,
 archetype TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS character_requests (
 account TEXT NOT NULL REFERENCES accounts(id),
 command TEXT NOT NULL,
 name TEXT NOT NULL, kingdom TEXT NOT NULL, archetype TEXT NOT NULL,
 character TEXT NOT NULL REFERENCES characters(id),
 PRIMARY KEY(account,command)
);
"""


def initialize_characters(db):
    initialize_combat(db)
    db.executescript(SCHEMA)


def create_character(db,account,command,name,kingdom,archetype):
    """Actor identity and spawn are chosen by server, never client input."""
    if not all(isinstance(s,str) and 0<len(s)<=128 for s in (account,command)):
        raise ValueError("invalid identifiers")
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,15}",name):
        raise ValueError("invalid name")
    if not isinstance(kingdom,str) or kingdom not in KINGDOMS or not isinstance(archetype,str) or archetype not in CLASSES:
        raise ValueError("unknown kingdom or class")
    db.execute("BEGIN IMMEDIATE")
    try:
        prior=db.execute("SELECT name,kingdom,archetype,character FROM character_requests WHERE account=? AND command=?",(account,command)).fetchone()
        if prior is not None:
            if prior[:3]!=(name,kingdom,archetype):
                raise ValueError("command conflict")
            actor=prior[3]
        else:
            if db.execute("SELECT 1 FROM accounts WHERE id=?",(account,)).fetchone() is None:
                raise ValueError("unknown account")
            if db.execute("SELECT count(*) FROM characters WHERE account=?",(account,)).fetchone()[0]>=MAX_SLOTS:
                raise ValueError("character slot limit")
            if db.execute("SELECT 1 FROM characters WHERE name_key=?",(name.lower(),)).fetchone():
                raise ValueError("name unavailable")
            actor=uuid4().hex
            x,z=KINGDOMS[kingdom]
            db.execute("INSERT INTO wallets VALUES (?,0)",(actor,))
            db.execute("INSERT INTO progression VALUES (?,0)",(actor,))
            db.execute("INSERT INTO combat_actors(id,x,z) VALUES (?,?,?)",(actor,x,z))
            db.execute("INSERT INTO characters VALUES (?,?,?,?,?,?)",(actor,account,name,name.lower(),kingdom,archetype))
            db.execute("INSERT INTO actor_classes VALUES (?,?)",(actor,archetype))
            db.execute("INSERT INTO character_requests VALUES (?,?,?,?,?,?)",(account,command,name,kingdom,archetype,actor))
        result={"id":actor,"name":name,"kingdom":kingdom,"class":archetype}
        db.execute("COMMIT")
        return result
    except BaseException:
        db.execute("ROLLBACK")
        raise


def list_characters(db,account):
    """Trusted account binding is required at the caller; no public endpoint."""
    return [dict(zip(("id","name","kingdom","class"),row)) for row in db.execute(
        "SELECT id,name,kingdom,archetype FROM characters WHERE account=? ORDER BY name_key",(account,))]
