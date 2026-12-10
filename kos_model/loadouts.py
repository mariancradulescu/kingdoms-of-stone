"""Original class/gear rules; synthetic values, not reference balance."""
from .progression import level_for

# skill: (class, minimum level, damage, radius, cooldown)
CLASS_SKILLS={
 "cleave":("warrior",1,35,3000,6),
 "flurry":("rogue",1,22,2800,3),
 "arc":("mage",1,27,7500,8),
 "spirit":("shaman",1,20,6000,5),
 "guard_strike":("warden",1,30,2600,5),
 "valor":("warrior",3,50,3000,9),
}
# prototype item kind: (class, level, damage bonus)
GEAR={
 "iron_blade":("warrior",1,8),
 "swift_dagger":("rogue",1,5),
 "ash_staff":("mage",1,7),
 "spirit_charm":("shaman",1,6),
 "oak_guard":("warden",1,7),
 "tempered_blade":("warrior",3,15),
}
SCHEMA="""
CREATE TABLE IF NOT EXISTS actor_classes (
 actor TEXT PRIMARY KEY REFERENCES combat_actors(id),
 archetype TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gear_traits (
 item TEXT PRIMARY KEY REFERENCES items(id),
 kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS equipped_weapon (
 actor TEXT PRIMARY KEY REFERENCES actor_classes(actor),
 item TEXT NOT NULL UNIQUE REFERENCES gear_traits(item)
);
CREATE TABLE IF NOT EXISTS equip_receipts (
 actor TEXT NOT NULL REFERENCES actor_classes(actor),
 command TEXT NOT NULL,
 item TEXT NOT NULL REFERENCES gear_traits(item),
 PRIMARY KEY(actor,command)
);
"""


def initialize_loadouts(db):
    from .market import initialize_market
    initialize_market(db)
    db.executescript(SCHEMA)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='characters'").fetchone():
        db.execute("INSERT OR IGNORE INTO actor_classes SELECT id,archetype FROM characters")


def resolve_skill(db,actor,skill,base_skills):
    profile=db.execute("SELECT a.archetype,p.xp FROM actor_classes a JOIN progression p ON p.actor=a.actor WHERE a.actor=?",(actor,)).fetchone()
    if profile is None:
        if skill not in base_skills:
            raise ValueError("fixture skill unavailable")
        return base_skills[skill]
    cls,xp=profile
    level=level_for(xp)
    if skill=="strike":
        damage,radius,cooldown=base_skills[skill]
    else:
        rule=CLASS_SKILLS.get(skill)
        if rule is None or rule[0]!=cls or level<rule[1]:
            raise ValueError("skill unavailable to class or level")
        damage,radius,cooldown=rule[2:]
    row=db.execute("SELECT g.kind,i.owner FROM equipped_weapon e JOIN gear_traits g ON g.item=e.item JOIN items i ON i.id=e.item WHERE e.actor=?",(actor,)).fetchone()
    if row:
        kind,owner=row
        rule=GEAR.get(kind)
        if owner!=actor or rule is None or rule[0]!=cls or level<rule[1]:
            raise ValueError("invalid equipped item")
        damage+=rule[2]
    return damage,radius,cooldown


def equip(db,actor,command,item):
    if not all(isinstance(s,str) and 0<len(s)<=128 for s in (actor,command,item)):
        raise ValueError("invalid identifiers")
    db.execute("BEGIN IMMEDIATE")
    try:
        prior=db.execute("SELECT item FROM equip_receipts WHERE actor=? AND command=?",(actor,command)).fetchone()
        if prior:
            if prior!=(item,):
                raise ValueError("command conflict")
        else:
            profile=db.execute("SELECT a.archetype,p.xp FROM actor_classes a JOIN progression p ON p.actor=a.actor WHERE a.actor=?",(actor,)).fetchone()
            gear=db.execute("SELECT g.kind,i.owner FROM gear_traits g JOIN items i ON i.id=g.item WHERE g.item=?",(item,)).fetchone()
            if profile is None or gear is None or gear[1]!=actor:
                raise ValueError("unknown or unowned equipment")
            rule=GEAR.get(gear[0])
            if rule is None or rule[0]!=profile[0] or level_for(profile[1])<rule[1]:
                raise ValueError("class or level restriction")
            if db.execute("SELECT 1 FROM listings WHERE item=? AND state='open'",(item,)).fetchone():
                raise ValueError("listed equipment")
            db.execute("INSERT INTO equipped_weapon VALUES (?,?) ON CONFLICT(actor) DO UPDATE SET item=excluded.item",(actor,item))
            db.execute("INSERT INTO equip_receipts VALUES (?,?,?)",(actor,command,item))
        db.execute("COMMIT")
        return item
    except BaseException:
        db.execute("ROLLBACK")
        raise
