"""Retry packing for the D wire format. The exact serialized prompt is the accounting unit."""
from dataclasses import replace
from cases import digest
from m2.ollama import prompt
from m42.context import build,MAX_PROMPT_BYTES
from m42b.batch import PROTOCOL


def pack(case,location,previous=(),feedback=''):
    req,log=build(case,location,'D',previous,feedback)
    reserve=0 if previous or feedback else PROTOCOL['context']['retry_reserve']
    log.update(arm='packed',reserve=reserve)
    suffix=req.failure[len(case.failure):]
    pieces=[]
    for i,entry in enumerate(log['bindings']):
        pieces.append(('bindings',entry,('\n公开调用（静态，非运行值）:' if not i else '\n')+entry))
    for entry in log['chain']:
        pieces.append(('chain',entry,'\n调用链:'+entry))
    for entry in log['read_only']:
        row=next(r for r in location['pool'] if r['method']==entry['method'])
        lines=case.sources[row['file'].split('/')[-1]].splitlines()
        snippet='\n'.join(lines[row['start_line']-1:row['end_line']])
        pieces.append(('read_only',entry,'\n只读方法 '+entry['method']+':\n'+snippet))
    # Preserve target numbers, lines and full feedback. Remove only complete optional blocks.
    blocks=''.join(s for _,_,s in pieces)
    if not suffix.endswith(blocks):raise ValueError('unexpected D wire layout')
    prefix=suffix.removesuffix(blocks)
    for key in ('bindings','chain','read_only'):log[key]=[]
    def measure(content):
        msg=prompt(replace(req,failure=case.failure+content),previous)
        return len(msg.encode()),digest(msg)
    log['unpacked_bytes']=measure(suffix)[0]
    mandatory=measure('')[0]
    if not req.targets:log['stop']='no_editable_target'
    if mandatory>MAX_PROMPT_BYTES:log['stop']='mandatory_overflow'
    ceiling=max(mandatory,MAX_PROMPT_BYTES-reserve)
    log['mandatory_bytes']=mandatory
    content='';seen=set()
    for key,entry,block in pieces:
        candidate=(content or prefix)+block
        duplicate=block in seen
        if duplicate or measure(candidate)[0]>ceiling or (key=='bindings' and not log[key] and '公开调用' not in block):
            log['omitted'].append([entry,'duplicate' if duplicate else 'serialized budget'])
            continue
        seen.add(block);log[key].append(entry);content=candidate
    log['bytes'],log['prompt_sha256']=measure(content)
    log['headroom']=MAX_PROMPT_BYTES-log['bytes']
    return replace(req,failure=case.failure+content),log
