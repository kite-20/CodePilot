"""Offline M1 tests. Synthetic snippets exercise the static index only, never the JVM runner."""
import json
import unittest
from dataclasses import replace

from cases import Case, ROOT, digest, load_case, project
from locate import diagnose, index_sources, rank, resolve_frames


class InputBoundaryTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT / 'fixtures/postage'
        self.sources = {p.name: p.read_text(encoding='utf-8') for p in folder.glob('*.java')}
        self.report = json.loads((ROOT / 'examples/postage.json').read_text(encoding='utf-8'))
        self.problem = (folder / 'README.md').read_text(encoding='utf-8')

    def project(self):
        return project('postage', self.report, self.problem, self.sources)

    def test_only_original_failure_and_visible_sources(self):
        expected = self.project()
        self.report['runs'].reverse()
        for run in self.report['runs']:
            run['diff'] = run['accepted'] = 'POISON'
            run['suites']['regression'] = {'output': 'POISON'}
            if run['variant'] != 'baseline':
                run['suites']['original'] = {'passed': False, 'output': 'POISON'}
        self.problem = self.problem.split('\n\n')[0] + '\n\n' + expected.problem + '\n\nPOISON'
        self.assertEqual(expected, self.project())
        self.assertNotIn('POISON', repr(expected))
        self.assertNotIn('Parcel.java', expected.problem)
        self.assertNotIn('regression', expected.sources['Check.java'])
        self.assertNotIn('MAX_VALUE', expected.sources['Check.java'])
        self.assertIn('501g: expected 600 cents, got 300', expected.failure)

    def test_reject_stale_sources(self):
        self.sources['Shipping.java'] += '\n'
        with self.assertRaisesRegex(ValueError, '不匹配'):
            self.project()

    def test_reject_unreviewed_test_layout_even_after_replay(self):
        self.sources['Check.java'] = '// shifted\n' + self.sources['Check.java']
        self.report['source_hashes']['Check.java'] = digest(self.sources['Check.java'])
        with self.assertRaisesRegex(ValueError, '可见范围'):
            self.project()

    def test_no_fallback_to_regression_or_other_variants(self):
        self.report['runs'][0]['suites']['original']['passed'] = True
        with self.assertRaisesRegex(ValueError, '原始失败'):
            self.project()
        self.report['runs'].pop(0)
        with self.assertRaisesRegex(ValueError, '唯一'):
            self.project()


class LocalizationTests(unittest.TestCase):
    def test_real_test_only_stack_and_line_ranges(self):
        report = diagnose(load_case('postage'))
        self.assertEqual(report['status'], 'candidates')
        self.assertFalse(report['model_called'])
        self.assertIn('测试栈', report['uncertainties'][0])
        first, second = report['candidates']
        self.assertEqual((first['file'], first['method'], first['start_line'], first['end_line']),
                         ('fixtures/postage/Parcel.java', 'Parcel.billableUnits(int)', 2, 5))
        self.assertEqual((first['evidence_line'], first['source']), (4, 'return grams / 500;'))
        self.assertIn('整数除法', ''.join(first['reasons']))
        self.assertIn('Shipping.feeCents(int)', first['trace'][1])
        self.assertEqual(second['method'], 'Shipping.feeCents(int)')

    def test_second_business_and_overload(self):
        report = diagnose(load_case('admission'))
        self.assertEqual([c['method'] for c in report['candidates']],
                         ['AgeRule.allows(int)', 'Gate.canEnter(int)'])
        self.assertIn('严格比较', ''.join(report['candidates'][0]['reasons']))

    def test_rename_decoys_and_unrelated_calls(self):
        case = load_case('postage')

        def rename(text):
            return (text.replace('Parcel', 'Box').replace('Shipping', 'Counter')
                    .replace('billableUnits', 'count').replace('feeCents', 'cost'))

        sources = {rename(k): rename(v) for k, v in case.sources.items()}
        sources['Noise.java'] = 'class Noise { static int count(int n) { return n / 500; } }'
        sources['Check.java'] = sources['Check.java'].replace('int actual', 'Noise.count(grams); int actual')
        sources['Counter.java'] = sources['Counter.java'].replace(
            'return Math', 'Noise.count(grams); /* } Noise.count(grams); */ return Math')
        report = diagnose(replace(case, sources=sources))
        self.assertEqual([c['method'] for c in report['candidates']], ['Box.count(int)', 'Counter.cost(int)'])

    def test_stack_at_initializer_and_multiline_expression(self):
        case = load_case('postage')
        sources = dict(case.sources)
        sources['Parcel.java'] = sources['Parcel.java'].replace('grams / 500', 'grams /\n                500')
        report = diagnose(replace(case, failure='Error\n at Check.check(Check.java:3)', sources=sources))
        self.assertEqual([c['method'] for c in report['candidates']],
                         ['Parcel.billableUnits(int)', 'Shipping.feeCents(int)'])

    def test_assert_guard_over_aliases_and_floating_point(self):
        case = Case('static', 'unit 20', 'AssertionError\n at Spec.run(Spec.java:5)', {
            'Spec.java': '''class Spec {
    void run() {
        double initial = Api.value();
        double actual = initial;
        assert actual == 1;
    }
}''',
            'Api.java': 'class Api { static double value() { return 21.0 / 20; } }',
        }, frozenset(['Spec.java']))
        row, = diagnose(case)['candidates']
        self.assertEqual(row['method'], 'Api.value()')
        self.assertNotIn('整数除法', ''.join(row['reasons']))

    def test_missing_stack(self):
        report = diagnose(replace(load_case('postage'), failure='AssertionError: expected 500'))
        self.assertEqual(report['status'], 'insufficient_evidence')
        self.assertEqual(report['candidates'], [])
        self.assertTrue(report['uncertainties'])

    def test_no_reachable_business_or_invalid_frame(self):
        case = load_case('postage')
        for line in (5, 500):
            with self.subTest(line=line):
                changed = dict(case.sources)
                changed['Check.java'] = changed['Check.java'].replace('Shipping.feeCents(grams)', '0')
                report = diagnose(replace(case, sources=changed, failure=f'Error\n at Check.check(Check.java:{line})'))
                self.assertEqual(report['status'], 'insufficient_evidence')
                self.assertEqual(report['candidates'], [])
                self.assertTrue(report['uncertainties'])

    def test_top_three_cycles_and_direct_production_frame(self):
        case = Case('static', 'quota 42', 'Error\n at Spec.run(Spec.java:2)', {
            'Spec.java': 'class Spec {\n void run() { Api.a(); }\n}',
            'Api.java': '''class Api {
    static int a() { return b(); }
    static int b() { return c(); }
    static int c() { return d(); }
    static int d() { return a() / 42; }
}''',
        }, frozenset(['Spec.java']))
        methods = index_sources(case.sources)
        frames = resolve_frames(case.failure, methods)
        rows = rank(case, methods, frames)
        self.assertEqual([r['method'] for r in rows], ['Api.d()', 'Api.a()', 'Api.b()'])
        self.assertEqual([r['rank'] for r in rows], [1, 2, 3])
        no_contract = rank(replace(case, problem=''), methods, frames)
        self.assertEqual(no_contract[0]['method'], 'Api.a()')
        frames = resolve_frames('Error\n at Api.b(Api.java:3)\n at Spec.run(Spec.java:2)', methods)
        self.assertEqual(rank(case, methods, frames)[0]['method'], 'Api.b()')

    def test_invalid_java_is_not_low_confidence_success(self):
        with self.assertRaisesRegex(RuntimeError, 'Java 索引失败'):
            index_sources({'Bad.java': 'class Bad { missing syntax }'})


if __name__ == '__main__':
    unittest.main()
