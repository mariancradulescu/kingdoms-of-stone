"""Read the explicit MT2009 global refinement overlay; never execute SQL."""
import re
from collections import defaultdict, Counter
from .convert_source_shops import integer

RECIPE_COLS = ('id', *(k for i in range(5) for k in (f'vnum{i}', f'count{i}')), 'cost', 'src_vnum', 'result_vnum', 'prob')


def literals(data, table, columns, ending, ignore=False):
    start = ('INSERT '+('IGNORE ' if ignore else '')+'INTO '+table+' ('+','.join(columns)+') VALUES').encode()
    if data.count(start) != 1:
        raise ValueError('missing or ambiguous overlay table '+table)
    payload = data.split(start,1)[1].split(ending,1)
    if len(payload) != 2:
        raise ValueError('missing overlay boundary '+table)
    body = payload[0].strip()
    row = rb'\(\d+(?:,\d+){'+str(len(columns)-1).encode()+rb'}\)'
    if not re.fullmatch(row+rb'(?:,\s*'+row+rb')*',body):
        raise ValueError('nonliteral overlay rows '+table)
    return [tuple(map(int,m[1:-1].split(b','))) for m in re.findall(row,body)]


def apply_overlay(data, recipes, items):
    # Inputs are copied; the baseline is independently reproducible.
    raw = literals(data,'world.refine_proto',RECIPE_COLS,b'ON DUPLICATE KEY UPDATE')
    steps = literals(data,'tmp_refine_global',('src','res','rid','tr'),b';')
    material_rows = literals(data,'tmp_refine_global_mat',('rid','vnum'),b';',True)
    overlay = {r[0]:dict(zip(RECIPE_COLS,(str(v).encode() for v in r))) for r in raw}
    if len(overlay)!=len(raw) or any(not 40000<=k<=49999 for k in overlay) or overlay.keys() & recipes.keys():
        raise ValueError('duplicate or conflicting overlay recipe identities')
    if len({s[0] for s in steps})!=len(steps) or len(set(material_rows))!=len(material_rows):
        raise ValueError('duplicate overlay step or material')
    materials=defaultdict(set)
    for rid,vnum in material_rows:
        if rid not in overlay or not vnum: raise ValueError('invalid overlay material identity')
        materials[rid].add(vnum)
    for rid,r in overlay.items():
        if {integer(r,f'vnum{i}') for i in range(5)}-{0} != materials[rid]:
            raise ValueError('overlay material index does not match recipe')
    updated=dict(items); selected=[]; deferred=[]
    for src,res,rid,tr in steps:
        if not src or not res or rid not in overlay or tr not in (0,1):
            raise ValueError('invalid overlay transition')
        reasons=[]
        if src not in items: reasons.append('missing_source')
        if res not in items: reasons.append('missing_target')
        if materials[rid]-items.keys(): reasons.append('missing_material')
        if src in items and not (integer(items[src],'refined_vnum')==res or (tr==1 and integer(items[src],'refined_vnum')==0)):
            reasons.append('target_guard')
        record={'item':src,'target':res,'set':rid,'transition_flag':tr}
        if reasons:
            deferred.append({**record,'reasons':reasons}); continue
        selected.append(record)
        updated[src]={**items[src],'refined_vnum':str(res).encode(),'refine_set':str(rid).encode()}
    used={s['set'] for s in selected}
    combined={**recipes,**{rid:overlay[rid] for rid in used}}
    report={'source_overlay_recipes':len(raw),'source_overlay_steps':len(steps),
            'source_overlay_material_rows':len(material_rows),'selected_steps':len(selected),
            'selected_recipes':len(used),'deferred_steps':deferred,
            'deferred_reason_counts':dict(Counter(reason for r in deferred for reason in r['reasons'])),
            'selected_step_rows':selected,'unused_overlay_recipe_ids':sorted(overlay.keys()-used),
            'policy':'explicit_mt2009_global_overlay_on_supplied_snapshot'}
    return combined,updated,report
