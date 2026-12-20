"""M4.4 offline verifier and paired scoring. No model, Java candidate or Docker execution."""
import argparse
import difflib
from collections import Counter
from itertools import combinations

from benchmark.audit import EXPECTED, text, write
from benchmark.metrics import rate
from cases import digest, load_case
from m2.judge import reviewed_sources
from m3.policy import reserve, settle, verdict
from m3.store import encode, TERMINAL, legal
from m42b.editor import render
from m43.team import rotate, intervention
from m44.context import remaining
from m44.run import BASE, CONFIG, DATA, RESULTS, folder_for, jobs, read, register, version
from m44.trial import evidence, samples, verify_binding
from score43 import checked_probe, require

ARMS = CONFIG['arms']


def check_holdout():
    """Audit-only side. Not imported by the worker or by menu construction."""
    lock = read(DATA/'lock.json')
    audit = RESULTS/lock['audit']
    manifest = read(DATA/'manifest.json')
    require(read(BASE/'strategy.lock.json')['utc'] < manifest['utc'] < lock['utc'], 'freeze chronology')
    require(digest(text(DATA/'manifest.json')) == lock['pin'], 'audit manifest changed')
    index = read(audit/'summary.json')
    require(index['pin']==lock['pin'] and index['probe']['boundary']=='passed', 'audit boundary')
    public = {m['id']:m for m in read(DATA/'public.json')}
    require(len(public)==len(manifest['rows'])==CONFIG['new'], 'wrong holdout size')
    for row in manifest['rows']:
        name = row['id']
        require(index['checks'][name] and all(public[name][k]==v for k,v in row.items() if k!='oracle'), 'manifest mismatch')
        oracle = DATA/'oracle'/(name+'.json')
        require(digest(text(oracle))==row['oracle'], 'oracle drift')
        info = read(oracle)
        source = reviewed_sources(name)
        raw = read(audit/(name+'.json'))
        for variant, pair in EXPECTED.items():
            files = dict(source)
            f = info['file']
            if variant!='baseline':
                files[f] = files[f].replace(info['before'],info[variant],1)
            result = raw[variant]
            require(result['hashes']=={k:digest(v) for k,v in files.items()}, 'variant mismatch')
            steps = result['steps']
            require(result['matches'] and steps['compile']['exit']==0, 'variant compile')
            for key,want in zip(('original','regression'),pair):
                require(steps[key]['passed'] is want and steps[key]['exit']==int(not want), 'variant verdict')
                if not want: require('java.lang.AssertionError:' in steps[key]['output'],'not an assertion')


def receipt(t,kind,content,result):
    key=digest(encode([t['versions'],t['strategy'],kind,content]))
    require(any(c['binding']==key and c['kind']==kind and c['receipt']==result for c in t['checks']),
            'missing bound '+kind)


def trace(t):
    u=t['usage']
    require(t['state'] in TERMINAL and t['accepted']==(t['state']=='SUCCEEDED'), 'not terminal')
    require(t['rev']==len(t['events']) and t['events'][-1]['usage']==u, 'trace totals')
    prev={'state':None}
    for i,e in enumerate(t['events'],1):
        require(e['seq']==i and e['from']==prev['state'], 'event discontinuity')
        require(legal(prev,e['to']) if i>1 else e['to']=='CREATED', 'illegal edge')
        prev={'state':e['to'],'resume_from':e['from']}
    require(prev['state']==t['state'] and t['events'][-1]['elapsed_ms']==t['elapsed_ms'], 'final event')
    require(t['limits']==CONFIG['limits'] and t['validation_cap']==CONFIG['container_limit'], 'limits')
    require(len(t['checks'])<=t['validation_cap'] and u['calls']<=t['limits']['calls'] and
            len(t['attempts'])==u['attempts']<=t['limits']['attempts'], 'over budget')
    calls=[a['call'] for a in t['attempts'] if 'call' in a]
    counts=dict(calls=0,charged_tokens=0,known_input=0,known_output=0,unknown_calls=0,input_tokens=0,output_tokens=0)
    for c in calls:
        reserve(counts)
        if c['received']: settle(counts,c)
        else: require(t['state']=='UNCERTAIN','unsettled generation')
    require(all(u[k]==v for k,v in counts.items()),'usage drift')
    require(len(calls)==sum(e['event']=='generation_reserved' for e in t['events']), 'generation events')
    return calls


def check_patch(case,t,a,reparse):
    n=t['menu'][a['canonical_choice']-1]
    f=n['file']; src=case.sources[f]
    require(f not in case.tests and src[n['start']:n['end']]==n['before'] and digest(src)==n['base'], 'source span')
    changed=src[:n['start']]+n['after']+src[n['end']:]
    path=f'fixtures/{case.name}/{f}'
    diff=''.join(difflib.unified_diff(src.splitlines(True),changed.splitlines(True),'a/'+path,'b/'+path))
    require((a['file'],a['base'],a['updated'],a['diff'])==(f,digest(src),digest(changed),diff),'patch evidence')
    if reparse:
        change=render(case,t['location'],t['menu'],encode({'choice':a['canonical_choice']}))
        require(change.updated==changed and change.diff==diff,'typed rendering')


def audit(t,meta,reparse=False):
    calls=trace(t)
    name=t['fixture']; arm=t['arm']; case=load_case(name); spec=meta['spec']
    provider='offline_rules' if arm=='first' else CONFIG['model']
    require(t['experiment_key']==digest(encode([spec,meta['expr'],t['rotation'],t['validation_cap']])), 'contract binding')
    require(t['provider']==provider and (t['problem'],t['failure'])==(case.problem,case.failure),'public inputs')
    require(t['versions']['files']=={k:digest(v) for k,v in reviewed_sources(name).items()},'file drift')
    require(t['node_ids']==meta['node_ids'], 'inventory')
    if 'menu' in t:
        require(t['node_ids']==[n['node_id'] for n in t['menu']] and rotate(t['menu'],t['rotation'])==t['display'],'menu order')
        for n in t['menu']:
            require(n['node_id']==digest(encode({k:v for k,v in n.items() if k not in ('base','node_id')})), 'node ID')
    if 'baseline' in t: receipt(t,'baseline',None,t['baseline'])
    data={'verified':[],'rejected':[]}
    if 'samples' in t or any('data' in a for a in t['attempts']):
        data=samples(arm,spec,t['attempts'])
        require(t.get('samples',data)==data,'sample drift')
    probes=data['verified']
    props=[]; choices=[]; hits=0
    for i,a in enumerate(t['attempts']):
        if 'role' not in a: continue
        if 'request_digest' in a and a['request_digest'] and 'call' not in a:
            require(t['reason'] in ('model_unavailable','timeout','budget_exhausted','version_invalid','environment_error','prompt_overflow'), 'missing call')
            continue
        verify_binding(case,t,i,spec)
        if a['role']=='counter':
            require(arm=='D' and i==0 and a['source']=='isolated','counter role')
            continue
        require(a['role']=='proposal' and a['source']!='isolated','proposal role')
        if props:
            old=props[0]
            allowed=remaining(case,t['display'],old)
            require(arm!='first' and len(props)==1 and evidence(old) and
                    old['excluded']==[n['node_id'] for n in t['display'] if n not in allowed], 'illegal revision')
        props.append(a)
        if 'node_id' not in a: continue
        item=dict(position=a['choice'],canonical=a['canonical_choice'],node=a['node_id'],source=a['source'],
                  edit=a['edit'],verdict=None,block=False,public=None,regression=None)
        choices.append(item)
        if 'updated' in a: check_patch(case,t,a,reparse)
        if 'verification' not in a: continue
        v=a['verification']; steps=v['steps']
        receipt(t,'judge',a['updated'],v)
        status=verdict(dict(t,attempts=t['attempts'][:i+1]))
        require(status!='evidence_mismatch','inconsistent judge')
        if probes:
            receipt(t,'probe',[a['updated'],probes],a['probe'])
            checked_probe(a['probe'],probes)
        else: require('probe' not in a,'unverified data')
        veto=intervention(v,a.get('probe')) is not None
        if veto: hits+=len(a['probe']['mismatches'])
        item.update(verdict=status,block=veto,public=steps.get('original',{}).get('passed'),
                    regression=steps.get('regression',{}).get('passed'))
    require(len(props)<=2 and (arm!='first' or not calls and len(props)<=1),'role limits')
    if t['state']=='UNCERTAIN':
        require(t['reason']=='model_outcome_unknown' and calls and not calls[-1]['received'],'uncertainty evidence')
    if t['accepted']:
        require(verdict(t)=='accepted' and not choices[-1]['block'] and t['accepted_attempt']==len(t['attempts']), 'invalid success')
    first=choices[0] if choices else {}
    wrong=first.get('verdict')=='regression_failed'; correct=first.get('verdict')=='accepted'
    revised=len(choices)==2
    repeat=revised and (choices[0]['node']==choices[1]['node'] or props[0].get('updated')==props[1].get('updated'))
    u=t['usage']
    return dict(name=name,rotation=t['rotation'],arm=arm,menu=[n['node_id'] for n in t.get('display',[])],
                first_request=props[0]['request_digest'] if props else None,choices=choices,reason=t['reason'],accepted=t['accepted'],
                abstain=t['reason'] in ('empty_menu','abstained'),empty=t['reason']=='empty_menu',
                valid=len(probes),invalid=data['rejected'],observed=sum(len(probes) for a in props if a.get('probe',{}).get('status')=='observed'),
                mismatches=hits,wrong=wrong,correct=correct,true_block=wrong and first['block'],false_block=correct and first['block'],
                all_false=sum(c['block'] and c['verdict']=='accepted' for c in choices),
                all_true=sum(c['block'] and c['verdict']=='regression_failed' for c in choices),
                offered=len(props)==2,revised=revised,repeated=repeat,changed=revised and not repeat,
                revision_source=props[-1]['source'] if len(props)==2 else None,
                trigger=props[0].get('failure') if len(props)==2 else None,
                revision_ok=revised and t['accepted'],revision_wrong=revised and choices[-1]['verdict'] in ('public_failed','regression_failed','compile_failed'),
                calls=u['calls'],unknown_calls=u['unknown_calls'],known_input=u['known_input'],known_output=u['known_output'],
                counter_calls=sum(c['role']=='counter' for c in calls),tokens=u['charged_tokens'],
                input_tokens=u['input_tokens'],output_tokens=u['output_tokens'],elapsed_ms=t['elapsed_ms'],checks=len(t['checks']))


def summary(rows):
    def total(k):
        values=[r[k] for r in rows]
        return None if None in values else sum(values)
    n=len(rows)
    initial=[r['choices'][0] for r in rows if r['choices']]
    valid=total('valid'); bad=Counter(x for r in rows for x in r['invalid'])
    return dict(cells=n,tasks=len({r['name'] for r in rows}),full=rate(total('accepted'),n),
                first_position=rate(sum(c['position']==1 for c in initial),len(initial)),
                initial_full=rate(total('correct'),n),verified=rate(valid,valid+sum(bad.values())),rejected=bad,
                covered=rate(sum(r['valid']>0 for r in rows),n),
                initial_true=rate(total('true_block'),total('wrong')),initial_false=rate(total('false_block'),total('correct')),
                new_revision=rate(total('changed'),total('offered')),repeat=rate(total('repeated'),total('revised')),
                repaired=rate(total('revision_ok'),total('revised')),wrong_revision=rate(total('revision_wrong'),total('revised')),
                counter_revision=rate(sum(r['revision_ok'] and r['trigger']=='verified_counterexample' for r in rows),
                                      sum(r['trigger']=='verified_counterexample' for r in rows)),
                rule_revision=rate(sum(r['revision_ok'] and r['revision_source']=='singleton_rule' for r in rows),
                                   sum(r['revision_source']=='singleton_rule' for r in rows)),
                abstention=rate(total('abstain'),n),reasons=Counter(r['reason'] for r in rows),
                **{k:total(k) for k in ('observed','mismatches','all_true','all_false','empty','calls','counter_calls',
                                        'input_tokens','output_tokens','known_input','known_output','unknown_calls','tokens','checks','elapsed_ms')})


def compare(rows):
    paired={}
    for a,b in combinations(ARMS,2):
        buckets={k:[] for k in ('better','worse','both_pass','both_fail','different_first','unknown_call_pair')}
        for x,y in zip([r for r in rows if r['arm']==a],[r for r in rows if r['arm']==b],strict=True):
            key=x['name']+':'+str(x['rotation'])
            require((x['name'],x['rotation'])==(y['name'],y['rotation']),'unpaired tasks')
            if x['menu'] and y['menu']: require(x['menu']==y['menu'],'menu mismatch')
            if x['first_request'] and y['first_request']:
                require(x['first_request']==y['first_request'],'different first prompts')
            if x['choices'] and y['choices'] and x['choices'][0]['node']!=y['choices'][0]['node']:
                buckets['different_first'].append(key)
            if x['unknown_calls'] or y['unknown_calls']:
                buckets['unknown_call_pair'].append(key)
            if x['accepted']==y['accepted']:
                tag='both_pass' if x['accepted'] else 'both_fail'
            else:
                tag='better' if y['accepted'] else 'worse'
            buckets[tag].append(key)
        paired[a+'->'+b]=buckets
    return paired


def decision(stats):
    primary=stats['primary']; new=stats['new']
    def wins(arm,part=primary): return part[arm]['full']['numerator']
    default=ARMS[0]
    for other in ARMS[1:]:
        if (not primary[other].get('unknown_calls') and primary[other]['all_false']==0 and wins(other,new)>=wins(ARMS[0],new)
                and wins(other)>=wins(default)+2):
            default=other
    control=min((a for a in ARMS if a!=default),
                key=lambda a:(-wins(a),primary[a]['all_false'],primary[a]['calls'],ARMS.index(a)))
    return dict(default=default,control=control)


def score(folder, *, reparse=False, partial=False, persist=False):
    v=version();tasks=register();check_holdout()
    info=read(folder/'run.json')
    require(info['config']==CONFIG and info['version']==v and info['utc']>read(DATA/'lock.json')['utc'],'run lock')
    ids=info['ids']; rows=[]; missing=[]; hashes={}
    require(len(ids)==len(set(ids.values())),'duplicate task ID')
    for name,k,arm in jobs(tasks):
        key=f'{name}.{k}.{arm}'
        path=folder/(key+'.json')
        if not path.exists():
            missing.append(key);continue
        t=read(path)
        hashes[key]=digest(text(path))
        require((t['task_id'],t['fixture'],t['rotation'],t['arm'],t['strategy'])==(ids[key],name,k,arm,v),'identity')
        rows.append(audit(t,tasks[name],reparse))
    for limit in ('calls','tokens','checks'):
        require(sum(r[limit] for r in rows)<=CONFIG['batch'][limit],'batch budget')
    if any('.0.' in key for key in missing):
        require(partial,'incomplete batch: '+str(missing))
        return {'missing':missing,'verified_cells':len(rows),'default':'first','provisional':True}
    require(len(rows)+len(missing)==CONFIG['batch']['cells'],'wrong matrix size')
    require(set(ids)==set(hashes) and (not missing or partial or (folder/'interruptions.json').exists()),
            'partial rotations require an explicit snapshot')
    target=folder if not missing else folder/('snapshot-'+str(len(rows)))
    if persist: target.mkdir(exist_ok=True)
    primary=[r for r in rows if not r['rotation']]
    new={m['id'] for m in read(DATA/'public.json')}
    parts={'primary':primary,'old':[r for r in primary if r['name'] not in new],
           'new':[r for r in primary if r['name'] in new],
           'old_multi':[r for r in primary if r['name'] not in new and len(r['menu'])>1],
           'cycle':[r for r in rows if r['name'] in CONFIG['rotate']], 'all':rows}
    stats={part:{a:summary([r for r in subset if r['arm']==a]) for a in ARMS} for part,subset in parts.items()}
    # A missing rotation is not a negative observation. Never pair it against another order.
    counts=Counter((r['name'],r['rotation']) for r in rows)
    pairs={part:compare([r for r in subset if counts[r['name'],r['rotation']]==len(ARMS)])
           for part,subset in parts.items()}
    selection=decision(stats)
    coverage=dict(planned=CONFIG['batch']['cells'],sealed=len(rows),missing=missing,
                  primary_terminal=len(primary),unconfirmed=[k for k in hashes if read(folder/(k+'.json'))['state']=='UNCERTAIN'],
                  incomplete_verification=[k for k in hashes if not any('verification' in a for a in read(folder/(k+'.json'))['attempts'])],
                  paired_orders=sum(n==len(ARMS) for n in counts.values()))
    for key,data in [('coverage',coverage),('rows',rows),('summary',stats),('changes',pairs),('decision',selection),('digests',hashes)]:
        path=target/(key+'.json')
        if path.exists(): require(read(path)==data,'score drift: '+key)
        elif persist: write(path,data)
        else: raise ValueError('missing derived artifact '+key)
    return dict(selection,verified_cells=len(rows),missing=missing,full={p:[stats[p][a]['full']['numerator'] for a in ARMS]
                                                         for p in ('old','new','primary','cycle')})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',nargs='?',default='m44-20261219T144743Z-fe84f97f')
    parser.add_argument('--reparse',action='store_true',help='also rebuild typed AST from trusted original sources')
    parser.add_argument('--partial',action='store_true',help='audit incomplete batches; no decision unless all primary tasks are terminal')
    args=parser.parse_args()
    print(score(folder_for(args.run),reparse=args.reparse,partial=args.partial,persist=True))
