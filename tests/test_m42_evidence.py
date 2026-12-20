"""Offline M4.2 experiment checks: real persisted calls and observations, no new generation."""
import json
import unittest
from unittest.mock import patch

from benchmark.audit import catalog, materials
from cases import FIXTURES,load_case,digest
from m2.judge import PINNED,SUITES
from m2.ollama import PUBLIC,parse_answer
from m2.patch import apply
from m42.context import allowed,projection,MAX_PROMPT_BYTES
from m42.run import DIR,HOLD,RESULTS,read
from score42 import ARMS,collect,scores,deltas,rate
import audit42

RUN='m42-20261219T114024Z-45656b01'


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for reg in (FIXTURES,SUITES,PINNED,PUBLIC):
            ctx=patch.dict(reg,{})
            ctx.start();cls.addClassCleanup(ctx.stop)
        cls.folder=RESULTS/RUN
        cls.run_info=read(cls.folder/'run.json')
        cls.rows=collect(cls.folder)
        cls.scores=scores(cls.rows)

    def test_frozen_baseline_numbers_and_unchanged_denominators(self):
        self.assertEqual(len(self.rows),36)
        self.assertEqual(self.scores['original']['all']['A']['top1'],rate(21,28))
        self.assertEqual(self.scores['original']['all']['A']['top3'],rate(26,28))
        self.assertEqual(self.scores['old_L3']['all']['A']['top1'],rate(1,8))
        self.assertEqual(self.scores['old_L3']['all']['A']['top3'],rate(6,8))
        for a in ARMS:
            self.assertEqual(self.scores['original']['supported'][a]['n'],12)
            self.assertEqual(self.scores['holdout']['supported'][a]['n'],6)
            self.assertEqual(self.scores['cross']['all'][a]['n'],16)
        self.assertEqual(len(set(self.run_info['ids'].values())),72)
        self.assertLess(read(HOLD/'data.lock.json')['sealed'], self.run_info['created'])

    def test_score_files_recomputed_from_all_trials(self):
        for key,expected in [('changes',deltas(self.rows)),('rows',self.rows),('summary',self.scores)]:
            self.assertEqual(read(self.folder/(key+'.json')),expected)
        for change in deltas(self.rows).values():
            for groups in change.values():
                ids=sum(groups.values(),[])
                self.assertEqual(len(ids),len(set(ids)))
                self.assertEqual(set(ids),{r['id'] for r in self.rows})

    def test_recall_and_edit_eligibility(self):
        for r in self.rows:
            for a in ARMS:
                if r[a]['top3']: self.assertTrue(r[a]['recalled'])
            self.assertEqual(r['B']['rank'],r['C']['rank'])
            self.assertEqual(r['C']['rank'],r['D']['rank'])
            self.assertEqual(r['C']['invalid'],0)
            self.assertEqual(r['D']['invalid'],0)
            self.assertEqual(r['C']['targets'],r['D']['targets'])
        self.assertEqual(self.scores['holdout']['all']['D']['n'],8)

    def test_accepted_lines_match_ollama_and_compiled_files(self):
        for r in self.rows:
            c=load_case(r['id'])
            for arm in ARMS:
                task=read(self.folder/f"{r['id']}.{arm}.json")
                if not r['supported']:
                    self.assertFalse(task['accepted']);self.assertNotIn('attempts',task);continue
                self.assertEqual(task['provider'],'qwen2:1.5b')
                self.assertEqual(task['limits'],self.run_info['config']['limits'])
                previous=[]
                for attempt in task['attempts']:
                    call=attempt.get('call')
                    if not call: continue
                    self.assertLessEqual(len(call['prompt'].encode()),MAX_PROMPT_BYTES)
                    self.assertNotIn('Regression.java',call['prompt'])
                    self.assertNotIn('acceptance_version',call['prompt'])
                    if 'raw' not in attempt:continue
                    request,_=projection(c,task['location'],arm,tuple(previous))
                    _,raw=parse_answer(call['response'],request)
                    self.assertEqual(raw,attempt['raw'])
                    previous.append(raw)
                    if 'verification' not in attempt:continue
                    change=apply(c,request,raw)
                    self.assertEqual(change.diff,attempt['diff'])
                    self.assertEqual(attempt['verification']['hashes'],
                                     {**task['versions']['files'],change.filename:digest(change.updated)})

    def test_static_target_denominators_use_source_not_answers(self):
        # Only after inference: check the independently assigned capability labels against M2.
        gold={r['id']:materials(r)[1] for r in catalog()}
        gold.update({r['id']:audit42.material(r)[1] for r in audit42.rows()})
        for r in self.rows:
            name=r['id'];g=gold[name];case=load_case(name)
            loc=read(self.folder/f'{name}.B.loc.json')
            req,_=projection(case,loc,'D')
            for t in req.targets:
                node=next(c for c in loc['pool'] if c['method']==t.method)
                self.assertTrue(allowed(case,node))
                self.assertIn(t.before,case.sources[t.file])
                if t.method==g['method'] and t.file==g['file'] and t.before==g['before']:
                    edit={'file':t.file,'line':t.line,'base':t.base,'before':t.before,
                          'after':g['reference'],'plan':'policy audit only'}
                    self.assertTrue(r['supported'])
                    self.assertEqual(apply(case,req,json.dumps(edit)).updated,
                                     case.sources[t.file].replace(g['before'],g['reference']))
