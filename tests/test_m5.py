"""Offline acceptance. Stub transport tests never count as live model or Docker results."""
import http.client
import json
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cases import ROOT, FIXTURES
from m2.judge import PINNED, SUITES
from m2.ollama import PUBLIC
from m5 import archive
from m5.live import Live, Unavailable, FLOOR, preflight, validate
from m5.server import Server


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arc=archive.Archive()

    def test_frozen_totals_from_sixty_cells(self):
        summary=json.loads((archive.RUN/'snapshot-65/summary.json').read_text(encoding='utf8'))
        self.assertEqual(len(self.arc.details),60)
        for k,row in self.arc.index['stats'].items():
            arm='first' if k=='A' else k
            expected=summary['primary'][arm]
            self.assertEqual(row['passed'],expected['full']['numerator'])
            self.assertEqual(row['new'],summary['new'][arm]['full']['numerator'])
            self.assertEqual(row['elapsed'],expected['elapsed_ms'])
            self.assertEqual(row['charged_tokens'],expected['tokens'])
            self.assertEqual(row['calls'],expected['calls'])
        self.assertEqual(len(self.arc.index['coverage']['missing']),7)

    def test_public_projection_has_no_internal_evidence(self):
        blob=json.dumps([self.arc.index,*self.arc.details.values()])
        for private in ['Regression.java','Regression.main','prompt','C:\\\\Users','remote_host','oracle','checks',
                        'submission','server_version','response','reference','snapshots','experiment_key','judge/']:
            self.assertNotIn(private,blob)

    def test_workshop_three_observations_and_two_rounds(self):
        c=self.arc.details['workshop','C']
        first,second=c['proposals']
        self.assertTrue(first['original']); self.assertFalse(first['regression'])
        self.assertEqual(first['observations'][2],dict(args=[False,True,True],expected=True,actual='false',mismatch=True))
        self.assertEqual(second['observations'][2]['actual'],'true')
        self.assertTrue(second['original'] and second['regression'])
        self.assertEqual((first['number'],second['number'],second['position']),(1,2,1))
        self.assertEqual(self.arc.details['workshop','D']['status'],'failed')
        self.assertEqual(self.arc.details['workshop','D']['rejected'],2)

    def test_missing_or_changed_cell_stays_missing(self):
        original=archive.pinned
        def load(path,pin):
            if path.name=='workshop.0.C.json': raise FileNotFoundError
            if path.name=='studio.0.D.json': raise ValueError('digest mismatch')
            return original(path,pin)
        with patch('m5.archive.pinned',side_effect=load): broken=archive.Archive()
        self.assertNotIn(('workshop','C'),broken.details)
        self.assertEqual(broken.index['stats']['C']['missing'],1)
        self.assertEqual(broken.index['stats']['D']['missing'],1)
        self.assertEqual(broken.index['total'],15)

    def test_critical_cases(self):
        orchard=self.arc.details['orchard','B']
        self.assertEqual(orchard['status'],'unknown')
        self.assertIsNone(orchard['usage']['input_tokens'])
        self.assertEqual(orchard['usage']['charged_tokens'],2304)
        self.assertIsNone(orchard['proposals'][0]['regression'])
        self.assertIsNone(orchard['proposals'][0]['number'])
        self.assertEqual(len(self.arc.details['deposit','C']['nodes']),8)
        self.assertEqual(self.arc.details['studio','C']['status'],'failed')
        self.assertEqual(self.arc.details['festival','C']['proposals'][1]['source'],'singleton_rule')
        self.assertTrue(any(not e['public'] for e in self.arc.details['festival','C']['graph']))

    def test_no_socket_subprocess_or_database_for_history(self):
        with patch('sqlite3.connect',side_effect=AssertionError),patch('subprocess.run',side_effect=AssertionError),\
             patch('socket.create_connection',side_effect=AssertionError):
            self.assertEqual(len(archive.Archive().details),60)


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=tempfile.TemporaryDirectory(dir=ROOT);cls.addClassCleanup(temp.cleanup)
        cls.folder=Path(temp.name)/'ledger'
        cls.server=Server(0,Live(cls.folder));cls.addClassCleanup(cls.server.server_close)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start();cls.addClassCleanup(cls.server.shutdown)

    def request(self,path,body=None,**headers):
        conn=http.client.HTTPConnection(self.server.host,timeout=4)
        try:
            if body is not None:
                headers={'Origin':'http://'+self.server.host,'Content-Type':'application/json',
                         'X-CodePilot':self.server.token,**headers}
            conn.request('GET' if body is None else 'POST',path,body,headers)
            res=conn.getresponse()
            return res.status,res.read().decode(),res.getheader('Content-Security-Policy')
        finally:
            conn.close()

    def test_loopback_and_no_side_effects(self):
        self.assertEqual(self.server.server_address[0],'127.0.0.1')
        for path in ('/','/style.css','/app.js','/logo.svg','/api/index','/api/history/workshop/C','/api/live'):
            status,body,csp=self.request(path)
            self.assertEqual(status,200)
            self.assertIn("default-src 'self'",csp)
        self.assertEqual(body,'null'); self.assertFalse(self.folder.exists())

    def test_fixed_routes_only(self):
        for path in ('/api/start','/experiments/','/api/history/workshop/X','/api/history/../D',
                     '/m44/corpus/oracle/roast.json','/api/live/'+('f'*32)):
            self.assertEqual(self.request(path)[0],404)
        self.assertEqual(self.request('/',Host='localhost')[0],403)

    def test_no_cross_origin_start_or_unknown_fields(self):
        with patch('m5.live.preflight',side_effect=AssertionError):
            self.assertEqual(self.request('/api/start','{}',Origin='http://localhost')[0],403)
            self.assertEqual(self.request('/api/check','{}',**{'X-CodePilot':'wrong'})[0],403)
            self.assertEqual(self.request('/api/start','{"task":"workshop","arm":"C","path":"x"}')[0],400)
            self.assertEqual(self.request('/api/start',' '*257)[0],400)

    def test_low_space_disables_admission_without_probe(self):
        with patch('m5.live.shutil.disk_usage',return_value=SimpleNamespace(free=FLOOR-1)),\
             patch('subprocess.run',side_effect=AssertionError):
            code,body,_=self.request('/api/check','{}')
            self.assertEqual(code,409); self.assertIn('5 GiB',body)
            self.assertEqual(self.request('/api/start',json.dumps(dict(task='workshop',arm='C',request='a'*32)))[0],409)
            self.assertFalse(self.folder.exists())

    def test_engine_timeout_stops_before_model(self):
        with patch('m5.live.shutil.disk_usage',return_value=SimpleNamespace(free=FLOOR)),\
             patch('subprocess.run',side_effect=subprocess.TimeoutExpired('docker',3)) as cmd,\
             patch('m2.ollama.check_local',side_effect=AssertionError):
            code,msg,_=self.request('/api/check','{}')
            self.assertEqual(code,409); self.assertIn('3 秒',msg)
            cmd.assert_called_once();self.assertEqual(cmd.call_args.kwargs['timeout'],3)


class LiveControl(unittest.TestCase):
    def setUp(self):
        for registry in FIXTURES,SUITES,PINNED,PUBLIC:
            context=patch.dict(registry,{});context.start();self.addCleanup(context.stop)
        temp=tempfile.TemporaryDirectory(dir=ROOT);self.addCleanup(temp.cleanup)
        self.path=Path(temp.name);self.live=Live(self.path)
        self.req=dict(task='workshop',arm='C',request='1'*32)

    def test_fixed_input(self):
        for extra in [dict(task='../'),dict(task=[]),dict(arm='B'),dict(arm='first'),dict(model='x'),dict(request='abc'),dict(url='')]:
            with self.assertRaises(ValueError):validate(dict(self.req,**extra))
        validate(self.req);validate(dict(self.req,arm='D'))

    def test_no_implicit_start(self):
        with self.assertRaises(Unavailable): self.live.start(self.req)
        self.assertIsNone(self.live.status())

    def test_persistent_submission_and_recovery_use_real_m3_ledger(self):
        # Hold the thread before dispatch. Neither a model nor a container is contacted.
        with patch('m5.live.preflight'),patch('m5.live.check_space'),patch('threading.Thread.start') as start:
            self.live.check();tid=self.live.start(self.req)
            self.assertEqual(self.live.start(self.req),tid)
            with self.assertRaises(Unavailable):self.live.start(dict(self.req,request='2'*32))
            self.assertEqual(self.live.status()['state'],'CREATED')
            self.assertTrue(self.live.status()['running']);start.assert_called_once()
            after=Live(self.path);self.assertTrue(after.status(tid)['recoverable'])
            self.assertEqual(after.start(self.req),tid)
            with self.assertRaises(ValueError):after.start(dict(self.req,arm='D'))
            after.check()
            with self.assertRaises(Unavailable):after.start(dict(self.req,request='2'*32))
            after.check();self.assertEqual(after.start({'id':tid},resume=True),tid)
            self.assertEqual(start.call_count,2)

    def test_role_d_real_worker_stops_before_contact_on_space_drop(self):
        with patch('m5.live.preflight'),patch('m5.live.check_space'),\
             patch('m5.live.shutil.disk_usage',return_value=SimpleNamespace(free=FLOOR-1)),\
             patch('m2.ollama.local_api',side_effect=AssertionError),patch('subprocess.run',side_effect=AssertionError):
            self.live.check();tid=self.live.start(dict(self.req,arm='D'))
            deadline=time.monotonic()+6
            while self.live.active and time.monotonic()<deadline:time.sleep(.04)
            t=self.live.status(tid)
            self.assertEqual((t['arm'],t['state'],t['usage']['calls']),('D','INTERRUPTED',0))
            self.assertTrue(t['recoverable']);self.assertEqual(t['mode'],'live')
