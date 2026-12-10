"""Disposable server-authority specification; not a network or shipped server.

All positions, ticks, actor identity and skills are trusted server state.
Client intent supplies only command ID, target ID and skill ID.
"""
from .encounter import initialize
from .progression import initialize_progression, grant_stone_experience
from .loadouts import CLASS_SKILLS, initialize_loadouts, resolve_skill
from .loot import initialize_loot, create_drop_in_transaction

MAX_BALANCE = 10**12
SKILLS = {"strike": (25, 3000, 5), "bolt": (15, 8000, 8)}
SCHEMA = """
CREATE TABLE IF NOT EXISTS combat_actors (
 id TEXT PRIMARY KEY REFERENCES wallets(id),
 x INTEGER NOT NULL, z INTEGER NOT NULL,
 next_tick INTEGER NOT NULL DEFAULT 0 CHECK(next_tick>=0)
);
CREATE TABLE IF NOT EXISTS combat_targets (
 id TEXT PRIMARY KEY REFERENCES stones(id),
 x INTEGER NOT NULL, z INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS combat_receipts (
 actor TEXT NOT NULL REFERENCES combat_actors(id),
 command TEXT NOT NULL,
 target TEXT NOT NULL REFERENCES combat_targets(id),
 skill TEXT NOT NULL,
 hp INTEGER NOT NULL, reward INTEGER NOT NULL,
 PRIMARY KEY(actor,command)
);
"""


def initialize_combat(db):
    initialize(db)
    db.executescript(SCHEMA)
    initialize_progression(db)
    initialize_loadouts(db)
    initialize_loot(db)


def attack(db, actor, command, target, skill, tick):
    """Apply one authorized intent atomically; duplicate intent returns receipt."""
    if not all(isinstance(s, str) and 0 < len(s) <= 128
               for s in (actor, command, target, skill)):
        raise ValueError("invalid identifiers")
    if (skill not in SKILLS and skill not in CLASS_SKILLS) or type(tick) is not int or not 0 <= tick <= 2**63-10:
        raise ValueError("invalid skill or server tick")
    db.execute("BEGIN IMMEDIATE")
    try:
        prior = db.execute(
            "SELECT target,skill,hp,reward FROM combat_receipts WHERE actor=? AND command=?",
            (actor, command)).fetchone()
        if prior is not None:
            if prior[:2] != (target, skill):
                raise ValueError("command conflict")
            result = prior[2:]
        else:
            player = db.execute(
                "SELECT a.x,a.z,a.next_tick,w.balance FROM combat_actors a "
                "JOIN wallets w ON w.id=a.id WHERE a.id=?", (actor,)).fetchone()
            stone = db.execute(
                "SELECT t.x,t.z,s.hp,s.reward FROM combat_targets t "
                "JOIN stones s ON s.id=t.id WHERE t.id=?", (target,)).fetchone()
            if player is None or stone is None:
                raise ValueError("unknown actor or target")
            damage,radius,cooldown = resolve_skill(db,actor,skill,SKILLS)
            x,z,next_tick,balance = player
            tx,tz,hp,bounty = stone
            if hp <= 0 or tick < next_tick or (x-tx)**2+(z-tz)**2 > radius**2:
                raise ValueError("dead target, cooldown or range")
            remaining = max(0, hp-damage)
            reward = bounty if remaining == 0 else 0
            if balance + reward > MAX_BALANCE:
                raise ValueError("wallet cap")
            db.execute("UPDATE stones SET hp=? WHERE id=?", (remaining,target))
            db.execute("UPDATE combat_actors SET next_tick=? WHERE id=?", (tick+cooldown,actor))
            db.execute("UPDATE wallets SET balance=balance+? WHERE id=?", (reward,actor))
            db.execute("INSERT INTO combat_receipts VALUES (?,?,?,?,?,?)",
                       (actor,command,target,skill,remaining,reward))
            if remaining == 0:
                grant_stone_experience(db,actor,command,target)
                create_drop_in_transaction(db,actor,command,target)
            result = (remaining,reward)
        db.execute("COMMIT")
        return result
    except BaseException:
        db.execute("ROLLBACK")
        raise
