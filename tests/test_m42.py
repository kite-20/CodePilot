"""All new snippets are static analysis inputs; none are run as Java programs."""
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from benchmark.registry import register
from cases import Case, FIXTURES, load_case
from m2.judge import PINNED,SUITES
from m2.ollama import PUBLIC,prompt,schema
from m42.context import projection,allowed
from m42.flow import retrieve,baseline


def sample(methods,expression='Api.entry(42)',failure=4):
    return Case('unit','整数参数 42',f'AssertionError\n at Spec.run(Spec.java:{failure})',{
        'Spec.java':'''class Spec {
    void run() {
        int actual = '''+expression+''';
        if (actual != 10) throw new AssertionError(actual);
    }
}''', 'Api.java':'class Api {\n'+methods+'\n}'},frozenset(['Spec.java']))


class FlowTests(unittest.TestCase):
    def test_latest_write_and_definition_time_alias(self):
        case=sample('''static int entry(int v) {
    int a = ignored(v);
    a = real(v);
    int copy = a;
    a = ignored(42);
    return copy;
}
static int ignored(int x) { return x / 42; }
static int real(int n) { return n / 4; }''')
        r=retrieve(case)
        self.assertEqual([i['method'] for i in r['pool']],['Api.real(int)','Api.entry(int)'])
        self.assertEqual(r['pool'][0]['paths'][0]['parameters'],{'n':'42'})
        self.assertEqual(r['edges'][1]['line'],4)

    def test_overload_nested_and_concrete_bindings(self):
        r=retrieve(sample('''static int entry(int x) { return fold(scale(x), x - 2); }
static int fold(int a, int b) { return a + b; }
static int scale(String s) { return s.length(); }
static int scale(int v) { return v / 5; }'''))
        methods={row['method']:row for row in r['pool']}
        self.assertNotIn('Api.scale(java.lang.String)',methods)
        self.assertEqual(methods['Api.scale(int)']['paths'][0]['parameters'],{'v':'42'})
        self.assertEqual(methods['Api.fold(int,int)']['paths'][0]['parameters'],{'a':'scale(42)','b':'(42-2)'})

    def test_cycle_and_depth(self):
        c=sample('''static int entry(int v) { return b(v); }
static int b(int v) { return c(v); }
static int c(int v) { return d(v); }
static int d(int v) { return v < 4 ? entry(v) : v / 3; }''')
        r=retrieve(c)
        self.assertEqual(len(r['pool']),4)
        self.assertEqual(len(r['candidates']),3)
        self.assertEqual(r['candidates'][0]['method'],'Api.d(int)')
        self.assertIn('cycle:',repr(r['uncertainties']))
        cut=retrieve(c,depth=2)
        self.assertEqual(len(cut['pool']),2)
        self.assertIn('depth limit',repr(cut['uncertainties']))

    def test_ambiguous_write_not_certified(self):
        r=retrieve(sample('''static int entry(int v) {
    int a = 0;
    if (v > 5) a = v;
    return next(a);
}
static int next(int x) { return x / 4; }'''))
        self.assertIn('conditional',repr(r['uncertainties']))
        self.assertEqual(r['edges'][1]['arguments']['x'],'?')

    def test_missing_test_frame(self):
        r=retrieve(sample('static int entry(int v){return v;}',failure=100))
        self.assertEqual(r['status'],'insufficient_evidence')
        self.assertEqual(r['pool'],[])


class ContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for reg in (FIXTURES,SUITES,PINNED,PUBLIC):
            backup=patch.dict(reg,{})
            backup.start();cls.addClassCleanup(backup.stop)
        register()
        cls.case=load_case('granary')
        cls.r=retrieve(cls.case)

    def test_read_only_excluded_from_schema(self):
        req,log=projection(self.case,self.r,'C')
        self.assertEqual([t.method for t in req.targets],['Settlement.bags(int)'])
        self.assertEqual(schema(req,True)['properties']['target']['enum'],[1])
        self.assertEqual(len(log['read_only']),2)
        self.assertNotIn('5300',prompt(req,()))
        self.assertFalse(allowed(self.case,self.r['pool'][-1]))

    def test_d_static_arguments_and_retry(self):
        prior=(json.dumps({'after':'return grams / 70;'}),)
        req,log=projection(self.case,self.r,'D',prior,'public message')
        self.assertIn('Weighing.net(5300, 300)',prompt(req,prior))
        self.assertIn('静态',prompt(req,prior))
        self.assertIn('public message',prompt(req,prior))
        self.assertEqual(log,projection(self.case,self.r,'D',prior,'public message')[1])
        self.assertEqual(len(log['bindings']),1)
        self.assertNotIn('regression',prompt(req,prior))

    def test_no_legal_target(self):
        c=load_case('voucher');req,log=projection(c,retrieve(c),'D')
        self.assertFalse(req.targets)
        self.assertEqual(log['stop'],'no_editable_target')

    def test_deterministic_overflow(self):
        long=replace(self.case,problem='需求'*2000)
        req,log=projection(long,self.r,'D')
        self.assertEqual(log['stop'],'prompt_overflow')
        self.assertEqual(log,projection(long,self.r,'D')[1])
        with patch('m42.context.MAX_CODE',1):
            req,log=projection(self.case,self.r,'D')
            self.assertFalse(req.targets)
            self.assertTrue(log['omitted'])

    def test_failure_frame_filters_other_calls(self):
        case=load_case('postage');r=retrieve(case)
        req,log=projection(case,r,'D')
        self.assertIn('check(501, 600)',req.failure)
        self.assertNotIn('check(500, 300)',req.failure)
        self.assertNotIn('MAX_VALUE',req.failure)
        self.assertNotIn('1288490400',req.failure)
        self.assertEqual(r['pool'][0]['paths'][0]['parameters'],{'grams':'501'})
