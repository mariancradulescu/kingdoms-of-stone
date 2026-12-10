"""Original loot and bounded inventory experiment; all rewards server-defined."""
from hashlib import sha256
import json
from .loadouts import GEAR

CAPACITY=24
SCHEMA="""
CREATE TABLE IF NOT EXISTS loot_targets (
 target TEXT PRIMARY KEY REFERENCES stones(id),
 kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS loot_drops (
 id TEXT PRIMARY KEY, actor TEXT NOT NULL REFERENCES wallets(id),
 target TEXT NOT NULL REFERENCES stones(id), kind TEXT NOT NULL,
 claimed_item TEXT UNIQUE REFERENCES items(id)
);
CREATE TABLE IF NOT EXISTS loot_claims (
 actor TEXT NOT NULL REFERENCES wallets(id), command TEXT NOT NULL,
 drop_id TEXT NOT NULL REFERENCES loot_drops(id), item TEXT NOT NULL REFERENCES items(id),
 PRIMARY KEY(actor,command)
);
"""


def initialize_loot(db):
    db.executescript(SCHEMA)


def create_drop_in_transaction(db,actor,command,target):
    if not db.in_transaction:
        raise RuntimeError("active transaction required")
    row=db.execute("SELECT kind FROM loot_targets WHERE target=?",(target,)).fetchone()
    if row is None:
        return None
    kind=row[0]
    if kind not in GEAR:
        raise ValueError("invalid server loot configuration")
    drop_id=sha256(json.dumps([actor,command,target],separators=(",",":")).encode()).hexdigest()
    db.execute("INSERT INTO loot_drops(id,actor,target,kind) VALUES (?,?,?,?)",(drop_id,actor,target,kind))
    return drop_id


def claim(db,actor,command,drop_id):
    if not all(isinstance(s,str) and 0<len(s)<=128 for s in (actor,command,drop_id)):
        raise ValueError("invalid identifiers")
    db.execute("BEGIN IMMEDIATE")
    try:
        prior=db.execute("SELECT drop_id,item FROM loot_claims WHERE actor=? AND command=?",(actor,command)).fetchone()
        if prior:
            if prior[0]!=drop_id:
                raise ValueError("command conflict")
            item=prior[1]
        else:
            row=db.execute("SELECT actor,kind,claimed_item FROM loot_drops WHERE id=?",(drop_id,)).fetchone()
            if row is None or row[0]!=actor or row[2] is not None or row[1] not in GEAR:
                raise ValueError("unavailable drop")
            if db.execute("SELECT count(*) FROM items WHERE owner=?",(actor,)).fetchone()[0]>=CAPACITY:
                raise ValueError("inventory full")
            item="loot:"+drop_id
            db.execute("INSERT INTO items VALUES (?,?)",(item,actor))
            db.execute("INSERT INTO gear_traits VALUES (?,?)",(item,row[1]))
            db.execute("UPDATE loot_drops SET claimed_item=? WHERE id=?",(item,drop_id))
            db.execute("INSERT INTO loot_claims VALUES (?,?,?,?)",(actor,command,drop_id,item))
        db.execute("COMMIT")
        return item
    except BaseException:
        db.execute("ROLLBACK")
        raise


def inventory(db,actor):
    """Trusted actor binding required; no public endpoint."""
    return db.execute("SELECT i.id,g.kind FROM items i LEFT JOIN gear_traits g ON g.item=i.id WHERE i.owner=? ORDER BY i.id",(actor,)).fetchall()
