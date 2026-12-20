"""Real Linux Docker tests, opt-in so M1 and controller tests also work without Docker."""
import os
import time
import unittest
from unittest.mock import patch

from cases import load_case
from locate import diagnose
from m2 import sandbox
from m2.judge import Judge, reviewed_sources
from m2.patch import apply
from m2.provider import context, edit
from repair import repair


@unittest.skipUnless(os.getenv('CODEPILOT_TEST_DOCKER') == '1', 'set CODEPILOT_TEST_DOCKER=1')
class DockerIntegrationTests(unittest.TestCase):
    def test_postage_real_retry_and_originals(self):
        before = reviewed_sources('postage')
        report = repair('postage')
        self.assertTrue(report['accepted'], report)
        self.assertEqual(report['isolation']['watchdog_exit'], 124)
        self.assertEqual(report['baseline']['status'], 'test_failed')
        first, second = report['attempts']
        steps = first['verification']['steps']
        self.assertTrue(steps['original']['passed'])
        self.assertFalse(steps['regression']['passed'])
        self.assertEqual(second['status'], 'passed')
        self.assertEqual(reviewed_sources('postage'), before)

    def test_admission_and_separate_judge(self):
        report = repair('admission')
        self.assertTrue(report['accepted'], report)
        self.assertFalse(report['baseline']['steps']['regression']['passed'])
        self.assertIn('AdmissionRegression.java', report['baseline']['hashes'])
        self.assertNotIn('AdmissionRegression', repr(report['input']))
        self.assertEqual(report['accepted_attempt'], 1)

    def test_real_compile_error(self):
        case = load_case('admission')
        request = context(case, diagnose(case))
        raw = edit(request.targets[0], 'years / 18', 'test only: incompatible return type')
        change = apply(case, request, raw)
        result = Judge('admission', time.monotonic()+30).verify(change)
        self.assertEqual(result['status'], 'compile_failed', result)
        self.assertEqual(list(result['steps']), ['compile'])

    def test_negative_boundary_and_host_watchdog(self):
        # Tighten the test expectation, not the runtime policy. The probe must refuse to proceed.
        with patch.object(sandbox, 'PROBE', sandbox.PROBE.replace('402653184', '12345')):
            with self.assertRaises(sandbox.SandboxError):
                sandbox.probe(time.monotonic()+20)
        with self.assertRaises(TimeoutError):
            sandbox._run('sleep 8', time.monotonic()+2)
