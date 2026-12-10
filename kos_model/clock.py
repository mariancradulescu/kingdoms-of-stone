"""Persistent logical simulation clock for isolated experiments.

Only the trusted server scheduler may advance it. No elapsed wall-time
catch-up, distributed clock, fixed-rate scheduler or production election.
"""
from .encounter import connect

MAX_TICK=2**63-10


def initialize_clock(db):
    db.execute("CREATE TABLE IF NOT EXISTS simulation_clock (id INTEGER PRIMARY KEY CHECK(id=1), tick INTEGER NOT NULL CHECK(tick>=0))")
    db.execute("INSERT OR IGNORE INTO simulation_clock VALUES (1,0)")


class DurableClock:
    def __init__(self,path):
        self.path=path
        db=connect(path)
        try:
            initialize_clock(db)
        finally:
            db.close()

    def __call__(self):
        db=connect(self.path)
        try:
            return db.execute("SELECT tick FROM simulation_clock WHERE id=1").fetchone()[0]
        finally:
            db.close()

    def advance(self):
        db=connect(self.path)
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                tick=db.execute("SELECT tick FROM simulation_clock WHERE id=1").fetchone()[0]
                if tick>=MAX_TICK:
                    raise ValueError("simulation clock exhausted")
                db.execute("UPDATE simulation_clock SET tick=? WHERE id=1",(tick+1,))
                db.execute("COMMIT")
                return tick+1
            except BaseException:
                db.execute("ROLLBACK")
                raise
        finally:
            db.close()
