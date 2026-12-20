import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cases import ROOT,FIXTURES,digest,load_case
from m2.ollama import PUBLIC
from m2.judge import SUITES,PINNED
from m3.store import encode
from m42.run import inputs,read
from m42b.batch import HERE
from m43.run import new,Team,Ledger,OLD,ADAPTERS,CONFIG
from m43.contracts import expected,validate,public_request
from m43.team import intervention,rotate,identify
from m43.probe import sample_data


class Roles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for registry in FIXTURES,SUITES,PINNED,PUBLIC:
            ctx=patch.dict(registry,{});ctx.start();cls.addClassCleanup(ctx.stop)
        inputs()
        cls.meta=dict(spec=list(OLD['dispatch']),expr=ADAPTERS['dispatch'],node_ids=read(HERE/'scope.json')['inventory']['dispatch']['located_nodes'])

    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=ROOT);self.addCleanup(tmp.cleanup)
        self.store=Ledger(Path(tmp.name));self.tid=new(self.store,'dispatch','pair',0,self.meta,'unit')
        self.messages=[];self.answers=[{'cases':[{'args':[False,True,False],'expected':True}]},{'choice':2},{'choice':3}]
        for name,kwargs in [('m2.ollama.check_local',{}),('m2.ollama.local_api',dict(side_effect=self.api))]:
            ctx=patch(name,**kwargs);ctx.start();self.addCleanup(ctx.stop)

    def api(self,path,timeout,payload=None):
        if path=='version':return {'version':'test-double'}
        self.messages.append(payload)
        return {'model':CONFIG['model'],'response':json.dumps(self.answers.pop(0)),'done':True,'prompt_eval_count':50,'eval_count':8}

    def worker(self,stop=None):
        def hook(s):
            if s==stop:raise KeyboardInterrupt
        return Team(self.store,'pair','unit',lambda:'unit',spec=self.meta['spec'],expr=self.meta['expr'],on_checkpoint=hook)

    def test_domain_expected_and_dedup(self):
        data=validate(OLD['dispatch'],json.dumps({'cases':[{'args':[False,True,False],'expected':False},
             {'args':[False,True,False],'expected':True},{'args':[False,True,False],'expected':True}]}))
        self.assertEqual(data['rejected'],['wrong expected','duplicate'])
        self.assertEqual(sample_data(OLD['dispatch'],data['verified']),'false,true,false\n')
        for obj in [{'cases':[]},{'cases':[{'args':[1,True,False],'expected':True}]},
                    {'cases':[{'args':[False,True,False],'expected':1}]},{'cases':[{'code':'return 1;'}]}]:
            self.assertFalse(validate(OLD['dispatch'],json.dumps(obj))['verified'])
        with self.assertRaises(ValueError):expected(OLD['payout'],[1,0,0])
        self.assertEqual(expected(OLD['rain'],[-1,0,8]),4)
        self.assertEqual(expected(OLD['streak'],[False,True,True,False]),2)

    def test_unverified_is_not_a_block(self):
        public={'status':'passed','steps':{'original':{'passed':True}}}
        for evidence in [None,{'status':'unverified_exception','mismatches':[1]},{'status':'observed','mismatches':[]}]:
            self.assertIsNone(intervention(public,evidence))
        self.assertIsNone(intervention({'status':'compile_failed'},None))

    def test_unknown_counter_never_resends(self):
        t=self.worker('CALLING').run(self.tid)
        self.assertEqual(t['resume_from'],'CALLING')
        self.assertEqual(self.worker().run(self.tid)['state'],'UNCERTAIN')
        self.assertFalse(self.messages)

    def test_counter_checkpoint_and_private_projection(self):
        self.answers[0]={'cases':[{'args':[False,True,False],'expected':False}]}
        t=self.worker('FEEDBACK').run(self.tid)
        self.assertEqual(t['attempts'][0]['data']['verified'],[])
        self.assertEqual(t['usage']['calls'],1)
        t=self.worker('PROPOSED').run(self.tid)
        self.assertEqual(t['usage']['calls'],2)
        self.assertEqual(self.messages[0],public_request(CONFIG['model'],load_case('dispatch').problem,self.meta['spec']))
        for forbidden in ('choice','Dispatch','操作','Regression','candidate','return ','预期答案'):
            self.assertNotIn(forbidden,self.messages[0]['prompt'])
        self.assertNotIn('公开规格反例',self.messages[1]['prompt'])
        self.assertNotIn('wrong expected',self.messages[1]['prompt'])

    def test_scoring_detects_false_block_and_wrong_expectation_is_excluded(self):
        from m43.probe import sample_data
        from score43 import checked_probe
        spec=OLD['dispatch']
        tests=validate(spec,json.dumps({'cases':[{'args':[True,True,False],'expected':True}]}))
        self.assertEqual(tests['verified'],[])
        with self.assertRaises(ValueError):sample_data(spec,tests['verified'])
        with self.assertRaises(ValueError):checked_probe({'status':'observed'},tests['verified'])
        observation={'args':[False,False,True],'expected':True,'actual':'false'}
        simulated={'status':'passed','steps':{'original':{'passed':True},'regression':{'passed':True}}}
        self.assertEqual(intervention(simulated,{'status':'observed','mismatches':[observation]}),observation)
        self.assertIsNone(intervention(simulated,None))

    def test_counter_payload_never_becomes_source(self):
        for payload in ['{"cases":[{"args":["1;"],"expected":true}]}',
                        '{"cases":[],"cases":[]}', '{"cases":[],"java":"x"}',
                        '{"cases":[{"args":[false,true,true],"expected":true,"extra":0}]}']:
            self.assertFalse(validate(OLD['dispatch'],payload)['verified'])
        broken={'args':[False,False,True],'expected':False}
        from m3.policy import Stale
        with self.assertRaises(Stale):sample_data(OLD['dispatch'],[broken])

    def test_lost_container_slot_does_not_reset(self):
        from m3.policy import Budget
        task=self.store.read(self.tid);task['validation_cap']=1
        with self.assertRaises(TimeoutError):
            self.store.checked(task,'judge','x',lambda:(_ for _ in ()).throw(TimeoutError()))
        with self.assertRaises(Budget):
            Ledger(self.store.folder).checked(task,'judge','x',lambda:{'never':True})
        self.assertIsNone(self.store.receipts(self.tid)[0]['receipt'])

    def test_order_remaps_node_ids(self):
        sample=[{'node_id':'a'},{'node_id':'b'},{'node_id':'c'}]
        for offset in range(3):
            shown=rotate(sample,offset)
            for pos in range(1,4):
                ident,num=identify(shown,pos,sample)
                self.assertEqual(ident,sample[num-1]['node_id'])
                self.assertEqual(num,1+(offset+pos-1)%3)
        with self.assertRaises(ValueError):rotate(sample*2,1)
        with self.assertRaises(ValueError):identify(sample,0,sample)

    def test_validation_reservation_cached_and_bounded(self):
        from m3.policy import Budget
        t=self.store.read(self.tid);t['validation_cap']=1
        self.store.checked(t,'probe',{},lambda:{'observed':True})
        result=self.store.checked(t,'probe',{},lambda:self.fail('rerun'))
        self.assertTrue(result['observed'])
        with self.assertRaises(Budget):self.store.checked(t,'judge','x',lambda:None)

    @unittest.skipUnless(__import__('os').getenv('CODEPILOT_TEST_DOCKER')=='1','Docker required')
    def test_forced_true_interception_and_revision_in_docker(self):
        # Synthetic choices ONLY; container observations are real. Not a scored trial.
        t=self.worker().run(self.tid)
        self.assertTrue(t['accepted'],(t.get('error'),t.get('reason')))
        self.assertEqual(t['attempts'][1]['classification'],'true_block')
        self.assertEqual(t['usage']['calls'],3)
        self.assertEqual(len(self.store.receipts(self.tid)),5)
        self.assertIn('公开规格反例',self.messages[2]['prompt'])
        self.assertNotIn('Regression',self.messages[2]['prompt'])
        self.assertNotIn('regression_failed',self.messages[2]['prompt'])
        self.assertEqual(self.worker().run(self.tid)['rev'],t['rev'])
        self.assertEqual(len(self.messages),3)
