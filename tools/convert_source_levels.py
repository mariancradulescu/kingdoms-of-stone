#!/usr/bin/env python3
"""Convert the recovered MT2009 2.12.0 database experience table.
Never execute SQL, infer missing levels, or adopt panel display values.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tomllib
import zipfile

from .convert_source_shops import rows, integer, indexed

CHANNEL = re.compile(r'/src/serverfiles/chs/ch[0-9]+/CONFIG$')
CAP = re.compile(rb'(?m)^\s*MAX_LEVEL\s*:\s*([0-9]+)\s*$')


def convert(database, configs):
    if not configs:
        raise ValueError('no source channel configuration')
    caps = []
    for config in configs:
        matches = CAP.findall(config)
        if len(matches) != 1:
            raise ValueError('missing or ambiguous channel level cap')
        caps.append(int(matches[0]))
    cap = caps[0]
    if not 2 <= cap <= 255 or any(x != cap for x in caps):
        raise ValueError('conflicting or unrepresentable source level cap')
    table = indexed(rows(database, 'exp_table'), 'level')
    values = {level: integer(row, 'exp') for level, row in table.items()}
    if any(not 1 <= level <= 255 or not 1 <= value <= 0xffffffff
           for level, value in values.items()):
        raise ValueError('unrepresentable source level or experience')
    if not set(range(1, cap)).issubset(values):
        raise ValueError('missing source experience level')
    projected = [{'level': level, 'experience': values[level]} for level in range(1, cap)]
    text = 'format = 1\n' + ''.join(
        f'\n[[level]]\nlevel = {row["level"]}\nexperience = {row["experience"]}\n'
        for row in projected)
    if tomllib.loads(text)['level'] != projected:
        raise RuntimeError('experience serialization mismatch')
    report = {'source_rows': len(values), 'source_channel_count': len(caps),
              'source_max_level': cap, 'candidate_levels': len(projected),
              'deferred_at_or_above_cap': sorted(level for level in values if level >= cap),
              'candidate_above_signed_32bit': sum(r['experience'] > 0x7fffffff for r in projected),
              'native_content_validated': False, 'runtime_verified': False,
              'reference_version_verified': False, 'source_rights_verified': False}
    return text, report, values


def run(archive, out):
    with zipfile.ZipFile(archive) as z:
        names = [n for n in z.namelist() if n.endswith('/dumps/common.sql')]
        if len(names) != 1 or z.getinfo(names[0]).file_size > 32*1024**2:
            raise ValueError('expected one bounded common SQL snapshot')
        database = z.read(names[0])
        configs = [n for n in z.namelist() if CHANNEL.search(n)]
        if len(configs) != len(set(configs)) or len(configs) > 1024:
            raise ValueError('invalid channel configuration population')
        if any(z.getinfo(n).file_size > 1024**2 for n in configs):
            raise ValueError('channel configuration too large')
        text, report, values = convert(database, [z.read(n) for n in configs])
        panel = [n for n in z.namelist() if n.endswith('/static/exp_levels.json')]
        if len(panel) == 1 and z.getinfo(panel[0]).file_size <= 1024**2:
            shown = json.loads(z.read(panel[0]))
            if isinstance(shown, list):
                report['panel_comparable_rows'] = sum(level < len(shown) for level in values)
                report['panel_differing_rows'] = sum(level < len(shown) and shown[level] != exp
                                                     for level, exp in values.items())
    report['database_sha256'] = hashlib.sha256(database).hexdigest()
    with Path(archive).open('rb') as f:
        report['archive_sha256'] = hashlib.file_digest(f, 'sha256').hexdigest()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out/'operator').mkdir()
    (out/'operator'/'levels.toml').write_text(text, encoding='utf-8')
    (out/'receipt.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.archive, args.out), sort_keys=True))
