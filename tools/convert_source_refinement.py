#!/usr/bin/env python3
"""Reuse recovered MT2009 refinement recipes in the native operator schema.
Base recipes only: no smith routing, scroll bonuses or live migration execution.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import zipfile

from .convert_source_shops import rows, integer, indexed
from .refine_overlay import apply_overlay


def convert(data):
    recipes=indexed(rows(data,'refine_proto'),'id')
    items=indexed(rows(data,'item_proto'),'vnum')
    return convert_tables(recipes,items)


def convert_tables(recipes,items):
    accepted=[]; rejected=[]
    for number,r in sorted(recipes.items()):
        reasons=set()
        price,prob=(integer(r,k) for k in ('cost','prob'))
        if not 1<=number<=65535: reasons.add('set_width')
        if not 1<=prob<=100: reasons.add('probability')
        if not 0<=price<=2_000_000_000: reasons.add('cost')
        if integer(r,'src_vnum') or integer(r,'result_vnum'):
            reasons.add('unexpected_explicit_transition')
        materials=[]; seen=set(); terminated=False
        for i in range(5):
            item,count=(integer(r,k) for k in (f'vnum{i}',f'count{i}'))
            # InitializeRefineTable stops at the first zero material identity.
            if item==0:
                terminated=True
                if count: reasons.add('orphan_count')
                continue
            if terminated:
                reasons.add('material_after_terminator')
                continue
            if item in seen: reasons.add('duplicate_material')
            seen.add(item)
            proto=items.get(item)
            if proto is None or item<=1 or item>0xffffffff:
                reasons.add('material_identity')
            elif not 1<=count<=200 or (count>1 and
                 (not integer(proto,'flag')&4 or count>integer(proto,'stack'))):
                reasons.add('material_count')
            materials.append({'item':item,'count':count})
        if len(materials)>4: reasons.add('native_material_limit')
        if reasons:
            rejected.append({'set':number,'reasons':sorted(reasons)})
        else:
            accepted.append({'set':number,'chance':prob,'gold':price,'items':materials})
    valid={r['set'] for r in accepted}
    transitions=[]; exceptions=[]
    for vnum,r in sorted(items.items()):
        target,recipe=(integer(r,k) for k in ('refined_vnum','refine_set'))
        if not target and not recipe: continue
        row={'item':vnum,'target':target,'set':recipe}
        reasons=[]
        if not target: reasons.append('no_target')
        elif target not in items: reasons.append('missing_target')
        if not recipe: reasons.append('no_set')
        elif recipe not in recipes: reasons.append('missing_set')
        elif recipe not in valid: reasons.append('deferred_set')
        if reasons: exceptions.append({**row,'reasons':reasons})
        else: transitions.append(row)
    if len(accepted)+len(rejected)!=len(recipes):
        raise RuntimeError('refinement row conservation failed')
    report={'source_recipe_count':len(recipes),'source_item_count':len(items),
            'candidate_recipes':len(accepted),'deferred_recipes':rejected,
            'candidate_transitions':len(transitions),'transition_exceptions':exceptions,
            'transition_reason_counts':dict(Counter(reason for r in exceptions for reason in r['reasons'])),
            'base_recipes_only':True,'native_runtime_verified':False,
            'complete_current_release':False}
    return accepted,transitions,report


def run(archive,out,global_update=None):
    with zipfile.ZipFile(archive) as z:
        names=[n for n in z.namelist() if n.endswith('/dumps/world.sql')]
        if len(names)!=1: raise ValueError('expected exactly one world snapshot')
        info=z.getinfo(names[0])
        if info.file_size>64*1024**2: raise ValueError('world snapshot too large')
        data=z.read(info)
    if global_update is None:
        recipes,transitions,report=convert(data)
    else:
        with zipfile.ZipFile(global_update) as z:
            names=[n for n in z.namelist() if n.endswith('/refine_global_2x.sql')]
            if len(names)!=1: raise ValueError('expected exactly one global refinement overlay')
            if z.getinfo(names[0]).file_size>8*1024**2: raise ValueError('overlay too large')
            overlay=z.read(names[0])
        base_recipes=indexed(rows(data,'refine_proto'),'id')
        base_items=indexed(rows(data,'item_proto'),'vnum')
        combined,updated,delta=apply_overlay(overlay,base_recipes,base_items)
        recipes,transitions,report=convert_tables(combined,updated)
        valid={(r['item'],r['target'],r['set']) for r in transitions}
        delta['native_candidate_steps']=sum((r['item'],r['target'],r['set']) in valid
                                            for r in delta['selected_step_rows'])
        delta['overlay_sha256']=hashlib.sha256(overlay).hexdigest()
        with Path(global_update).open('rb') as f:
            delta['update_archive_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
        report['base_recipes_only']=False
        report['global_overlay']=delta
    report['world_sha256']=hashlib.sha256(data).hexdigest()
    with Path(archive).open('rb') as f:
        report['archive_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
    out=Path(out); out.mkdir(parents=True,exist_ok=False)
    operator=out/'operator'; operator.mkdir()
    text='format = 1\n'
    for r in recipes:
        text+=f"\n[[set]]\nset = {r['set']}\nchance = {r['chance']}\ngold = {r['gold']}\n"
        text+='items = ['+', '.join("{ item = %d, count = %d }"%(m['item'],m['count']) for m in r['items'])+']\n'
    (operator/'upgrades.toml').write_text(text,encoding='utf-8')
    (out/'transitions.json').write_text(json.dumps(transitions,indent=2)+'\n',encoding='utf-8')
    (out/'receipt.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--global-update',type=Path,help='explicit separate global-mode update ZIP; never inferred')
    a=p.parse_args()
    report=run(a.archive,a.out,a.global_update)
    summary={k:v for k,v in report.items() if k not in ('deferred_recipes','transition_exceptions','global_overlay')}
    if 'global_overlay' in report:
        summary['global_overlay']={k:v for k,v in report['global_overlay'].items() if not isinstance(v,list)}
    print(json.dumps(summary))
