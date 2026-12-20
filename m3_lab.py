"""M3 reproducible process-fault lab. Archive snapshots separately; never rewrite old trials."""
import json
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from cases import ROOT
from m2.sandbox import HOST
from m3.store import Store
from task import summary

MODEL = 'qwen2:1.5b'


def cli(*args, root=ROOT, expect=0):
    proc = subprocess.run([sys.executable, '-X', 'utf8', 'task.py', *args], cwd=root,
                          capture_output=True, encoding='utf-8', timeout=180)
    if proc.returncode != expect:
        raise RuntimeError(f'{args}: exit {proc.returncode} {proc.stdout} {proc.stderr}')
    return json.loads(proc.stdout)


def child(kind, tid, root=ROOT):
    return subprocess.Popen([sys.executable, '-X', 'utf8', '-m', 'tests.m3_fault', kind, tid],
                            cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8')


def join(proc, code=0):
    out, err = proc.communicate(timeout=150)
    if proc.returncode != code:
        raise RuntimeError(f'unexpected exit {proc.returncode}: {out} {err}')
    return {'pid': proc.pid, 'exit': code, 'stdout': out.strip()}


def wait_state(store, tid, proc, state):
    end = time.monotonic() + 60
    while proc.poll() is None and time.monotonic() < end:
        if store.read(tid)['state'] == state:
            return
        time.sleep(.04)
    raise RuntimeError(f'worker did not reach {state}: {store.read(tid)["state"]}')


def kill_in_container(store, tid):
    proc = child('watch', tid)
    try:
        wait_state(store, tid, proc, 'VERIFYING')
        name = 'codepilot-m3-' + tid + '-candidate'
        while proc.poll() is None:
            running = subprocess.check_output(['docker', '--host', HOST, 'ps', '-q', '--filter',
                                               f'name=^/{name}$'], timeout=5, encoding='utf-8').strip()
            if running:
                proc.kill()
                proc.wait(timeout=10)
                if not proc.returncode:
                    raise RuntimeError('worker exited before kill')
                return {'pid': proc.pid, 'exit': proc.returncode, 'observed_running_container': running}
        raise RuntimeError('missed verification window')
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.communicate(timeout=30)


def private_copy(folder):
    for name in ('task.py', 'cases.py', 'repair.py', 'locate.py', 'tests/__init__.py', 'tests/m3_fault.py',
                 'examples/admission.json', 'tools/SourceIndex.java', 'judge/AdmissionRegression.java'):
        (folder/name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT/name, folder/name)
    for name in ('m2', 'm3', 'fixtures/admission'):
        shutil.copytree(ROOT/name, folder/name, ignore=shutil.ignore_patterns('__pycache__'))


def experiment(label, root, record):
    name = {'located': 'postage', 'repeated': 'humidity', 'consecutive': 'duration',
            'attempt_budget': 'postage'}.get(label, 'admission')
    real = label in ('clean', 'saved', 'unknown', 'repeated', 'consecutive', 'no-model', 'token_budget')
    flags = ['--provider', MODEL] if real else []
    if label == 'attempt_budget':
        flags += ['--attempts', '1']
    if label == 'token_budget':
        flags += ['--tokens', '100']
    tid = cli('create', name, *flags, root=root)['task_id']
    store = Store(root / '.codepilot')
    record['task_id'] = tid
    checkpoints = record['observations'] = []

    def observe():
        checkpoints.append(summary(store.read(tid)))

    def resume(*args, expect=0):
        result = cli('resume', tid, *args, root=root, expect=expect)
        checkpoints.append(result)
        return result

    try:
        if label == 'clean':
            resume()
        elif label in ('saved', 'located'):
            stage = 'VALIDATED' if label == 'saved' else 'LOCATED'
            record['crash'] = join(child(stage, tid), 73)
            record['after_death'] = cli('status', tid)
            observe()
            if label == 'saved':
                resume('--pause-after', 'READY', expect=3)
                resume('--pause-after', 'VERIFIED', expect=3)
            end = resume()
            if resume() != end:
                raise RuntimeError('terminal replay changed')
        elif label == 'verifying':
            record['crash'] = kill_in_container(store, tid)
            observe()
            resume()
        elif label == 'race':
            resume('--pause-after', 'LOCATED', expect=3)
            proc = child('hold', tid)
            wait_state(store, tid, proc, 'PROPOSING')
            record['contender'] = cli('resume', tid, expect=4)
            record['owner'] = join(proc)
            observe()
        elif label == 'unknown':
            record['crash'] = join(child('unknown', tid), 74)
            observe()
            resume(expect=1)
            resume(expect=1)
        elif label in ('version', 'no-docker', 'no-model'):
            record['injection'] = join(child(label, tid, root))
            observe()
        else:
            resume(expect=1)
    finally:
        record['report'] = store.read(tid, events=True)


def run():
    folder = ROOT / 'experiments' / ('m3-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir()
    print(folder, flush=True)
    results = {}
    for label in ('clean', 'saved', 'located', 'verifying', 'race', 'unknown', 'version',
                  'no-docker', 'no-model', 'repeated', 'consecutive', 'attempt_budget', 'token_budget'):
        record = {'scenario': label}
        try:
            if label == 'version':
                with tempfile.TemporaryDirectory(dir=ROOT/'.codepilot') as tmp:
                    private_copy(Path(tmp))
                    experiment(label, Path(tmp), record)
            else:
                experiment(label, ROOT, record)
        except Exception as exc:
            record['lab_error'] = f'{type(exc).__name__}: {exc}'
        (folder/f'{label}.json').write_text(json.dumps(record, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
        row = summary(record['report']) if 'report' in record else {}
        if 'lab_error' in record:
            row['lab_error'] = record['lab_error']
        results[label] = row
        print(label, row.get('state'), row.get('reason'), row.get('elapsed_ms'), row.get('lab_error', ''), flush=True)
    (folder/'summary.json').write_text(json.dumps(results, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    return int(any('lab_error' in row for row in results.values()))


if __name__ == '__main__':
    sys.exit(run())
