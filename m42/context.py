"""Policy-aware edit projection. Candidate legality is not an input to flow ranking."""
import re
from dataclasses import replace

from m2.provider import context
from m2.ollama import prompt
from cases import digest

MAX_PROMPT_BYTES=1792
MAX_CODE=950
MAX_TARGETS=3


def allowed(case,row):
    file=row['file'].rsplit('/',1)[-1]
    if file in case.tests or file not in case.sources or row['file']!=f'fixtures/{case.name}/{file}':
        return False
    line=row['evidence_line']
    if not row['start_line']<=line<=row['end_line']:
        return False
    source=case.sources[file].splitlines()[line-1].strip()
    return (source==row['source'] and
            bool(re.fullmatch(r'return [a-zA-Z_]\w*\s*[/<>]\s*\d+;',source)))


def options(case,report,arm):
    # A and B are the unfiltered controls, not the deployable selector.
    pool=report['pool'] if arm in 'CD' else report['candidates']
    return [r for r in pool if arm in 'AB' or allowed(case,r)][:MAX_TARGETS]


def build(case, report, arm, previous=(), feedback=''):
    targets=options(case,report,arm)
    request=replace(context(case,dict(report,candidates=targets)),feedback=feedback)
    log={'arm':arm,'targets':[],'read_only':[],'omitted':[],'bindings':[],'chain':[]}
    if arm in 'AB':
        log['targets']=[{'method':t.method,'reason':'unfiltered control'} for t in request.targets]
        for row in report['pool']:
            if row['method'] not in {t.method for t in request.targets}:
                log['omitted'].append([row['method'],'outside top-3'])
        return request,log
    # Reserve space for an unchanged target list on retries. No line is ever cut in half.
    selected=[]; used=0
    for t in request.targets:
        cost=len(t.snippet.encode())+len(t.before.encode())+80
        if used+cost>MAX_CODE:
            log['omitted'].append([t.method,'target budget']);continue
        used+=cost;selected.append(t)
        log['targets'].append({'method':t.method,'reason':'eligible return in ranked dependency slice'})
    request=replace(request,targets=tuple(selected))
    chosen={t.method for t in selected}
    if not selected:
        log['omitted'] += [[r['method'],'no legal target'] for r in report['pool']]
        return request,log
    # The original provider keeps the JSON schema, system instruction and retry fields.
    # Append bounded evidence to the public failure section, never to the editable enum.
    suffix='\n仅编号候选可编辑；以下只读。' if len(report['pool'])>len(selected) else ''
    if arm=='D':
        path_edges=[e for r in targets if r['method'] in chosen for p in r['paths'] for e in p['edges']]
        path_edges.extend(report['edges'])
        seen=set()
        for edge in path_edges:
            if not edge['public']:
                continue
            entry=f"L{edge['line']} {edge['expression']} {edge['arguments']}"
            if entry in seen: continue
            seen.add(entry)
            addition=('\n公开调用（静态，非运行值）:' if not log['bindings'] else '\n')+entry
            if len((suffix+addition).encode())+used<=MAX_CODE and len(log['bindings'])<3:
                suffix+=addition;log['bindings'].append(entry)
            else: log['omitted'].append([entry,'public evidence budget'])
    seen=set()
    for r in targets:
        if r['method'] not in chosen:continue
        for e in r['paths'][0]['edges']:
            if e['public']:continue
            entry=f"{e['caller']}:{e['line']} → {e['callee']}"
            if entry in seen: continue
            seen.add(entry)
            if arm=='D': entry+=f" 静态绑定:{e['arguments']}"
            addition='\n调用链:'+entry
            if len((suffix+addition).encode())+used<=MAX_CODE:
                suffix+=addition;log['chain'].append(entry)
            else: log['omitted'].append([entry,'chain budget'])
    for row in report['pool']:
        if row['method'] in chosen: continue
        src=case.sources[row['file'].rsplit('/',1)[-1]].splitlines()
        snippet='\n'.join(src[row['start_line']-1:row['end_line']])
        addition='\n只读方法 '+row['method']+':\n'+snippet
        if len((suffix+addition).encode())+used>MAX_CODE:
            log['omitted'].append([row['method'],'read-only budget']);continue
        suffix+=addition
        log['read_only'].append({'method':row['method'],'reason':'ranked dependency, not a numbered edit'})
    request=replace(request,failure=request.failure+suffix)
    return request,log


def projection(case,report,arm,previous=(),feedback=''):
    req,log=build(case,report,arm,previous,feedback)
    message=prompt(req,previous)
    log.update(bytes=len(message.encode()),prompt_sha256=digest(message))
    if not req.targets:
        log['stop']='no_editable_target'
    elif log['bytes']>MAX_PROMPT_BYTES:
        log['stop']='prompt_overflow'
    return req,log
