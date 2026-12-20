"""M4.2 symbol-resolved bounded retrieval. No scorer, oracle or regression imports."""
import re
import subprocess
import tempfile
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

from cases import ROOT,digest
import locate

DEPTH, POOL, EDGES, TOP = 10, 64, 256, 3


@dataclass
class Method:
    file: str
    start: int
    end: int
    result: str
    params: list
    facts: dict = field(default_factory=lambda:defaultdict(list))


def index(sources, timeout=25):
    (ROOT/'.codepilot').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'.codepilot') as work:
        for name,text in sources.items():
            if not re.fullmatch(r'[\w$]+\.java', name):
                raise ValueError('invalid name')
            (Path(work)/name).write_text(text,encoding='utf-8')
        result=subprocess.run(['java','-Dstdout.encoding=UTF-8',str(ROOT/'m42/FlowIndex.java'),*sorted(sources)],
                              cwd=work,timeout=timeout,capture_output=True,encoding='utf-8',errors='replace')
    if result.returncode:
        raise RuntimeError(result.stderr[:500])
    methods={}
    for line in result.stdout.splitlines():
        kind,key,*data=line.split('\t')
        if kind=='method':
            file,start,end,ret,params=data
            methods[key]=Method(file,int(start),int(end),ret,params.split(',') if params else [])
        else:
            methods[key].facts[kind].append(data)
    return methods


def bindings(edge, env):
    def expand(val):
        expr=re.sub(r'\$([A-Za-z_]\w*)',lambda m:env.get(m[1], '?'),val)
        return expr if len(expr)<=120 else '?'
    return {k:expand(v) for k,v in zip(edge[6::2],edge[7::2])}


def expand(methods,frames,tests,depth=DEPTH,limit=POOL):
    # Start at the *outermost* public test frame, not at an unbound assertion helper.
    roots=[k for k in frames if methods[k].file in tests]
    if not roots:
        return {},[],['no matched public test frame']
    queue=deque([(roots[-1],{},[],())]); reached={}; edges=[]; notes=[]; seen=set()
    while queue:
        key,env,path,ancestors=queue.popleft()
        if key in ancestors:
            notes.append('cycle: '+key); continue
        identity=(key,tuple(env.items()))
        if identity in seen:
            continue
        seen.add(identity)
        m=methods[key]
        if m.file not in tests:
            if key not in reached and len(reached)>=limit:
                notes.append('pool limit');break
            reached.setdefault(key,[]).append((path,env))
        for line,var in m.facts['unknown']:
            notes.append(f'conditional/compound definition unknown: {key}:{line} {var}')
        if len(path)>=depth:
            notes.append('depth limit: '+key);continue
        local=set()
        for e in m.facts['call']:
            start,end,line,role,callee,expr=e[:6]
            if callee not in methods:
                continue
            if key in frames:
                site=frames[key]
                if not (int(start)<=site<=int(end) or site==int(line)):
                    continue
            elif role=='statement':
                continue
            if (line,callee,expr) in local:
                continue
            local.add((line,callee,expr))
            if len(edges)>=EDGES:
                return reached,edges,notes+['edge limit']
            args=bindings(e,env)
            link={'caller':key,'line':int(line),'callee':callee,'expression':expr,'role':role,
                  'arguments':args,'public':m.file in tests,'static_only':True}
            edges.append(link)
            queue.append((callee,args,[*path,link],(*ancestors,key)))
    return reached,edges,list(dict.fromkeys(notes))


def score(case,key,methods,paths,frames):
    m=methods[key]; facts=m.facts; path,env=paths[0]
    src=case.sources[m.file].splitlines()
    returns=[int(f[0]) for f in facts['return']]
    operations=[(int(line),op) for line,op,role in facts['op'] if role in ('return','guard')]
    outgoing={f[4] for f in facts['call'] if f[4] in methods and f[3]!='statement'}
    numbers=set(re.findall(r'\d+',case.problem))
    shared={v for _,v,role in facts['number'] if v in numbers and role=='return'}
    ops={op for _,op in operations}
    pure_forward=bool(outgoing) and not ops and not facts['number'] and len(returns)==1
    hard=ops.intersection({'DIVIDE','REMAINDER','LESS_THAN','GREATER_THAN','LESS_THAN_EQUAL','GREATER_THAN_EQUAL'})
    has_guard=bool(facts['guard'])
    pure_forward=pure_forward and not has_guard
    bound=any('?' not in v for v in env.values())
    kind='aggregation' if facts['branch'] else 'forwarder' if pure_forward else 'decision' if has_guard else 'calculation' if ops else 'transform' if facts['param'] else 'literal'
    features={'stack':20 if key in frames else 0,'returned_operation':5 if ops else 0,
              'division_or_comparison':4 if hard else 0,'parameter_dependency':3 if facts['param'] else 0,
              'static_binding':1 if bound else 0,'decision':5 if has_guard else 0,'loop_or_switch':9 if facts['branch'] else 0,
              'contract_literal':2 if shared else 0,'forwarder':-6 if pure_forward else 0,
              'literal_leaf':-4 if kind=='literal' else 0,'distance':-0.25*len(path),
              'local_return_dependency':2 if not outgoing and facts['param'] else 0}
    if any(f[3]=='return' and f[4] not in methods for f in facts['call']):
        features['library_transform']=2
    # Evidence line is independent of the edit policy. Prefer return expressions over signatures.
    returned=[(int(ln),op) for ln,op,role in facts['op'] if role=='return']
    evidence=next((ln for ln,op in returned if ln in returns and op in hard),None)
    if not evidence:
        evidence=next((ln for ln,op in returned if ln in returns),None)
    evidence=evidence or (returns[-1] if returns else m.start)
    return {'method':key,'file':f'fixtures/{case.name}/{m.file}','start_line':m.start,'end_line':m.end,
            'source':src[evidence-1].strip(),'evidence_line':evidence,'score':sum(features.values()),
            'role':kind,'weights':features,'reasons':[f'{k} {v:+g}' for k,v in features.items() if v],
            'trace':[f"{e['caller']}:{e['line']} → {e['callee']}" for e in path],
            'paths':[{'edges':p,'parameters':args} for p,args in paths],
            'definitions':facts['def'],'operations':operations,'returns':returns,'shared_numbers':sorted(shared)}


def retrieve(case,timeout=25,*,depth=DEPTH,limit=POOL):
    methods=index(case.sources,timeout)
    frames=locate.resolve_frames(case.failure,methods)
    reached,edges,notes=expand(methods,frames,case.tests,depth,limit)
    pool=sorted((score(case,k,methods,paths,frames) for k,paths in reached.items()),
                key=lambda r:(-r['score'],r['method']))
    for i,item in enumerate(pool,1):item['rank']=i
    return {'fixture':case.name,'mode':'flow-v2','visible_source_hashes':{k:digest(v) for k,v in case.sources.items()},
            'frames':frames,'edges':edges,'pool':pool,'candidates':pool[:TOP],
            'uncertainties':notes+['Static use-def and argument expressions, not runtime values.'],
            'status':'candidates' if pool else 'insufficient_evidence'}


def baseline(case,timeout=25):
    # Read the original trace before M1 truncates; rank() itself is unchanged.
    methods=locate.index_sources(case.sources,timeout=timeout)
    frames=locate.resolve_frames(case.failure,methods)
    valid=any(methods[k].file in case.tests for k in frames)
    candidates=locate.rank(case,methods,frames) if valid else []
    pool=[{'method':k,'file':f'fixtures/{case.name}/{methods[k].file}'}
          for k,_ in locate.trace(frames,methods,case.tests)] if valid else []
    return {'fixture':case.name,'mode':'original','visible_source_hashes':{k:digest(v) for k,v in case.sources.items()},
            'frames':frames,'pool':pool,'candidates':candidates,'edges':[],'status':'candidates' if candidates else 'insufficient_evidence'}
