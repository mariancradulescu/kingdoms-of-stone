"""Original party experience allocation rule experiment, not reference parity.

Trusted server supplies eligible members and base pool. Integer arithmetic
conserves the pool. Personal bonuses, where configured, are separate credits.
"""
from dataclasses import dataclass

MAX_XP=10**12
MAX_MEMBERS=64


@dataclass(frozen=True)
class Member:
    id: str
    level: int
    eligible: bool=True
    personal_bonus_bp: int=0


def allocate(pool, members, mode="equal"):
    if type(pool) is not int or not 0<=pool<=MAX_XP or mode not in ("equal","level"):
        raise ValueError("invalid pool or mode")
    if len(members)>MAX_MEMBERS:
        raise ValueError("too many members")
    ids=set()
    eligible=[]
    for m in members:
        if not isinstance(m,Member) or not isinstance(m.id,str) or not 0<len(m.id)<=128 or m.id in ids:
            raise ValueError("invalid or duplicate member")
        if type(m.level) is not int or not 1<=m.level<=10000 or type(m.eligible) is not bool or type(m.personal_bonus_bp) is not int or not 0<=m.personal_bonus_bp<=10000:
            raise ValueError("invalid member attributes")
        ids.add(m.id)
        if m.eligible:
            eligible.append(m)
    if not eligible:
        if pool:
            raise ValueError("positive pool without eligible recipients")
        return {}
    weights={m.id:1 if mode=="equal" else m.level for m in eligible}
    total=sum(weights.values())
    base={k:pool*w//total for k,w in weights.items()}
    ranked=sorted(weights,key=lambda k:(-(pool*weights[k]%total),k))
    for k in ranked[:pool-sum(base.values())]:
        base[k]+=1
    return {m.id:(base[m.id],base[m.id]*m.personal_bonus_bp//10000) for m in sorted(eligible,key=lambda m:m.id)}
