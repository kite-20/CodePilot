"""M4.4 serial experiment. Reuses M4.3 task creation and the M3 ledger, never old answers."""
import argparse
import re
import time
import uuid
from datetime import datetime,timezone
from pathlib import Path
from cases import ROOT,FIXTURES,load_case,digest
from benchmark.audit import write,text
from m2.judge import PINNED,SUITES,reviewed_sources
from m2.ollama import PUBLIC
from m3.store import encode,TERMINAL
from m42.run import RESULTS,read
from m43 import run as previous
from m43.probe import Ledger
from m44.trial import Trial

BASE=ROOT/'m44'
DATA=BASE/'corpus'
CONFIG=read(BASE/'protocol.json')


def implementation():
    if any(CONFIG[k]!=previous.CONFIG[k] for k in ('limits','container_limit','model','options')):
        raise ValueError('incompatible M3 creation policy')
    return dict(previous=previous.version(), files={p.name:digest(text(p)) for p in BASE.iterdir()
                if p.suffix=='.py' or p.name=='protocol.json'})


def seal():
    path=BASE/'strategy.lock.json'
    if path.exists():raise ValueError('already sealed')
    write(path,dict(utc=datetime.now(timezone.utc).isoformat(),implementation=implementation()))


def version():
    lock=read(BASE/'strategy.lock.json')
    if lock['implementation']!=implementation():raise ValueError('strategy drift')
    manifest=read(DATA/'lock.json')
    if digest(text(DATA/'public.json'))!=manifest['public'] or manifest['strategy']!=digest(encode(lock)):
        raise ValueError('test set drift')
    audit=RESULTS/manifest['audit']
    if not re.fullmatch(r'audit44-\d{8}T\d{6}Z',audit.name) or audit.parent!=RESULTS:
        raise ValueError('invalid audit')
    if digest(text(audit/'summary.json'))!=manifest['summary']:
        raise ValueError('audit drift')
    return digest(encode([lock,manifest]))


def register():
    tasks=previous.register()
    if len(tasks)!=CONFIG['old']: raise ValueError('old inventory')
    for row in read(DATA/'public.json'):
        name=row['id'];files=[row['test'],*row['sources']];reg=row['regression']
        if not re.fullmatch('[a-z]+',name) or any(not re.fullmatch('[A-Za-z]+[.]java',f) for f in files+[reg]):
            raise ValueError('bad fixture path')
        if (name in FIXTURES and FIXTURES[name]!=tuple(files)) or name in tasks:raise ValueError('duplicate task')
        for f in files+[reg]:
            if PINNED.setdefault(f,row['pins'][f])!=row['pins'][f]:raise ValueError('pin conflict')
        FIXTURES[name]=tuple(files);SUITES[name]=(Path(files[0]).stem,Path(reg).stem);PUBLIC[name]=row['public']
        reviewed_sources(name)
        c=load_case(name)
        if digest(c.problem+'\n'+c.failure)!=PUBLIC[name]:raise ValueError('unreviewed input')
        tasks[name]=dict(spec=row['spec'],expr=row['expr'],node_ids=row['node_ids'],group='new_multi')
    if len(tasks)!=CONFIG['old']+CONFIG['new']: raise ValueError('new inventory')
    return tasks


def jobs(tasks):
    for name in tasks:
        for arm in CONFIG['arms']: yield name,0,arm
    for name in CONFIG['rotate']:
        for k in range(1,len(tasks[name]['node_ids'])):
            for arm in CONFIG['arms']: yield name,k,arm


def folder_for(name):
    if not re.fullmatch(r'm44-\d{8}T\d{6}Z-[a-f0-9]{8}',name):raise ValueError('invalid id')
    return RESULTS/name


def batch(resume=None):
    v=version();tasks=register();queue=list(jobs(tasks));budget=CONFIG['batch']
    paid=sum(arm!='first' for _,_,arm in queue)
    if len(queue)!=budget['cells'] or len(queue)*CONFIG['container_limit']>budget['checks'] or any(paid*CONFIG['limits'][k]>budget[k] for k in ('calls','tokens')):
        raise ValueError('batch budget')
    store=Ledger(ROOT/'.codepilot'/'m44')
    if resume:folder=folder_for(resume)
    else:
        now=datetime.now(timezone.utc);folder=folder_for(now.strftime('m44-%Y%m%dT%H%M%SZ-')+uuid.uuid4().hex[:8]);folder.mkdir()
        write(folder/'run.json',dict(utc=now.isoformat(),version=v,deadline=time.time()+budget['seconds'],
                                    config=CONFIG,owner=uuid.uuid4().hex,ids={}))
    print(folder.name,flush=True)
    with store.owner(read(folder/'run.json')['owner']):
        info=read(folder/'run.json')
        if info['version']!=v or info['config']!=CONFIG:raise ValueError('run mismatch')
        for name,k,arm in queue:
            key=f'{name}.{k}.{arm}';path=folder/(key+'.json');meta=tasks[name]
            if key not in info['ids']:
                if time.time()+CONFIG['limits']['seconds']>info['deadline']:raise TimeoutError('batch deadline')
                info['ids'][key]=previous.new(store,name,arm,k,meta,v);write(folder/'run.json',info)
            tid=info['ids'][key];t=store.read(tid)
            if (t['fixture'],t['rotation'],t['arm'],t['limits'],t['strategy'],t['node_ids'])!=(name,k,arm,CONFIG['limits'],v,meta['node_ids']):
                raise ValueError('wrong checkpoint')
            if t['state'] not in TERMINAL:
                if time.time()+CONFIG['limits']['seconds']>info['deadline']:raise TimeoutError('batch deadline')
                Trial(store,arm,v,version,spec=meta['spec'],expr=meta['expr']).run(tid)
            t=store.read(tid,events=True);t['checks']=store.receipts(tid)
            if t['state'] not in TERMINAL:raise KeyboardInterrupt
            if path.exists():
                if read(path)!=t:raise ValueError('different sealed cell')
                continue
            write(path,t);print(key,t['reason'],t['usage']['calls'],t['elapsed_ms'],flush=True)
            if t['state'] in ('UNCERTAIN','STALE') or t.get('budget')=='seconds' or t['reason'] in (
                'timeout','environment_error','model_unavailable','evidence_mismatch','invalid_evidence','baseline_mismatch','model_error'):
                raise RuntimeError('stopped, inspect '+key+' before explicit resume')
    return folder

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--resume');args=p.parse_args();batch(args.resume)
