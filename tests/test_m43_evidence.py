"""Audit raw M4.3 evidence from the archive only; never use supervisor material as input."""
import json
import unittest
from unittest.mock import patch

from benchmark.audit import EXPECTED,text
from cases import FIXTURES, ROOT, digest, load_case
from m2.judge import PINNED, SUITES
from m2.ollama import PUBLIC
from m3.store import encode
from m43.contracts import expected
from m43.run import BASE,DATA,RESULTS,CONFIG,read,register,folder_for
from m43.team import rotate,identify
from score43 import score,audit

RUN='m43-20261219T135856Z-36525919'


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for reg in FIXTURES,SUITES,PINNED,PUBLIC:
            ctx=patch.dict(reg,{});ctx.start();cls.addClassCleanup(ctx.stop)
        cls.folder=folder_for(RUN);cls.meta=register()
        cls.rows,cls.stats,cls.changes=score(cls.folder)

    def test_four_new_after_freeze_three_real_variants(self):
        strategy=read(BASE/'strategy.lock.json');manifest=read(DATA/'manifest.json');lock=read(DATA/'lock.json')
        self.assertLess(strategy['utc'],manifest['utc']);self.assertLess(manifest['utc'],lock['utc'])
        self.assertLess(lock['utc'],read(self.folder/'run.json')['utc'])
        self.assertEqual(digest(text(DATA/'manifest.json')),lock['pin'])
        self.assertEqual(len(manifest['rows']),4)
        folder=RESULTS/lock['audit'];summary=read(folder/'summary.json')
        self.assertEqual(summary['probe']['boundary'],'passed')
        for r in manifest['rows']:
            n=r['id'];entry=self.meta[n]
            self.assertGreaterEqual(len(entry['node_ids']),2)
            spec=read(DATA/'oracle'/f'{n}.json')
            self.assertEqual(digest(text(DATA/'oracle'/f'{n}.json')),r['oracle'])
            src=load_case(n).sources[spec['file']]
            for kind,states in EXPECTED.items():
                record=read(folder/f'{n}.json')[kind]
                changed=src if kind=='baseline' else src.replace(spec['before'],spec[kind],1)
                self.assertEqual(record['hashes'],{**r['pins'],spec['file']:digest(changed)})
                self.assertEqual(record['steps']['compile']['exit'],0)
                self.assertEqual(tuple(record['steps'][s]['passed'] for s in ('original','regression')),states)

    def test_new_public_relations_boundaries(self):
        def value(n,*x):return expected(self.meta[n]['spec'],list(x))
        self.assertTrue(value('workshop',False,True,True));self.assertFalse(value('workshop',True,True,False))
        self.assertFalse(value('deposit',True,True,True));self.assertTrue(value('deposit',True,False,False))
        self.assertEqual([h for h in range(24) if value('studio',h)],[9,10,11,14,15,16])
        self.assertEqual([d for d in range(1,31) if value('couponweek',d)],[2,3,4,5,12])
        with self.assertRaises(ValueError):value('studio',24)

    def test_same_total_limits_and_original_order_denominator(self):
        self.assertEqual(len(self.rows),51)
        self.assertEqual(len({r['name'] for r in self.rows}),11)
        for arm in CONFIG['arms']:
            self.assertEqual(self.stats['canonical'][arm]['cells'],11)
            self.assertEqual(self.stats['rotations'][arm]['cells'],9)
            self.assertEqual(self.stats['rotations'][arm]['tasks'],3)
            self.assertEqual(self.stats['old_single'][arm]['cells'],4)
            self.assertEqual(self.stats['new_multi'][arm]['cells'],4)
        self.assertEqual(self.stats['all_cells']['first']['calls'],0)
        for r in self.rows:
            self.assertLessEqual(r['calls'],3);self.assertLessEqual(r['tokens'],7500)
            self.assertLessEqual(r['checks'],5)
            self.assertLessEqual(len(r['choices']),2)
        for delta in self.changes['canonical'].values():
            ids=sum(delta.values(),[])
            self.assertEqual(len(ids),11);self.assertEqual(len(ids),len(set(ids)))

    def test_rotation_covers_every_semantic_id_once_at_position_one(self):
        for name in ('dispatch','market','festival'):
            ids=self.meta[name]['node_ids']
            trials=[r for r in self.rows if r['name']==name and r['arm']=='first']
            self.assertEqual([r['menu'][0] for r in trials],ids)
            for r in trials:
                self.assertEqual(r['choices'][0]['position'],1)
                self.assertEqual(r['choices'][0]['semantic'],ids[r['rotation']])
                self.assertEqual(sorted(r['menu']),sorted(ids))

    def test_counter_request_isolated_and_fixed_under_rotation(self):
        by_name={}
        for r in self.rows:
            if r['arm']!='pair':continue
            n=r['name'];t=read(self.folder/f"{n}.{r['rotation']}.pair.json")
            first=t['attempts'][0];call=first['call']
            self.assertEqual(first['role'],'counter')
            self.assertEqual(call['wire_sha256'],by_name.setdefault(n,call['wire_sha256']))
            self.assertEqual(set(json.loads(call['prompt'].splitlines()[-1])),{'业务','输入','返回'})
            for forbidden in ['choice','Regression','候选','公开失败','return ','node_id','reference','assertion']:
                self.assertNotIn(forbidden,call['prompt'])
            for a in t['attempts'][1:]:
                if 'call' in a:
                    self.assertNotIn('regression',a['call']['prompt']);self.assertNotIn('Regression',a['call']['prompt'])
                if 'counterexample' in a:
                    ce=a['counterexample']
                    self.assertIn({k:ce[k] for k in ('args','expected')},first['data']['verified'])
                    self.assertTrue(a['verification']['steps']['original']['passed'])

    def test_changed_payload_refused(self):
        t=read(self.folder/'dispatch.0.pair.json');t['attempts'][0]['call']['prompt']+='irrelevant'
        with self.assertRaises(ValueError):audit(t,self.meta['dispatch'])
    def test_real_admission_continuous_and_resumed(self):
        folder=RESULTS/'live43-20261219T141943Z'
        from m43.gate import rebuild
        a=read(folder/'continuous.json');b=read(folder/'restart.json')
        self.assertEqual(b['history'][0]['state']['resume_from'],'LOCATED')
        self.assertNotEqual(b['history'][0]['pid'],b['history'][1]['pid'])
        self.assertEqual(a['task']['usage'],b['task']['usage'])
        for result in [a,b]:
            t=result['task'];self.assertTrue(t['accepted']);self.assertEqual(t['usage']['calls'],1)
            self.assertEqual(result['history'][-1]['state']['usage'],t['usage'])
            self.assertEqual(dict(first_equal=True,**rebuild(t)[0]),read(folder/'summary.json'))

    def test_supplemental_direct_first_and_paired_exclusion(self):
        folder=RESULTS/'first43-20261219T141825Z'
        for r in read(DATA/'public.json'):
            direct=read(folder/(r['id']+'.json'))
            self.assertEqual(direct['model_calls'],0)
            self.assertEqual(direct['node_id'],r['node_ids'][0])
            locked=read(self.folder/(r['id']+'.0.first.json'))
            if r['id']=='deposit':
                self.assertEqual(locked['reason'],'missing_target_context')
                self.assertFalse(locked['accepted'])
                self.assertEqual(direct['result']['status'],'passed')
            else:self.assertEqual(locked['accepted'],direct['result']['status']=='passed')
        self.assertFalse(read(RESULTS/'first43-20261219T141527Z/timeout.json')['candidate_ran'])
