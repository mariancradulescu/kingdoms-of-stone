#!/usr/bin/env python3
"""Convert explicit MT2009 2.12 world snapshot standard NPC shop candidates.
No SQL execution, no application of migrations, no guessed dynamic prices.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import zipfile

TABLES = ('shop', 'shop_item', 'item_proto', 'mob_proto')
TOKEN = re.compile(rb"\s*(?:(?P<string>'(?:[^'\\]|\\.|'')*')|(?P<number>[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|(?P<null>NULL)|(?P<punct>[(),;]))", re.S)


def rows(data, table):
    name = re.escape(table.encode('ascii'))
    schema = re.search(rb'(?m)^CREATE TABLE '+bytes([96])+name+bytes([96])+rb' \(\r?\n(.*?)\r?\n\) ENGINE=', data, re.S)
    if not schema:
        raise ValueError(f'missing schema {table}')
    cols = [m.decode('ascii') for m in re.findall(rb'(?m)^\s*'+bytes([96])+rb'([^'+bytes([96])+rb']+)'+bytes([96])+rb' ', schema[1])]
    if not cols or len(cols) != len(set(cols)):
        raise ValueError(f'invalid schema {table}')
    quoted = bytes([96])+name+bytes([96])
    inserts = list(re.finditer(rb'(?m)^INSERT INTO '+quoted+rb' VALUES\s*', data))
    all_inserts = list(re.finditer(rb'(?im)^INSERT\s+(?:IGNORE\s+)?INTO\s+'+quoted+rb'(?=\s|\()', data))
    if not inserts or len(inserts) != len(all_inserts):
        raise ValueError(f'unsupported insert syntax {table}')
    result = []
    for match in inserts:
        pos=match.end()
        def take():
            nonlocal pos
            tok=TOKEN.match(data,pos)
            if not tok:
                raise ValueError(f'invalid literal in {table} at {pos}')
            pos=tok.end()
            return tok.lastgroup,tok[tok.lastgroup]
        while True:
            if take()!=('punct',b'('): raise ValueError('expected tuple')
            values=[]
            for i in range(len(cols)):
                typ,val=take()
                if typ=='punct': raise ValueError('expected literal')
                values.append(val)
                if take()!=('punct',b')' if i==len(cols)-1 else b','):
                    raise ValueError(f'column mismatch {table}')
            result.append(dict(zip(cols,values)))
            typ,end=take()
            if (typ,end)==('punct',b';'): break
            if (typ,end)!=('punct',b','): raise ValueError('expected row separator')
    return result


def integer(row,field):
    raw=row[field]
    if not re.fullmatch(rb'[+-]?\d+',raw): raise ValueError(f'noninteger {field}')
    return int(raw)


def indexed(records,field):
    result={}
    for row in records:
        key=integer(row,field)
        if key in result: raise ValueError(f'duplicate identity {field}={key}')
        result[key]=row
    return result


def convert(data):
    tables={name:rows(data,name) for name in TABLES}
    shops=indexed(tables['shop'],'vnum')
    items=indexed(tables['item_proto'],'vnum')
    mobs=indexed(tables['mob_proto'],'vnum')
    goods=defaultdict(list)
    seen=set()
    for r in tables['shop_item']:
        key=tuple(integer(r,k) for k in ('shop_vnum','item_vnum','count'))
        if key in seen: raise ValueError('duplicate shop good')
        seen.add(key); goods[key[0]].append(key[1:])
    npc_shops=Counter(integer(r,'npc_vnum') for r in shops.values())
    result=[]; deferred=[]
    for sid,shop in shops.items():
        npc=integer(shop,'npc_vnum'); entries=goods.pop(sid,[])
        reasons=set(); candidate=[]; occupied=set()
        if npc<=0: reasons.add('no_direct_npc')
        elif npc not in mobs or integer(mobs[npc],'type')!=1: reasons.add('npc_identity_not_qualified')
        if npc>0 and npc_shops[npc]>1: reasons.add('multiple_shops_for_npc')
        if not entries: reasons.add('empty_shop')
        for item,count in entries:
            if item<=1 or item>0xffffffff:
                reasons.add('item_identity_not_representable'); continue
            proto=items.get(item)
            if proto is None:
                reasons.add('missing_item'); continue
            size,flag,gold,stack=(integer(proto,k) for k in ('size','flag','gold','stack'))
            if not 1<=count<=200 or (count>1 and (not flag&4 or count>stack)):
                reasons.add('count_not_representable')
            if not 1<=size<=8:
                reasons.add('size_not_representable'); continue
            # Source CShop::SetShopItems base price: dwGold, not shop_buy_price.
            if gold<0: reasons.add('negative_gold'); continue
            price=(count if gold==0 else count//gold) if flag&8 else gold*count
            if not 0<=price<=2_000_000_000: reasons.add('price_not_representable')
            # Native shop uses a 5x8 grid. Reject entire shop on overflow.
            position=next((x for x in range(40) if x//5+size<=8 and all(x+5*j not in occupied for j in range(size))),None)
            if position is None: reasons.add('native_shop_grid_overflow')
            else: occupied.update(position+5*j for j in range(size))
            candidate.append({'npc':npc,'item':item,'count':count,'price':price})
        if reasons:
            deferred.append({'shop':sid,'npc':npc,'goods':len(entries),'reasons':sorted(reasons)})
        else: result.append({'shop':sid,'npc':npc,'goods':candidate})
    for sid,entries in goods.items(): deferred.append({'shop':sid,'npc':None,'goods':len(entries),'reasons':['missing_shop']})
    if sum(len(r['goods']) for r in result)+sum(r['goods'] for r in deferred)!=len(tables['shop_item']):
        raise RuntimeError('shop row conservation failed')
    return result,{'source_rows':{k:len(v) for k,v in tables.items()},'candidate_shops':len(result),'candidate_goods':sum(len(r['goods']) for r in result),'deferred':deferred,'base_prices_only':True,'native_runtime_verified':False,'complete_current_release':False}


def run(archive,out):
    with zipfile.ZipFile(archive) as z:
        names=[n for n in z.namelist() if n.endswith('/dumps/world.sql')]
        if len(names)!=1: raise ValueError('expected exactly one world snapshot')
        info=z.getinfo(names[0])
        if info.file_size>64*1024**2: raise ValueError('world snapshot too large')
        data=z.read(info)
    result,report=convert(data)
    report['world_sha256']=hashlib.sha256(data).hexdigest()
    with Path(archive).open('rb') as f:
        report['archive_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
    out=Path(out); out.mkdir(parents=True,exist_ok=False)
    # Deliberately separate candidate from a validated operator supplement.
    text='format = 1\n'
    for shop in result:
        for good in shop['goods']:
            text+='\n[[good]]\n'+''.join(f'{k} = {v}\n' for k,v in good.items())
    (out/'operator').mkdir()
    (out/'operator'/'shops.toml').write_text(text,encoding='utf-8')
    (out/'receipt.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--archive',type=Path,required=True); p.add_argument('--out',type=Path,required=True)
    a=p.parse_args(); r=run(a.archive,a.out); print(json.dumps({k:v for k,v in r.items() if k!='deferred'}))
