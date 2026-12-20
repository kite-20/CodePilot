"""Policy and packing tests; no model responses here count as experimental observations."""
import copy
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from cases import ROOT,FIXTURES,load_case,digest
from m2.ollama import PUBLIC,prompt
from m2.judge import PINNED,SUITES
from m42.run import inputs,read
from m42.flow import retrieve
from m42b.batch import HERE
from m42b.editor import discover,choose,parse_rows,render,reachable
from m42b.packing import pack
from m42b.replay import reconstruct
from m42b.engine import choice_prompt


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for reg in FIXTURES,PUBLIC,PINNED,SUITES:
            backup=patch.dict(reg,{})
            backup.start();cls.addClassCleanup(backup.stop)
        inputs()
        cls.case=load_case('dispatch')
        cls.loc=retrieve(cls.case)
        cls.nodes=reachable(discover(cls.case),cls.loc)

    def test_non_choice_and_out_of_range(self):
        for bad in ('[]','{}','null','{"choice":true}','{"choice":1.0}','{"choice":-1}','{"choice":4}',
                    '{"choice":1,"choice":2}','{"choice":1,"file":"X.java"}','{"choice":1,"after":"return true;"}',
                    '{"choice":"1; call();"}', '{"choice":1,"op":"call"}', 'x'*129):
            with self.subTest(bad=bad),self.assertRaises(ValueError):choose(bad,self.nodes)
        self.assertIsNone(choose('{"choice":0}',self.nodes))

    def test_bound_typed_single_site(self):
        change=render(self.case,self.loc,self.nodes,'{"choice":3}')
        self.assertEqual(change.filename,'Dispatch.java')
        self.assertEqual(change.base,digest(self.case.sources[change.filename]))
        self.assertEqual(change.updated,self.case.sources[change.filename].replace('paid || credit','(paid || credit)'))
        self.assertNotIn('DispatchTest',change.diff)

    def test_reject_stale_and_missing_evidence(self):
        changed=dict(self.case.sources);changed['Dispatch.java']+='\n'
        with self.assertRaises(ValueError):render(replace(self.case,sources=changed),self.loc,self.nodes,'{"choice":1}')
        with self.assertRaises(ValueError):render(self.case,self.loc,[],'{"choice":1}')
        with self.assertRaises(ValueError):render(self.case,dict(self.loc,pool=[]),self.nodes,'{"choice":1}')

    def test_tampered_node_metadata_cannot_reach_renderer(self):
        with patch('m42b.editor.discover',return_value=self.nodes):
            for key,value in [('file','DispatchTest.java'),('file','Other.java'),('base','wrong'),('type','INT'),
                              ('scope',''),('end',99999),('after','paid; call();'),('method','Other.x()'),('parameter','x')]:
                bad=copy.deepcopy(self.nodes);bad[0][key]=value
                with self.subTest(key=key),self.assertRaises(ValueError):render(self.case,self.loc,bad,'{"choice":1}')
            for bad in [self.nodes*2,self.nodes[::-1],self.nodes[:1]]:
                with self.assertRaises(ValueError):render(self.case,self.loc,bad,'{"choice":1}')

    def test_reject_bad_symbol_types_and_sibling_binding(self):
        src='''final class Dispatch {
            static int f(int total, int[] a, boolean flag, long b) {
                { int duplicate=2; }
                { int duplicate=3; }
                double x=4;
                int uninitialized;
                return total / a.length;
            }
            static boolean g(boolean v, boolean w) { return v && call(w); }
            static boolean call(boolean v) { return v; }
            static int h(int x, int y) { return Math.abs(x/y); }
            static int j(int x,int y) { return (x++)/y; }
            static int k(long x,int y) { return (int)(x/y); }
        }'''
        c=replace(self.case,sources={**self.case.sources,'Dispatch.java':src})
        self.assertEqual(discover(c),[])
        with self.assertRaises(ValueError):discover(replace(c,tests=frozenset()))

    def test_node_ambiguity_and_type_proof(self):
        from m42b.editor import FIELDS
        node=self.nodes[0];row='\t'.join(str(node[k]) for k in FIELDS)
        with self.assertRaisesRegex(ValueError,'ambiguous'):parse_rows(row+'\n'+row,self.case.sources)
        with self.assertRaises(ValueError):parse_rows(row.replace('BOOLEAN','INT'),self.case.sources)
        with self.assertRaises(ValueError):parse_rows(row.rsplit('\t',1)[0],self.case.sources)

    def test_scope_has_no_test_targets(self):
        data=read(HERE/'scope.json')
        for name,entry in data['inventory'].items():
            if entry['route']=='legacy':continue
            for n in entry['all_nodes']:
                self.assertIn(n['file'],FIXTURES[name][1:])
                self.assertNotIn(';',n['after'])
                self.assertTrue(n['scope'])

    def test_menu_only_accepts_choices(self):
        text,schema,log=choice_prompt(self.case,self.loc,self.nodes)
        self.assertEqual(schema['properties']['choice']['enum'],[0,1,2,3])
        self.assertFalse(schema['additionalProperties'])
        self.assertLessEqual(log['bytes'],1792)
        self.assertNotIn('after',text)
        self.assertNotIn('!frozen && (paid || credit)',text)

    def test_archived_retries_measured_after_serialization(self):
        rebuilt=reconstruct()
        for n,old in [('shippingday',1831),('spools',1835)]:
            self.assertEqual(rebuilt[n][1]['old_bytes'],old)
            self.assertTrue(all(r['new_bytes']<=1792 and r['sendable'] for r in rebuilt[n]))
            self.assertTrue(rebuilt[n][1]['omitted'])

    def test_retry_target_identity_and_mandatory_rejection(self):
        case=load_case('spools');loc=retrieve(case)
        first,info=pack(case,loc)
        self.assertGreaterEqual(info['headroom'],240)
        prior=(json.dumps({'after':'return cm / 77;'}),)
        other,log=pack(case,loc,prior,'中"文\\'*300)
        self.assertEqual(log['stop'],'mandatory_overflow')
        self.assertEqual(first.targets,other.targets)
        self.assertEqual(log['bytes'],len(prompt(other,prior).encode()))
        self.assertEqual(other.problem,case.problem)
        self.assertEqual(other.failure,case.failure)


class StructuredStateTests(unittest.TestCase):
    """Synthetic choices check transitions; no test double is written to an experiment directory."""
    @classmethod
    def setUpClass(cls):
        for reg in FIXTURES,PUBLIC,PINNED,SUITES:
            backup=patch.dict(reg,{})
            backup.start();cls.addClassCleanup(backup.stop)
        inputs()
        from m42b.batch import check,RESULTS,PROTOCOL
        cls.v=check('matrix')
        cls.case=load_case('gallery')
        cls.loc=read(RESULTS/PROTOCOL['historical']/'gallery.B.loc.json')
        cls.menu=reachable(discover(cls.case),cls.loc)

    def setUp(self):
        from m3.store import Store
        from m3.policy import Limits
        from m42.worker import create_arm
        tmp=tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.store=Store(Path(tmp.name))
        self.tid=create_arm(self.store,'gallery','S',self.v,Limits(),'qwen2:1.5b')
        for key,value in [('m42.worker.retrieve',self.loc),('m42b.engine.discover',self.menu),
                          ('m42b.editor.discover',self.menu),('m2.ollama.check_local',None)]:
            cm=patch(key,return_value=value);cm.start();self.addCleanup(cm.stop)

    def worker(self,pause=None):
        from m42b.engine import StructuredWorker
        from m42b.batch import check
        def hook(state):
            if state==pause:raise KeyboardInterrupt
        return StructuredWorker(self.store,'S',self.v,lambda:check('matrix'),on_checkpoint=hook)

    def api(self,path,timeout,payload=None):
        if path=='version':return {'version':'unit'}
        self.assertEqual(path,'generate')
        self.assertNotIn('Regression',payload['prompt'])
        return {'model':'qwen2:1.5b','done':True,'response':'{"choice":1}',
                'prompt_eval_count':31,'eval_count':4,'done_reason':'stop'}

    def test_no_docker_no_host_fallback(self):
        with patch('m2.ollama.local_api',side_effect=self.api),patch('m2.sandbox.probe',side_effect=FileNotFoundError()),patch('m2.sandbox._run') as execute:
            t=self.worker().run(self.tid)
        self.assertEqual(t['reason'],'environment_error')
        self.assertFalse(t['accepted'])
        self.assertNotIn('verification',t['attempts'][0]);execute.assert_not_called()

    def test_resume_bound_choice_no_regeneration(self):
        with patch('m2.ollama.local_api',side_effect=self.api) as api:
            t=self.worker('PROPOSED').run(self.tid)
            self.assertEqual(t['resume_from'],'PROPOSED')
            saved=self.worker('VALIDATED').run(self.tid)
        self.assertEqual(saved['resume_from'],'VALIDATED')
        self.assertEqual(saved['usage']['charged_tokens'],35)
        self.assertEqual(sum(c.args[0]=='generate' for c in api.call_args_list),1)
        self.assertIn('||',saved['attempts'][0]['diff'])

    def test_unknown_request_is_terminal(self):
        with patch('m2.ollama.local_api',side_effect=self.api):
            t=self.worker('CALLING').run(self.tid)
        with patch('m2.ollama.local_api',side_effect=AssertionError('resend')):
            final=self.worker().run(self.tid)
        self.assertEqual(t['resume_from'],'CALLING')
        self.assertEqual(final['state'],'UNCERTAIN')
        self.assertEqual(final['usage']['charged_tokens'],2304)

    def test_repeated_choice_is_not_verified_twice(self):
        from m2.judge import reviewed_sources
        hashes={k:digest(v) for k,v in reviewed_sources('gallery').items()}
        def verify(change=None,**kwargs):
            return {'status':'test_failed','hashes':hashes if not change else {**hashes,change.filename:digest(change.updated)},
                    'steps':{'compile':{'exit':0},'original':{'passed':bool(change),'output':self.case.failure if not change else 'PASS original'},
                             'regression':{'passed':False,'output':'PRIVATE_MARK'}}}
        with patch('m2.ollama.local_api',side_effect=self.api) as api,patch('m3.worker.Judge') as judge:
            judge.return_value.proof={};judge.return_value.verify.side_effect=verify
            t=self.worker().run(self.tid)
        self.assertEqual(t['reason'],'repeated_patch')
        self.assertEqual(t['usage']['verifications'],1)
        self.assertEqual(t['usage']['calls'],2)
        self.assertNotIn('PRIVATE_MARK',repr(api.call_args_list))
        self.assertEqual(judge.return_value.verify.call_count,2)

    def test_unbound_and_tampered_receipts(self):
        from m3.policy import Stale
        with patch('m2.ollama.local_api',side_effect=self.api):
            t=self.worker('VALIDATED').run(self.tid)
        for field in ('diff','updated','base','raw','proposal_sha256'):
            worker=self.worker();worker.case=self.case;worker.t=copy.deepcopy(t)
            worker.t['state']='SUCCEEDED';worker.t['attempts'][0][field]='tampered'
            with self.subTest(field=field),self.assertRaises(Stale):worker.checked_patch()
