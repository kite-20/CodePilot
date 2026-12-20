"""Offline only: compare independent replications with D and optional supervisor metadata."""
import json
from pathlib import Path
from cases import digest
from m42b.batch import RESULTS,PROTOCOL,read,check,jobs
from benchmark.audit import write


def compact(t):
    trials=[]
    for a in t['attempts']:
        call=a.get('call',{});st=a.get('verification',{}).get('steps',{})
        trials.append(dict(prompt=call.get('prompt_sha256'),response=digest(call['response']) if 'response' in call else None,
                           edit=call.get('proposal',{}).get('after'),public=st.get('original',{}).get('passed'),
                           regression=st.get('regression',{}).get('passed'),failure=a.get('failure')))
    return dict(fixture=t['fixture'],task_id=t['task_id'],arm=t['arm'],server=t.get('server_version'),
                model=t['versions']['model'],accepted=t['accepted'],reason=t['reason'],usage=t['usage'],trials=trials)


def summarize(folder):
    run=read(folder/'run.json')
    if run['version']!=check('replication'):raise ValueError('changed replication strategy')
    results={}
    for name,arm,i in jobs('replication',[]):
        archive=read(RESULTS/PROTOCOL['historical']/f'{name}.D.json')
        key=f'{name}.{arm}.{i}'; t=read(folder/f'{key}.json')
        if t['task_id']!=run['ids'][key] or t['strategy']!=run['version']:raise ValueError('task mismatch')
        for k in ('provider','versions','limits','arm','server_version'):
            if t[k]!=archive[k]:raise ValueError('changed '+k)
        first=t['attempts'][0]['call'];control=archive['attempts'][0]['call']
        if any(first[k]!=control[k] for k in ('prompt','prompt_sha256','format')):raise ValueError('different request')
        row=results.setdefault(name,dict(archive=compact(archive),trials=[]))
        row['trials'].append(compact(t))
    for name,r in results.items():
        r['unique_first_responses']=len(set(t['trials'][0]['response'] for t in r['trials']))
        r['passed']=sum(t['accepted'] for t in r['trials'])
    return results


def supervisor(path):
    records=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    output={}
    for item in records:
        t=item['rerun'];name=item['fixture']
        if name not in PROTOCOL['replication']['names']:raise ValueError('not in public audit scope')
        historic=read(RESULTS/PROTOCOL['historical']/f'{name}.D.json')
        first=t['attempts'][0]['call'];control=historic['attempts'][0]['call']
        output[name]={'first_input_equal':first['prompt']==control['prompt'] and first['format']==control['format'],
                      'first_response_equal':first['response']==control['response'],
                      'same_versions':all(t[k]==historic[k] for k in ('versions','server_version','limits','provider','arm','strategy')),
                      'response_digest':digest(first['response']),'accepted':t['accepted'],'reason':t['reason'],
                      'public':t['attempts'][0]['verification']['steps']['original']['passed'],
                      'regression':t['attempts'][0]['verification']['steps']['regression']['passed']}
    return output


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('replication',type=Path)
    p.add_argument('--mentor',type=Path)
    args=p.parse_args();folder=args.replication.resolve()
    if folder.parent!=RESULTS or not folder.name.startswith('m42b-replication-'):raise ValueError('wrong directory')
    for k,data in [('replication',summarize(folder)),('mentor-audit',supervisor(args.mentor) if args.mentor else None)]:
        if data is None:continue
        path=folder/(k+'.json')
        if path.exists():
            if read(path)!=data:raise ValueError('archive drift')
        else:write(path,data)
        print(k, list(data))
