"""One actual Ollama checkpoint comparison. Separate from forced retries and the three-arm matrix."""
import json
import subprocess
import sys
from datetime import datetime,timezone
from m43.gate import rebuild,inputs,MODEL,ROOT,RESULTS,write
from m43.stable import record


def run():
    inputs();folder=RESULTS/datetime.now(timezone.utc).strftime('live43-%Y%m%dT%H%M%SZ');folder.mkdir()
    print(folder.name,flush=True)
    def cli(*args):
        p=subprocess.Popen([sys.executable,'-X','utf8','resume43.py',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8')
        stdout,stderr=p.communicate(timeout=180)
        if p.returncode not in (0,1,3):raise RuntimeError(stderr)
        return json.loads(stdout),p.pid
    reports=[]
    for mode in ('continuous','restart'):
        entry,pid=cli('run','admission',*(['--pause-after','LOCATED'] if mode=='restart' else []))
        tid=entry['task_id'];history=[dict(pid=pid,state=entry)]
        if mode=='restart':
            if entry.get('resume_from')!='LOCATED':raise ValueError('did not pause')
            value,worker=cli('resume',tid);history.append(dict(pid=worker,state=value))
        task,_=cli('report',tid)
        end,pid=cli('resume',tid);history.append(dict(pid=pid,state=end))
        final,_=cli('report',tid)
        write(folder/f'{mode}.json',dict(task=task,history=history))
        if task!=final:raise ValueError('terminal replay changed')
        rebuilt=rebuild(task)
        if not rebuilt:raise ValueError('missing request')
        reports.append(rebuilt[0]);print(mode,task['reason'],task['usage'],flush=True)
    if reports[0]!=reports[1]:raise ValueError('different live requests')
    write(folder/'summary.json',dict(first_equal=True,**reports[0]))

if __name__=='__main__':run()
