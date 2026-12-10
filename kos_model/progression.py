"""Durable, original experience grant experiment. Trusted server events only."""
import json
from math import isqrt
from .encounter import initialize
from .party import allocate

MAX_TOTAL_XP=10**12
SCHEMA="""
CREATE TABLE IF NOT EXISTS progression (
 actor TEXT PRIMARY KEY REFERENCES wallets(id),
 xp INTEGER NOT NULL CHECK(xp BETWEEN 0 AND 1000000000000)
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
