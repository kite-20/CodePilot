"""Offline audit and scores. No run path imports this module or reads reference edits."""
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from benchmark.audit import write
from benchmark.metrics import rate,stages
from cases import digest,load_case
from m2.ollama import prompt,schema,parse_answer
from m2.patch import apply
from m3.store import encode
from m3.policy import verdict
from repair import feedback
from m42.context import projection
from m42.run import HOLD
from m42b.batch import HERE,PROTOCOL,RESULTS,check,read,jobs,inputs
from m42b.editor import choose,reachable,render
from m42b.engine import choice_prompt
from m42b.packing import pack


def require(ok,reason):
    if not ok:raise ValueError(reason)


def reference_hashes(name,holdout):
    audit=read(HOLD/'data.lock.json')['audit'] if holdout else 'audit-20261219T102947Z'
    item=read(RESULTS/audit/f'{name}.json')['reference']
    require(item['matches'] and item['status']=='passed','reference not verified')
    return item['hashes']


def scope_audit(row,case,scope):
    # Score only AFTER the public menu was frozen. Exact byte-equivalent expressibility is a lower bound.
    name=row['id'];entry=scope[name];expected=reference_hashes(name,row['split']=='holdout')
    if row['supported']:
        loc=read(RESULTS/PROTOCOL['historical']/f'{name}.B.loc.json')
        req,_=projection(case,loc,'D')
        paths=[]
        for target in req.targets:
            if target.file not in expected:continue
            src=case.sources[target.file]
            # Reference text stays on the audit side, never routed through a provider.
            if row['split']=='holdout':spec=read(HOLD/'oracle'/f'{name}.json')
            else:spec=read(HERE.parent/'benchmark/judge'/f'{name}.json')
            if target.before!=spec['before'] or target.method!=spec['method']:continue
            raw=json.dumps(dict(file=target.file,base=target.base,line=target.line,before=target.before,
                                after=spec['reference'],plan='offline capability audit'))
            if digest(apply(case,req,raw).updated)==expected[target.file]:paths.append(target.method)
        require(paths,'legacy target not reproducible')
        return {'route':'legacy','expressible':True,'located':True,'proof':paths}
    exact=[];located=[]
    for node in entry['all_nodes']:
        src=case.sources[node['file']];start,end=node['start'],node['end']
        require(src[start:end]==node['before'] and digest(src)==node['base'],'site drift')
        updated=src[:start]+node['after']+src[end:]
        if digest(updated)==expected[node['file']] and digest(src)!=expected[node['file']]:
            exact.append(node['node_id'])
            if node['node_id'] in entry['located_nodes']:located.append(node['node_id'])
    return {'route':entry['route'],'expressible':bool(exact),'located':bool(located),
            'proof':exact,'located_proof':located,'operations':len(entry['located_nodes'])}


def audit_task(t,arm,case,scope,*,reparse=False):
    require(t['state'] in ('SUCCEEDED','FAILED') and t['fixture']==case.name and t['arm']==arm,'task mismatch')
    require(t['limits']==PROTOCOL['limits'] and t['provider']==PROTOCOL['model'],'limits or provider drift')
    require(t['events'][-1]['usage']==t['usage'] and len(t['events'])==t['rev'],'usage/event mismatch')
    require((t['state']=='SUCCEEDED')==t['accepted'],'wrong terminal state')
    if t['accepted']:require(verdict(t)=='accepted','unbacked success')
    # SQLite snapshots use sorted JSON keys. The separately frozen public graph retains
    # declaration order for argument maps, which v2 formats positionally into the wire text.
    loc=read(RESULTS/PROTOCOL['historical']/(case.name+'.B.loc.json'))
    for key in ('pool','candidates','edges','visible_source_hashes','frames'):
        require(loc[key]==t['location'][key], 'changed public flow graph')
    calls=[];previous=[];notice='';prev_choice=None
    if arm=='S':
        nodes=reachable(scope['all_nodes'],loc)
        require(t['menu']==nodes,'typed menu drift')
    for a in t['attempts']:
        if arm=='S':
            msg,fmt,selection=choice_prompt(case,loc,nodes,prev_choice,notice)
        else:
            if arm=='D':req,selection=projection(case,loc,'D',tuple(previous),notice)
            else:req,selection=pack(case,loc,tuple(previous),notice)
            msg=prompt(req,tuple(previous));fmt=schema(req,True)
        require(a['selection']==selection,'selection drift')
        if 'call' not in a:
            require(selection.get('stop')==t['reason'],'missing call');continue
        c=a['call'];calls.append(c)
        require(c['prompt']==msg and c['prompt_sha256']==digest(msg) and c['format']==fmt,'unapproved request')
        require(len(msg.encode())==selection['bytes']<=1792 and 'stop' not in selection,'bad preflight')
        if arm=='S' and 'choice' in a:
            choice=choose(c['response'],nodes);prev_choice=a['choice']
            require(prev_choice==json.loads(c['response'])['choice'],'choice changed')
            if choice:
                require(a['raw']==encode({'choice':prev_choice,'node_id':choice['node_id'],
                                              'menu_sha256':digest(encode(nodes))}),'unbound choice')
                if reparse:
                    change=render(case,loc,nodes,c['response'])
                    require(change.diff==a['diff'] and digest(change.updated)==a['updated'],'render drift')
                file=choice['file'];src=case.sources[file]
                require(a['file']==file and a['base']==digest(src) and a['updated']==digest(src[:choice['start']]+choice['after']+src[choice['end']:]),'source mismatch')
        elif arm!='S' and 'raw' in a:
            _,raw=parse_answer(c['response'],req);require(raw==a['raw'],'proposal drift')
            if 'diff' in a:
                change=apply(case,req,a['raw'])
                require(change.diff==a['diff'] and digest(change.updated)==a['updated'],'legacy render drift')
            previous.append(raw)
        if 'verification' in a:
            require(a['verification']['hashes']=={**t['versions']['files'],a['file']:a['updated']},'verification drift')
            notice=feedback(a['verification'],a['file'])
            if a.get('failure')=='regression_failed':require(not notice,'private feedback')
        elif a.get('failure')=='invalid_patch':notice='请返回一个不同于原行且合法的单行 return 语句。'
        elif a.get('failure')=='format_error':notice='只返回合法 choice 整数。' if arm=='S' else '上次输出格式无效，请按指定 JSON 格式生成。'
    require(len(calls)==t['usage']['calls'],'count mismatch')
    for field in ('input_tokens','output_tokens'):
        values=[c[field] for c in calls]
        require((sum(values) if None not in values else None)==t['usage'][field],'token mismatch')


def task_row(t):
    attempts=t.get('attempts',[])
    return dict(stages(t),reason=t['reason'],state=t['state'],
                selected=any('raw' in a for a in attempts),executed=sum('verification' in a for a in attempts),
                retry_refused=sum('stop' in a.get('selection',{}) for a in attempts[1:]),
                retry_requests=sum('call' in a for a in attempts[1:]),
                failures=[a['failure'] for a in attempts if 'failure' in a],
                prompt_sizes=[a['selection']['bytes'] for a in attempts])


def aggregate(rows,arm):
    data=[r[arm] for r in rows];n=len(data)
    def total(k):
        vals=[r.get(k,0) for r in data]
        return None if None in vals else sum(vals)
    full=total('full');ins=total('input_tokens');outs=total('output_tokens')
    return dict(n=n,**{k:rate(total(k),n) for k in ('eligible','expressible','located','selected','valid','compiled','public','full')},
                **{k:total(k) for k in ('calls','input_tokens','output_tokens','elapsed_ms','executed','retry_refused','retry_requests')},
                retry_rejection=rate(total('retry_refused'),total('retry_requests')+total('retry_refused')),
                blocked=rate(total('false_accepts'),total('public_candidates')),
                tokens_per_success=rate(ins+outs,full) if None not in (ins,outs) else None,
                reasons=dict(Counter(d['reason'] for d in data)))


def report(folder,*,reparse=False):
    run=read(folder/'run.json');scope=read(HERE/'scope.json')['inventory'];rows=inputs()
    require(run['version']==check('matrix') and run['protocol']==PROTOCOL,'matrix drift')
    keys={f'{n}.{a}.{i}' for n,a,i in jobs('matrix',rows)}
    require(set(run['ids'])==keys and len(set(run['ids'].values()))==len(keys),'incomplete or duplicate run')
    for row in rows:
        name=row['id'];case=load_case(name);support=scope_audit(row,case,scope)
        row['audit']=support
        for arm in 'DEF':
            actual=arm if row['supported'] or arm!='F' else 'S'
            eligible=row['supported'] or (arm=='F' and support['route']=='structured')
            if eligible:
                key=name+'.'+actual+'.1'
                if arm=='D':t=read(RESULTS/PROTOCOL['historical']/f'{name}.D.json')
                else:
                    t=read(folder/(key+'.json'))
                    require(t['task_id']==run['ids'][key] and t['strategy']==run['version'],'different task')
                audit_task(t,actual,case,scope[name],reparse=reparse)
            else:t={'state':'unsupported','reason':'unsupported'}
            row[arm]=dict(task_row(t),eligible=eligible,expressible=support['expressible'] if arm=='F' else row['supported'],
                          located=support['located'] if arm=='F' else row['supported'])
    groups={'all':rows,'legacy18':[r for r in rows if r['supported']],
            'added':[r for r in rows if not r['supported'] and r['F']['eligible']],
            'unsupported':[r for r in rows if not r['F']['eligible']],
            'multiple':[r for r in rows if r['audit'].get('operations',0)>1],
            'single':[r for r in rows if r['audit'].get('operations',0)==1]}
    summary={k:{a:aggregate(g,a) for a in 'DEF'} for k,g in groups.items()}
    changes={}
    for a,b in combinations('DEF',2):
        delta={key:[] for key in ('better','worse','same_pass','same_fail','still_unsupported','new_not_fixed')}
        for r in rows:
            x,y=r[a],r[b]
            label=('still_unsupported' if not y['eligible'] else 'new_not_fixed' if not x['eligible'] and not y['full'] else
                   'better' if y['full'] and not x['full'] else 'worse' if x['full'] and not y['full'] else
                   'same_pass' if x['full'] else 'same_fail')
            delta[label].append(r['id'])
        changes[a+'->'+b]=delta
    for key,data in [('summary',summary),('rows',rows),('changes',changes)]:
        p=folder/(key+'.json')
        if p.exists():require(read(p)==data,'archive drift '+key)
        else:write(p,data)
    return rows,summary,changes


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('batch');p.add_argument('--reparse',action='store_true')
    args=p.parse_args()
    if Path(args.batch).name!=args.batch or not args.batch.startswith('m42b-matrix-'):p.error('bad run id')
    _,metrics,_=report(RESULTS/args.batch,reparse=args.reparse)
    print(json.dumps(metrics['all'],indent=2))
