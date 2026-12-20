"""Frozen runner. A task is a fresh M3 id for one fixture, rotation and arm."""
import argparse
import json
import re
import time
import uuid
from datetime import datetime,timezone
from pathlib import Path
from cases import ROOT,FIXTURES,load_case,digest
from benchmark.audit import write,text
from m2.judge import PINNED,SUITES,reviewed_sources
from m2.ollama import PUBLIC,MODELS,OPTIONS
from m3.store import encode,TERMINAL
from m3.policy import create,Limits
from m42.run import RESULTS,read,inputs
from m42.flow import retrieve
from m42b.editor import discover,reachable
from m42b.batch import check,HERE
from m43.gate import version as gate_version
from m43.contracts import OLD,ADAPTERS
from m43.team import Team
from m43.probe import Ledger

BASE=ROOT/'m43'
DATA=BASE/'corpus'
GATE=RESULTS/'gate43-20261219T134908Z'
CONFIG=read(BASE/'protocol.json')


def implementation():
    gate=read(GATE/'gate.json')
    if gate['version']!=gate_version() or len(gate['passed'])!=5:raise ValueError('recovery gate not passed')
    for name,r in gate['passed'].items():
        if not r['equal'] or digest(text(GATE/(name+'.json')))!=r['records']:raise ValueError('gate evidence changed')
    if OPTIONS!=CONFIG['options']:raise ValueError('model options changed')
    return dict(files={p.name:digest(text(p)) for p in BASE.iterdir() if p.suffix=='.py' or p.name=='protocol.json'},
                model=MODELS[CONFIG['model']],v42b=check('matrix'),gate=digest(encode(gate)))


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
    return digest(encode([lock,manifest]))


def register():
    inputs_old=inputs();scope=read(HERE/'scope.json')['inventory'];tasks={}
    for name,spec in OLD.items():
        ids=scope[name]['located_nodes']
        tasks[name]=dict(spec=list(spec),expr=ADAPTERS[name],node_ids=ids,group='old_multi' if len(ids)>1 else 'old_single')
    for row in read(DATA/'public.json'):
        name=row['id'];files=[row['test'],*row['sources']];reg=row['regression']
        if not re.fullmatch('[a-z]+',name) or any(not re.fullmatch('[A-Za-z]+[.]java',f) for f in files+[reg]):
            raise ValueError('bad fixture path')
        if any(r['id']==name for r in inputs_old) or name in tasks:raise ValueError('duplicate task')
        for f in files+[reg]:
            if PINNED.setdefault(f,row['pins'][f])!=row['pins'][f]:raise ValueError('pin conflict')
        FIXTURES[name]=tuple(files);SUITES[name]=(Path(files[0]).stem,Path(reg).stem);PUBLIC[name]=row['public']
        reviewed_sources(name)
        c=load_case(name)
        if digest(c.problem+'\n'+c.failure)!=PUBLIC[name]:raise ValueError('unreviewed input')
        tasks[name]=dict(spec=row['spec'],expr=row['expr'],node_ids=row['node_ids'],group='new_multi')
    return tasks


def jobs(tasks):
    for name,m in tasks.items():
        count=len(m['node_ids']) if m['group']=='old_multi' else 1
        for rotation in range(count):
            for arm in CONFIG['arms']:yield name,rotation,arm


def new(store,name,arm,k,meta,v):
    cap=CONFIG['container_limit']
    class Bound:
        def create(self,data):
            return store.create(dict(data,rotation=k,arm=arm,strategy=v,node_ids=meta['node_ids'],validation_cap=cap,
                                     experiment_key=digest(encode([meta['spec'],meta['expr'],k,cap]))))
    return create(Bound(),name,'offline_rules' if arm=='first' else CONFIG['model'],Limits(**CONFIG['limits']))


def folder_for(name):
    if not re.fullmatch(r'm43-\d{8}T\d{6}Z-[a-f0-9]{8}',name):raise ValueError('invalid id')
    return RESULTS/name


def batch(resume=None):
    v=version();tasks=register();queue=list(jobs(tasks));budget=CONFIG['batch']
    paid=sum(arm!='first' for _,_,arm in queue)
    if len(queue)>budget['cells'] or any(paid*CONFIG['limits'][k]>budget[k] for k in ('calls','tokens')):
        raise ValueError('batch budget')
    store=Ledger(ROOT/'.codepilot'/'m43')
    if resume:folder=folder_for(resume)
    else:
        now=datetime.now(timezone.utc);folder=folder_for(now.strftime('m43-%Y%m%dT%H%M%SZ-')+uuid.uuid4().hex[:8]);folder.mkdir()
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
                info['ids'][key]=new(store,name,arm,k,meta,v);write(folder/'run.json',info)
            tid=info['ids'][key];t=store.read(tid)
            if (t['fixture'],t['rotation'],t['arm'],t['limits'],t['strategy'],t['node_ids'])!=(name,k,arm,CONFIG['limits'],v,meta['node_ids']):
                raise ValueError('wrong checkpoint')
            if t['state'] not in TERMINAL:
                if time.time()+CONFIG['limits']['seconds']>info['deadline']:raise TimeoutError('batch deadline')
                Team(store,arm,v,version,spec=meta['spec'],expr=meta['expr']).run(tid)
            t=store.read(tid,events=True);t['checks']=store.receipts(tid)
            if t['state'] not in TERMINAL:raise KeyboardInterrupt
            if path.exists():
                if read(path)!=t:raise ValueError('different sealed cell')
                continue
            write(path,t);print(key,t['reason'],t['usage']['calls'],t['elapsed_ms'],flush=True)
            if t['state'] in ('UNCERTAIN','STALE') or t.get('budget')=='seconds' or t['reason'] in (
                'timeout','environment_error','model_unavailable','evidence_mismatch','invalid_evidence','baseline_mismatch'):
                raise RuntimeError('stopped, inspect '+key+' before explicit resume')
    return folder

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--resume');args=p.parse_args();batch(args.resume)
