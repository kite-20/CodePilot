"""Audit the frozen experiments without invoking a model or re-executing a patch."""
import json
import unittest


from cases import ROOT, digest, load_case
from compare import ARMS, TASKS
from m2.judge import PINNED
from m2.ollama import MODELS, OPTIONS, parse_answer, prompt
from m2.patch import apply
from m2.provider import context


class EvidenceTests(unittest.TestCase):
    def test_frozen_experiments(self):
        for stamp in ('20261219T070002Z', '20261219T070404Z', '20261219T080529Z'):
            folder = ROOT / 'experiments' / stamp
            rows = json.loads((folder / 'summary.json').read_text(encoding='utf-8'))
            self.assertEqual([(r['arm'], r['fixture']) for r in rows], [(a, t) for a in ARMS for t in TASKS])
            for row in rows:
                with self.subTest(stamp=stamp, report=row['report']):
                    report = json.loads((folder / row['report']).read_text(encoding='utf-8'))
                    for key in ('status', 'accepted', 'call_count', 'input_tokens', 'output_tokens', 'elapsed_ms'):
                        self.assertEqual(report[key], row[key])
                    self.assertEqual(report['budget'], {'max_attempts': 2, 'seconds': 90})
                    if row['arm'] == 'offline_rules':
                        self.assertFalse(report['model_called'])
                        self.assertEqual(report['call_count'], 0)
                        continue
                    case = load_case(row['fixture'])
                    request = context(case, report['location'])
                    self.assertEqual(report['model_digest'], MODELS[row['arm']])
                    self.assertEqual(report['options'], OPTIONS)
                    self.assertEqual(report['call_count'], len(report['calls']))
                    self.assertIn(report['call_count'], (1, 2))
                    self.assertEqual(report['calls'][0]['prompt'], prompt(request, ()))
                    for i, call in enumerate(report['calls']):
                        self.assertEqual(call['prompt_sha256'], digest(call['prompt']))
                        for forbidden in ('MAX_VALUE', 'Regression', '1288490400', 'regression',
                                          '2147483647', 'JUDGE_ONLY', '对照修补', 'grams == 501'):
                            self.assertNotIn(forbidden, call['prompt'])
                        if not call['received']:
                            self.assertIsNone(call['output_tokens'])
                            continue
                        if i:
                            retry = json.loads(call['prompt'].splitlines()[-1])
                            prior = report['attempts'][i-1].get('verification', {}).get('steps', {})
                            if prior.get('original', {}).get('passed'):
                                self.assertNotIn('反馈', retry)
                        if 'proposal' not in call:
                            continue
                        proposal, raw = parse_answer(call['response'], request)
                        attempt = report['attempts'][i]
                        self.assertEqual(proposal, attempt['proposal'])
                        if 'diff' in attempt:
                            change = apply(case, request, raw)
                            self.assertEqual(attempt['diff'], change.diff)
                            self.assertEqual(attempt['updated'], digest(change.updated))
                            if 'verification' in attempt:
                                for name, value in attempt['verification']['hashes'].items():
                                    self.assertEqual(value, digest(change.updated) if name == change.filename else PINNED[name])
                    if report['accepted']:
                        steps = report['attempts'][report['accepted_attempt']-1]['verification']['steps']
                        self.assertEqual(steps['compile']['exit'], 0)
                        self.assertTrue(steps['original']['passed'] and steps['regression']['passed'])
