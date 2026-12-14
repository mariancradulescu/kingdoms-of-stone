"""Conserve source kill pools; emit complete neutral candidates with zero effective rarity.
No protected client access, execution of source programs or automatic activation.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tomllib
import zipfile

from .convert_source_drops import groups
from .convert_source_shops import rows, integer, indexed

ROLL_RANGE = 4_000_000
MAX_WEIGHT = 2**31 - 1


def effective_rarity(mob, monster, item, raw):
    """Recovered SetDropRarePct semantics for the 2.12 snapshot.

    This is not a general Metin2 version claim or an attribute generator.
    """
    raw = min(100, max(0, raw))
    kind, rank = integer(monster, 'type'), integer(monster, 'rank')
    value = max(raw, 30) if kind == 2 else max(raw, 100) if rank >= 4 else 0
    if 191 <= mob <= 194:
        value = max(raw, 25)
    elif 491 <= mob <= 494 or mob in (681, 781, 782, 1181, 1182, 2181, 2182, 2281, 2282, 2381, 2382):
        value = max(raw, 100)
    if integer(item, 'type') == 2:
        value = max(raw, value * (80 if integer(item, 'subtype') in (0, 1, 2) else 50) // 100)
    return value


def convert(data, world):
    items = indexed(rows(world, 'item_proto'), 'vnum')
    mobs = indexed(rows(world, 'mob_proto'), 'vnum')
    pools = [g for g in groups(data) if g['fields'].get(b'type') == b'kill']
    identities = Counter(int(g['fields'][b'mob']) for g in pools)
    accepted, deferred, disabled = [], [], []
    for g in pools:
        fields = g['fields']
        mob = int(fields[b'mob'])
        kills = int(fields.get(b'kill_drop', b'-1'))
        count = len(g['rows'])
        reason = None
        entries = []
        # The source skips kill_drop=0 before constructing any pool.
        if set(fields) != {b'mob', b'type', b'kill_drop'}:
            reason = 'unsupported_group_fields'
        elif kills == 0:
            disabled.append({'line': g['line'], 'mob': mob, 'rows': count})
            continue
        elif identities[mob] != 1:
            reason = 'duplicate_mob_pool'
        elif not 1 <= kills <= ROLL_RANGE or not 1 <= count <= 255:
            reason = 'unsupported_gate_or_size'
        elif mob not in mobs or integer(mobs[mob], 'type') == 1:
            reason = 'missing_or_npc_mob'
        elif [int(r[0]) for _, r in g['rows']] != list(range(1, count+1)):
            reason = 'ambiguous_source_numbering'
        else:
            for _, r in g['rows']:
                if len(r) != 5 or any(not x.isdigit() for x in r[1:]):
                    reason = 'unsupported_row_fields'
                    break
                item, amount, weight, rare = map(int, r[1:])
                proto = items.get(item)
                if not 1 < item <= 0xffffffff or proto is None:
                    reason = 'missing_or_invalid_item'
                    break
                if not 1 <= amount <= 200 or (amount > 1 and (not integer(proto, 'flag') & 4 or amount > integer(proto, 'stack'))):
                    reason = 'unsupported_stack'
                    break
                if not 1 <= weight <= MAX_WEIGHT:
                    reason = 'invalid_weight'
                    break
                if effective_rarity(mob, mobs[mob], proto, rare) != 0:
                    reason = 'effective_rarity_requires_native_support'
                    break
                entries.append({'item': item, 'count': amount, 'weight': weight, 'source_raw_rarity': rare})
            if reason is None and sum(x['weight'] for x in entries) > MAX_WEIGHT:
                reason = 'weight_sum_overflow'
        if reason:
            deferred.append({'line': g['line'], 'mob': mob, 'rows': count, 'reason': reason})
        else:
            accepted.append({'monster': mob, 'kills': kills, 'threshold': ROLL_RANGE//kills, 'entries': entries})
    n = sum(len(g['rows']) for g in pools)
    candidate_rows = sum(len(g['entries']) for g in accepted)
    if n != candidate_rows + sum(g['rows'] for g in deferred+disabled):
        raise RuntimeError('weighted source row conservation failed')
    text = 'format = 1\n'
    expected = []
    for g in accepted:
        for entry in g['entries']:
            row = {'monster': g['monster'], 'item': entry['item'], 'count': entry['count'], 'chance': 0,
                   'kill_per_drop': g['kills'], 'kill_weight': entry['weight']}
            text += '\n[[drop]]\n' + ''.join(f'{k} = {v}\n' for k,v in row.items())
            expected.append(row)
    if tomllib.loads(text).get('drop', []) != expected:
        raise RuntimeError('weighted candidate readback mismatch')
    return text, {'source_groups': len(pools), 'source_rows': n, 'candidate_groups': len(accepted),
                  'candidate_rows': candidate_rows,
                  'candidate_raw_nonzero_rarity_reset_rows': sum(e['source_raw_rarity']>0 for g in accepted for e in g['entries']),
                  'disabled_groups': len(disabled),
                  'disabled_rows': sum(g['rows'] for g in disabled), 'deferred_groups': len(deferred),
                  'deferred_rows': sum(g['rows'] for g in deferred),
                  'deferred_reasons': dict(Counter(g['reason'] for g in deferred)),
                  'deferred': deferred, 'disabled': disabled,
                  'neutral_delta_percent': 100, 'source_roll_range': ROLL_RANGE,
                  'one_weighted_selection_per_successful_pool': True,
                  'dynamic_rates_conserved': False, 'rarity_effects_conserved': False, 'item_instance_generation_verified': False,
                  'native_validated': False, 'runtime_verified': False, 'product_balance_verified': False}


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
    with Path(archive).open('rb') as f:
        report['archive_sha256'] = hashlib.file_digest(f, 'sha256').hexdigest()
    report['source_sha256'] = hashlib.sha256(data).hexdigest()
    report['world_sha256'] = hashlib.sha256(world).hexdigest()
    report['candidate_sha256'] = hashlib.sha256(text.encode()).hexdigest()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out/'weighted-drops.toml').write_text(text, encoding='utf-8')
    (out/'receipt.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    print(json.dumps({k:v for k,v in run(a.archive,a.out).items() if k not in ('deferred','disabled')}))
