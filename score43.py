"""Offline score reconstruction. No model calls, no historical graphs and no candidate execution."""
import argparse
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from cases import digest,load_case
from benchmark.audit import write
from benchmark.metrics import rate
from m2.judge import reviewed_sources
from m3.store import encode,TERMINAL
from m3.policy import verdict
from m42b.editor import choose,render
from m43.contracts import validate,expected
from m43.stable import record
from m43.team import prepare,identify,rotate,intervention
from m43.run import CONFIG,version,read,folder_for,register,jobs


def require(ok,note):
    if not ok:raise ValueError(note)


def checked_probe(probe,tests):
    if not probe:return None
    require(bool(tests),'unverified probe')
    if probe['status']!='observed':
        require(not probe['mismatches'],'unobserved veto')
        return probe
    out=probe['steps']['probe'];actual=out['output'].splitlines()
    require(out['exit']==0 and len(actual)==len(tests),'invalid probe output')
    def printed(value):return str(value).lower() if type(value)==bool else str(value)
    wrong=[dict(c,actual=y) for c,y in zip(tests,actual) if printed(c['expected'])!=y]
    require(wrong==probe['mismatches'],'probe mismatch')
    return probe


def audit(t,meta,*,reparse=False):
    name=t['fixture'];case=load_case(name);arm=t['arm'];usage=t['usage']
    require(t['state'] in TERMINAL and t['accepted']==(t['state']=='SUCCEEDED'),'not terminal')
    require(t['events'][-1]['usage']==usage and t['rev']==len(t['events']),'events')
    require(t['limits']==CONFIG['limits'] and usage['calls']<=t['limits']['calls'],'limits')
    require(t['validation_cap']==CONFIG['container_limit'] and len(t['checks'])<=t['validation_cap'],'validation cap')
    require(t['versions']['files']=={k:digest(v) for k,v in reviewed_sources(name).items()},'version drift')
    if t['accepted']:require(verdict(t)=='accepted','insufficient evidence')
    if 'menu' in t:
        require(meta['node_ids']==[n['node_id'] for n in t['menu']],'node drift')
        require(rotate(t['menu'],t['rotation'])==t['display'],'display mismatch')
    if 'baseline' in t:
        require(any(c['receipt']==t['baseline'] and c['kind']=='baseline' for c in t['checks']),'missing baseline')
    verified=[];rejected=[];trials=[];calls=[];previous=[];blocked=[];unknown=False
    for i,a in enumerate(t['attempts']):
        if 'role' not in a:continue
        role,payload,log=prepare(case,t,previous,meta['spec'])
        request=record(payload)
        require(a['role']==role and a['selection']==log and a['request_digest']==request['sha256'],'request evidence drift')
        call=a.get('call');previous.append(a)
        if call:
            require(arm!='first' and call['role']==role and call['format']==payload['format'],'wrong caller/schema')
            require(call['wire_sha256']==request['sha256'] and call['prompt']==payload['prompt'],'request bytes')
            calls.append(call)
            if not call['received']:
                require(t['state']=='UNCERTAIN','unknown receipt');unknown=True;continue
        if role=='counter':
            require(i==0 and arm=='pair','counter context')
            data=validate(meta['spec'],call['response']) if call['done_reason']!='length' else {'verified':[],'rejected':['truncated']}
            require(data==a['data'],'expected check')
            verified=data['verified'];rejected=data['rejected']
            continue
        if 'choice' not in a:continue
        raw=call['response'] if call else '{"choice":1}'
        require(arm=='first' or call,'no model evidence')
        node=choose(raw,t['display']);semantic,j=identify(t['display'],a['choice'],t['menu'])
        require(node['node_id']==semantic==a['node_id'] and j==a['canonical_choice'] and raw==a['raw'],'choice mapping')
        src=case.sources[node['file']];start,end=node['start'],node['end']
        require(src[start:end]==node['before'] and digest(src)==node['base'],'source span')
        changed=src[:start]+node['after']+src[end:]
        require(digest(changed)==a['updated'] and node['file']==a['file'],'render drift')
        if reparse:
            change=render(case,t['location'],t['menu'],encode({'choice':j}))
            require(change.diff==a['diff'] and change.updated==changed,'typed edit drift')
        trial={'position':a['choice'],'semantic':semantic,'canonical':j,'edit':node['after'],'public':None,'regression':None}
        trials.append(trial)
        if 'verification' not in a:continue
        v=a['verification'];step=v['steps']
        require(v['hashes']=={**t['versions']['files'],a['file']:a['updated']},'different compiled files')
        require(any(c['kind']=='judge' and c['receipt']==v for c in t['checks']),'missing judge receipt')
        probe=checked_probe(a.get('probe'),verified)
        if probe:require(any(c['kind']=='probe' and c['receipt']==probe for c in t['checks']),'missing probe receipt')
        ce=intervention(v,probe)
        require(ce==a.get('counterexample'),'unjustified veto')
        trial.update(public=step.get('original',{}).get('passed'),regression=step.get('regression',{}).get('passed'))
        if ce:
            label='false_block' if trial['regression'] else 'true_block'
            require(label==a['classification'],'block drift');blocked.append(label)
    require(len(calls)==usage['calls'] and len(trials)<=2,'call/attempt count')
    for k in ('input_tokens','output_tokens'):
        values=[c[k] for c in calls]
        require(usage[k]==(sum(values) if None not in values else None),'usage drift')
    first=trials[0] if trials else {}
    return dict(name=name,rotation=t['rotation'],arm=arm,group=meta['group'],status=t['reason'],accepted=t['accepted'],
                choices=trials,menu=[n['node_id'] for n in t.get('display',[])],calls=usage['calls'],
                tokens=usage['charged_tokens'],input_tokens=usage['input_tokens'],output_tokens=usage['output_tokens'],
                elapsed_ms=t['elapsed_ms'],checks=len(t['checks']),abstained=t['reason']=='abstained',
                verified=len(verified),invalid=rejected,has_counter=bool(verified),
                initial_public=first.get('public') is True,initial_wrong=first.get('public') is True and first.get('regression') is False,
                initial_correct=first.get('public') is True and first.get('regression') is True,
                true_blocks=blocked.count('true_block'),false_blocks=blocked.count('false_block'),
                revised_after_counter=any('counterexample' in a for a in t['attempts'][:-1]),
                counter_repair=bool(blocked and t['accepted']),
                cost_by_role={r:{'calls':sum(c['role']==r for c in calls),
                    'input':sum(c['input_tokens'] or 0 for c in calls if c['role']==r) if not unknown else None,
                    'output':sum(c['output_tokens'] or 0 for c in calls if c['role']==r) if not unknown else None}
                    for r in ('counter','proposal')})


def summary(rows):
    n=len(rows)
    def total(k):
        values=[r[k] for r in rows];return None if None in values else sum(values)
    initial=[r['choices'][0] for r in rows if r['choices']]
    return dict(cells=n,tasks=len({r['name'] for r in rows}),full=rate(total('accepted'),n),
        picked_first=rate(sum(x['position']==1 for x in initial),len(initial)),
        initial_public=total('initial_public'),initial_wrong=total('initial_wrong'),initial_correct=total('initial_correct'),
        true_block_rate=rate(total('true_blocks'),total('initial_wrong')),
        false_block_rate=rate(total('false_blocks'),total('initial_correct')),
        rejected=Counter(k for r in rows for k in r['invalid']),
        reasons=Counter(r['status'] for r in rows),
        **{k:total(k) for k in ('abstained','verified','has_counter','revised_after_counter','counter_repair','true_blocks',
                                 'false_blocks','calls','input_tokens','output_tokens','tokens','elapsed_ms','checks')})


def score(folder,reparse=False):
    tasks=register();v=version();info=read(folder/'run.json');results=[]
    require(info['config']==CONFIG and info['version']==v,'run lock')
    for name,k,arm in jobs(tasks):
        key=f'{name}.{k}.{arm}';t=read(folder/(key+'.json'))
        require((t['task_id'],t['fixture'],t['rotation'],t['arm'],t['strategy'])==(info['ids'][key],name,k,arm,v),'identity')
        results.append(audit(t,tasks[name],reparse=reparse))
    require(len(set(info['ids'].values()))==len(results)==len(info['ids']),'duplicate task')
    for k in ('calls','tokens'):
        require(sum(r[k] for r in results)<=CONFIG['batch'][k],'batch budget')
    parts={'canonical':[r for r in results if r['rotation']==0], 'all_cells':results,
           'old':[r for r in results if r['group']!='new_multi' and r['rotation']==0],
           'old_single':[r for r in results if r['group']=='old_single'],
           'old_multi':[r for r in results if r['group']=='old_multi' and r['rotation']==0],
           'rotations':[r for r in results if r['group']=='old_multi'],
           'new_multi':[r for r in results if r['group']=='new_multi']}
    stats={};changes={}
    for label,part in parts.items():
        stats[label]={a:summary([r for r in part if r['arm']==a]) for a in CONFIG['arms']}
        changes[label]={}
        for a,b in combinations(CONFIG['arms'],2):
            buckets={'better':[],'worse':[],'both_pass':[],'both_fail':[]}
            left=[r for r in part if r['arm']==a];right=[r for r in part if r['arm']==b]
            for x,y in zip(left,right,strict=True):
                require((x['name'],x['rotation'],x['menu'])==(y['name'],y['rotation'],y['menu']),'unpaired menus')
                bucket=('better' if y['accepted'] else 'worse') if x['accepted']!=y['accepted'] else ('both_pass' if x['accepted'] else 'both_fail')
                buckets[bucket].append(x['name']+':'+str(x['rotation']))
            changes[label][a+'->'+b]=buckets
    for key,data in [('rows',results),('summary',stats),('changes',changes)]:
        path=folder/(key+'.json')
        if path.exists():require(read(path)==data,'score drift: '+key)
        else:write(path,data)
    return results,stats,changes

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('run');parser.add_argument('--reparse',action='store_true')
    args=parser.parse_args();rows,stats,changes=score(folder_for(args.run),args.reparse)
    for k,group in stats.items():print(k,{a:str(m['full']['numerator'])+'/'+str(m['cells']) for a,m in group.items()})
