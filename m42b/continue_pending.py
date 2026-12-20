"""Explicit post-stop continuation: acknowledge already terminal timeouts, never retry them."""
import argparse
import time
from datetime import datetime,timezone
from pathlib import Path

from cases import ROOT,digest
from m2 import sandbox,ollama
from m3.policy import Limits
from m3.store import Store,TERMINAL,encode
from m42.worker import create_arm
from m42b.batch import PROTOCOL,RESULTS,check,jobs,inputs,read,write
from m42b.engine import PackedWorker,StructuredWorker


def finish(name,ack):
    if Path(name).name!=name or not name.startswith('m42b-matrix-'):raise ValueError('invalid directory')
    folder=RESULTS/name;state=read(folder/'run.json');store=Store(ROOT/'.codepilot'/'m42b')
    with store.owner(state['owner']):
        state=read(folder/'run.json');v=check('matrix');queue=jobs('matrix',inputs())
        if state['version']!=v or state['protocol']!=PROTOCOL or state['mode']!='matrix':raise ValueError('protocol drift')
        limits=Limits(**PROTOCOL['limits']);budget=PROTOCOL['matrix']
        if len(queue)>budget['tasks'] or any(len(queue)*getattr(limits,k)>budget[k] for k in ('calls','tokens')):
            raise ValueError('budget exceeded')
        old=state['ids'];keys=[f'{n}.{a}.{i}' for n,a,i in queue]
        if list(old)!=keys[:len(old)]:raise ValueError('non-prefix ledger')
        for k,tid in old.items():
            t=store.read(tid,events=True)
            if t['state'] not in ('SUCCEEDED','FAILED') or t!=read(folder/f'{k}.json'):
                raise ValueError('missing terminal evidence')
            if t['reason'] in ('environment_error','invalid_evidence','evidence_mismatch','model_unavailable','baseline_mismatch'):
                raise ValueError('do not resume environmental failure')
        last=store.read(ack)
        if (not old or ack!=list(old.values())[-1] or last.get('budget')!='seconds' or last['state']!='FAILED'
                or last['usage']['unknown_calls']):raise ValueError('only acknowledge last confirmed timeout')
        if time.time()+limits.seconds>state['deadline']:raise TimeoutError('original batch expired')
        probe=sandbox.probe(time.monotonic()+30);ollama.check_local(PROTOCOL['model'],time.monotonic()+5)
        record={'original_prefix':dict(old),'stop_id':ack,'stop_snapshot':digest(encode(last)),
                'deadline':state['deadline'],'probe':probe,'utc':datetime.now(timezone.utc).isoformat(),
                'reason':'explicit continuation after environment recheck; preserve failed cell, no retry'}
        write(folder/f'continue-{ack}.json',record)
        for n,a,i in queue[len(old):]:
            if time.time()+limits.seconds>state['deadline']:raise TimeoutError('original batch expired')
            key=f'{n}.{a}.{i}';tid=create_arm(store,n,a,v,limits,PROTOCOL['model']);old[key]=tid
            write(folder/'run.json',state)
            cls=StructuredWorker if a=='S' else PackedWorker
            cls(store,a,v,lambda:check('matrix')).run(tid)
            t=store.read(tid,events=True)
            if t['state'] not in TERMINAL:raise KeyboardInterrupt
            write(folder/(key+'.json'),t);print(key,t['reason'],t['usage']['calls'],t['elapsed_ms'],flush=True)
            if t['state'] in ('STALE','UNCERTAIN') or t['reason'] in ('environment_error','model_unavailable','timeout','invalid_evidence','baseline_mismatch','evidence_mismatch') or t.get('budget')=='seconds':
                raise RuntimeError('batch stopped: '+key)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('batch');p.add_argument('--ack-timeout',required=True)
    args=p.parse_args();finish(args.batch,args.ack_timeout)
