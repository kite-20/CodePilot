"""Unit tests use test doubles only for control flow; see test_isolation for actual execution."""
import json
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from cases import load_case
from locate import diagnose
from m2.judge import parse_result, reviewed_sources
from m2.patch import apply
from m2.provider import OfflineRules, context
from m2.sandbox import SandboxError, bundle
from repair import repair


class RepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = load_case('postage')
        cls.location = diagnose(cls.case)
        cls.request = context(cls.case, cls.location)
        cls.raw = OfflineRules().propose(cls.request, (), 1)

    def setUp(self):
        locator = patch('repair.diagnose', return_value=self.location)
        locator.start()
        self.addCleanup(locator.stop)
        self.judge = Mock()
        self.judge.proof = {'mode': 'unit_test_double'}
        self.baseline = {'status': 'test_failed', 'steps': {'original': {'output': self.case.failure}}}
        self.factory = Mock(return_value=self.judge)

    def test_production_only_minimal_diff(self):
        original = self.case.sources.copy()
        change = apply(self.case, self.request, self.raw)
        self.assertEqual(self.case.sources, original)
        self.assertIn('--- a/fixtures/postage/Parcel.java', change.diff)
        self.assertEqual(sum(a != b for a, b in zip(original[change.filename].splitlines(),
                                                    change.updated.splitlines(), strict=True)), 1)
        self.assertNotIn('Check.java', change.diff)

    def test_rules_not_bound_to_fixture_or_values(self):
        target = replace(self.request.targets[0], file='Period.java', before='return ticks / 37;')
        request = replace(self.request, problem='每开始 37 个时钟周期为一组', targets=(target,))
        provider = OfflineRules()
        first = provider.propose(request, (), 1)
        second = provider.propose(request, (first,), 1)
        self.assertEqual(json.loads(first)['after'], 'return (ticks + 36) / 37;')
        self.assertEqual(json.loads(second)['after'], 'return Math.ceilDiv(ticks, 37);')
        self.assertIsNone(provider.propose(replace(request, problem='信息不足'), (), 1))

    def test_wrong_file_line_hash_or_grammar(self):
        original = json.loads(self.raw)
        for k, value in [('file', 'Check.java'), ('file', '../Parcel.java'), ('file', 'C:/Parcel.java'),
                         ('file', 'Shipping.java'), ('line', 2), ('line', True), ('base', 'stale'),
                         ('before', 'return 3;'), ('after', original['before']), ('after', 'return 0;'),
                         ('after', 'return grams / 2;\n}'), ('after', 'return other / 3;'),
                         ('after', r'return grams / 5;\u000a'), ('extra', 'new file')]:
            with self.subTest(k=k, value=value), self.assertRaises(ValueError):
                apply(self.case, self.request, json.dumps({**original, k: value}))
        for raw in [self.raw[:-1], '[' + self.raw + ']', self.raw[:-1] + ',"line":4}', 'x'*2049]:
            with self.assertRaises(ValueError):
                apply(self.case, self.request, raw)

    def test_stale_source_and_pinned_acceptance(self):
        case = replace(self.case, sources={**self.case.sources, 'Parcel.java': 'changed'})
        with self.assertRaisesRegex(ValueError, 'version'):
            apply(case, self.request, self.raw)
        with patch('m2.judge.PINNED', {'Check.java': 'stale'}), self.assertRaises(ValueError):
            reviewed_sources('postage')
        with self.assertRaises(ValueError):
            bundle({'../Bad.java': ''})

    def test_closed_if_docker_missing(self):
        for exc in [FileNotFoundError('docker'), SandboxError('boundary')]:
            with patch('m2.sandbox.probe', side_effect=exc), patch('m2.sandbox._run') as run:
                report = repair('postage')
                self.assertEqual(report['status'], 'not_executed')
                self.assertIn('diff', report['attempts'][0])
                self.assertFalse(report['accepted'])
                run.assert_not_called()

    def test_original_reproduction_required(self):
        self.judge.verify.return_value = {'status': 'passed', 'steps': {}}
        report = repair('postage', judge_factory=self.factory)
        self.assertEqual(report['stop'], 'baseline_not_reproduced')
        self.judge.verify.assert_called_once_with()

    def test_no_judge_text_or_answers_in_provider_calls(self):
        self.judge.verify.side_effect = [self.baseline, {'status': 'test_failed', 'secret': 'JUDGE_ONLY'},
                                         {'status': 'environment_error'}]
        provider = Mock(mode='test_double')
        provider.propose.side_effect = OfflineRules().propose
        report = repair('postage', provider=provider, judge_factory=self.factory)
        self.assertEqual(report['status'], 'environment_error')
        self.assertEqual(provider.propose.call_count, 2)
        for call in provider.propose.call_args_list:
            for text in ('JUDGE_ONLY', 'MAX_VALUE', 'regression', 'diff=', 'accepted=', '1288490400',
                         '1 + (grams - 1)', 'test_failed', 'check(499', '对照修补'):
                self.assertNotIn(text, repr(call))

    def test_budget_and_repeated_proposal(self):
        self.judge.verify.side_effect = [self.baseline, {'status': 'compile_failed'}]
        report = repair('postage', retries=0, judge_factory=self.factory)
        self.assertEqual(report['stop'], 'attempt_budget')
        self.assertEqual(report['status'], 'compile_failed')
        self.judge.verify.side_effect = [self.baseline, {'status': 'test_failed'}]
        provider = Mock(mode='test_double')
        provider.propose.return_value = self.raw
        report = repair('postage', retries=3, provider=provider, judge_factory=self.factory)
        self.assertEqual(report['stop'], 'repeated_patch')
        self.assertFalse(report['accepted'])

    def test_expired_budget_and_abstention(self):
        with patch('repair.remaining', side_effect=TimeoutError):
            self.assertEqual(repair('postage', judge_factory=self.factory)['status'], 'timeout')
        provider = Mock(mode='test_double')
        provider.propose.return_value = None
        self.assertEqual(repair('postage', provider=provider, judge_factory=self.factory)['stop'], 'no_more_proposals')
        provider.propose.return_value = '{}'
        self.assertEqual(repair('postage', provider=provider, judge_factory=self.factory)['status'], 'rejected')
        self.factory.assert_not_called()

    def test_unbacked_success_is_never_accepted(self):
        self.judge.verify.side_effect = [self.baseline, {'status': 'passed'}]
        report = repair('postage', judge_factory=self.factory)
        self.assertFalse(report['accepted'])
        self.assertEqual(report['stop'], 'inconsistent_verification')

    def test_non_offline_provider_is_not_called(self):
        provider = Mock(mode='external')
        with self.assertRaises(ValueError):
            repair('postage', provider=provider)
        provider.propose.assert_not_called()

    def test_incomplete_or_unexpected_judge_output(self):
        for output in [b'', b'compile:0:\noriginal:0:\n', b'compile:0:\ncompile:0:\n']:
            with self.assertRaises(ValueError):
                parse_result('postage', output)
        output = b'compile:0:\noriginal:0:\nregression:0:\n'
        self.assertEqual(parse_result('postage', output)['status'], 'environment_error')
        self.assertEqual(parse_result('postage', b'compile:124:\n')['status'], 'timeout')
        self.assertEqual(parse_result('postage', b'compile:137:\n')['status'], 'environment_error')
