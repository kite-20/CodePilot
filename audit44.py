"""Fixed variant audit only. Not imported by the experiment runner."""
from m44.run import BASE,DATA,ROOT,RESULTS,implementation,write,read,text,encode,digest,datetime,timezone,load_case,FIXTURES
from m42.flow import retrieve
from m42b.editor import discover,reachable
from benchmark.audit import EXPECTED
from m2 import sandbox
from m2.judge import BUILD,parse_result
import time

PIN='d308e9023103a8c0d066366cfa7d26ba5b6f15649518dded4e8d580738f83a51'


def audit():
    lock=read(BASE/'strategy.lock.json');manifest=read(DATA/'manifest.json')
    if lock['implementation']!=implementation() or digest(text(DATA/'manifest.json'))!=PIN or manifest['utc']<=lock['utc']:
        raise ValueError('not frozen')
    if len(manifest['rows'])!=4:raise ValueError('audit limit')
    folder=RESULTS/datetime.now(timezone.utc).strftime('audit44-%Y%m%dT%H%M%SZ');folder.mkdir()
    deadline=time.monotonic()+600;index={'pin':PIN,'probe':sandbox.probe(deadline),'checks':{}};print(folder.name,flush=True)
    public=[]
    for row in manifest['rows']:
        name=row['id'];folder_src=ROOT/'fixtures'/name;oracle=DATA/'oracle'/f'{name}.json';spec=read(oracle)
        test=row['test'];reg=row['regression'];files=[test,*row['sources']]
        problem=text(folder_src/'README.md').split('\n\n')[1].strip()
        src={f:text(folder_src/f) for f in files};src[reg]=text(ROOT/'judge'/reg)
        if digest(text(oracle))!=row['oracle'] or digest(problem)!=row['problem'] or {k:digest(v) for k,v in src.items()}!=row['pins']:
            raise ValueError('unreviewed material')
        if spec['file'] not in row['sources'] or src[spec['file']].count(spec['before'])!=1:raise ValueError('binding')
        results={}
        for kind,states in EXPECTED.items():
            variant=src.copy();f=spec['file']
            if kind!='baseline':variant[f]=variant[f].replace(spec['before'],spec[kind],1)
            script=BUILD+f'step original java -Xmx64m -cp . {test[:-5]}\nstep regression java -Xmx64m -cp . {reg[:-5]}\n'
            res=sandbox._run(script,deadline,sandbox.bundle(variant),seconds=18)
            if res.returncode:raise RuntimeError('container failed')
            result=parse_result(name,res.stdout);steps=result['steps'];ok=steps['compile']['exit']==0 and all(
                steps[k]['passed'] is state and (state or 'java.lang.AssertionError:' in steps[k]['output'])
                for k,state in zip(('original','regression'),states))
            results[kind]=dict(result,matches=ok,hashes={k:digest(v) for k,v in variant.items()});write(folder/f'{name}.json',results)
        index['checks'][name]=all(v['matches'] for v in results.values());write(folder/'summary.json',index)
        if not index['checks'][name]:raise RuntimeError('variant audit failed '+name)
        casefile=ROOT/'examples'/f'{name}.json';original=results['baseline']['steps']['original']
        doc={'fixture':name,'mode':'isolated_original','model_called':False,'source_hashes':{f:row['pins'][f] for f in files},
             'runs':[{'variant':'baseline','suites':{'original':original}}]}
        if casefile.exists():
            if read(casefile)!=doc:raise ValueError('public evidence changed')
        else:write(casefile,doc)
        FIXTURES[name]=tuple(files);case=load_case(name);menu=reachable(discover(case),retrieve(case))
        if len(menu)<2:raise ValueError('not multi-choice')
        meta={k:v for k,v in row.items() if k!='oracle'}
        public.append(dict(meta,public=digest(problem+'\n'+original['output']),node_ids=[m['node_id'] for m in menu]))
        print(name,'PASS',len(menu),flush=True)
    if (DATA/'lock.json').exists():
        if read(DATA/'public.json')!=public:raise ValueError('published menu drift')
    else:
        write(DATA/'public.json',public)
        write(DATA/'lock.json',dict(utc=datetime.now(timezone.utc).isoformat(),strategy=digest(encode(lock)),
              public=digest(text(DATA/'public.json')),audit=folder.name,pin=PIN,summary=digest(text(folder/'summary.json'))))

if __name__=='__main__':audit()
