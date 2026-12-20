import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cases import ROOT, FIXTURES, load_case
from m2.judge import SUITES, PINNED
from m2.ollama import PUBLIC
from m3.policy import Stale
from m3.store import encode
from m43.run import register, new, Ledger, RESULTS, read
from m43.stable import wire
from m44.context import project, remaining, fingerprint, boundaries
from m44.trial import Trial, plan, evidence, verify_binding


class Treatments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for registry in FIXTURES, SUITES, PINNED, PUBLIC:
            ctx=patch.dict(registry,{});ctx.start();cls.addClassCleanup(ctx.stop)
        cls.tasks=register()

    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=ROOT);self.addCleanup(tmp.cleanup)
        self.store=Ledger(Path(tmp.name))
        self.answers=[];self.requests=[]
        for name,kwargs in [('m2.ollama.check_local',{}),('m2.ollama.local_api',dict(side_effect=self.api))]:
            ctx=patch(name,**kwargs);ctx.start();self.addCleanup(ctx.stop)

    def api(self,path,timeout,payload=None):
        if path=='version':return {'version':'test-double'}
        self.requests.append(wire(payload))
        return dict(model=payload['model'],response=json.dumps(self.answers.pop(0)),done=True,prompt_eval_count=90,eval_count=8)

    def start(self,name,arm):
        self.arm=arm;self.meta=self.tasks[name]
        self.tid=new(self.store,name,arm,0,self.meta,'unit')

    def run_to(self,stop=None):
        def hook(state):
            if state==stop:raise KeyboardInterrupt
        return Trial(self.store,self.arm,'unit',lambda:'unit',spec=self.meta['spec'],expr=self.meta['expr'],on_checkpoint=hook).run(self.tid)

    def old(self,name):
        return read(next(RESULTS.glob('m43-*/'+name+'.0.first.json')))

    def test_deposit_full_menu_stable_and_overflow_rejects_before_counter(self):
        t=self.old('deposit');case=load_case('deposit');spec=self.tasks['deposit']['spec']
        t.update(arm='B',provider='qwen2:1.5b')
        menu,src,payload,meta=plan(case,t,[],spec)
        self.assertEqual((src,len(meta['ids']),len(set(meta['ids']))),('model',8,8))
        self.assertIn('if (returned)',payload['prompt'])
        self.assertEqual(wire(payload),wire(plan(case,json.loads(encode(t)),[],spec)[2]))
        t['arm']='D'
        self.assertEqual(plan(case,t,[],spec)[1],'isolated')
        from dataclasses import replace
        with patch('m44.trial.public_request', side_effect=AssertionError):
            self.assertEqual(plan(replace(case,problem='x'*1800),t,[],spec)[1],'prompt_overflow')

    def test_exclude_equivalent_diff_not_just_number(self):
        t=self.old('studio');case=load_case('studio');node=t['display'][1]
        file,updated=fingerprint(case,node)
        same=dict(node,node_id='alias')
        self.assertEqual(remaining(case,[same,*t['display']],dict(file=file,updated=updated,node_id=node['node_id'])),t['display'][::2])

    def test_no_hidden_feedback_or_revision(self):
        t=self.old('studio');a=t['attempts'][0]
        self.assertFalse(a['verification']['steps']['regression']['passed'])
        self.assertIsNone(evidence(a))
        with self.assertRaises(Stale):plan(load_case('studio'),dict(t,arm='B'),[a],self.tasks['studio']['spec'])

    def test_deterministic_boundaries_checked(self):
        for m in self.tasks.values():
            d=boundaries(m['spec']); self.assertEqual(len(d['verified']),3); self.assertEqual(d['rejected'],[])

    def test_calling_window_is_not_replayed(self):
        self.start('deposit','D')
        self.assertEqual(self.run_to('CALLING')['resume_from'],'CALLING')
        self.assertEqual(self.run_to()['state'],'UNCERTAIN')
        self.assertFalse(self.requests)

    @unittest.skipUnless(os.getenv('CODEPILOT_TEST_DOCKER')=='1','Docker opt-in')
    def test_direct_first_deposit_no_projection(self):
        self.start('deposit','first')
        with patch('m44.trial.project',side_effect=AssertionError):
            t=self.run_to()
        self.assertTrue(t['accepted'],t.get('error',t['reason']))
        self.assertEqual((t['usage']['calls'],len(self.requests)),(0,0))

    @unittest.skipUnless(os.getenv('CODEPILOT_TEST_DOCKER')=='1','Docker opt-in')
    def test_checked_exclusion_and_checkpoint_wire(self):
        self.start('studio','D');case=load_case('studio')
        self.answers=[{'cases':[{'args':[0],'expected':False}]},{'choice':3},{'choice':2}]
        self.run_to('FEEDBACK')
        self.run_to('PROPOSED')
        t=self.run_to('FEEDBACK')
        self.assertEqual(t['attempts'][-1]['failure'],'verified_counterexample')
        before=wire(plan(case,t,t['attempts'],self.meta['spec'])[2])
        t=self.run_to()
        self.assertTrue(t['accepted'],t.get('error',t['reason']))
        self.assertEqual(self.requests[-1],before)
        self.assertEqual(len(t['attempts'][-1]['ids']),2)
        self.assertNotIn(t['attempts'][1]['node_id'],t['attempts'][-1]['ids'])
        self.assertEqual(self.run_to()['usage']['calls'],3)
        a=copy.deepcopy(t);a['attempts'][-1]['node_id']='tampered'
        with self.assertRaises(Stale):verify_binding(case,a,2,self.meta['spec'])

    def test_only_one_remaining_and_empty_are_not_model_results(self):
        case=load_case('studio');t=self.old('studio');t.update(arm='B',provider='qwen2:1.5b')
        old=t['attempts'][0]
        old['verification']['steps']['original'].update(passed=False,output='public observed failure')
        old.update(failure='public_failed',edit=t['display'][0]['after'])
        for size,want in [(1,'empty_menu'),(2,'singleton_rule'),(3,'model')]:
            display,source,payload,_=plan(case,dict(t,display=t['display'][:size]),[old],self.tasks['studio']['spec'])
            self.assertEqual((len(display),source),(size-1,want))
            self.assertEqual(payload is not None, size==3)

    def test_public_projection_not_sensitive_to_private_output(self):
        case=load_case('studio');t=self.old('studio');t.update(arm='C',provider='qwen2:1.5b')
        old=t['attempts'][0]
        old.update(failure='verified_counterexample',edit=t['display'][0]['after'],
                   probe={'status':'observed','mismatches':[{'args':[9],'expected':True,'actual':'false'}]})
        def message(): return wire(plan(case,t,[old],self.tasks['studio']['spec'])[2])
        before=message()
        old['verification']['steps']['regression'].update(output='PRIVATE_SENTINEL',passed=True)
        old['verification']['status']='passed'
        self.assertEqual(before,message())
        self.assertNotIn(b'PRIVATE_SENTINEL',message())

    def test_exclusion_requires_specific_failure(self):
        for code in ('environment_error','timeout','compile_failed'):
            self.assertIsNone(evidence({'verification':{'status':code}}))

    def test_counter_overflow_disallows_generation(self):
        self.start('deposit','D')
        with patch('m44.trial.project',return_value=({'stop':'prompt_overflow'},None)):
            t=self.run_to()
        self.assertEqual((t['reason'],t['usage']['calls']),('prompt_overflow',0))
        self.assertFalse(self.requests)
