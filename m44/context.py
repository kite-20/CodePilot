"""Pure public projection. No task labels, oracle, or regression data as prompt fields."""
import json
from itertools import product
from cases import digest
from m3.store import encode
from m43.contracts import expected, validate
from m43.stable import body, canonical


def boundaries(spec):
    """Three contract-only probes: endpoints/transition or high-sensitivity Boolean corner."""
    _, kind, n, _, relation = spec
    if kind == 'boolean' and n:
        domain = [list(p) for p in product((False, True), repeat=n)]
        def sensitivity(p):
            return sum(expected(spec, p) != expected(spec, p[:i]+[not v]+p[i+1:])
                       for i, v in enumerate(p))
        pivot = max(domain, key=sensitivity)
        opposite = [not v for v in pivot]
        other = [p for p in domain if expected(spec,p)!=expected(spec,pivot)]
        points = list(dict.fromkeys(tuple(x) for x in [pivot,opposite]+other+domain))[:3]
    elif n == 1:
        lo, hi = (relation['min'], relation['max']) if isinstance(relation, dict) else (0,23)
        points = [[lo], [hi], [next((i for i in range(lo+1, hi) if expected(spec,[i])!=expected(spec,[lo])), (lo+hi)//2)]]
    elif n == 3:
        points = [[0,0,1],[100,100,100],[100,1,2]]
    elif kind == 'boolean':
        points = [[False],[True]*5,[True,False,True]]
    elif relation == 'average':
        points = [[-1],[20]*5,[-1,0,20]]
    else:
        points = [[0],[100]*5,[0,100]]
    rows = [{'args':list(x),'expected':expected(spec,list(x))} for x in points]
    return validate(spec, encode({'cases':rows}))


def fingerprint(case, node):
    src = case.sources[node['file']]
    return node['file'], digest(src[:node['start']]+node['after']+src[node['end']:])


def remaining(case, display, excluded):
    if not excluded:
        return display
    return [n for n in display if n['node_id'] != excluded['node_id'] and
            fingerprint(case,n) != (excluded['file'],excluded['updated'])]


def project(case, loc, display, model, notice='', cap=1792):
    # A site is listed once. Distinct alternatives at that site remain separate choices.
    sites, options = [], []
    targets = {n['method'] for n in display}
    sources = {}
    for row in canonical(loc)['pool']:
        key = row['method']
        if key in targets:
            lines = case.sources[row['file'].split('/')[-1]].splitlines()
            sources[key] = '\n'.join(lines[row['start_line']-1:row['end_line']])
    for i,n in enumerate(display,1):
        site = [n['file'],n['line'],n['start'],n['before']]
        if site not in sites:
            sites.append(site)
        options.append([i,sites.index(site)+1,n['after']])
    calls = sorted({e['expression'] for r in loc['pool'] for p in r.get('paths',[])
                    for e in p['edges'] if e.get('public')})
    data = {'业务':case.problem,'公开失败':case.failure.splitlines()[0], '静态调用':calls,
            '源码':sources,'位置':sites,'候选':options}
    if notice:
        data['公开反馈'] = notice
    msg = ('修复 Java。位置按1起编号：[文件,行,偏移,原文]。候选：[choice,位置编号,替换文本]。'
           '只选一项，返回 JSON，0 放弃。\n'+json.dumps(data,ensure_ascii=False,separators=(',',':')))
    meta = dict(ids=[n['node_id'] for n in display], included=list(sources), bytes=len(msg.encode()))
    if not display:
        meta['stop']='empty_menu'
    elif targets != set(sources):
        meta['stop']='missing_target_context'
    elif meta['bytes'] > cap:
        meta['stop']='prompt_overflow'
    schema={'type':'object','properties':{'choice':{'type':'integer','enum':list(range(len(display)+1))}},
            'required':['choice'],'additionalProperties':False}
    return meta,body(model,msg,schema)
