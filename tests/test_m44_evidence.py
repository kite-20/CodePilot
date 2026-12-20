import copy
import unittest
from unittest.mock import patch

from cases import FIXTURES
from m2.judge import SUITES, PINNED
from m2.ollama import PUBLIC
from m3.policy import Stale
from m44.run import BASE, CONFIG, DATA, folder_for, jobs, read, register, version
from score44 import ARMS, audit, check_holdout, compare, decision, score

RUN=folder_for('m44-20261219T144743Z-fe84f97f')
ARCHIVE=RUN/'snapshot-65'


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for registry in FIXTURES,SUITES,PINNED,PUBLIC:
            ctx=patch.dict(registry,{});ctx.start();cls.addClassCleanup(ctx.stop)
        cls.tasks=register()

    def test_pins_and_audit_before_matrix(self):
        self.assertEqual(version(),read(RUN/'run.json')['version'])
        check_holdout()
        self.assertLess(read(DATA/'lock.json')['utc'],read(RUN/'run.json')['utc'])
        self.assertLess(read(BASE/'strategy.lock.json')['utc'],read(DATA/'manifest.json')['utc'])
        self.assertTrue(all(len(r['node_ids'])>1 for r in read(DATA/'public.json')))

    def test_denominators_and_cost_envelope(self):
        queue=list(jobs(self.tasks));budget=CONFIG['batch']
        self.assertEqual(len(set(queue)),budget['cells'])
        self.assertEqual(sum(k==0 for _,k,_ in queue),60)
        self.assertEqual(len(queue)*CONFIG['container_limit'],budget['checks'])
        for key in ('calls','tokens'):
            self.assertEqual(sum(arm!='first' for _,_,arm in queue)*CONFIG['limits'][key],budget[key])

    def test_selection_thresholds_and_holdout_veto(self):
        def run(scores,new,blocked):
            def part(wins):return {a:{'full':{'numerator':w},'calls':i,'all_false':int(a in blocked)}
                                   for i,(a,w) in enumerate(zip(ARMS,wins))}
            return decision({'primary':part(scores),'new':part(new)})
        self.assertEqual(run([8,9,9,9],[2]*4,[]),dict(default='first',control='B'))
        self.assertEqual(run([8,10,11,12],[2,2,2,1],[])['default'],'B')
        self.assertEqual(run([8,10,11,12],[2]*4,['B','D'])['default'],'C')
        self.assertEqual(run([8,10,11,12],[2]*4,[])['default'],'D')

    def test_identity_usage_and_receipt_corruption_rejected(self):
        original=read(RUN/'gallery.0.B.json')
        for field in ('usage','receipt','wire','span','diff','event'):
            t=copy.deepcopy(original); a=t['attempts'][0]
            if field=='usage':t['usage']['charged_tokens']+=1
            if field=='receipt':t['checks'][-1]['binding']='corrupt'
            if field=='wire':a['call']['prompt']+=' '
            if field=='span':t['menu'][0]['after']='false'
            if field=='diff':a['diff']+=' '
            if field=='event':t['events'][1]['from']='SUCCEEDED'
            with self.assertRaises((ValueError,Stale),msg=field): audit(t,self.tasks['gallery'])

    def test_paired_prompt_mismatch_rejected(self):
        rows=[audit(read(RUN/f'gallery.0.{a}.json'),self.tasks['gallery']) for a in ARMS]
        self.assertEqual(compare(rows)['B->D']['both_pass'],['gallery:0'])
        rows[-1]['first_request']='drift'
        with self.assertRaises(ValueError):compare(rows)

    def test_rebuild_snapshot_and_exact_missing_no_external_calls(self):
        with patch('m2.ollama.local_api',side_effect=AssertionError),patch('m2.sandbox._run',side_effect=AssertionError):
            result=score(RUN)
        self.assertEqual(result['verified_cells'],65)
        self.assertEqual(result['missing'],[f'studio.2.{a}' for a in ARMS[1:]]+[f'festival.1.{a}' for a in ARMS])
        self.assertEqual(result['verified_cells']+len(result['missing']),72)
        self.assertEqual(result['full']['primary'],[8,8,12,11])
        self.assertNotEqual(result['default'],result['control'])

    def test_task_level_statistics_independent_of_rotations(self):
        stats=read(ARCHIVE/'summary.json');rows=read(ARCHIVE/'rows.json')
        for arm in ARMS:
            main=[r for r in rows if r['arm']==arm and r['rotation']==0]
            self.assertEqual(len({r['name'] for r in main}),15)
            s=stats['primary'][arm]
            self.assertEqual(s['full']['numerator'],sum(r['accepted'] for r in main))
            self.assertEqual(s['full']['denominator'],15)
            self.assertEqual(stats['cycle'][arm]['tasks'],2)
            self.assertEqual(stats['cycle'][arm]['cells'],4 if arm=='first' else 3)
            self.assertEqual(stats['old'][arm]['cells'],11)
            self.assertEqual(stats['new'][arm]['cells'],4)
            self.assertEqual(s['repaired']['denominator'],sum(len(r['choices'])==2 for r in main))
            self.assertEqual(s['initial_true']['denominator'],sum(r['choices']!=[] and r['choices'][0]['public'] is True
                         and r['choices'][0]['regression'] is False for r in main))
            self.assertEqual(s['initial_false']['denominator'],sum(r['choices']!=[] and r['choices'][0]['public'] is True
                         and r['choices'][0]['regression'] is True for r in main))
            self.assertEqual(s['calls'],sum(r['calls'] for r in main))

    def test_uncertain_terminal_cost_and_no_resend(self):
        t=read(RUN/'orchard.0.B.json')
        self.assertEqual(t['state'],'UNCERTAIN')
        self.assertEqual((t['usage']['calls'],t['usage']['charged_tokens']),(1,2304))
        self.assertIsNone(t['usage']['input_tokens'])
        self.assertEqual(len([e for e in t['events'] if e['to']=='CALLING']),1)
        self.assertFalse(t['checks'])
        self.assertEqual(t['attempts'][0]['request_digest'],read(RUN/'orchard.0.C.json')['attempts'][0]['request_digest'])
        self.assertEqual(read(ARCHIVE/'changes.json')['new']['B->C']['unknown_call_pair'],['orchard:0'])

    def test_rule_and_model_credit_separate(self):
        for arm in ('B','C','D'):
            t=read(RUN/f'festival.0.{arm}.json')
            a=t['attempts'][-1]
            self.assertEqual((a['source'],len(a['ids'])),('singleton_rule',1))
            self.assertNotIn('call',a)
            self.assertEqual(t['usage']['calls'],1+(arm=='D'))
        t=read(RUN/'workshop.0.C.json')
        self.assertTrue(t['accepted'])
        self.assertEqual(t['attempts'][0]['failure'],'verified_counterexample')
        self.assertEqual(t['attempts'][1]['source'],'model')

    def test_uncommitted_receipt_is_not_a_verdict(self):
        t=read(RUN/'studio.1.D.json')
        self.assertEqual(t['reason'],'budget_exhausted')
        self.assertEqual(t['checks'][-1]['kind'],'judge')
        self.assertIsNone(t['checks'][-1]['receipt'])
        self.assertNotIn('verification',t['attempts'][-1])
        self.assertFalse(t['accepted'])
        self.assertEqual(read(ARCHIVE/'coverage.json')['incomplete_verification'],
                         ['orchard.0.B','studio.1.D','studio.2.first'])
