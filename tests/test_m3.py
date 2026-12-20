"""Failure injection uses local private SQLite files. Synthetic responses never enter lab evidence."""
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cases import ROOT
from m2 import ollama
from m3.policy import Limits, create, reservation, verdict
from m3.store import Busy, Store, TERMINAL, legal
from m3.worker import Worker
from m3_lab import MODEL, child, cli, join, wait_state
from task import status


def pause(at):
    def hook(state):
        if state == at:
            raise KeyboardInterrupt
    return hook


def reply(text, *, measured=True):
    data = {'response': text, 'model': MODEL, 'done': True}
    if measured:
        data.update(prompt_eval_count=22, eval_count=18)
    return data


def proposal(line):
    return json.dumps({'target': 1, 'after': line, 'cause': 'unit test', 'plan': 'unit test'})


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name))
        location = json.loads((ROOT/'examples/admission.location.json').read_text(encoding='utf-8'))
        locate = patch('m3.worker.diagnose', return_value=location)
        self.locate = locate.start()
        self.addCleanup(locate.stop)

    def run_model(self, *replies, limits=Limits(), at=None):
        tid = create(self.store, 'admission', MODEL, limits)
        with patch('m2.ollama.check_local'), patch('m2.ollama.local_api', side_effect=[
                v for r in replies for v in ({'version': 'test'}, r)]):
            return Worker(self.store, on_checkpoint=pause(at)).run(tid)

    def test_illegal_edges_and_conflicting_revision(self):
        tid = create(self.store, 'admission')
        a, b = self.store.read(tid), self.store.read(tid)
        with self.assertRaises(ValueError):
            self.store.save(a, 'SUCCEEDED', 'forged')
        self.store.save(a, 'LOCATING', 'first')
        with self.assertRaises(Busy):
            self.store.save(b, 'LOCATING', 'second')
        self.assertEqual(self.store.read(tid)['rev'], 2)
        for state in TERMINAL:
            for dest in ('FAILED', 'LOCATED', 'PROPOSING', 'SUCCEEDED'):
                self.assertFalse(legal({'state': state}, dest))

    def test_event_failure_rolls_back_snapshot(self):
        tid = create(self.store, 'admission')
        with closing(self.store.connect()) as db:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT, 'fault'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.save(self.store.read(tid), 'LOCATING', 'injected')
        report = self.store.read(tid, events=True)
        self.assertEqual((report['state'], len(report['events'])), ('CREATED', 1))

    def test_invalid_id_and_limits(self):
        for limits in ({'calls': -1}, {'attempts': 0}, {'tokens': True}, {'operation': 0}, {'seconds': -5}):
            with self.assertRaises(ValueError):
                Limits(**limits)
        with self.assertRaises(ValueError):
            status(self.store, '../bad')

    def test_proposal_saved_does_not_call_twice(self):
        result = self.run_model(reply(proposal('return years >= 18;')), at='PROPOSED')
        self.assertEqual(result['resume_from'], 'PROPOSED')
        with patch('m3.worker.Worker.check_model'), patch.object(ollama.Ollama, 'propose') as generate:
            task = Worker(self.store, on_checkpoint=pause('VALIDATED')).run(result['task_id'])
            generate.assert_not_called()
        self.assertEqual(task['usage']['charged_tokens'], 40)
        self.assertEqual(task['usage']['attempts'], 1)
        self.assertIn('+        return years >= 18;', task['attempts'][0]['diff'])
        self.locate.assert_called_once()

    def test_unfinished_send_does_not_replay(self):
        result = self.run_model(reply('ignored'), at='CALLING')
        with patch('m2.ollama.local_api') as http:
            final = Worker(self.store).run(result['task_id'])
            self.assertEqual(final['state'], 'UNCERTAIN')
            self.assertEqual(final['usage']['charged_tokens'], reservation())
            self.assertEqual(final, Worker(self.store).run(result['task_id']))
            http.assert_not_called()

    def test_unknown_tokens_and_token_admission(self):
        result = self.run_model(reply('invalid', measured=False), limits=Limits(tokens=reservation()))
        self.assertEqual(result['usage']['unknown_calls'], 1)
        self.assertIsNone(result['usage']['input_tokens'])
        self.assertIsNone(result['usage']['output_tokens'])
        self.assertEqual(result['usage']['charged_tokens'], reservation())
        self.assertEqual(result['budget'], 'tokens')
        self.assertEqual(result['usage']['calls'], 1)
        self.assertIsNone(result['attempts'][0]['call']['input_tokens'])

    def test_model_call_cap_survives_interrupt(self):
        t = self.run_model(reply('invalid'), limits=Limits(calls=1), at='FEEDBACK')
        with patch('m3.worker.Worker.check_model'), patch('m2.ollama.local_api') as http:
            final = Worker(self.store).run(t['task_id'])
            http.assert_not_called()
        self.assertEqual((final['reason'], final['budget']), ('budget_exhausted', 'calls'))
        self.assertEqual(final['usage']['charged_tokens'], 40)

    def test_elapsed_budget_does_not_restart(self):
        tid = create(self.store, 'admission', limits=Limits(seconds=1))
        first = Worker(self.store, on_checkpoint=pause('LOCATED')).run(tid)
        with patch('m3.worker.now_ms', return_value=first['started_ms'] + 1500):
            last = Worker(self.store).run(tid)
        self.assertEqual(last['budget'], 'seconds')
        self.assertEqual(last['usage']['attempts'], 0)
        self.assertGreaterEqual(last['elapsed_ms'], 1500)

    def test_operation_and_model_timeout_are_not_retried(self):
        self.locate.side_effect = TimeoutError
        t = Worker(self.store).run(create(self.store, 'admission', limits=Limits(operation=2)))
        self.assertLessEqual(self.locate.call_args.kwargs['timeout'], 2)
        self.assertEqual(t['reason'], 'timeout')
        self.locate.side_effect = None
        t = self.run_model(TimeoutError())
        self.assertEqual(t['state'], 'UNCERTAIN')
        self.assertEqual(t['usage']['calls'], 1)

    def test_malformed_reply_and_invalid_patch_have_different_failures(self):
        result = self.run_model(reply('not json'), reply(proposal('return 7;')))
        self.assertEqual([a['failure'] for a in result['attempts']], ['format_error', 'invalid_patch'])
        self.assertEqual(result['budget'], 'attempts')
        self.assertEqual(result['usage']['calls'], 2)

    def test_model_error_and_no_fallback(self):
        response = reply('test')
        response['done'] = False
        with patch('m3.worker.OfflineRules.propose', side_effect=AssertionError('no fallback')):
            result = self.run_model(response)
        self.assertEqual(result['reason'], 'model_error')
        self.assertEqual(result['usage']['calls'], 1)

    def test_changed_model_prompt_settings_and_accepted_sources(self):
        for change in (patch.dict(ollama.MODELS, {MODEL: 'changed'}),
                       patch.object(ollama, 'INSTRUCTION', 'changed'),
                       patch.dict(ollama.OPTIONS, {'num_predict': 1}),
                       patch.dict('m2.judge.PINNED', {'AdmissionTest.java': 'changed'}),
                       patch.dict('m2.judge.PINNED', {'AdmissionRegression.java': 'changed'}),
                       patch.dict('m2.judge.PINNED', {'AgeRule.java': 'changed'})):
            tid = create(self.store, 'admission', MODEL)
            Worker(self.store, on_checkpoint=pause('LOCATED')).run(tid)
            with change, patch('m2.ollama.local_api') as http:
                self.assertEqual(Worker(self.store).run(tid)['state'], 'STALE')
                http.assert_not_called()

    def test_version_changes_after_read_not_reused(self):
        tid = create(self.store, 'admission')
        t = Worker(self.store, on_checkpoint=pause('VALIDATED')).run(tid)
        with patch('m3.worker.Worker.get_judge') as judge, patch.dict(ollama.OPTIONS, {'seed': 3}):
            self.assertEqual(Worker(self.store).run(tid)['state'], 'STALE')
            judge.assert_not_called()
        self.assertEqual(t['usage']['calls'], 0)

    def test_verdict_distinguishes_failures_and_needs_evidence(self):
        t = self.store.read(create(self.store, 'admission'))
        a = {'file': 'AgeRule.java', 'updated': 'new'}
        t['attempts'] = [a]
        t['baseline'] = {'hashes': t['versions']['files'], 'steps': {'original': {'output': t['failure']}}}
        result = a['verification'] = {'status': 'passed', 'hashes': {**t['versions']['files'], 'AgeRule.java': 'new'}}
        self.assertEqual(verdict(t), 'evidence_mismatch')
        result['status'] = 'compile_failed'
        self.assertEqual(verdict(t), 'compile_failed')
        result.update(status='test_failed', steps={'original': {'passed': False}, 'regression': {'passed': False}})
        self.assertEqual(verdict(t), 'public_failed')
        result['steps']['original']['passed'] = True
        self.assertEqual(verdict(t), 'regression_failed')


class ProcessTests(unittest.TestCase):
    def test_real_exit_resume_and_conflict(self):
        tid = cli('create', 'duration')['task_id']
        join(child('LOCATED', tid), 73)
        self.assertEqual(cli('status', tid)['state'], 'INTERRUPTED')
        first = child('hold', tid)
        wait_state(Store(), tid, first, 'PROPOSING')
        self.assertEqual(cli('resume', tid, expect=4)['error'], 'Busy')
        join(first)
        trace = cli('trace', tid)
        self.assertEqual(sum(e['event'] == 'location_saved' for e in trace), 1)
        self.assertEqual(trace[-1]['event'], 'no_proposal')

    @unittest.skipUnless(os.getenv('CODEPILOT_TEST_DOCKER') == '1', 'requires Docker')
    def test_verified_checkpoint_is_not_rerun(self):
        tid = cli('run', 'admission', '--pause-after', 'VERIFIED', expect=3)['task_id']
        before = cli('report', tid)
        after = cli('resume', tid)
        self.assertTrue(after['accepted'])
        self.assertEqual(before['usage'], after['usage'])
        self.assertEqual(after, cli('resume', tid))
        self.assertEqual(before['attempts'], cli('report', tid)['attempts'])
