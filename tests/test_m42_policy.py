"""Versioned execution and audit checks; no generation or Docker required for this suite."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import audit42
from benchmark.audit import EXPECTED, text
from cases import ROOT, FIXTURES, digest, load_case
from m2.judge import PINNED, SUITES
from m2.ollama import PUBLIC, Ollama
from m3.store import Store,encode
from m3.policy import Limits
from m42.context import projection,allowed
from m42.flow import retrieve
from m42.run import DIR,HOLD,RESULTS,inputs,read,verify_lock
from m42.worker import ArmWorker,create_arm
from score42 import aggregate,deltas,rate


class V2Policy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for reg in (FIXTURES, SUITES, PINNED, PUBLIC):
            ctx=patch.dict(reg,{})
            ctx.start();cls.addClassCleanup(ctx.stop)
        cls.rows=inputs()
        cls.version=verify_lock()

    def setUp(self):
        folder=tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(folder.cleanup)
        self.store=Store(Path(folder.name))

    def new(self,name,arm):
        return create_arm(self.store,name,arm,self.version,Limits(),'qwen2:1.5b')

    def test_freeze_precedes_new_data_and_still_checks_legacy(self):
        lock=read(DIR/'strategy.lock.json')
        data=read(HOLD/'data.lock.json')
        manifest=read(HOLD/'manifest.json')
        self.assertLess(lock['frozen_utc'],manifest['created'])
        self.assertLess(manifest['created'],data['sealed'])
        self.assertEqual(digest(encode(lock)),data['strategy'])
        self.assertEqual(len(self.rows),36)
        self.assertEqual(len({r['id'] for r in self.rows}),36)
        self.assertEqual(sum(r['supported'] for r in self.rows),18)
        with patch('m42.run.version',return_value={}):
            with self.assertRaises(ValueError):verify_lock()

    def test_all_holdout_variants_have_distinct_verified_inputs(self):
        lock=read(HOLD/'data.lock.json');folder=RESULTS/lock['audit']
        index=read(folder/'summary.json')
        self.assertEqual(index['manifest'],audit42.PIN)
        self.assertEqual(index['probe']['boundary'],'passed')
        self.assertEqual(len(index['tasks']),8)
        for row in audit42.rows():
            with self.subTest(task=row['id']):
                files,truth=audit42.material(row)
                self.assertGreaterEqual(len(row['sources']),3)
                self.assertNotIn(row['regression'],load_case(row['id']).sources)
                records=read(folder/(row['id']+'.json'))
                self.assertEqual(load_case(row['id']).failure,records['baseline']['steps']['original']['output'])
                for kind,want in EXPECTED.items():
                    changed=files.copy();file=truth['file']
                    if kind!='baseline':changed[file]=changed[file].replace(truth['before'],truth[kind],1)
                    record=records[kind]
                    self.assertEqual(record['hashes'],{k:digest(v) for k,v in changed.items()})
                    self.assertEqual(record['steps']['compile']['exit'],0)
                    self.assertEqual(tuple(record['steps'][k]['passed'] for k in ('original','regression')),want)

    def test_no_legal_target_means_no_request(self):
        with patch.object(Ollama,'propose',side_effect=AssertionError('should abstain')):
            result=ArmWorker(self.store,'D',self.version,verify_lock).run(self.new('cart','D'))
        self.assertEqual(result['reason'],'no_editable_target')
        self.assertEqual(result['usage']['calls'],0)

    def test_resume_refuses_arm_or_version_switch(self):
        for new_arm,new_version in [('A',self.version),('D','other')]:
            t=ArmWorker(self.store,new_arm,new_version,verify_lock).run(self.new('archive','D'))
            self.assertEqual(t['state'],'STALE')
            self.assertEqual(t['usage']['attempts'],0)

    def test_resumed_worker_uses_saved_graph(self):
        tid=self.new('granary','C')
        def interrupt(stage):
            if stage=='LOCATED':raise KeyboardInterrupt
        worker=ArmWorker(self.store,'C',self.version,verify_lock,on_checkpoint=interrupt)
        saved=worker.run(tid)
        self.assertEqual(saved['state'],'INTERRUPTED')
        with patch('m42.worker.retrieve',side_effect=AssertionError('must reuse checkpoint')):
            def stop(stage):
                if stage=='PROPOSING':raise KeyboardInterrupt
            resumed=ArmWorker(self.store,'C',self.version,verify_lock,on_checkpoint=stop).run(tid)
        self.assertEqual(saved['location'],resumed['location'])
        self.assertEqual(resumed['usage']['attempts'],1)

    def test_public_slice_cannot_import_annotations(self):
        c=load_case('postage')
        with patch('benchmark.audit.materials',side_effect=AssertionError('retriever read answer')):
            loc=retrieve(c)
            req,log=projection(c,loc,'D')
        for fragment in ('MAX_VALUE','regression','correct','mutant','reference','1288490400', '499, 300'):
            self.assertNotIn(fragment,repr(req))
        self.assertTrue(all(allowed(c,row) for row in loc['pool'] if row['method'] in {t.method for t in req.targets}))
        self.assertEqual([t.method for t in req.targets],['Parcel.billableUnits(int)'])
        self.assertEqual(len(log['read_only']),1)


class ScoreTests(unittest.TestCase):
    def test_ratio_denominators_and_pairwise_changes(self):
        def item(key,values,support=True):
            row={'id':key,'supported':support}
            for arm,value in zip('ABCD',values):
                row[arm]={'state':'FAILED' if support else 'unsupported','reason':'fixture','targets':2,
                          'invalid':1,'full':bool(value),'rr':value,'target_hit':bool(value),
                          'input_tokens':40 if support else 0,'output_tokens':10 if support else 0}
            return row
        rows=[item('one',[0,1,1,1]),item('two',[1,1,0,0]),item('three',[0,0,0,0],False)]
        results=aggregate(rows,'D')
        self.assertEqual(results['full'],rate(1,3))
        self.assertEqual(results['invalid_targets'],rate(3,6))
        self.assertEqual(results['tokens_per_success'],rate(100,1))
        self.assertEqual(results['regression_blocked']['value'],None)
        change=deltas(rows)['A->D']['full']
        self.assertEqual(change['better'],['one'])
        self.assertEqual(change['worse'],['two'])
        self.assertEqual(change['unsupported'],['three'])
        rows[0]['A']['input_tokens']=None
        self.assertIsNone(aggregate(rows,'A')['tokens_per_success']['value'])
