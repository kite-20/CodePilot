"""Bounded local trials. All generation and execution go through the M3 ledger."""
import argparse
import time
import uuid
from datetime import datetime,timezone
from pathlib import Path
from cases import ROOT,digest
from benchmark.audit import write,text
from evaluate import read
from m42.run import RESULTS,verify_lock,inputs
from m42.worker import ArmWorker,create_arm
from m3.store import Store,TERMINAL,encode
from m3.policy import Limits
from m2.ollama import OPTIONS,MODELS

HERE=ROOT/'m42b'
PROTOCOL=read(HERE/'protocol.json')


def pinned(mode):
    files=['protocol.json','batch.py']
    if mode=='matrix':
        files += ['packing.py','engine.py','Nodes.java','editor.py','scope.json']
    return {'files':{f:digest(text(HERE/f)) for f in files},'v2':verify_lock(),
            'model':MODELS[PROTOCOL['model']], 'options':OPTIONS}


def seal(mode):
    path=HERE/(mode+'.lock.json')
    if path.exists():raise ValueError('already frozen')
    write(path,dict(version=pinned(mode),utc=datetime.now(timezone.utc).isoformat()))


def check(mode):
    lock=read(HERE/(mode+'.lock.json'))
    if lock['version']!=pinned(mode) or OPTIONS!=PROTOCOL['options']:
        raise ValueError('frozen strategy drift')
    return digest(encode(lock))


def jobs(mode,rows):
    if mode=='replication':
        plan=PROTOCOL[mode]
        return [(name,'D',i+1) for i in range(plan['rounds']) for name in plan['names']]
    extra=read(HERE/'scope.json')['located']
    legacy=[r['id'] for r in rows if r['supported']]
    if not set(extra)<=set(r['id'] for r in rows if not r['supported']):raise ValueError('scope mismatch')
    return [(name,arm,1) for arm in ('E','F') for name in legacy]+[(n,'S',1) for n in extra]


def run(mode,resume=None):
    version=check(mode);rows=inputs();queue=jobs(mode,rows);limits=Limits(**PROTOCOL['limits'])
    budget=PROTOCOL[mode];count=len(queue)
    if count>budget.get('tasks',9) or count*limits.calls>budget.get('calls',18) or count*limits.tokens>budget.get('tokens',45000):
        raise ValueError('batch too large')
    store=Store(ROOT/'.codepilot'/'m42b')
    if not resume:
        now=datetime.now(timezone.utc)
        folder=RESULTS/now.strftime('m42b-'+mode+'-%Y%m%dT%H%M%SZ')
        folder.mkdir()
        write(folder/'run.json',dict(start=now.isoformat(),deadline=time.time()+budget['seconds'],
              version=version,protocol=PROTOCOL,mode=mode,owner=uuid.uuid4().hex,ids={}))
    else:
        if not resume.startswith('m42b-'+mode+'-') or Path(resume).name!=resume:raise ValueError('bad run id')
        folder=RESULTS/resume
    print(folder.name,flush=True)
    with store.owner(read(folder/'run.json')['owner']):
        info=read(folder/'run.json')
        if info['version']!=version or info['mode']!=mode or info['protocol']!=PROTOCOL:raise ValueError('batch changed')
        for name,arm,i in queue:
            key=f'{name}.{arm}.{i}';path=folder/(key+'.json')
            if key not in info['ids']:
                if time.time()+limits.seconds>info['deadline']:raise TimeoutError('batch time')
                info['ids'][key]=create_arm(store,name,arm,version,limits,PROTOCOL['model'])
                write(folder/'run.json',info)
            tid=info['ids'][key];task=store.read(tid)
            if (task['fixture'],task['arm'],task['strategy'],task['provider'],task['limits'])!=(name,arm,version,PROTOCOL['model'],PROTOCOL['limits']):
                raise ValueError('wrong checkpoint')
            if task['state'] not in TERMINAL:
                if time.time()+limits.seconds>info['deadline']:raise TimeoutError('batch time')
                cls=ArmWorker
                if mode=='matrix':
                    from m42b.engine import PackedWorker,StructuredWorker
                    cls=StructuredWorker if arm=='S' else PackedWorker
                cls(store,arm,version,lambda:check(mode)).run(tid)
            task=store.read(tid,events=True)
            if task['state'] not in TERMINAL:raise KeyboardInterrupt
            if path.exists():
                if read(path)!=task:raise ValueError('evidence conflict')
            else:write(path,task)
            print(key,task['reason'],task['usage']['calls'],task['elapsed_ms'],flush=True)
            if task['state'] in ('STALE','UNCERTAIN') or task['reason'] in ('environment_error','timeout','invalid_evidence','model_unavailable','evidence_mismatch','baseline_mismatch') or task.get('budget')=='seconds':
                raise RuntimeError('batch stopped: '+key)
    return folder


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['replication','matrix'])
    parser.add_argument('--resume')
    args=parser.parse_args();run(args.mode,args.resume)
