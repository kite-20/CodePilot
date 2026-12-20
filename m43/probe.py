"""Isolated probe of a validated public datum. Model data is never interpolated into source or shell."""
import base64
import json
import time
from contextlib import closing
from m2 import sandbox
from m2.judge import BUILD, reviewed_sources
from cases import digest,FIXTURES
from m3.policy import Budget,Stale
from m3.store import Store,encode,now_ms
from m43.contracts import adapter,expected


class Ledger(Store):
    """External validation reservations survive process death independently of the next state transition."""
    def __init__(self,folder):
        super().__init__(folder)
        with closing(self.connect()) as db:
            db.execute('CREATE TABLE IF NOT EXISTS checks(id TEXT, seq INTEGER, kind TEXT, binding TEXT, at_ms INTEGER, receipt TEXT, PRIMARY KEY(id,seq))')

    def receipts(self,tid):
        with closing(self.connect()) as db:
            return [dict(seq=i,kind=k,binding=b,at_ms=m,receipt=json.loads(r) if r else None)
                    for i,k,b,m,r in db.execute('SELECT seq,kind,binding,at_ms,receipt FROM checks WHERE id=? ORDER BY seq',(tid,))]

    def checked(self,task,kind,content,operation):
        tid=task['task_id'];binding=digest(encode([task['versions'],task['strategy'],kind,content]))
        with closing(self.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            prior=db.execute('SELECT receipt FROM checks WHERE id=? AND binding=? AND receipt IS NOT NULL',(tid,binding)).fetchone()
            if prior:return json.loads(prior[0])
            n=db.execute('SELECT count(*) FROM checks WHERE id=?',(tid,)).fetchone()[0]
            if n>=task['validation_cap']:raise Budget('container_checks')
            db.execute('INSERT INTO checks VALUES(?,?,?,?,?,NULL)',(tid,n+1,kind,binding,now_ms()))
        result=operation()
        with closing(self.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('UPDATE checks SET receipt=? WHERE id=? AND seq=? AND receipt IS NULL',
                          (encode(result),tid,n+1)).rowcount!=1:raise Stale('missing reservation')
        return result


def sample_data(spec,verified):
    lines=[]
    for item in verified:
        x=item['args'];y=expected(spec,x)
        if type(y)!=type(item['expected']) or y!=item['expected']:raise Stale('changed test input')
        lines.append(','.join(str(v).lower() for v in x))
    if not 1<=len(lines)<=3:raise ValueError('bad probe count')
    return '\n'.join(lines)+'\n'


def execute_probe(case,change,verified,spec,expr,job,deadline):
    original=reviewed_sources(case.name)
    sources={f:original[f] for f in FIXTURES[case.name][1:]}
    if digest(sources[change.filename])!=change.base:raise Stale('stale public probe')
    sources[change.filename]=change.updated
    sources['Probe.java']=adapter(expr)
    # The pre-existing sandbox archive writer accepts only *.java names. Rename the data
    # before javac in the read-only container's tmpfs; the bytes are only decimals/booleans.
    sources['Samples.java']=sample_data(spec,verified)
    script=BUILD.replace('tar -xf -','tar -xf -\nmv Samples.java inputs.txt')+'step probe java -Xmx64m -cp . Probe\n'
    proc=sandbox._run(script,deadline,sandbox.bundle(sources),seconds=13,job=job)
    if proc.returncode:raise sandbox.SandboxError('isolated probe exit '+str(proc.returncode))
    steps={}
    for line in proc.stdout.decode('ascii').splitlines():
        key,rc,data=line.split(':',2)
        steps[key]={'exit':int(rc),'output':base64.b64decode(data,validate=True).decode('utf8').strip()}
    if 'compile' not in steps or steps['compile']['exit']!=0 or 'probe' not in steps:
        raise sandbox.SandboxError('incomplete probe compilation')
    if steps['probe']['exit']:
        if steps['probe']['exit']==124:raise TimeoutError('probe timeout')
        return {'steps':steps,'mismatches':[],'status':'unverified_exception'}
    actual=steps['probe']['output'].splitlines()
    if len(actual)!=len(verified):raise sandbox.SandboxError('bad probe result cardinality')
    mismatches=[]
    for v,got in zip(verified,actual):
        want=v['expected'];target=str(want).lower() if type(want)==bool else str(want)
        if target!=got:mismatches.append(dict(v,actual=got))
    return {'steps':steps,'mismatches':mismatches,'status':'observed'}
