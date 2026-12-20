"""M4.1 protocol tests. Synthetic counters here are not model results."""
import json
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from cases import ROOT, FIXTURES, digest, load_case
from m2.judge import PINNED, SUITES
from m2.ollama import PUBLIC
from m3.worker import Worker
from benchmark.audit import DATA, EXPECTED, catalog, materials, text, write
from benchmark.metrics import group, hit, rate, stages, summarize
from evaluate import checked_config, compare, directory, read, repair_one, version
from m2.ollama import prompt
from m2.patch import apply
from m2.provider import context
from m3.store import Store


class Corpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for registry in (FIXTURES, PUBLIC, PINNED, SUITES):
            backup = patch.dict(registry, {})
            backup.start()
            cls.addClassCleanup(backup.stop)
        cls.lock, cls.policy = checked_config()
        cls.rows = catalog()

    def test_split_and_unique_business_sources(self):
        self.assertEqual(len({r['id'] for r in self.rows}),28)
        self.assertEqual(Counter(r['split'] for r in self.rows),{'dev':12,'frozen':12,'history':4})
        new = [r for r in self.rows if r['split']!='history']
        self.assertEqual(Counter((r['split'],r['level']) for r in new),
                         {(s,l):4 for s in ('dev','frozen') for l in ('L1','L2','L3')})
        self.assertEqual(len({r['title'] for r in new}),24)
        self.assertEqual(len({r['category'] for r in new}),24)
        self.assertEqual(len({r['input_version'] for r in new}),24)
        self.assertEqual(len({r['acceptance_version'] for r in new}),24)
        self.assertTrue(all(len(r['sources'])>=3 for r in new if r['level']=='L3'))
        for split in ['dev','frozen']:
            self.assertEqual(sum(r['supported'] for r in new if r['split']==split),4)

    def test_reviewed_materials_and_version_binding(self):
        for r in self.rows:
            with self.subTest(task=r['id']):
                src,spec=materials(r)
                self.assertIn(spec['file'],r['sources'])
                self.assertTrue(spec['method'].startswith(Path(spec['file']).stem+'.'))
                self.assertTrue(spec['alternative'])
                self.assertEqual(len({spec[k] for k in ('before','reference','mutant')}),3)
                for k in ('input','acceptance'):
                    self.assertEqual(r[k+'_version'],digest(json.dumps(r[k],sort_keys=True)))
                if r['split']!='history':
                    self.assertNotIn(r['regression'],load_case(r['id']).sources)
                    self.assertNotIn(r['regression'].split('.')[0],src[r['test']])
        bad=dict(self.rows[0],acceptance={'oracle':'bad','regression':'bad'})
        with self.assertRaises(ValueError):
            materials(bad)

    def test_all_three_real_variants(self):
        folder=ROOT/'experiments'/self.lock['audit']
        audit=read(folder/'summary.json')
        self.assertEqual(audit['probe']['boundary'],'passed')
        self.assertEqual(audit['catalog'],self.lock['catalog'])
        self.assertEqual(audit['tasks'],{r['id']:True for r in self.rows})
        for r in self.rows:
            src,spec=materials(r)
            record=read(folder/(r['id']+'.json'))
            for variant,expect in EXPECTED.items():
                with self.subTest(task=r['id'],version=variant):
                    data=record[variant];steps=data['steps']
                    self.assertEqual(steps['compile']['exit'],0)
                    self.assertEqual(tuple(steps[s]['passed'] for s in ('original','regression')),expect)
                    actual=src.copy()
                    if variant!='baseline':
                        actual[spec['file']]=src[spec['file']].replace(spec['before'],spec[variant],1)
                    self.assertEqual(data['hashes'],{k:digest(v) for k,v in actual.items()})
            self.assertEqual(load_case(r['id']).failure,record['baseline']['steps']['original']['output'])

    def test_frozen_config_rejects_drift(self):
        self.assertEqual(self.lock['files'],version())
        with patch('evaluate.version',return_value={}):
            with self.assertRaises(ValueError):
                checked_config()
        with self.assertRaises(ValueError):
            directory('../examples')

    def test_batch_checkpoint_resume_without_replacement_id(self):
        row=next(r for r in self.rows if r['id']=='dial')
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            folder=Path(tmp)
            store=Store(folder)
            state={'protocol':self.policy,'deadline':time.time()+600,'ids':{}}
            real=Worker.run
            def injected(worker,tid):
                def stop(node):
                    if node=='LOCATED':
                        raise KeyboardInterrupt
                worker.on_checkpoint=stop
                return real(worker,tid)
            with patch.object(Worker,'run',injected), self.assertRaises(KeyboardInterrupt):
                repair_one(store,folder,state,row,'offline_rules',{})
            persisted=read(folder/'run.json')
            tid=persisted['ids']['dial.offline_rules']
            self.assertEqual(store.read(tid)['state'],'INTERRUPTED')
            with patch('m3.worker.diagnose',side_effect=AssertionError('duplicate location')):
                result=repair_one(store,folder,persisted,row,'offline_rules',{})
            self.assertEqual(result['task_id'],tid)
            self.assertEqual(result['reason'],'no_proposal')
            with patch.object(Worker,'run',side_effect=AssertionError('completed task rerun')):
                self.assertEqual(result,repair_one(store,folder,persisted,row,'offline_rules',{}))
            write(folder/'dial.offline_rules.json',dict(result,accepted=True))
            with self.assertRaises(ValueError):
                repair_one(store,folder,persisted,row,'offline_rules',{})

    def test_registry_and_diagnostic_projection(self):
        for r in self.rows:
            c=load_case(r['id'])
            self.assertTrue(c.problem and c.failure)
            self.assertEqual(set(c.sources)-c.tests,set(r['sources']))
            self.assertNotIn('Regression',c.failure)
            self.assertNotIn('regression',c.sources[r['test']])
            self.assertNotIn('reference',c.problem)


class Metrics(unittest.TestCase):
    def row(self, rank, supported, task):
        arm=dict(stages(task),reason='example',state='SUCCEEDED' if supported else 'unsupported')
        return {'level':'L1','split':'dev','rank':rank,'supported':supported,
                'offline_rules':arm,'qwen2:1.5b':arm}

    def candidate(self, public, regression):
        return {'diff':'diff','raw':'raw','verification':{'steps':{'compile':{'exit':0},
                'original':{'passed':public},'regression':{'passed':regression}}}}

    def test_exact_path_signature_and_rank(self):
        gold={'file':'X.java','method':'X.f(int)'}
        top={'file':'fixtures/id/X.java','method':'X.f(int)'}
        others=[dict(top,method='X.f(long)'),dict(top,file='X.java')]
        self.assertEqual(hit('id',others+[top],gold),3)
        self.assertIsNone(hit('id',others+others+[top],gold))
        rows=[self.row(r,True,{}) for r in (1,2,3,None)]
        result=group(rows)
        self.assertEqual(result['top1'],rate(1,4))
        self.assertEqual(result['top3'],rate(3,4))
        self.assertAlmostEqual(result['mrr']['value'],(1+0.5+1/3)/4)

    def test_candidate_risk_and_task_counts_are_not_confused(self):
        task={'accepted':True,'attempts':[self.candidate(True,False),self.candidate(True,True)],
              'usage':{'calls':2,'input_tokens':400,'output_tokens':80}}
        other={'reason':'repeated_patch','attempts':[self.candidate(False,False),{'raw':'duplicate'}],
               'usage':{'calls':2,'input_tokens':300,'output_tokens':70}}
        data=summarize([self.row(1,True,task),self.row(3,True,other),self.row(None,False,{})])
        full=data['all']['all']['qwen2:1.5b']
        self.assertEqual(full['false_accept_risk'],rate(1,2))
        self.assertEqual(full['repeated_patch'],rate(1,4))
        self.assertEqual(full['valid'],rate(2,3))
        self.assertEqual(full['public'],rate(1,3))
        self.assertEqual(full['full'],rate(1,3))
        self.assertEqual(data['all']['supported']['qwen2:1.5b']['full'],rate(1,2))
        self.assertEqual(full['per_success']['input_tokens'],rate(700,1))
        self.assertEqual(full['per_success']['calls'],rate(4,1))

    def test_null_means_not_estimable(self):
        self.assertIsNone(group([])['mrr']['value'])
        task={'usage':{'input_tokens':None,'unknown_calls':1}}
        m=group([self.row(None,True,task)])['offline_rules']
        self.assertIsNone(m['input_tokens'])
        self.assertIsNone(m['per_success']['input_tokens']['value'])
        self.assertIsNone(m['false_accept_risk']['value'])
        self.assertIsNone(m['per_success']['calls']['value'])
        with self.assertRaises(ValueError):
            stages({'accepted':True})

    def test_compile_failure_and_environment_counts(self):
        failed={'diff':'d','raw':'r','verification':{'steps':{'compile':{'exit':1}}}}
        data=stages({'attempts':[failed],'reason':'environment_error'})
        self.assertTrue(data['valid'] and data['environment'])
        self.assertFalse(data['compiled'] or data['public'] or data['full'])
        self.assertTrue(stages({'budget':'seconds'})['timeout'])


class FrozenEvidence(unittest.TestCase):
    RUN='m41-20261219T103305Z-463ce992'

    @classmethod
    def setUpClass(cls):
        for registry in (FIXTURES, PUBLIC, PINNED, SUITES):
            backup=patch.dict(registry,{})
            backup.start()
            cls.addClassCleanup(backup.stop)
        cls.lock, cls.policy=checked_config()
        cls.folder=directory(cls.RUN)

    def test_support_matches_unchanged_engine(self):
        # Judge-side only. We test expressibility locally, never send this record to a provider.
        for row in catalog():
            name=row['id']
            case=load_case(name)
            src,spec=materials(row)
            loc=read(self.folder/f'{name}.location.json')
            request=context(case,loc)
            possible=False
            for t in request.targets:
                if (t.file,t.method)!=(spec['file'],spec['method']):
                    continue
                edit={'file':t.file,'line':t.line,'before':t.before,'base':t.base,'plan':'audit only',
                      'after':t.before.replace(spec['before'],spec['reference'])}
                try:
                    change=apply(case,request,json.dumps(edit))
                except ValueError:
                    continue
                possible=change.updated==src[t.file].replace(spec['before'],spec['reference'])
            self.assertEqual(possible,row['supported'],name)

    def test_complete_matrix_and_reconstructed_summary(self):
        run=read(self.folder/'run.json')
        self.assertEqual(run['lock'],self.lock)
        rows=read(self.folder/'rows.json')
        self.assertEqual({r['id'] for r in rows},{r['id'] for r in catalog()})
        self.assertEqual(len(rows),28)
        self.assertEqual(len(set(run['ids'].values())),24)
        calls=charged=0
        for r in rows:
            name=r['id']
            loc=read(self.folder/f'{name}.location.json')
            self.assertEqual(r['rank'],hit(name,loc['candidates'],materials(r)[1]))
            for arm in self.policy['providers']:
                key=name+'.'+arm.replace(':','-')
                task=read(self.folder/(key+'.json'))
                self.assertEqual(r[arm],dict(stages(task),state=task['state'],reason=task['reason']))
                if not r['supported']:
                    self.assertEqual(task['state'],'unsupported')
                    self.assertFalse(task['accepted'])
                    self.assertNotIn('attempts',task)
                    continue
                self.assertEqual(task['task_id'],run['ids'][key])
                self.assertEqual(task['limits'],self.policy['limits'])
                self.assertEqual(task['events'][-1]['usage'],task['usage'])
                self.assertEqual(task['location']['candidates'],loc['candidates'])
                calls+=task['usage']['calls'];charged+=task['usage']['charged_tokens']
                previous=[]
                for a in task['attempts']:
                    if 'call' in a:
                        sent=a['call']['prompt']
                        self.assertEqual(digest(sent),a['call']['prompt_sha256'])
                        if not previous:
                            self.assertEqual(sent,prompt(context(load_case(name),loc),()))
                        for token in ('Regression.java','regression','reference','mutant','acceptance_version','benchmark/judge'):
                            self.assertNotIn(token,sent)
                        if previous and previous[-1].get('failure')=='regression_failed':
                            self.assertNotIn('反馈',json.loads(sent.splitlines()[-1]))
                        if 'raw' in a:
                            self.assertEqual(json.loads(a['raw'])['after'],json.loads(a['call']['response'])['after'])
                    previous.append(a)
        self.assertLessEqual(calls,self.policy['batch']['calls'])
        self.assertLessEqual(charged,self.policy['batch']['tokens'])
        self.assertEqual(read(self.folder/'summary.json'),summarize(rows))

    def test_comparison_and_protocol_mismatch(self):
        delta=compare(self.RUN,self.RUN)['delta']
        self.assertEqual(delta['all']['all']['offline_rules']['full'],0)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            other='m41-20261219T000000Z-abcdefff'
            folder=Path(tmp)/other
            folder.mkdir()
            run=read(self.folder/'run.json')
            write(folder/'run.json',dict(run,protocol={}))
            with patch('evaluate.directory',side_effect=[self.folder,folder]), self.assertRaises(ValueError):
                compare(self.RUN,other)
