"""Shared canonical projection at the generation, recovery and scoring boundary."""
import json
from cases import digest
from m2 import ollama
from m3.store import encode
from m3.policy import Stale
from m42b.packing import pack
from m42b.engine import PackedWorker, StructuredWorker, choice_prompt


def canonical(value):
    # Same map ordering and tuple->array conversion as the real SQLite checkpoint.
    # Lists (including arguments as source expressions and menu order) never get sorted.
    return json.loads(encode(value))


def body(model,message,schema):
    if tuple(schema['properties'])==('choice',):
        return {'model':model,'stream':False,'format':schema,'prompt':message,'options':ollama.OPTIONS}
    return {'model':model,'stream':False,'prompt':message,'options':ollama.OPTIONS,'format':schema}


def wire(payload):
    return json.dumps(payload,ensure_ascii=False).encode('utf8')


def project(case,loc,attempts,feedback,model):
    prev=tuple(a['raw'] for a in attempts if 'raw' in a)
    req,log=pack(case,canonical(loc),prev,feedback)
    return req,log,body(model,ollama.prompt(req,prev),ollama.schema(req,True))


def menu_project(case,loc,menu,previous,feedback,model):
    msg,fmt,log=choice_prompt(case,canonical(loc),canonical(menu),previous,feedback)
    return log,body(model,msg,fmt)


def record(payload):
    msg=payload['prompt'];fields=json.loads(msg.splitlines()[-1]);targets=fields.get('候选',fields.get('操作'))
    return {'wire':wire(payload).decode(),'sha256':digest(wire(payload).decode()),
            'prompt_sha256':digest(msg),'schema_sha256':digest(wire(payload['format']).decode()),
            'target_sha256':digest(wire(targets).decode())}


class StablePacked(PackedWorker):
    def projection(self):
        t=self.t
        return project(self.case,t['location'],t['attempts'][:-1],t.get('feedback',''),t['provider'])

    def projected(self):
        return self.projection()[:2]

    def before_send(self,call,version):
        req,log,payload=self.projection()
        if wire(payload)!=wire(body(self.t['provider'],call['prompt'],call['format'])):
            raise Stale('request changed')
        call['wire_sha256']=record(payload)['sha256']
        super().before_send(call,version)


class StableMenu(StructuredWorker):
    def before_send(self,call,version):
        t=self.t
        prev=t['attempts'][-2].get('choice') if len(t['attempts'])>1 else None
        _,payload=menu_project(self.case,t['location'],t['menu'],prev,t.get('feedback',''),t['provider'])
        if wire(payload)!=wire(body(t['provider'],call['prompt'],call['format'])):raise Stale('menu request changed')
        call['wire_sha256']=record(payload)['sha256']
        super().before_send(call,version)
