"""Experimental authoritative fixed-step movement.

No real map collision mesh or networking. A trusted simulation tick, not elapsed
client time, is used. At most one movement intent per actor per tick.
"""
from .combat import initialize_combat

STEP = 500
LIMIT = 10000
SCHEMA = """
CREATE TABLE IF NOT EXISTS movement_state (
 actor TEXT PRIMARY KEY REFERENCES combat_actors(id),
 last_tick INTEGER NOT NULL CHECK(last_tick>=0)
);
CREATE TABLE IF NOT EXISTS movement_receipts (
 actor TEXT NOT NULL REFERENCES combat_actors(id),
 command TEXT NOT NULL,
 dx INTEGER NOT NULL, dz INTEGER NOT NULL,
 x INTEGER NOT NULL, z INTEGER NOT NULL,
 PRIMARY KEY(actor,command)
);
"""


def initialize_movement(db):
    initialize_combat(db)
    db.executescript(SCHEMA)


def move(db, actor, command, dx, dz, tick):
    if not all(isinstance(s,str) and 0<len(s)<=128 for s in (actor,command)):
        raise ValueError("invalid identifiers")
    if type(dx) is not int or type(dz) is not int or (dx==0 and dz==0):
        raise ValueError("invalid displacement")
    if dx*dx+dz*dz>STEP*STEP:
        raise ValueError("speed limit")
    if type(tick) is not int or not 0<=tick<=2**63-1:
        raise ValueError("invalid trusted tick")
    db.execute("BEGIN IMMEDIATE")
    try:
        prior=db.execute("SELECT dx,dz,x,z FROM movement_receipts WHERE actor=? AND command=?",
                         (actor,command)).fetchone()
        if prior is not None:
            if prior[:2]!=(dx,dz):
                raise ValueError("command conflict")
            result=prior[2:]
        else:
            pos=db.execute("SELECT x,z FROM combat_actors WHERE id=?", (actor,)).fetchone()
            last=db.execute("SELECT last_tick FROM movement_state WHERE actor=?", (actor,)).fetchone()
            if pos is None or (last is not None and tick<=last[0]):
                raise ValueError("unknown actor or nonincreasing movement tick")
            x,z=pos[0]+dx,pos[1]+dz
            if abs(x)>LIMIT or abs(z)>LIMIT:
                raise ValueError("world boundary")
            db.execute("UPDATE combat_actors SET x=?,z=? WHERE id=?", (x,z,actor))
            db.execute("INSERT INTO movement_state VALUES (?,?) ON CONFLICT(actor) DO UPDATE SET last_tick=excluded.last_tick", (actor,tick))
            db.execute("INSERT INTO movement_receipts VALUES (?,?,?,?,?,?)", (actor,command,dx,dz,x,z))
            result=(x,z)
        db.execute("COMMIT")
        return result
    except BaseException:
        db.execute("ROLLBACK")
        raise
