"""Transport capture, not a model benchmark: force two stages without relying on model sampling."""
import json
import os
import subprocess
import sys
from unittest.mock import patch
from cases import ROOT,load_case,digest
from benchmark.audit import write,text
from m3.store import Store,encode
from m3.policy import Limits
from m42.run import inputs,read,RESULTS
from m42.worker import create_arm
from m42b.batch import check
from m43.stable import StablePacked,StableMenu,project,menu_project,record

NAMES=('admission','postage','ferry','meter')
MODEL='qwen2:1.5b'


def version():return digest(check('matrix')+text(ROOT/'m43/stable.py'))


def drive(tid,stop=''):
    inputs();store=Store(ROOT/'.codepilot'/'gate43');t=store.read(tid);menu=t['fixture']=='dispatch'
    captured=[]
    def api(path,timeout,payload=None):
        if path=='version':return {'version':'transport-double'}
        if path!='generate':raise ValueError(path)
        captured.append(record(payload))
        # Force deterministic invalid proposals for retry. The menu trial uses the real Docker judge.
        n=len(worker.t['attempts'])
        answer={'choice':1} if menu else {'target':1,'cause':'capture','plan':'capture','after':f'return {n};'}
        return {'done':True,'model':MODEL,'response':json.dumps(answer),'prompt_eval_count':10,'eval_count':5}
    def hook(stage):
        if stage==stop:
            if stage=='LOCATED':os._exit(73)
            raise KeyboardInterrupt
    cls=StableMenu if menu else StablePacked
    worker=cls(store,t['arm'],version(),version,on_checkpoint=hook)
    with patch('m2.ollama.check_local'),patch('m2.ollama.local_api',side_effect=api):
        result=worker.run(tid)
    print(json.dumps({'pid':os.getpid(),'requests':captured,'usage':result['usage'],'state':result['state']}))


def rebuild(t):
    case=load_case(t['fixture']);result=[];notice='';prev=[]
    for a in t['attempts']:
        if 'menu' in t:
            payload=menu_project(case,t['location'],t['menu'],prev[-1]['choice'] if prev else None,notice,MODEL)[1]
        else:payload=project(case,t['location'],prev,notice,MODEL)[2]
        snap=record(payload)
        if snap['sha256']!=a['call']['wire_sha256']:raise ValueError('scoring drift')
        result.append(snap);prev.append(a)
        if a.get('failure')=='invalid_patch':notice='请返回一个不同于原行且合法的单行 return 语句。'
        if 'verification' in a:
            from repair import feedback
            notice=feedback(a['verification'],a['file'])
    return result


def run(folder):
    inputs();store=Store(ROOT/'.codepilot'/'gate43')
    old=read(folder/'old.json')
    if len(old)!=18 or {n for n,r in old.items() if not r['same']}!=set(NAMES):raise ValueError('legacy repro gate')
    if (folder/'gate.json').exists():raise ValueError('already archived')
    summary={}
    for n in (*NAMES,'dispatch'):
        trials=[]
        for stops in [('',),('LOCATED','PROPOSED','FEEDBACK','','')]:
            tid=create_arm(store,n,'menu' if n=='dispatch' else 'packed',version(),Limits(seconds=180),MODEL)
            captures=[];runs=[]
            for stop in stops:
                proc=subprocess.Popen([sys.executable,'-X','utf8','-m','m43.gate','child',tid,stop],cwd=ROOT,
                                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8')
                stdout,stderr=proc.communicate(timeout=100)
                if stop=='LOCATED' and proc.returncode==73:
                    runs.append({'pid':proc.pid,'exit':73});continue
                if proc.returncode:raise RuntimeError(stderr)
                item=json.loads(stdout);captures.extend(item.pop('requests'));runs.append(item)
            t=store.read(tid,events=True)
            if captures!=rebuild(t) or len(captures)!=2 or t['usage']['calls']!=2:raise ValueError('retry or capture missing')
            trials.append({'runs':runs,'requests':captures,'task':t})
        if trials[0]['requests']!=trials[1]['requests'] or trials[0]['task']['usage']!=trials[1]['task']['usage']:
            raise ValueError('different after resume: '+n)
        filename=folder/(n+'.json')
        write(filename,{'mode':'test_transport_not_model','trials':trials})
        summary[n]=dict(equal=True,first=trials[0]['requests'][0]['sha256'],retry=trials[0]['requests'][1]['sha256'],
                        records=digest(text(filename)),calls_per_trial=2)
        print(n,summary[n],flush=True)
    write(folder/'gate.json',{'version':version(),'mode':'test_transport_not_model','passed':summary})

if __name__=='__main__':
    if sys.argv[1]=='child':drive(*sys.argv[2:])
    else:run(RESULTS/sys.argv[1])
