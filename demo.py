"""Replay three fixed, trusted versions of an original Java fixture, offline."""
import difflib
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIXTURE = ROOT / 'fixtures' / 'postage'
FILES = ('Parcel.java', 'Shipping.java', 'Check.java')
BEFORE = 'return grams / 500;'
# Recorded examples, NOT model inference. Only the fixture's single expression changes.
VERSIONS = {
    'baseline': BEFORE,
    'overfit': 'return grams == 501 ? 2 : grams / 500;',
    'candidate': 'return 1 + (grams - 1) / 500;',
}
EXPECTED = {'baseline': (False, False), 'overfit': (True, False), 'candidate': (True, True)}


def launch(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, timeout=25, capture_output=True,
                          encoding='utf-8', errors='replace', check=False)


def run(version, inputs):
    old = inputs['Parcel.java']
    if old.count(BEFORE) != 1:
        raise ValueError('Unexpected original source; not applying a preset change')
    new = old.replace(BEFORE, VERSIONS[version])
    diff = ''.join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        'a/Parcel.java', 'b/Parcel.java'))
    with tempfile.TemporaryDirectory(prefix='postage-', dir=ROOT) as tmp:
        for name, content in inputs.items():
            (Path(tmp) / name).write_text(new if name == 'Parcel.java' else content, encoding='utf-8')
        build = launch(['javac', '-proc:none', '-encoding', 'UTF-8', '-classpath', '.', *FILES], tmp)
        if build.returncode:
            raise RuntimeError('Fixture build failed: ' + build.stderr[:500])
        suites = {}
        for kind in ('original', 'regression'):
            res = launch(['java', '-cp', '.', 'Check', kind], tmp)
            if res.returncode == 0 and res.stdout.strip() == 'PASS ' + kind:
                ok = True
            elif res.returncode != 0 and 'java.lang.AssertionError' in res.stderr:
                ok = False
            else:
                raise RuntimeError('Unexpected JVM or harness error: ' + res.stderr[:500])
            suites[kind] = {'passed': ok, 'output': (res.stdout + res.stderr).strip()}
    return {'variant': version, 'diff': diff, 'suites': suites,
            'accepted': all(v['passed'] for v in suites.values())}


def demo():
    inputs = {name: (FIXTURE / name).read_text(encoding='utf-8') for name in FILES}
    results = [run(k, inputs) for k in VERSIONS]
    for item in results:
        states = tuple(test['passed'] for test in item['suites'].values())
        print(f"{item['variant']:10s} original={states[0]} regression={states[1]} accepted={item['accepted']}")
        if states != EXPECTED[item['variant']]:
            raise RuntimeError('Unexpected outcome in ' + item['variant'])
    if any((FIXTURE / k).read_text(encoding='utf-8') != v for k, v in inputs.items()):
        raise RuntimeError('Original files changed during demonstration')
    result = {'mode': 'offline_fixed_replay', 'fixture': 'postage', 'model_called': False,
              'source_hashes': {k: hashlib.sha256(v.encode()).hexdigest() for k,v in inputs.items()},
              'runs': results}
    (ROOT / 'examples' / 'postage.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('PASS: fixed replay only; no model or external repository was used.')


if __name__ == '__main__':
    try:
        demo()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as err:
        print('DEMO ERROR:', err, file=sys.stderr)
        sys.exit(1)
