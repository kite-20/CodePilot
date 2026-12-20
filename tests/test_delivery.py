"""Start a minimal copy in an isolated interpreter; no private ledger or execution engine."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cases import ROOT
from m5.archive import RUN


class OfflineDelivery(unittest.TestCase):
    def test_history_in_clean_copy_without_ledger_or_runner(self):
        # Copy only the reviewed public viewer, its pinned inputs and the Java files shown in diffs.
        snap = RUN / 'snapshot-65'
        files = {ROOT/'cases.py', ROOT/'pilot.py', ROOT/'m44/corpus/public.json',
                 snap/'coverage.json', snap/'digests.json', *(ROOT/'m5').glob('*.py'),
                 *(ROOT/'m5/web').glob('*')}
        for path in RUN.glob('*.0.*.json'):
            task = json.loads(path.read_text(encoding='utf8'))
            files.add(path)
            for node in task['menu']:
                files.add(ROOT/'fixtures'/task['fixture']/node['file'])
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            dest = Path(tmp)
            for path in files:
                target = dest/path.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path,target)
            proc = subprocess.run([sys.executable,'-I','-B','-X','utf8','-c',CHECK],cwd=dest,
                                  capture_output=True,text=True,encoding='utf8',timeout=25)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(proc.stdout.strip(),'60')
            self.assertFalse((dest/'.codepilot').exists())


CHECK = '''
import http.client, json, sys, threading
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from pilot import Server
if Path('.codepilot').exists() or Path('m3').exists():
    raise AssertionError('not a minimal distribution')
with Server(0) as server:
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    def get(path):
        c=http.client.HTTPConnection(server.host,timeout=3)
        try:
            c.request('GET',path)
            response=c.getresponse()
            if response.status!=200:raise AssertionError(path)
            return response.read()
        finally:
            c.close()
    try:
        for url in ['/','/app.js','/style.css','/logo.svg']:
            if not get(url): raise AssertionError(url)
        entries=json.loads(get('/api/index'))['rows']
        count=0
        for row in entries:
            for arm in 'ABCD':
                detail=json.loads(get('/api/history/'+row['name']+'/'+arm))
                if (detail['mode'],detail['arm'],detail['name'])!=('archive',arm,row['name']):
                    raise AssertionError('wrong projection')
                count+=1
        print(count)
    finally:
        server.shutdown()
'''
