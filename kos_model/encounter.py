"""Disposable persistence experiment: one authoritative encounter and reward.

No network authentication, spatial rules, cooldown or production scalability.
Callers must supply an already authorized server-calculated damage value.
"""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS stones (
    id TEXT PRIMARY KEY, hp INTEGER NOT NULL CHECK(hp >= 0),
    reward INTEGER NOT NULL CHECK(reward >= 0)
);
CREATE TABLE IF NOT EXISTS wallets (
    id TEXT PRIMARY KEY, balance INTEGER NOT NULL CHECK(balance >= 0)
);
CREATE TABLE IF NOT EXISTS commands (
    player TEXT NOT NULL, command TEXT NOT NULL,
    stone TEXT NOT NULL, damage INTEGER NOT NULL,
    hp INTEGER NOT NULL, reward INTEGER NOT NULL,
    PRIMARY KEY(player, command)
);
"""


def connect(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.execute("PRAGMA foreign_keys=ON")
    return db


def initialize(db):
    db.executescript(SCHEMA)


def hit(db, player, command, stone, damage):
    """Atomic HP/reward/receipt; replay returns previous receipt without credit."""
    if not all(isinstance(v, str) and 0 < len(v) <= 128 for v in (player, command, stone)):
        raise ValueError("invalid identifiers")
    if type(damage) is not int or not 0 < damage <= 1_000_000:
        raise ValueError("invalid damage")
    db.execute("BEGIN IMMEDIATE")
    try:
        prior = db.execute(
            "SELECT stone, damage, hp, reward FROM commands WHERE player=? AND command=?",
            (player, command),
        ).fetchone()
        if prior is not None:
            if prior[:2] != (stone, damage):
                raise ValueError("command identifier reused with different payload")
            result = prior[2:]
        else:
            row = db.execute("SELECT hp,reward FROM stones WHERE id=?", (stone,)).fetchone()
            if row is None:
                raise ValueError("unknown stone")
            if db.execute("SELECT 1 FROM wallets WHERE id=?", (player,)).fetchone() is None:
                raise ValueError("unknown player")
            hp, bounty = row
            remaining = max(0, hp - damage)
            earned = bounty if hp > 0 and remaining == 0 else 0
            db.execute("UPDATE stones SET hp=? WHERE id=?", (remaining, stone))
            db.execute("UPDATE wallets SET balance=balance+? WHERE id=?", (earned, player))
            db.execute("INSERT INTO commands VALUES (?,?,?,?,?,?)",
                       (player, command, stone, damage, remaining, earned))
            result = (remaining, earned)
        db.execute("COMMIT")
        return result
    except BaseException:
        db.execute("ROLLBACK")
        raise
