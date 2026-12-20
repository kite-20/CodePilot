"""Post-run M4.2 scorer. No oracle access in m42.flow, m42.context or m42.worker."""
import argparse
import json
from collections import Counter
from itertools import combinations

import audit42
from benchmark.audit import catalog, materials, write
from benchmark.metrics import hit, rate, stages
from cases import digest,load_case
from m2.ollama import prompt, schema
from m3.policy import verdict
from m3.store import TERMINAL
from m42.context import allowed,projection
from m42.run import DIR, HOLD, RESULTS, folder_for,inputs,read,verify_lock

ARMS='ABCD'
OLD=RESULTS/'m41-20261219T103305Z-463ce992'


def require(ok,reason):
    if not ok:raise ValueError(reason)


def measure_location(case,loc,arm,gold):
    def root(r):
        return r['file']==f"fixtures/{case.name}/{gold['file']}" and r['method']==gold['method']
    rank=hit(case.name,loc['candidates'],gold)
    recalled=any(root(r) for r in loc['pool'])
    req,selection=projection(case,loc,arm)
    require(loc['selection'][arm]==selection,'nonreproducible selection')
    choices=[] if 'stop' in selection else list(req.targets)
    by_method={r['method']:r for r in (loc['candidates'] if arm in 'AB' else loc['pool'])}
    legal=[t for t in choices if allowed(case,by_method[t.method])]
    target=any(root(by_method[t.method]) and t.before==gold['before'] for t in legal)
    return {'rank':rank,'recalled':recalled,'pool_size':len(loc['pool']),
            'miss':None if rank else 'rerank_cut' if recalled else 'not_recalled',
            'top1':rank==1,'top3':bool(rank),'rr':1/rank if rank else 0,
            'targets':len(choices),'invalid':len(choices)-len(legal),'target_hit':target,
            'location_ms':loc['elapsed_ms'],'read_only':len(selection['read_only']),
            'dropped':selection['omitted'],'first_prompt_bytes':selection['bytes']}


def verify_task(t,case,arm,run,loc):
    if t['state']=='unsupported':
        require(not t['accepted'] and 'attempts' not in t,'unsupported execution')
        return
    require(t['state'] in TERMINAL and t['fixture']==case.name and t['arm']==arm,'incomplete or wrong task')
    require(t['task_id']==run['ids'][f'{case.name}.{arm}'],'wrong ledger')
    require(t['strategy']==run['version'] and t['limits']==run['config']['limits'],'strategy/budget drift')
    require(t['location']['candidates']==loc['candidates'] and t['location']['pool']==loc['pool'],'static and live differ')
    require(t['events'][-1]['usage']==t['usage'] and len(t['events'])==t['rev'],'inconsistent events')
    if t['accepted']:require(verdict(t)=='accepted','missing evidence')
    previous=[];feedback='';calls=[]
    # Rebuild the precise visible context from the static report and public-only feedback.
    from repair import feedback as project_feedback
    for a in t['attempts']:
        req,log=projection(case,loc,arm,tuple(previous),feedback)
        if 'selection' in a:require(a['selection']==log,'selection changed')
        if 'call' in a:
            call=a['call'];calls.append(call)
            msg=prompt(req,tuple(previous))
            require(call['prompt']==msg and call['prompt_sha256']==digest(msg),'unexpected model input')
            require(not log.get('stop') and call['format']==schema(req,True),'invalid generation request')
            if 'raw' in a:
                require(json.loads(a['raw'])['after']==json.loads(call['response'])['after'],'changed model output')
        if 'raw' in a:previous.append(a['raw'])
        if a.get('failure')=='format_error':feedback='上次输出格式无效，请按指定 JSON 格式生成。'
        elif a.get('failure')=='invalid_patch':feedback='请返回一个不同于原行且合法的单行 return 语句。'
        elif 'verification' in a:feedback=project_feedback(a['verification'],a['file'])
    require(t['usage']['calls']==len(calls),'call count')
    if not t['usage']['unknown_calls']:
        for k in ('input_tokens','output_tokens'):
            require(sum(c[k] for c in calls)==t['usage'][k],'token count drift')


def collect(folder):
    run=read(folder/'run.json')
    require(run['version']==verify_lock() and run['rows']==inputs(),'batch drift')
    require(run['config']==read(DIR/'protocol.json'),'protocol drift')
    gold={r['id']:materials(r)[1] for r in catalog()}
    gold.update({r['id']:audit42.material(r)[1] for r in audit42.rows()})
    results=[]
    for row in run['rows']:
        name=row['id'];case=load_case(name);item=dict(row)
        for arm in ARMS:
            loc=read(folder/(name+'.'+('A' if arm=='A' else 'B')+'.loc.json'))
            if arm=='A' and row['split']!='holdout':
                require(loc['candidates']==read(OLD/(name+'.location.json'))['candidates'],'original ranking changed')
            task=read(folder/f'{name}.{arm}.json')
            require((task['state']!='unsupported')==row['supported'],'scope changed')
            verify_task(task,case,arm,run,loc)
            stats=measure_location(case,loc,arm,gold[name])
            if arm in 'CD': require(stats['invalid']==0,'illegal option')
            attempts=task.get('attempts',[])
            stats.update(stages(task),state=task['state'],reason=task['reason'],
                         failures=[a.get('failure') for a in attempts if a.get('failure')],
                         executed=sum('verification' in a for a in attempts),
                         verified_edits=[json.loads(a['raw'])['after'] for a in attempts if 'verification' in a],
                         prompt_tokens=[a['call']['input_tokens'] for a in attempts if 'call' in a])
            item[arm]=stats
        results.append(item)
    budget=run['config']['batch']
    for key,cap in [('calls','calls'),('charged_tokens','tokens')]:
        require(sum(r[a].get(key,0) for a in ARMS for r in results)<=budget[cap],'over budget')
    return results


def aggregate(rows,arm):
    n=len(rows); data=[r[arm] for r in rows]
    def total(k):
        values=[r.get(k,0) for r in data]
        return None if None in values else sum(values)
    def ratio(num,den):
        return rate(num,den) if num is not None else dict(numerator=None,denominator=den,value=None)
    calls=total('calls');full=total('full');started=sum(d['state']!='unsupported' for d in data)
    ins=total('input_tokens');outs=total('output_tokens')
    return {'n':n,'supported':sum(r['supported'] for r in rows),
            **{key:rate(total(key),n) for key in ('recalled','top1','top3','target_hit','valid','compiled','public','full','timeout','environment')},
            'mrr':rate(total('rr'),n),'invalid_targets':rate(total('invalid'),total('targets')),
            'regression_blocked':rate(total('false_accepts'),total('public_candidates')),
            'repeated':rate(total('duplicates'),total('edits')),
            'mean_pool':rate(total('pool_size'),n),'mean_location_ms':rate(total('location_ms'),n),
            'mean_task_ms':rate(total('elapsed_ms'),started),'mean_input':ratio(ins,calls),
            **{key:total(key) for key in ('calls','input_tokens','output_tokens','elapsed_ms','location_ms','unknown_calls','executed')},
            'tokens_per_success':ratio(ins+outs if None not in (ins,outs) else None,full),
            'calls_per_success':rate(calls,full),'ms_per_success':rate(total('elapsed_ms'),full),
            'stop_counts':dict(Counter(r['reason'] for r in data))}


def deltas(rows):
    contrasts={}
    for a,b in combinations(ARMS,2):
        entry={}
        for key in ('rr','target_hit','full'):
            buckets={k:[] for k in ('better','worse','same_positive','same_negative','unsupported')}
            for row in rows:
                x,y=row[a][key],row[b][key]
                if key=='full' and not row['supported']:label='unsupported'
                elif x!=y:label='better' if y>x else 'worse'
                else:label='same_positive' if x else 'same_negative'
                buckets[label].append(row['id'])
            entry[key]=buckets
        contrasts[a+'->'+b]=entry
    return contrasts


def scores(rows):
    parts={'all':rows,'original': [r for r in rows if r['split']!='holdout'],
           'old_L3':[r for r in rows if r['level']=='L3' and r['split']!='holdout'],
           'cross':[r for r in rows if r['level']=='L3']}
    for split in ('dev','frozen','history','holdout'):
        parts[split]=[r for r in rows if r['split']==split]
    return {key:{scope:{arm:aggregate(group,arm) for arm in ARMS}
                 for scope,group in [('all',part),('supported',[r for r in part if r['supported']])]}
            for key,part in parts.items()}


def score(folder):
    results=collect(folder)
    outputs={'rows':results,'summary':scores(results),'changes':deltas(results)}
    for name,data in outputs.items():
        path=folder/(name+'.json')
        if path.exists():require(read(path)==data,'archived score drift: '+name)
        else:write(path,data)
    return outputs


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_id')
    result=score(folder_for(parser.parse_args().run_id))
    for group in ('original','old_L3','holdout','all'):
        for arm,values in result['summary'][group]['all'].items():
            print(group,arm,{k:values[k]['numerator'] for k in ('recalled','top1','top3','full')},'/',values['n'])
