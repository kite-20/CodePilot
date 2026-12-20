"""Recompute all M4.2B rows from local sealed records only."""
import unittest
from unittest.mock import patch

from cases import FIXTURES, digest
from m2.judge import PINNED,SUITES
from m2.ollama import PUBLIC
from m3.store import encode
from m42b.batch import RESULTS,HERE,read
from m42b.replication_audit import summarize
from m42b.score import report
from m42b.replay import reconstruct

MATRIX=RESULTS/'m42b-matrix-20261219T123257Z'
REPLICAS=RESULTS/'m42b-replication-20261219T122458Z'


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for registry in FIXTURES,PUBLIC,PINNED,SUITES:
            ctx=patch.dict(registry,{})
            ctx.start();cls.addClassCleanup(ctx.stop)
        cls.rows,cls.summary,cls.changes=report(MATRIX)

    def test_original_d_repeats_are_independent(self):
        trials=summarize(REPLICAS)
        self.assertEqual(trials,read(REPLICAS/'replication.json'))
        ids={t['task_id'] for row in trials.values() for t in row['trials']}
        self.assertEqual(len(ids),9)
        self.assertFalse(ids.intersection(read(MATRIX/'run.json')['ids'].values()))
        for row in trials.values():
            self.assertEqual(len(row['trials']),3)
            for t in row['trials']:
                self.assertEqual(t['trials'][0]['prompt'],row['archive']['trials'][0]['prompt'])
                self.assertNotIn(t['task_id'],{row['archive']['task_id']})

    def test_offline_and_live_retries(self):
        self.assertEqual(reconstruct(),read(HERE/'offline_retry.json'))
        for name in ('shippingday','spools'):
            for arm in 'EF':
                t=read(MATRIX/f'{name}.{arm}.1.json')
                self.assertEqual(t['usage']['calls'],2)
                self.assertEqual(t['attempts'][0]['selection']['targets'],t['attempts'][1]['selection']['targets'])
                self.assertTrue(all(a['call']['received'] and a['selection']['bytes']<=1792 for a in t['attempts']))

    def test_reference_reach_is_not_model_success(self):
        self.assertEqual(len(self.rows),36)
        self.assertEqual(self.summary['all']['D']['eligible']['numerator'],18)
        added=self.summary['added']['F']
        self.assertEqual((added['n'],added['expressible']['numerator'],added['located']['numerator']), (7,7,7))
        self.assertEqual((added['selected']['numerator'],added['full']['numerator']), (6,4))
        self.assertEqual(self.summary['single']['F']['n'],4)
        self.assertEqual(self.summary['multiple']['F']['n'],3)
        for key,groups in self.changes.items():
            self.assertEqual(sorted(sum(groups.values(),[])),sorted(r['id'] for r in self.rows))

    def test_timeout_is_retained_not_replaced(self):
        receipt=read(next(MATRIX.glob('continue-*.json')))
        failed=read(MATRIX/'granary.F.1.json')
        self.assertEqual(failed['task_id'],receipt['stop_id'])
        self.assertEqual(failed['budget'],'seconds')
        self.assertFalse(failed['accepted'])
        # The receipt signs the M3 snapshot; the exported report also joins the event table.
        snapshot={k:v for k,v in failed.items() if k!='events'}
        self.assertEqual(digest(encode(snapshot)),receipt['stop_snapshot'])
        self.assertEqual(failed['events'][-1]['seq'],failed['rev'])
        self.assertEqual(failed['events'][-1]['usage'],failed['usage'])
        run=read(MATRIX/'run.json')
        self.assertEqual(receipt['deadline'],run['deadline'])
        self.assertTrue(receipt['original_prefix'].items()<=run['ids'].items())
        self.assertEqual(len(set(run['ids'].values())),43)

    def test_real_structured_edits_and_rejections(self):
        for n in read(HERE/'scope.json')['located']:
            t=read(MATRIX/f'{n}.S.1.json')
            for a in t['attempts']:
                c=a['call'];self.assertEqual(set(c['format']['properties']),{'choice'})
                self.assertNotIn('regression',c['prompt']);self.assertNotIn('oracle',c['prompt'])
                if 'verification' in a:
                    self.assertEqual(a['verification']['steps']['compile']['exit'],0)
                    self.assertEqual(t['probes'][0]['boundary'],'passed')
                    self.assertEqual(sum(1 for k,v in a['verification']['hashes'].items() if t['versions']['files'][k]!=v),1)
            if t['reason']=='repeated_patch':
                self.assertEqual(t['usage']['verifications'],1)
                self.assertEqual(t['usage']['calls'],2)
