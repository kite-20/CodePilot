"""Reconstruct archived public failure feedback offline only. No generation or execution."""
import json
from benchmark.audit import write
from cases import load_case
from m42.run import inputs,read,RESULTS
from m42.context import projection
from m42b.batch import HERE,PROTOCOL
from m42b.packing import pack
from m2.ollama import prompt
from repair import feedback


def reconstruct():
    inputs();observed={}
    for name in ('shippingday','spools'):
        c=load_case(name);d=read(RESULTS/PROTOCOL['historical']/f'{name}.D.json')
        first,retry=d['attempts'];prev=(first['raw'],)
        msg=feedback(first['verification'],first['file'])
        if not msg or first['failure']!='public_failed':raise ValueError('not public feedback')
        rows=[]
        for history,notice,old in [((),'',first),(prev,msg,retry)]:
            req,log=projection(c,d['location'],'D',history,notice)
            new,info=pack(c,d['location'],history,notice)
            if log!=old['selection'] or new.targets!=req.targets or info.get('stop'):
                raise ValueError('projection mismatch or unsendable')
            payload=json.loads(prompt(new,history).splitlines()[-1])
            assert payload['业务约定']==c.problem and payload['公开失败'].startswith(c.failure)
            if history:assert payload['反馈']==msg and payload['上次提案']==json.loads(prev[0])['after']
            rows.append({'old_bytes':log['bytes'],'new_bytes':info['bytes'],'old_digest':log['prompt_sha256'],
                         'new_digest':info['prompt_sha256'],'omitted':info['omitted'],'sendable':True})
        observed[name]=rows
    return observed

if __name__=='__main__':print(json.dumps(reconstruct(),ensure_ascii=False,indent=2))
