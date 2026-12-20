"""Judge-side dataset validation. Only digest-pinned, authored variants are accepted."""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from cases import ROOT, digest
from m2 import sandbox
from m2.judge import BUILD, parse_result

DATA = ROOT / 'benchmark'
CATALOG = '5fbe235f1ee68353ec1e5dfe14f5efd013576719f52499c4a264c4aa27461d03'
EXPECTED = {'baseline': (False, False), 'reference': (True, True), 'mutant': (True, False)}


def text(path):
    return path.read_text(encoding='utf-8')


def write(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def catalog():
    raw = text(DATA/'tasks.json')
    if digest(raw) != CATALOG:
        raise ValueError('catalog drift')
    return json.loads(raw)


def materials(row):
    name = row['id']
    folder = ROOT/'fixtures'/name
    sources = {f: text(folder/f) for f in row['input']}
    if {k: digest(v) for k, v in sources.items()} != row['input']:
        raise ValueError(f'{name}: original drift')
    sources.pop('README.md')
    oracle = text(DATA/'judge'/f'{name}.json')
    reg = row['regression']
    if reg:
        sources[reg] = text(ROOT/'judge'/reg)
    if {'oracle': digest(oracle), 'regression': digest(sources[reg or row['test']])} != row['acceptance']:
        raise ValueError(f'{name}: judge drift')
    spec = json.loads(oracle)
    if spec['file'] not in row['sources'] or sources[spec['file']].count(spec['before']) != 1:
        raise ValueError('invalid reference binding: ' + name)
    return sources, spec


def run_variant(row, kind, deadline):
    sources, spec = materials(row)
    if kind not in EXPECTED:
        raise ValueError('not a reviewed variant')
    if kind != 'baseline':
        f = spec['file']
        sources[f] = sources[f].replace(spec['before'], spec[kind], 1)
    test = Path(row['test']).stem
    original, regression = (test, Path(row['regression']).stem) if row['regression'] else ('Check original', 'Check regression')
    script = BUILD + f'step original java -Xmx64m -cp . {original}\nstep regression java -Xmx64m -cp . {regression}\n'
    start = time.monotonic()
    run = sandbox._run(script, deadline, sandbox.bundle(sources), seconds=18)
    if run.returncode:
        raise sandbox.SandboxError(f'judge container exited {run.returncode}')
    result = parse_result(row['id'], run.stdout)
    steps = result['steps']
    result['matches'] = (steps['compile']['exit'] == 0 and all(
        steps.get(label, {}).get('passed') is expected and
        (expected or 'java.lang.AssertionError:' in steps[label]['output'])
        for label, expected in zip(('original', 'regression'), EXPECTED[kind])))
    result['hashes'] = {f:digest(v) for f,v in sources.items()}
    result['elapsed_ms'] = round((time.monotonic()-start)*1000)
    return result


def audit():
    folder = ROOT/'experiments'/datetime.now(timezone.utc).strftime('audit-%Y%m%dT%H%M%SZ')
    folder.mkdir()
    deadline = time.monotonic() + 1800
    print(folder, flush=True)
    summary = {'catalog': CATALOG, 'probe': sandbox.probe(deadline), 'tasks': {}}
    for row in catalog():
        name = row['id']
        record = {}
        for kind in EXPECTED:
            record[kind] = run_variant(row, kind, deadline)
            write(folder/f'{name}.json',record)
        ok = all(item['matches'] for item in record.values())
        summary['tasks'][name] = ok
        print(name, ok, flush=True)
        write(folder/'summary.json',summary)
    return all(summary['tasks'].values())


if __name__ == '__main__':
    raise SystemExit(0 if audit() else 1)
