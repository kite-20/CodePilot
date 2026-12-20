"""M2.5: synthetic replies below are tests of transport and control flow, not observations."""
import json
import os
import re
import time
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from cases import FIXTURES, digest, load_case
from locate import diagnose
from m2.judge import reviewed_sources
from m2.ollama import (MODELS, PUBLIC, ModelError, Ollama, ParseError, check_local,
                       line_pattern, local_api, parse_answer, prompt)
from m2.patch import apply
from m2.provider import OfflineRules, context
from repair import feedback, repair

MODEL = 'qwen2:1.5b'


def answer(after):
    return json.dumps({'target': 1, 'cause': 'test cause', 'plan': 'test plan', 'after': after})


def envelope(response):
    return {'model': MODEL, 'done': True, 'response': response, 'prompt_eval_count': 31, 'eval_count': 17}


class LocalProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = load_case('duration')
        cls.location = diagnose(cls.case)
        cls.request = context(cls.case, cls.location)

    def test_new_sources_and_evidence(self):
        for task in FIXTURES:
            case = load_case(task)
            self.assertEqual(digest(case.problem + '\n' + case.failure), PUBLIC[task])
            reviewed_sources(task)
        for task in ['duration', 'humidity']:
            case = load_case(task)
            request = context(case, diagnose(case))
            self.assertEqual(request.targets[0].line, 3)
            self.assertTrue(request.targets[0].before.startswith('return '))
            self.assertIsNone(OfflineRules().propose(request, (), 1))

    def test_no_remote_or_unpinned_model(self):
        for name in ['invalid', MODEL + '-cloud', 'other:1b']:
            with self.assertRaises(ValueError):
                Ollama(name)
        good = {'name': MODEL, 'size': 10, 'digest': MODELS[MODEL], 'details': {'format': 'gguf'}}
        for diff in [{'digest': 'different'}, {'remote_host': 'external'}, {'remote_model': 'cloud'}, {'size': 0}]:
            with patch('m2.ollama.local_api', return_value={'models': [{**good, **diff}]}) as api:
                with self.assertRaises(ModelError):
                    check_local(MODEL, time.monotonic() + 5)
                self.assertEqual(api.call_count, 1)
                self.assertEqual(api.call_args.args[0], 'tags')

    def test_direct_loopback_no_redirect(self):
        with patch('http.client.HTTPConnection') as connection:
            client = connection.return_value
            client.getresponse.return_value.status = 307
            with self.assertRaises(ModelError):
                local_api('tags', 2)
            connection.assert_called_once_with('127.0.0.1', 11434, timeout=2)
            self.assertEqual(client.request.call_count, 1)
            client.close.assert_called_once()

    def test_slow_response_is_not_treated_as_success(self):
        with patch('http.client.HTTPConnection') as connection:
            client = connection.return_value
            response = client.getresponse.return_value
            response.status = 200
            def delayed_read(limit):
                time.sleep(0.15)
                return b'{}'
            response.read.side_effect = delayed_read
            with self.assertRaises(TimeoutError):
                local_api('tags', 0.03)
            client.sock.shutdown.assert_called_once()

    def test_output_is_preserved_not_corrected(self):
        bad = 'return seconds / 73;'
        obj, raw = parse_answer(answer(bad), self.request)
        self.assertEqual(json.loads(raw)['after'], bad)
        self.assertIn(bad, apply(self.case, self.request, raw).updated)
        self.assertEqual(obj['cause'], 'test cause')
        pattern = line_pattern(self.request)
        self.assertTrue(re.fullmatch(pattern, bad))
        self.assertNotIn('60', pattern)
        self.assertNotIn('100', pattern)
        _, raw = parse_answer(answer('return someOtherName / 12;'), self.request)
        with self.assertRaises(ValueError):
            apply(self.case, self.request, raw)

    def test_strict_json_and_metadata_binding(self):
        good = answer('return seconds / 73;')
        for malformed in [None, '{}', good[:-1], good[:-1]+',"target":1}', good[:-1]+',"file":"T.java"}',
                          good.replace('1,', 'true,'), good.replace('1,', '100,'), answer(''), '```'+good+'```']:
            with self.subTest(malformed=malformed), self.assertRaises(ParseError):
                parse_answer(malformed, self.request)

    def test_only_approved_public_context(self):
        case = load_case('postage')
        text = prompt(context(case, diagnose(case)), ())
        for secret in ('Integer.MAX_VALUE', 'regression', 'Check {', 'check(499', '1288490400',
                       'grams == 501', '1 + (grams - 1)', '对照修补', 'accepted', '裁判'):
            self.assertNotIn(secret, text)
        self.assertEqual(case.failure, json.loads(text.splitlines()[-1])['公开失败'])
        with patch('repair.load_case', return_value=replace(case, failure='JUDGE_ONLY')), patch('m2.ollama.local_api') as api:
            self.assertEqual(repair('postage', provider=Ollama(MODEL))['status'], 'input_error')
            api.assert_not_called()

    def test_only_selected_production_compiler_diagnostic(self):
        def diagnostic(message):
            return feedback({'status': 'compile_failed', 'steps': {'compile': {'output': message}}}, 'Playback.java')
        self.assertEqual(diagnostic('PlaybackRegression.java:2: error: JUDGE_ONLY'), '')
        self.assertEqual(diagnostic('Playback.java:3: error: type mismatch\nJUDGE_ONLY'),
                         'Playback.java:3: error: type mismatch')
        steps = {'original': {'passed': True, 'output': 'PASS original'}, 'regression': {'output': 'JUDGE_ONLY'}}
        self.assertEqual(feedback({'status': 'test_failed', 'steps': steps}, 'Playback.java'), '')

    def simulate(self, replies, judge=None):
        with (patch('repair.diagnose', return_value=self.location), patch('m2.ollama.check_local'),
              patch('m2.ollama.local_api', side_effect=[{'version':'unit-test'}, *replies]),
              patch.object(OfflineRules, 'propose', side_effect=AssertionError('no rule fallback'))):
            return repair('duration', provider=Ollama(MODEL), judge_factory=Mock(return_value=judge))

    def test_parse_retries_and_token_accounting(self):
        result = self.simulate([envelope('bad json'), envelope(answer('return seconds / 100;'))])
        self.assertFalse(result['accepted'])
        self.assertEqual([a['status'] for a in result['attempts']], ['parse_error', 'rejected'])
        self.assertEqual((result['call_count'], result['input_tokens'], result['output_tokens']), (2, 62, 34))
        self.assertEqual(result['calls'][0]['response'], 'bad json')

    def test_failure_never_falls_back_or_invents_tokens(self):
        result = self.simulate([ModelError('local failed')])
        self.assertEqual(result['status'], 'model_error')
        self.assertIsNone(result['output_tokens'])
        self.assertFalse(result['accepted'])
        self.assertFalse(result['model_called'])
        self.assertEqual(result['call_count'], 1)

    def test_public_retry_without_private_feedback(self):
        judge = Mock(proof={})
        judge.verify.side_effect = [
            {'status': 'test_failed', 'steps': {'original': {'output': self.case.failure}}},
            {'status': 'test_failed', 'steps': {'original': {'passed': False, 'output': 'PUBLIC_NOTE\ntrace'},
                                               'regression': {'output': 'JUDGE_ONLY'}}}]
        result = self.simulate([envelope(answer('return seconds / 73;'))]*2, judge)
        self.assertEqual(result['stop'], 'repeated_patch')
        retry = result['calls'][1]['prompt']
        self.assertIn('PUBLIC_NOTE', retry)
        self.assertIn('return seconds / 73;', retry)
        self.assertNotIn('JUDGE_ONLY', retry)
        self.assertEqual(judge.verify.call_count, 2)


@unittest.skipUnless(os.getenv('CODEPILOT_TEST_OLLAMA') == '1', 'set CODEPILOT_TEST_OLLAMA=1')
class LiveModelTests(unittest.TestCase):
    def test_real_local_response_not_success_rate(self):
        result = repair('humidity', provider=Ollama(MODEL), seconds=90, retries=0)
        self.assertTrue(result['model_called'], result.get('error'))
        self.assertEqual(result['call_count'], 1)
        self.assertGreater(result['input_tokens'], 0)
        self.assertGreater(result['output_tokens'], 0)
        self.assertIn('response', result['calls'][0])
        if result['accepted']:
            self.assertEqual(result['isolation']['boundary'], 'passed')
            self.assertEqual(result['attempts'][0]['verification']['status'], 'passed')
