"""One Team/M3 state machine, four treatments. first is A (not ArmWorker's old 'A' retriever)."""
import json
import time
from cases import digest
from m3.policy import Budget, Stale, verdict
from m3.store import encode, TERMINAL
from m3.worker import Worker
from m42b.editor import choose, discover, reachable, render
from m43.contracts import public_request, validate
from m43.probe import execute_probe
from m43.stable import record
from m43.team import Team, identify, intervention, rotate
from m44.context import boundaries, project, remaining
from repair import feedback


def samples(arm, spec, attempts):
    if arm == 'C':
        return boundaries(spec)
    if arm == 'D':
        counter = attempts[0]
        call = counter['call']
        data = ({'verified':[], 'rejected':['truncated']} if call['done_reason']=='length'
                else validate(spec,call['response']))
        if counter['role']!='counter' or counter['data']!=data:
            raise Stale('changed sample validation')
        return data
    return {'verified':[], 'rejected':[]}


def evidence(a):
    # Never infer a revision from the hidden label. Return only whitelisted public observations.
    result = a['verification']
    if result['status']=='test_failed' and result['steps']['original'].get('passed') is False:
        return 'public_failed', feedback(result,a['file'])
    ce = intervention(result,a.get('probe'))
    if ce:
        return 'verified_counterexample', '公开规格反例：'+encode({k:ce[k] for k in ('args','expected','actual')})
    return None


def plan(case,t,prior,spec):
    arm = t['arm']
    display = t['display']
    if arm=='first':
        if prior: raise Stale('first cannot revise')
        return display, 'fixed_first', None, {}
    proposals = [a for a in prior if a['role']=='proposal']
    notice = ''
    if proposals:
        old = proposals[0]
        proof = evidence(old)
        if len(proposals)!=1 or not proof or old['failure']!=proof[0]:
            raise Stale('revision without public evidence')
        display = remaining(case,display,old)
        notice = '已移除错误修改 '+old['edit']+'。'+proof[1]
        if len(display)<=1:
            return display, 'singleton_rule' if display else 'empty_menu', None, {}
    meta,payload = project(case,t['location'],display,t['provider'],notice)
    if 'stop' in meta:
        return display,meta['stop'],None,meta
    if arm=='D' and not prior:
        meta['preflight']=record(payload)['sha256']
        return display,'isolated',public_request(t['provider'],case.problem,spec),meta
    return display,'model',payload,meta


def binding(display,source,payload,meta):
    return dict(ids=[n['node_id'] for n in display],source=source,selection=meta,
                request_digest=record(payload)['sha256'] if payload else None)


def verify_binding(case,t,index,spec):
    a=t['attempts'][index]
    display,source,payload,meta=plan(case,t,t['attempts'][:index],spec)
    if any(a.get(k)!=v for k,v in binding(display,source,payload,meta).items()):
        raise Stale('projection drift')
    if payload:
        call=a['call']
        if (call['wire_sha256']!=a['request_digest'] or call['prompt']!=payload['prompt'] or
                call['format']!=payload['format'] or call['role']!=a['role']):
            raise Stale('request mismatch')
    elif 'call' in a:
        raise Stale('unexpected model call')
    if 'node_id' in a:
        raw=a['call']['response'] if source=='model' else '{"choice":1}'
        node=choose(raw,display)
        if (not node or a['raw']!=raw or digest(raw)!=a['proposal_sha256'] or
                json.loads(raw)['choice']!=a['choice'] or node['after']!=a['edit'] or
                identify(display,a['choice'],t['menu'])!=(a['node_id'],a['canonical_choice'])):
            raise Stale('choice mismatch')


class Trial(Team):
    def propose(self):
        t=self.t
        a=t['attempts'][-1]
        if 'menu' not in t:
            nodes=reachable(discover(self.case,min(self.allowance(),25)),t['location'])
            if [n['node_id'] for n in nodes]!=t['node_ids']:
                raise Stale('inventory changed')
            t.update(menu=nodes,display=rotate(nodes,t['rotation']))
        for i,old in enumerate(t['attempts'][:-1]):
            verify_binding(self.case,t,i,self.spec)
            if old['role']=='proposal':
                self.check_public_proof(old)
        display,source,payload,meta=plan(self.case,t,t['attempts'][:-1],self.spec)
        a.update(binding(display,source,payload,meta),role='counter' if source=='isolated' else 'proposal')
        if not display or meta.get('stop'):
            return self.stop(source)
        if payload is not None:
            if len(payload['prompt'].encode())>1792:
                return self.stop('prompt_overflow')
            raw=self.generate(payload)
            if raw is None: return self.stop('model_error')
        else:
            raw='{"choice":1}'
        if source=='isolated':
            a['data']=validate(self.spec,raw) if a['call']['done_reason']!='length' else {'verified':[],'rejected':['truncated']}
            return self.move('FEEDBACK','counter_saved',valid=len(a['data']['verified']))
        try:
            if a.get('call',{}).get('done_reason')=='length': raise ValueError('truncated')
            node=choose(raw,display)
        except ValueError as exc:
            return self.stop('format_error',error=str(exc))
        if not node: return self.stop('abstained')
        a.update(choice=json.loads(raw)['choice'],edit=node['after'],raw=raw,proposal_sha256=digest(raw))
        a['node_id'],a['canonical_choice']=identify(display,a['choice'],t['menu'])
        self.move('PROPOSED','proposal_saved',node=a['node_id'],source=source,position=a['choice'])

    def check_public_proof(self,a):
        t=self.t
        receipts=self.store.receipts(t['task_id'])
        def require(kind,content,result):
            key=digest(encode([t['versions'],t['strategy'],kind,content]))
            if not any(r['binding']==key and r['receipt']==result for r in receipts):
                raise Stale('missing bound '+kind)
        require('judge',a['updated'],a['verification'])
        valid=samples(self.arm,self.spec,t['attempts'])['verified']
        if valid or 'probe' in a:
            require('probe',[a['updated'],valid],a['probe'])

    def checked_patch(self):
        t=self.t
        for i,a in enumerate(t['attempts']):
            verify_binding(self.case,t,i,self.spec)
            if 'verification' in a: self.check_public_proof(a)
            if a['role']=='counter': continue
            if not hasattr(self,'patches'): self.patches={}
            key=digest(encode([t['menu'],a['node_id'],t['location']['visible_source_hashes']]))
            if key not in self.patches:
                limit=25 if t['state'] in TERMINAL else min(25,self.allowance())
                self.patches[key]=render(self.case,t['location'],t['menu'],encode({'choice':a['canonical_choice']}),timeout=limit)
            change=self.patches[key]
            if 'updated' in a and (a['updated'],a['base'],a['diff'],a['file'])!=(digest(change.updated),change.base,change.diff,change.filename):
                raise Stale('changed patch')
        return change

    def verify(self):
        t=self.t
        a=t['attempts'][-1]
        change=self.checked_patch()
        judge=self.get_judge()
        if sum('verification' in x for x in t['attempts'])>=2: raise Budget('candidate_limit')
        t['samples']=samples(self.arm,self.spec,t['attempts'])
        valid=t['samples']['verified']
        job=t['task_id']+'-candidate'
        if valid:
            a['probe']=self.store.checked(t,'probe',[a['updated'],valid],lambda:execute_probe(
                self.case,change,valid,self.spec,self.expr,job,time.monotonic()+self.allowance()))
        judge.deadline=time.monotonic()+self.allowance()
        a['verification']=self.store.checked(t,'judge',a['updated'],lambda:judge.verify(change,job=job))
        self.move('VERIFIED','verification_saved',result=a['verification']['status'])

    def decide(self):
        t=self.t
        code=verdict(t)
        if code not in ('accepted','public_failed','regression_failed'): return self.stop(code)
        self.checked_patch()
        a=t['attempts'][-1]
        proof=evidence(a)
        if not proof:
            if code=='accepted': return Worker.decide(self)
            return self.stop(code)
        reason,notice=proof
        a['failure']=reason
        if self.arm=='first' or sum(x['role']=='proposal' for x in t['attempts'])>=2:
            return self.stop(reason)
        a['excluded']=[n['node_id'] for n in t['display'] if n not in remaining(self.case,t['display'],a)]
        self.reject(reason,notice)
