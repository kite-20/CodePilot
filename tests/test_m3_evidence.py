"""Replay invariants over captured, real local process experiments without calling a model."""
import json
import unittest
from collections import Counter

from cases import ROOT, digest
from m3.policy import verdict
from m3.store import TERMINAL, legal


class ExperimentAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = ROOT / 'experiments/m3-20261219T090653Z'
        cls.rows = json.loads((cls.folder/'summary.json').read_text(encoding='utf-8'))
        cls.data = {label: json.loads((cls.folder/f'{label}.json').read_text(encoding='utf-8'))
                    for label in cls.rows}

    def test_event_order_usage_and_committed_results(self):
        self.assertEqual(len(self.rows), 13)
        for label, row in self.rows.items():
            with self.subTest(label=label):
                self.assertNotIn('lab_error', row)
                task = self.data[label]['report']
                self.assertEqual(row['task_id'], task['task_id'])
                self.assertIn(task['state'], TERMINAL)
                previous = task['events'][0]
                self.assertEqual(previous['to'], 'CREATED')
                for n, event in enumerate(task['events'][1:], 2):
                    self.assertEqual(event['seq'], n)
                    self.assertEqual(previous['to'], event['from'])
                    self.assertTrue(legal({'state': event['from'], 'resume_from': previous['from']}, event['to']))
                    self.assertGreaterEqual(event['elapsed_ms'], previous['elapsed_ms'])
                    for key in ('calls', 'attempts', 'verifications', 'known_input', 'known_output'):
                        self.assertGreaterEqual(event['usage'][key], previous['usage'][key])
                    previous = event
                self.assertEqual(previous['usage'], task['usage'])
                self.assertEqual(previous['to'], task['state'])
                self.assertEqual(previous['seq'], task['rev'])
                self.assertEqual(task['usage']['attempts'], len(task['attempts']))
                if task['accepted']:
                    self.assertEqual(verdict(task), 'accepted')
                for attempt in task['attempts']:
                    if 'call' not in attempt:
                        continue
                    call = attempt['call']
                    self.assertEqual(call['prompt_sha256'], digest(call['prompt']))
                    for hidden in ('Regression.java', 'regression', 'duration mismatch at', 'humidity mismatch at',
                                   'Integer.MAX_VALUE', 'accepted', '1288490400'):
                        self.assertNotIn(hidden, call['prompt'])
                    if 'diff' in attempt:
                        self.assertEqual(json.loads(call['response'])['after'], json.loads(attempt['raw'])['after'])

    def test_live_restart_and_idempotent_commit(self):
        normal = self.data['clean']['report']
        d = self.data['saved']
        recovered = d['report']
        self.assertTrue(normal['accepted'] and recovered['accepted'])
        self.assertEqual(normal['usage'], recovered['usage'])
        self.assertEqual(normal['attempts'][0]['diff'], recovered['attempts'][0]['diff'])
        self.assertEqual(d['crash']['exit'], 73)
        self.assertEqual(d['after_death']['resume_from'], 'VALIDATED')
        self.assertEqual(d['observations'][-1], d['observations'][-2])
        events = recovered['events']
        counts = Counter(e['event'] for e in events)
        for node in ('location_saved', 'generation_reserved', 'proposal_saved', 'baseline_saved', 'verification_saved'):
            self.assertEqual(counts[node], 1)
        self.assertEqual(counts['resume'], 3)
        self.assertNotEqual(d['crash']['pid'], events[-1]['pid'])
        self.assertEqual(len(recovered['probes']), 2)
        self.assertEqual(recovered['usage']['calls'], 1)
        self.assertEqual(recovered['usage']['charged_tokens'], 405)

    def test_real_crash_windows_and_single_owner(self):
        self.assertEqual(self.data['located']['after_death']['resume_from'], 'LOCATED')
        verify = self.data['verifying']
        self.assertTrue(verify['crash']['observed_running_container'])
        self.assertEqual(verify['observations'][0]['state'], 'VERIFYING')
        self.assertEqual(verify['report']['usage']['verifications'], 2)
        self.assertEqual(sum(e['event'] == 'verification_saved' for e in verify['report']['events']), 1)
        self.assertEqual(self.data['race']['contender']['error'], 'Busy')
        self.assertEqual(self.data['race']['report']['usage']['verifications'], 1)
        unknown = self.data['unknown']
        self.assertEqual(unknown['crash']['exit'], 74)
        self.assertIn('received_sha256=', unknown['crash']['stdout'])
        self.assertEqual(unknown['observations'][-2], unknown['observations'][-1])
        self.assertEqual(unknown['report']['state'], 'UNCERTAIN')
        usage = unknown['report']['usage']
        self.assertIsNone(usage['input_tokens'])
        self.assertEqual((usage['unknown_calls'], usage['calls'], usage['charged_tokens']), (1, 1, 2304))

    def test_negative_scenarios_stopped(self):
        for name, reason in [('no-docker', 'environment_error'), ('no-model', 'model_unavailable'),
                             ('version', 'version_invalid'), ('repeated', 'repeated_patch'),
                             ('consecutive', 'budget_exhausted'), ('attempt_budget', 'budget_exhausted'),
                             ('token_budget', 'budget_exhausted')]:
            self.assertFalse(self.rows[name]['accepted'])
            self.assertEqual(self.rows[name]['reason'], reason)
        self.assertEqual(self.rows['token_budget']['usage']['calls'], 0)
        self.assertEqual(self.rows['repeated']['usage']['verifications'], 1)
        attempts = self.data['consecutive']['report']['attempts']
        self.assertEqual([a['failure'] for a in attempts], ['regression_failed', 'public_failed'])
        self.assertNotIn('反馈', json.loads(attempts[1]['call']['prompt'].splitlines()[-1]))
