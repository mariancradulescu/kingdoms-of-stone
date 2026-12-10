"""Durable, original experience grant experiment. Trusted server events only."""
import json
from hashlib import sha256
from math import isqrt
from .encounter import initialize
from .party import Member, allocate

MAX_TOTAL_XP=10**12
SCHEMA="""
CREATE TABLE IF NOT EXISTS progression (
 actor TEXT PRIMARY KEY REFERENCES wallets(id),
 xp INTEGER NOT NULL CHECK(xp BETWEEN 0 AND 1000000000000)
);
CREATE TABLE IF NOT EXISTS xp_targets (
 target TEXT PRIMARY KEY REFERENCES stones(id), pool INTEGER NOT NULL CHECK(pool BETWEEN 0 AND 1000000000000),
 mode TEXT NOT NULL CHECK(mode IN ('equal','level'))
);
CREATE TABLE IF NOT EXISTS xp_party_members (
 actor TEXT PRIMARY KEY REFERENCES progression(actor), party TEXT NOT NULL,
 bonus_bp INTEGER NOT NULL DEFAULT 0 CHECK(bonus_bp BETWEEN 0 AND 10000)
);
CREATE TABLE IF NOT EXISTS xp_events (
 event TEXT PRIMARY KEY, payload TEXT NOT NULL, receipt TEXT NOT NULL
);
"""


def initialize_progression(db):
    initialize(db)
    db.executescript(SCHEMA)


def level_for(xp):
    if type(xp) is not int or not 0<=xp<=MAX_TOTAL_XP:
        raise ValueError("invalid cumulative XP")
    return min(100,1+isqrt(xp//100))


def grant_in_transaction(db,event,pool,members,mode="equal"):
    """Internal use only, within the caller's exclusive write transaction."""
    if not db.in_transaction:
        raise RuntimeError("active write transaction required")
    if not isinstance(event,str) or not 0<len(event)<=256:
        raise ValueError("invalid event")
    shares=allocate(pool,members,mode)
    payload=json.dumps([pool,mode,[[m.id,m.level,m.eligible,m.personal_bonus_bp] for m in sorted(members,key=lambda m:m.id)]],separators=(",",":"))
    prior=db.execute("SELECT payload,receipt FROM xp_events WHERE event=?",(event,)).fetchone()
    if prior:
        if prior[0]!=payload:
            raise ValueError("event conflict")
        return json.loads(prior[1])
    receipt={}
    for actor,(base,bonus) in shares.items():
        row=db.execute("SELECT xp FROM progression WHERE actor=?",(actor,)).fetchone()
        if row is None:
            raise ValueError("unknown progression actor")
        before=row[0]
        after=before+base+bonus
        if after>MAX_TOTAL_XP:
            raise ValueError("XP cap")
        receipt[actor]={"base":base,"bonus":bonus,"xp_before":before,"xp_after":after,"level_before":level_for(before),"level_after":level_for(after)}
    for actor,record in receipt.items():
        db.execute("UPDATE progression SET xp=? WHERE actor=?",(record["xp_after"],actor))
    db.execute("INSERT INTO xp_events VALUES (?,?,?)",(event,payload,json.dumps(receipt,separators=(",",":"),sort_keys=True)))
    return receipt


def grant(db,event,pool,members,mode="equal"):
    db.execute("BEGIN IMMEDIATE")
    try:
        result=grant_in_transaction(db,event,pool,members,mode)
        db.execute("COMMIT")
        return result
    except BaseException:
        db.execute("ROLLBACK")
        raise


def grant_stone_experience(db,actor,command,target):
    """Called only on a newly accepted lethal hit, inside its transaction."""
    configured=db.execute("SELECT pool,mode FROM xp_targets WHERE target=?",(target,)).fetchone()
    if configured is None:
        return None
    pool,mode=configured
    party=db.execute("SELECT party FROM xp_party_members WHERE actor=?",(actor,)).fetchone()
    if party is None:
        rows=db.execute("SELECT p.actor,p.xp,a.x,a.z,0 FROM progression p JOIN combat_actors a ON a.id=p.actor WHERE p.actor=?",(actor,)).fetchall()
    else:
        rows=db.execute("SELECT p.actor,p.xp,a.x,a.z,m.bonus_bp FROM xp_party_members m JOIN progression p ON p.actor=m.actor JOIN combat_actors a ON a.id=p.actor WHERE m.party=?",(party[0],)).fetchall()
    tx,tz=db.execute("SELECT x,z FROM combat_targets WHERE id=?",(target,)).fetchone()
    members=[Member(who,level_for(xp),who==actor or (x-tx)**2+(z-tz)**2<=8000**2,bonus) for who,xp,x,z,bonus in rows]
    if not any(m.id==actor for m in members):
        raise ValueError("killer lacks progression")
    identity=json.dumps([actor,command,target],separators=(",",":")).encode()
    return grant_in_transaction(db,"stone:"+sha256(identity).hexdigest(),pool,members,mode)
