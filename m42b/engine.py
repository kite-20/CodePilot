"""E/F transport and S finite-choice extension; one M3 state machine and one Docker judge."""
import json
import time

from cases import digest
from m2 import ollama
from m3.policy import Stale,settle
from m3.store import encode,TERMINAL
from m42.run import read
from m42.worker import ArmWorker
from m42b.batch import HERE,PROTOCOL
from m42b.editor import discover,reachable,choose,render
from m42b.packing import pack


class PackedWorker(ArmWorker):
    def projected(self):
        t=self.t
        prev=tuple(a['raw'] for a in t['attempts'][:-1] if 'raw' in a)
        return pack(self.case,t['location'],prev,t.get('feedback',''))


def choice_prompt(case,loc,menu,previous=None,feedback=''):
    fields={'业务约束':case.problem,'公开失败':case.failure,
            '操作':[{'choice':i,'方法':n['method'],'行':n['line'],'节点':n['before'],
                     '操作':n['operation'],'参数':n['parameter']} for i,n in enumerate(menu,1)]}
    if previous is not None:fields['上次选择']=previous
    if feedback:fields['公开反馈']=feedback
    instruction=('从有限操作中选择一项修复 Java 业务错误。只返回 JSON 对象，choice 为整数编号，0 表示放弃。'
                 'logic 替换逻辑运算符；regroup 改变结合方向；guard 增加条件；divisor 换除数；'
                 'arithmetic 换算术运算符；offset 调整长度；reset 换重置值。不要输出代码。\n')
    def message():return instruction+json.dumps(fields,ensure_ascii=False,separators=(',',':'))
    max_bytes=PROTOCOL['context']['max_utf8_bytes']
    core=len(message().encode());reserved=0 if previous is not None or feedback else PROTOCOL['context']['retry_reserve']
    ceiling=max(core,max_bytes-reserved)
    selected=[];omitted=[]
    methods={n['method'] for n in menu}
    for row in sorted(loc['pool'],key=lambda r:r['method'] not in methods):
        file=row['file'].split('/')[-1]
        lines=case.sources[file].splitlines()
        key='源码 '+row['method'];fields[key]='\n'.join(lines[row['start_line']-1:row['end_line']])
        if len(message().encode())>ceiling:
            del fields[key];omitted.append(row['method'])
        else:selected.append(row['method'])
    body=message()
    meta={'menu_sha256':digest(encode(menu)),'bytes':len(body.encode()),'mandatory_bytes':core,'reserve':reserved,
          'included':selected,'omitted':omitted,'prompt_sha256':digest(body)}
    if not menu:meta['stop']='no_editable_target'
    elif meta['bytes']>max_bytes:meta['stop']='mandatory_overflow'
    elif not methods.issubset(selected):meta['stop']='missing_target_context'
    schema={'type':'object','properties':{'choice':{'type':'integer','enum':list(range(len(menu)+1))}},
            'required':['choice'],'additionalProperties':False}
    return body,schema,meta


class StructuredWorker(ArmWorker):
    def menu(self):
        t=self.t
        limit=25 if t['state'] in TERMINAL else min(25,self.allowance())
        nodes=discover(self.case,limit)
        site=reachable(nodes,t['location'])
        frozen=read(HERE/'scope.json')['inventory'][self.case.name]
        if nodes!=frozen['all_nodes'] or [n['node_id'] for n in site]!=frozen['located_nodes']:
            raise Stale('node inventory drift')
        return site

    def propose(self):
        t=self.t;a=t['attempts'][-1]
        menu=self.menu()
        if 'menu' in t and t['menu']!=menu:raise Stale('selection changed')
        t['menu']=menu
        prev=t['attempts'][-2].get('choice') if len(t['attempts'])>1 else None
        message,schema,log=choice_prompt(self.case,t['location'],menu,prev,t.get('feedback',''))
        a['selection']=log
        if log.get('stop'):return self.stop(log['stop'])
        deadline=time.monotonic()+self.allowance()
        model=t['provider']
        ollama.check_local(model,deadline)
        version=ollama.local_api('version',min(5,ollama.remaining(deadline))).get('version')
        if not version:raise ollama.ModelError('missing local version')
        call={'format':schema,'prompt':message,'prompt_sha256':digest(message),'input_tokens':None,
              'output_tokens':None,'received':False}
        self.before_send(call,version)
        started=time.monotonic()
        reply=ollama.local_api('generate',ollama.remaining(deadline),{'model':model,'stream':False,
            'format':schema,'prompt':message,'options':ollama.OPTIONS})
        if reply.get('model')!=model or reply.get('remote_model') or reply.get('remote_host'):
            raise ollama.ModelError('unexpected response identity')
        call.update(received=True,elapsed_ms=round((time.monotonic()-started)*1000),input_tokens=reply.get('prompt_eval_count'),
                    output_tokens=reply.get('eval_count'),response=reply.get('response'),done_reason=reply.get('done_reason'),
                    total_ns=reply.get('total_duration'),load_ns=reply.get('load_duration'))
        a['call']=call;settle(t['usage'],call)
        if reply.get('done') is not True or not isinstance(call['response'],str):return self.stop('model_error')
        try:
            if call['done_reason']=='length':raise ValueError('generation truncated')
            node=choose(call['response'],menu)
        except ValueError as exc:
            a['error']=str(exc)
            return self.reject('format_error','只返回合法 choice 整数。')
        a['choice']=json.loads(call['response'])['choice']
        if node is None:return self.stop('abstained')
        a['raw']=encode({'choice':a['choice'],'node_id':node['node_id'],'menu_sha256':log['menu_sha256']})
        a['proposal_sha256']=digest(a['raw'])
        self.move('PROPOSED','proposal_saved',sha256=a['proposal_sha256'])

    def bound(self):
        t=self.t;a=t['attempts'][-1];menu=t['menu'];call=a['call']
        selected=choose(call['response'],menu)
        if not selected:raise ValueError('abstention cannot be applied')
        raw=encode({'choice':a['choice'],'node_id':selected['node_id'],'menu_sha256':digest(encode(menu))})
        prev=t['attempts'][-2].get('choice') if len(t['attempts'])>1 else None
        msg,schema,meta=choice_prompt(self.case,t['location'],menu,prev,t.get('feedback',''))
        if (raw!=a['raw'] or digest(raw)!=a['proposal_sha256'] or a['choice']!=json.loads(call['response'])['choice']
                or call['prompt']!=msg or call['format']!=schema or a['selection']!=meta or meta.get('stop')
                or call['prompt_sha256']!=digest(msg) or not call['received']):
            raise Stale('unbound or incomplete evidence')
        timeout=25 if t['state'] in TERMINAL else min(25,self.allowance())
        return render(self.case,t['location'],menu,call['response'],timeout=timeout)

    def validate(self):
        t=self.t;a=t['attempts'][-1]
        change=self.bound()
        a.update(diff=change.diff,file=change.filename,base=change.base,updated=digest(change.updated))
        if any(x.get('updated')==a['updated'] for x in t['attempts'][:-1]):return self.stop('repeated_patch')
        self.move('VALIDATED','patch_saved',sha256=a['updated'])

    def checked_patch(self):
        change=self.bound();a=self.t['attempts'][-1]
        if (a['file'],a['base'],a['updated'],a['diff'])!=(change.filename,change.base,digest(change.updated),change.diff):
            raise Stale('change evidence mismatch')
        return change
