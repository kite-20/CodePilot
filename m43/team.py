"""Three arms share M3 control, AST authority and independent judge. No hidden failure feedback."""
import json
import time
from cases import digest
from m2 import ollama
from m3.policy import Budget,Stale,settle,verdict
from m3.store import encode,TERMINAL
from m42.worker import ArmWorker
from m42b.editor import discover,reachable,choose,render
from m43.stable import menu_project,record
from m43.contracts import validate,public_request
from m43.probe import execute_probe
from repair import feedback


def rotate(nodes,k):
    if len({n['node_id'] for n in nodes})!=len(nodes) or not 0<=k<len(nodes):raise ValueError('invalid rotation')
    return nodes[k:]+nodes[:k]


def identify(display,choice,canonical):
    if type(choice)!=int or not 1<=choice<=len(display):raise ValueError('invalid display position')
    node=display[choice-1]
    exact=[i+1 for i,n in enumerate(canonical) if n==node]
    if len(exact)!=1:raise Stale('ambiguous semantic binding')
    return node['node_id'],exact[0]


def intervention(result,probe):
    if result.get('status') not in ('passed','test_failed'):return None
    if not result['steps']['original'].get('passed'):return None
    if not probe or probe.get('status')!='observed' or not probe['mismatches']:return None
    return probe['mismatches'][0]


def prepare(case,task,prior,spec):
    if task['arm']=='pair' and not prior:
        return 'counter',public_request(task['provider'],case.problem,spec),{}
    prev=[a for a in prior if a['role']=='proposal']
    if not prev:notice='';choice=None
    else:
        a=prev[-1];choice=a.get('choice');notice=''
        if a.get('counterexample'):
            notice='公开规格反例：'+encode(a['counterexample'])
        elif 'verification' in a:
            notice=feedback(a['verification'],a['file'])
        elif a.get('failure')=='format_error':notice='只返回合法 choice 整数。'
    meta,payload=menu_project(case,task['location'],task['display'],choice,notice,task['provider'])
    return 'proposal',payload,meta


class Team(ArmWorker):
    def __init__(self,*args,spec,expr,**kwargs):
        super().__init__(*args,**kwargs);self.spec=spec;self.expr=expr

    def check_version(self):
        super().check_version()
        t=self.t
        if digest(encode([self.spec,self.expr,t['rotation'],t['validation_cap']]))!=t['experiment_key']:
            raise Stale('contract/rotation drift')
        if 'menu' in t and rotate(t['menu'],t['rotation'])!=t['display']:raise Stale('order drift')

    def before_send(self,call,version):
        # Counter and proposer use the same durable CALLING window; neither can auto-resend.
        a=self.t['attempts'][-1]
        if a['request_digest']!=call['wire_sha256']:raise Stale('bad request')
        from m3.worker import Worker
        Worker.before_send(self,call,version)

    def generate(self,payload):
        t=self.t;a=t['attempts'][-1];deadline=time.monotonic()+self.allowance()
        ollama.check_local(t['provider'],deadline)
        version=ollama.local_api('version',min(5,ollama.remaining(deadline))).get('version')
        if not version:raise ollama.ModelError('missing server version')
        call={'role':a['role'],'prompt':payload['prompt'],'format':payload['format'],
              'prompt_sha256':digest(payload['prompt']),'wire_sha256':record(payload)['sha256'],
              'input_tokens':None,'output_tokens':None,'received':False}
        self.before_send(call,version)
        start=time.monotonic();response=ollama.local_api('generate',ollama.remaining(deadline),payload)
        if response.get('model')!=t['provider'] or response.get('remote_host') or response.get('remote_model'):
            raise ollama.ModelError('wrong model identity')
        call.update(received=True,elapsed_ms=round((time.monotonic()-start)*1000),response=response.get('response'),
                    input_tokens=response.get('prompt_eval_count'),output_tokens=response.get('eval_count'),
                    done_reason=response.get('done_reason'),total_ns=response.get('total_duration'))
        a['call']=call;settle(t['usage'],call)
        if response.get('done') is not True or not isinstance(call['response'],str):return None
        return call['response']

    def propose(self):
        t=self.t;a=t['attempts'][-1]
        if 'menu' not in t:
            nodes=reachable(discover(self.case,min(self.allowance(),25)),t['location'])
            if [n['node_id'] for n in nodes]!=t['node_ids']:raise Stale('menu inventory changed')
            t['menu']=nodes;t['display']=rotate(nodes,t['rotation'])
        role,payload,meta=prepare(self.case,t,t['attempts'][:-1],self.spec)
        a.update(role=role,selection=meta,request_digest=record(payload)['sha256'])
        if meta.get('stop'):return self.stop(meta['stop'])
        if len(payload['prompt'].encode())>1792:return self.stop('prompt_overflow')
        if role=='proposal' and sum(x.get('role')=='proposal' for x in t['attempts'])>2:
            return self.stop('proposal_budget')
        if self.arm=='first':
            raw='{"choice":1}';a['source']='fixed_first'
        else:
            raw=self.generate(payload)
            if raw is None:return self.stop('model_error')
        if role=='counter':
            a['data']=validate(self.spec,raw) if a['call']['done_reason']!='length' else {'verified':[],'rejected':['truncated']}
            self.move('FEEDBACK','counter_saved',valid=len(a['data']['verified']))
            return
        try:
            if a.get('call',{}).get('done_reason')=='length':raise ValueError('truncated')
            choice=choose(raw,t['display'])
        except ValueError as exc:
            a['error']=str(exc)
            if sum(x.get('role')=='proposal' for x in t['attempts'])>=2:return self.stop('format_error')
            return self.reject('format_error','只返回合法 choice 整数。')
        if choice is None:return self.stop('abstained')
        a['choice']=json.loads(raw)['choice']
        a['node_id'],a['canonical_choice']=identify(t['display'],a['choice'],t['menu'])
        a['raw']=raw;a['proposal_sha256']=digest(raw)
        self.move('PROPOSED','proposal_saved',node=a['node_id'],position=a['choice'])

    def checked_patch(self):
        t=self.t;a=t['attempts'][-1];role,payload,meta=prepare(self.case,t,t['attempts'][:-1],self.spec)
        expected='{"choice":1}' if self.arm=='first' else a['call']['response']
        if (role!='proposal' or a['selection']!=meta or expected!=a['raw'] or digest(expected)!=a['proposal_sha256']
            or record(payload)['sha256']!=a['request_digest'] or choose(expected,t['display'])['node_id']!=a['node_id']
            or json.loads(expected)['choice']!=a['choice'] or identify(t['display'],a['choice'],t['menu'])!=(a['node_id'],a['canonical_choice'])):
            raise Stale('selection evidence mismatch')
        if not hasattr(self,'_patches'):self._patches={}
        key=digest(encode([a['node_id'],t['menu'],t['location']['visible_source_hashes']]))
        if key not in self._patches:
            limit=25 if t['state'] in TERMINAL else min(25,self.allowance())
            self._patches[key]=render(self.case,t['location'],t['menu'],encode({'choice':a['canonical_choice']}),timeout=limit)
        change=self._patches[key]
        if 'updated' in a and (a['updated'],a['base'],a['diff'],a['file'])!=(digest(change.updated),change.base,change.diff,change.filename):
            raise Stale('different patch')
        return change

    def validate(self):
        t=self.t;a=t['attempts'][-1];change=self.checked_patch()
        a.update(updated=digest(change.updated),file=change.filename,base=change.base,diff=change.diff)
        if any(prev.get('updated')==a['updated'] for prev in t['attempts'][:-1]):return self.stop('repeated_patch')
        self.move('VALIDATED','patch_saved',sha256=a['updated'])

    def baseline(self):
        t=self.t;judge=self.get_judge()
        original=judge.verify
        judge.verify=lambda **kw:self.store.checked(t,'baseline',None,lambda:original(**kw))
        try:super().baseline()
        finally:judge.verify=original

    def verify(self):
        t=self.t;a=t['attempts'][-1];change=self.checked_patch();judge=self.get_judge()
        if sum('verification' in x for x in t['attempts'])>=2:raise Budget('candidate_limit')
        if self.arm=='pair':
            counter=t['attempts'][0];validated=validate(self.spec,counter['call']['response'])
            if counter['call']['done_reason']=='length':validated={'verified':[],'rejected':['truncated']}
            if validated!=counter['data']:raise Stale('different counter data')
            valid=validated['verified']
            if valid:
                proof=self.store.checked(t,'probe',[a['updated'],valid],lambda:execute_probe(
                    self.case,change,valid,self.spec,self.expr,t['task_id']+'-candidate',time.monotonic()+self.allowance()))
                a['probe']=proof
        judge.deadline=time.monotonic()+self.allowance()
        result=a['verification']=self.store.checked(t,'judge',a['updated'],lambda:judge.verify(change,job=t['task_id']+'-candidate'))
        self.move('VERIFIED','verification_saved',result=result['status'])

    def decide(self):
        t=self.t;a=t['attempts'][-1];code=verdict(t)
        ce=intervention(a['verification'],a.get('probe'))
        if code not in ('accepted','public_failed','regression_failed','compile_failed'):return self.stop(code)
        if ce:
            a['counterexample']=ce
            a['classification']='false_block' if code=='accepted' else 'true_block'
            failure='verified_counterexample'
            notice='公开规格反例：'+encode(ce)
        elif code=='accepted':return super().decide()
        elif code=='regression_failed':return self.stop(code)
        else:failure=code;notice=feedback(a['verification'],a['file'])
        if self.arm=='first' or sum(x['role']=='proposal' for x in t['attempts'])>=2:
            a['failure']=failure
            return self.stop(failure)
        self.reject(failure,notice)
