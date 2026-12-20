import json
import unittest
from unittest.mock import patch
from cases import ROOT,FIXTURES,digest
from benchmark.audit import text
from m2.judge import PINNED,SUITES
from m2.ollama import PUBLIC
from m42.run import read,inputs,RESULTS
from m43.gate import NAMES,rebuild,version
from m43.stable import canonical

GATE=RESULTS/'gate43-20261219T134908Z'


class Gate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for reg in (FIXTURES,SUITES,PINNED,PUBLIC):
            ctx=patch.dict(reg,{})
            ctx.start();cls.addClassCleanup(ctx.stop)
        inputs()

    def test_first_reproduce_then_fix(self):
        old=read(GATE/'old.json')
        self.assertEqual(len(old),18)
        self.assertEqual(set(NAMES),{n for n,r in old.items() if not r['same']})
        self.assertEqual(old,read(RESULTS/'gate43-20261219T134541Z/old.json'))
        self.assertEqual(version(),read(GATE/'gate.json')['version'])

    def test_wire_bytes_across_processes(self):
        for name in (*NAMES,'dispatch'):
            with self.subTest(name=name):
                path=GATE/(name+'.json');a,b=read(path)['trials']
                self.assertEqual(digest(text(path)),read(GATE/'gate.json')['passed'][name]['records'])
                self.assertEqual(a['requests'],b['requests'])
                self.assertEqual(b['runs'][0]['exit'],73)
                self.assertEqual(len({r['pid'] for r in b['runs']}),5)
                self.assertEqual(a['task']['usage'],b['task']['usage'])
                self.assertEqual(b['runs'][-1]['usage'],b['runs'][-2]['usage'])
                for trial in (a,b):
                    self.assertEqual(len(trial['requests']),2)
                    self.assertEqual(rebuild(trial['task']),trial['requests'])
                    self.assertEqual(trial['task']['usage']['calls'],2)
                    self.assertEqual(trial['requests'][0]['schema_sha256'],trial['requests'][1]['schema_sha256'])
                    self.assertEqual(trial['requests'][0]['target_sha256'],trial['requests'][1]['target_sha256'])
                    if name=='dispatch':
                        self.assertIn('公开反馈',trial['requests'][1]['wire'])
                        self.assertEqual(trial['task']['usage']['verifications'],1)

    def test_sorted_maps_ordered_lists(self):
        fixture={'z':True,'a':[{'y':0,'x':1},'b','a']}
        self.assertEqual(list(canonical(fixture)),['a','z'])
        self.assertEqual(list(canonical(fixture)['a'][0]),['x','y'])
        self.assertEqual(canonical(fixture)['a'][1:],['b','a'])
