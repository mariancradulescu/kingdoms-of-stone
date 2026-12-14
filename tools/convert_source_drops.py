"""Convert independent and level-conditioned drop rolls from recovered source.
No protected client access, SQL execution, or activation of candidate tables.
"""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import struct
import tomllib
import zipfile

from .convert_source_shops import rows, integer, indexed


def groups(data):
    result = []
    g = None
    opened = False
    for line, raw in enumerate(data.splitlines(), 1):
        tokens = raw.split(b'--', 1)[0].split()
        if not tokens or tokens[0].startswith(b'//'):
            continue
        key = tokens[0].lower()
        if key == b'group' and len(tokens) == 2 and g is None:
            g = {'line': line, 'fields': {}, 'rows': []}
            opened = False
        elif tokens == [b'{'] and g is not None and not opened:
            opened = True
        elif tokens == [b'}'] and g is not None and opened:
            result.append(g)
            g = None
        elif g is not None and opened and key.isdigit():
            g['rows'].append((line, tokens))
        elif g is not None and opened and key in (b'mob', b'type', b'kill_drop', b'level_limit') and len(tokens) == 2 and key not in g['fields']:
            g['fields'][key] = tokens[1]
        else:
            raise ValueError(f'unknown or ambiguous source syntax at {line}')
    if g is not None:
        raise ValueError('unfinished group')
    return result


def f32(n):
    return struct.unpack('<f', struct.pack('<f', n))[0]


def convert(data, world):
    items = indexed(rows(world, 'item_proto'), 'vnum')
    mobs = indexed(rows(world, 'mob_proto'), 'vnum')
    accepted, deferred = [], []
    population = groups(data)
    kinds = Counter()
    seen_limit = set()
    for g in population:
        fields = g['fields']
        if not {b'mob', b'type'} <= fields.keys():
            raise ValueError('missing group identity/type')
        mob, kind = int(fields[b'mob']), fields[b'type'].decode('ascii')
        numbers = [int(r[0]) for _, r in g['rows']]
        ambiguous = sorted(numbers) != list(range(1, len(numbers)+1)) or len(numbers) > 255
        limit = kind == 'limit'
        duplicate_limit = limit and mob in seen_limit
        if limit:
            seen_limit.add(mob)
        minimum = int(fields.get(b'level_limit', b'0')) if limit else 0
        for line, r in g['rows']:
            kinds[kind] += 1
            reason = None
            if ambiguous:
                reason = 'ambiguous_source_numbering'
            elif duplicate_limit:
                reason = 'duplicate_limit_group'
            elif kind not in ('drop', 'limit'):
                reason = 'non_independent_' + kind
            elif limit and (set(fields) != {b'mob', b'type', b'level_limit'} or len(r) != 4 or not 1 <= minimum <= 255):
                reason = 'unsupported_limit_fields'
            elif not limit and (set(fields) != {b'mob', b'type'} or len(r) not in (4, 5)):
                reason = 'unsupported_fields'
            elif not r[1].isdigit():
                reason = 'special_group_or_non_numeric_item'
            else:
                item, count = int(r[1]), int(r[2])
                proto = items.get(item)
                if mob not in mobs or integer(mobs[mob], 'type') == 1:
                    reason = 'missing_or_npc_mob'
                elif not 1 < item <= 0xffffffff or proto is None:
                    reason = 'missing_or_invalid_item'
                elif not 1 <= count <= 200 or (count > 1 and (not integer(proto,'flag') & 4 or count > integer(proto,'stack'))):
                    reason = 'unsupported_stack'
                else:
                    # Snapshot uses f32 multiplication then integer truncation.
                    # Neutral delta=100 and rand_range=4,000,000; native rolls
                    # in ppm. Only exactly representable probabilities qualify.
                    threshold = int(f32(f32(float(r[3])) * 10000.0))
                    denominator = 1000000 if limit else 4000000
                    divisor = denominator // 1000000
                    if not 0 < threshold <= denominator or threshold % divisor:
                        reason = 'probability_not_exact_native_ppm'
                    else:
                        accepted.append({'monster': mob, 'item': item, 'count': count, 'ppm': threshold//divisor, 'minimum': minimum})
            if reason:
                deferred.append({'line': line, 'mob': mob, 'reason': reason})
    if len(accepted)+len(deferred) != sum(kinds.values()):
        raise RuntimeError('drop row conservation failed')
    text = 'format = 1\n'
    for r in accepted:
        text += '\n[[drop]]\nmonster = {monster}\nitem = {item}\ncount = {count}\n'.format(**r)
        text += 'chance = ' + format(Decimal(r['ppm'])/10000, 'f') + '\n'
        if r['minimum']:
            text += f"min_killer_level = {r['minimum']}\n"
    parsed = tomllib.loads(text).get('drop', [])
    if len(parsed) != len(accepted) or any((round(r['chance']*10000), r.get('min_killer_level', 0)) != (a['ppm'], a['minimum']) for r,a in zip(parsed,accepted)):
        raise RuntimeError('native candidate roundtrip mismatch')
    return text, {'source_groups':len(population), 'source_rows':sum(kinds.values()),
                  'source_kinds':dict(kinds), 'candidate_rows':len(accepted),
                  'level_limited_candidate_rows':sum(bool(r['minimum']) for r in accepted),
                  'deferred_counts':dict(Counter(r['reason'] for r in deferred)),
                  'deferred':deferred, 'neutral_delta_percent':100, 'source_roll_range':4000000, 'level_roll_range':1000000,
                  'native_validated':False,'runtime_verified':False,
                  'dynamic_rates_conserved':False,'product_balance_verified':False}


def run(archive, out):
    with zipfile.ZipFile(archive) as z:
        def read(suffix, limit):
            names = [n for n in z.namelist() if n.endswith(suffix)]
            if len(names) != 1 or z.getinfo(names[0]).file_size > limit:
                raise ValueError('ambiguous or oversized source input')
            return z.read(names[0])
        data = read('/poland/mob_drop_item.txt', 8*1024**2)
        world = read('/dumps/world.sql', 64*1024**2)
    text, report = convert(data, world)
    report['source_sha256'] = hashlib.sha256(data).hexdigest()
    report['world_sha256'] = hashlib.sha256(world).hexdigest()
    with Path(archive).open('rb') as f:
        report['archive_sha256'] = hashlib.file_digest(f, 'sha256').hexdigest()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out/'operator').mkdir()
    (out/'operator'/'drops.toml').write_text(text, encoding='utf-8')
    (out/'receipt.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    print(json.dumps({k:v for k,v in run(a.archive,a.out).items() if k != 'deferred'}))
