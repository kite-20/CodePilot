"""Batch orchestration only. M3 owns every executable proposal, budget and checkpoint."""
import argparse
import json
import re
import sys
import time
import uuid
from datetime import datetime, timezone

from cases import ROOT, digest, load_case
from locate import diagnose
from m2.provider import OfflineRules, context
from m3.policy import Limits, create
from m3.store import Store, TERMINAL
from m3.worker import Worker
from benchmark.audit import DATA, CATALOG, catalog, materials, text, write
from benchmark.registry import register
from benchmark.metrics import hit, stages, summarize

RESULTS = ROOT / 'experiments'
ARMS = ('offline_rules', 'qwen2:1.5b')


def read(file):
    return json.loads(text(file))


def version():
    files = [ROOT/f for f in ('cases.py','locate.py','tools/SourceIndex.java','repair.py','task.py','evaluate.py',
                              'benchmark/protocol.json','benchmark/tasks.json','benchmark/public.json')]
    for sub in ('benchmark', 'm2', 'm3'):
        files.extend((ROOT/sub).glob('*.py'))
    return {p.relative_to(ROOT).as_posix():digest(text(p)) for p in files}


def checked_config():
    lock = read(DATA/'freeze.json')
    if lock['files'] != version() or lock['catalog'] != CATALOG:
        raise ValueError('frozen code, data or configuration changed')
    for row in catalog():
        materials(row)
    register()
    return lock, read(DATA/'protocol.json')


def directory(run):
    if not re.fullmatch(r'm41-\d{8}T\d{6}Z-[a-f0-9]{8}',run):
        raise ValueError('invalid run id')
    return RESULTS/run


def check_time(state, seconds):
    if time.time() + seconds > state['deadline']:
        raise TimeoutError('batch budget: cannot admit another operation')


def location(folder, state, row):
    path = folder/(row['id']+'.location.json')
    if not path.exists():
        check_time(state, 25)
        start = time.monotonic()
        result = diagnose(load_case(row['id']))
        result['elapsed_ms'] = round((time.monotonic()-start)*1000)
        write(path,result)
    return read(path)


def repair_one(store, folder, state, row, arm, loc):
    key = row['id'] + '.' + arm.replace(':','-')
    path = folder/(key+'.json')
    if path.exists():
        saved = read(path)
        if row['supported']:
            persisted = store.read(state['ids'][key],events=True)
            if saved != persisted:
                raise ValueError('export disagrees with M3 ledger: '+key)
        elif saved.get('state') != 'unsupported' or saved.get('accepted'):
            raise ValueError('unexpected unsupported record')
        return saved
    if not row['supported']:
        result = {'fixture':row['id'], 'state':'unsupported', 'reason':'unsupported',
                  'scope':row['scope'], 'accepted':False, 'provider':arm}
        if arm == 'offline_rules':
            req = context(load_case(row['id']), loc)
            result['dry_proposal'] = OfflineRules().propose(req, (), 1)
        write(path,result)
        return result
    limits = Limits(**state['protocol']['limits'])
    check_time(state,limits.seconds)
    if key not in state['ids']:
        # A crash before this mapping is saved can leave only an unstarted CREATED task.
        if arm != 'offline_rules':
            batch = state['protocol']['batch']
            count = 1 + sum(k.endswith('.'+arm.replace(':','-')) for k in state['ids'])
            if count*limits.calls > batch['calls'] or count*limits.tokens > batch['tokens']:
                raise ValueError('batch calls or token budget exhausted')
        state['ids'][key] = create(store,row['id'],arm,limits)
        write(folder/'run.json',state)
    tid = state['ids'][key]
    task = store.read(tid)
    if task['fixture'] != row['id'] or task['provider'] != arm or task['limits'] != state['protocol']['limits']:
        raise ValueError('wrong M3 checkpoint')
    if task['state'] not in TERMINAL:
        Worker(store).run(tid)
    result = store.read(tid,events=True)
    if result['state'] == 'INTERRUPTED':
        raise KeyboardInterrupt
    if result['state'] not in TERMINAL:
        raise ValueError('incomplete task')
    write(path,result)
    return result


def evaluate(resume=None, through='history'):
    lock, protocol = checked_config()
    store = Store()
    if resume:
        folder = directory(resume)
        state = read(folder/'run.json')
    else:
        now = datetime.now(timezone.utc)
        folder = directory('m41-'+now.strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
        folder.mkdir()
        state = {'lock':lock, 'protocol':protocol, 'ids':{}, 'batch_id':uuid.uuid4().hex,
                 'start':now.isoformat(), 'deadline':time.time()+protocol['batch']['seconds']}
        write(folder/'run.json',state)
    print(folder.name,flush=True)
    with store.owner(state['batch_id']):
        state = read(folder/'run.json')
        if state['lock'] != lock or protocol != state['protocol']:
            raise ValueError('version mismatch on resume')
        rows = catalog()
        locations = {r['id']:location(folder,state,r) for r in rows}
        completed = []
        for split in protocol['order']:
            if version() != lock['files']:
                raise ValueError('evaluation configuration changed')
            part = [r for r in rows if r['split']==split]
            for arm in ARMS:
                for row in part:
                    name = row['id']
                    task = repair_one(store,folder,state,row,arm,locations[name])
                    row[arm] = dict(stages(task),state=task['state'],reason=task['reason'])
                    print(split,arm,name,task['state'],task['reason'],flush=True)
                    if (row[arm]['timeout'] or row[arm]['environment'] or task['state'] in ('STALE','UNCERTAIN')
                            or task['reason'] in ('baseline_mismatch','invalid_evidence','evidence_mismatch')):
                        raise RuntimeError('unsafe to schedule further tasks: '+name)
            # Ground truth is joined only by the scorer, never passed to the worker.
            for row in part:
                name=row['id']
                gold=materials(row)[1]
                row['rank']=hit(name,locations[name]['candidates'],gold)
                completed.append(row)
            write(folder/f'{split}.scores.json',summarize(part)[split])
            if split == through:
                break
        if len(completed) == len(rows):
            write(folder/'rows.json',completed)
            write(folder/'summary.json',summarize(completed))
    return folder


def compare(first,second):
    dirs = [directory(n) for n in (first,second)]
    runs = [read(p/'run.json') for p in dirs]
    if runs[0]['lock']['catalog'] != runs[1]['lock']['catalog'] or runs[0]['protocol'] != runs[1]['protocol']:
        raise ValueError('incomparable tasks or budgets')
    summaries = [read(p/'summary.json') for p in dirs]
    def diff(x,y):
        if isinstance(x,dict) and 'value' in x:
            return diff(x['value'],y['value'])
        if isinstance(x,dict):
            return {k:diff(x[k],y[k]) for k in x if k not in ('rank_histogram','reasons')}
        return None if x is None or y is None else y-x
    return {'first':first,'second':second,'delta':diff(*summaries)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume',metavar='RUN_ID')
    parser.add_argument('--through',choices=['dev','frozen','history'],default='history')
    parser.add_argument('--compare',nargs=2,metavar=('FIRST','SECOND'))
    args=parser.parse_args()
    if args.compare:
        print(json.dumps(compare(*args.compare),indent=2))
    else:
        evaluate(args.resume,args.through)


if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit('interrupted; use --resume with the printed run id')
