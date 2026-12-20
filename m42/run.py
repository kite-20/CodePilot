"""Frozen M4.2 runner. The labels and reference edits live only in the post-run scorer."""
import argparse
import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from cases import ROOT, FIXTURES, digest, load_case
from benchmark.audit import catalog, text, write
from benchmark.registry import register
from evaluate import read, version
from m2.ollama import MODELS, OPTIONS, PUBLIC
from m2.judge import PINNED, SUITES, reviewed_sources
from m3.policy import Limits
from m3.store import Store, TERMINAL, encode
from m42 import flow
from m42.context import projection
from m42.worker import ArmWorker,create_arm

DIR=ROOT/'m42'
RESULTS=ROOT/'experiments'
HOLD=DIR/'holdout'


def strategy():
    legacy=read(ROOT/'benchmark/freeze.json')
    if legacy['files']!=version():
        raise ValueError('M4.1 lock mismatch')
    return {'files':{p.name:digest(text(p)) for p in sorted(DIR.iterdir())
                     if p.suffix in ('.py','.java') or p.name=='protocol.json'},
            'baseline_lock':digest(text(ROOT/'benchmark/freeze.json')),
            'options':OPTIONS,'model':MODELS['qwen2:1.5b']}


def inputs():
    register()
    rows=[{k:r[k] for k in ('id','level','split','supported','input_version','acceptance_version')} for r in catalog()]
    for row in read(HOLD/'public.json'):
        name=row['id']
        if not re.fullmatch('[a-z]+',name) or name in {r['id'] for r in rows}:
            raise ValueError('ambiguous task')
        files=[row['test'],*row['sources']]
        reg=row['regression']
        if any(not re.fullmatch('[A-Za-z]+[.]java',f) for f in files+[reg]):
            raise ValueError('invalid filename')
        for f in files+[reg]:
            if PINNED.setdefault(f,row['pins'][f])!=row['pins'][f]:
                raise ValueError('file pin conflict')
        FIXTURES[name]=tuple(files)
        SUITES[name]=(Path(files[0]).stem,Path(reg).stem)
        PUBLIC[name]=row['public']
        reviewed_sources(name)
        rows.append({k:row[k] for k in ('id','level','split','supported','input_version','acceptance_version')})
    for r in rows:
        c=load_case(r['id'])
        if digest(c.problem+'\n'+c.failure)!=PUBLIC[r['id']]:
            raise ValueError('unapproved inputs')
    return rows


def verify_lock():
    lock=read(DIR/'strategy.lock.json')
    if lock['strategy']!=strategy():
        raise ValueError('strategy drift')
    manifest=read(HOLD/'data.lock.json')
    if digest(text(HOLD/'public.json'))!=manifest['public'] or manifest['strategy']!=digest(encode(lock)):
        raise ValueError('dataset drift')
    return digest(encode([lock,manifest]))


def folder_for(name):
    if not re.fullmatch('m42-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}',name):
        raise ValueError('invalid run id')
    return RESULTS/name


def locate_one(case,arm,timeout=25):
    start=time.monotonic()
    result=(flow.baseline if arm=='A' else flow.retrieve)(case,timeout)
    result['elapsed_ms']=round((time.monotonic()-start)*1000)
    result['selection']={k:projection(case,result,k)[1] for k in ('A' if arm=='A' else 'BCD')}
    return result


def one(store,folder,run,row,arm,config):
    key=row['id']+'.'+arm
    path=folder/(key+'.json')
    if not row['supported']:
        if not path.exists():
            write(path,dict(fixture=row['id'],arm=arm,state='unsupported',accepted=False,reason='unsupported'))
        return read(path)
    if key not in run['ids']:
        count=len(run['ids'])+1
        limits=config['limits']; batch=config['batch']
        if count>batch['tasks'] or any(count*limits[k]>batch[k] for k in ('tokens','calls')):
            raise ValueError('batch capacity exhausted')
        run['ids'][key]=create_arm(store,row['id'],arm,run['version'],Limits(**limits),config['model'])
        write(folder/'run.json',run)
    tid=run['ids'][key]
    task=store.read(tid)
    if (task['arm'],task['fixture'],task['strategy'],task['limits'],task['provider'])!=(arm,row['id'],run['version'],config['limits'],config['model']):
        raise ValueError('wrong checkpoint')
    if task['state'] not in TERMINAL:
        if time.time()+config['limits']['seconds']>run['deadline']:
            raise TimeoutError('batch deadline')
        ArmWorker(store,arm,run['version'],verify_lock).run(tid)
    task=store.read(tid,events=True)
    if task['state'] not in TERMINAL:
        raise KeyboardInterrupt
    if path.exists() and read(path)!=task:
        raise ValueError('audit mismatch')
    if not path.exists():write(path,task)
    return task


def run_batch(resume=None,through='holdout'):
    v=verify_lock(); rows=inputs(); config=read(DIR/'protocol.json')
    store=Store(ROOT/'.codepilot'/'m42')
    if resume:
        folder=folder_for(resume)
    else:
        now=datetime.now(timezone.utc)
        folder=folder_for(now.strftime('m42-%Y%m%dT%H%M%SZ-')+uuid.uuid4().hex[:8])
        folder.mkdir()
        write(folder/'run.json',{'version':v,'created':now.isoformat(),'deadline':time.time()+config['batch']['seconds'],
                                  'ids':{},'owner':uuid.uuid4().hex,'config':config,'rows':rows})
    print(folder.name,flush=True)
    with store.owner(read(folder/'run.json')['owner']):
        run=read(folder/'run.json')
        if (run['version'],run['rows'],run['config'])!=(v,rows,config):raise ValueError('batch drift')
        for split in config['order']:
            for r in (r for r in rows if r['split']==split):
                for arm in 'AB':
                    path=folder/(r['id']+'.'+arm+'.loc.json')
                    if not path.exists():
                        if time.time()+25>run['deadline']:raise TimeoutError('batch deadline')
                        write(path,locate_one(load_case(r['id']),arm))
                for arm in config['arms']:
                    result=one(store,folder,run,r,arm,config)
                    print(split,r['id'],arm,result['reason'],result.get('elapsed_ms',0),flush=True)
                    if (result['state'] in ('STALE','UNCERTAIN') or result['reason'] in
                        ('environment_error','model_unavailable','timeout','baseline_mismatch','invalid_evidence','evidence_mismatch')
                        or result.get('budget')=='seconds'):
                        raise RuntimeError('stop on non-business failure: '+r['id']+' '+arm)
            if split==through:break
    return folder


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume')
    parser.add_argument('--through',choices=['dev','frozen','history','holdout'],default='holdout')
    parser.add_argument('--inspect',metavar='TASK')
    args=parser.parse_args()
    if args.inspect:
        verify_lock(); names={r['id'] for r in inputs()}
        if args.inspect not in names:parser.error('unknown task')
        print(json.dumps(locate_one(load_case(args.inspect),'D'),ensure_ascii=False,indent=2))
    else:
        run_batch(args.resume,args.through)
