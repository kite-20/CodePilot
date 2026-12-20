"""Holdout-only fixed-source audit. Never consume unreviewed edits here."""
from datetime import datetime, timezone
from pathlib import Path
import time

from benchmark.audit import EXPECTED, text,write
from cases import ROOT,digest
from evaluate import read
from m2 import sandbox
from m2.judge import BUILD,parse_result
from m3.store import encode
from m42.run import DIR,HOLD,RESULTS,strategy

PIN='bfa9878711be1a2e8c53fa59bc471b13aff62ce50b4b64cd66fa55f2de7ca807'


def rows():
    if digest(text(HOLD/'manifest.json'))!=PIN:raise ValueError('unapproved manifest')
    return read(HOLD/'manifest.json')['rows']


def material(row):
    base=ROOT/'fixtures'/row['id']
    src={f:text(base/f) for f in [row['test'],*row['sources']]}
    src[row['regression']]=text(ROOT/'judge'/row['regression'])
    spec=HOLD/'oracle'/(row['id']+'.json')
    if (digest(text(spec))!=row['oracle'] or digest(text(base/'README.md'))!=row['readme']
        or {k:digest(v) for k,v in src.items()}!=row['pins']):raise ValueError('material drift')
    gold=read(spec)
    if gold['file'] not in row['sources'] or src[gold['file']].count(gold['before'])!=1:raise ValueError('invalid binding')
    return src,gold


def audit():
    lock=read(DIR/'strategy.lock.json')
    if lock['strategy']!=strategy():raise ValueError('strategy mismatch')
    folder=RESULTS/datetime.now(timezone.utc).strftime('audit42-%Y%m%dT%H%M%SZ')
    folder.mkdir();print(folder,flush=True)
    deadline=time.monotonic()+900
    summary={'manifest':PIN,'probe':sandbox.probe(deadline),'tasks':{}}
    public=[]
    for r in rows():
        src,gold=material(r);name=r['id'];record={}
        script=BUILD+''.join(f'step {label} java -Xmx64m -cp . {Path(r[k]).stem}\n' for label,k in [('original','test'),('regression','regression')])
        for kind,want in EXPECTED.items():
            files=src.copy()
            if kind!='baseline':files[gold['file']]=files[gold['file']].replace(gold['before'],gold[kind],1)
            start=time.monotonic()
            run=sandbox._run(script,deadline,sandbox.bundle(files),seconds=18)
            if run.returncode:raise RuntimeError('container error '+str(run.returncode))
            out=parse_result(name,run.stdout);steps=out['steps']
            match=steps['compile']['exit']==0 and all(steps.get(label,{}).get('passed') is value and
                      (value or 'java.lang.AssertionError:' in steps[label]['output'])
                      for label,value in zip(('original','regression'),want))
            record[kind]=dict(out,matches=match,elapsed_ms=round((time.monotonic()-start)*1000),hashes={f:digest(v) for f,v in files.items()})
            write(folder/(name+'.json'),record)
        ok=all(t['matches'] for t in record.values());print(name,ok,flush=True)
        summary['tasks'][name]=ok;write(folder/'summary.json',summary)
        if not ok:continue
        original=record['baseline']['steps']['original']
        pins={f:r['pins'][f] for f in [r['test'],*r['sources']]}
        report={'fixture':name,'mode':'isolated_original','model_called':False,'source_hashes':pins,
                'runs':[{'variant':'baseline','suites':{'original':original}}]}
        p=ROOT/'examples'/f'{name}.json'
        if p.exists():
            if read(p)!=report:raise ValueError('public version drift')
        else:write(p,report)
        problem=text(ROOT/'fixtures'/name/'README.md').split('\n\n')[1].strip()
        info={k:v for k,v in r.items() if k not in ('oracle','title')}
        public.append(dict(info,public=digest(problem+'\n'+original['output']),
                   input_version=digest(encode([pins,problem,original])),acceptance_version=digest(encode([r['pins'][r['regression']],r['oracle']]))))
    if len(public)!=8:raise ValueError('holdout audit failed')
    if (HOLD/'data.lock.json').exists():
        if read(HOLD/'public.json')!=public:raise ValueError('changed frozen holdout')
    else:
        write(HOLD/'public.json',public)
        write(HOLD/'data.lock.json',{'strategy':digest(encode(lock)),'public':digest(text(HOLD/'public.json')),
              'audit':folder.name,'manifest':PIN,'sealed':datetime.now(timezone.utc).isoformat()})


if __name__=='__main__':audit()
