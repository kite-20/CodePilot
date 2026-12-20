"""Reproduce only the reviewed admission fixture. No dynamic source or patch input."""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REVIEWED = {
    'AdmissionTest.java': 'a75ced07d60753d804c3008ffe22471415b4d45ccf853e993e471b2237e8d53f',
    'AgeRule.java': 'f5ade478be7e6af9f0a7a8642b5e9603b573f504b5a2252b5a4c19139d16f7ee',
    'Gate.java': 'a4c01fcf3737f73ac851ecaf6a1dfbc1a394c92bf9a8476050248e802ce02c0f',
}


def replay():
    sources = {f: (ROOT / 'fixtures/admission' / f).read_text(encoding='utf-8') for f in REVIEWED}
    hashes = {f: hashlib.sha256(text.encode()).hexdigest() for f, text in sources.items()}
    if hashes != REVIEWED:
        raise ValueError('Admission fixture changed; refusing to execute')
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        for name, text in sources.items():
            (Path(tmp) / name).write_text(text, encoding='utf-8')
        subprocess.run(['javac', '-proc:none', '-encoding', 'UTF-8', '-cp', '.', *sources],
                       cwd=tmp, timeout=25, check=True)
        run = subprocess.run(['java', '-cp', '.', 'AdmissionTest'], cwd=tmp, timeout=25,
                             capture_output=True, encoding='utf-8')
    if not run.returncode or 'java.lang.AssertionError: age 18: expected true, got false' not in run.stderr:
        raise RuntimeError('Unexpected admission outcome: ' + run.stderr[:500])
    failure = {'passed': False, 'output': run.stderr.strip()}
    report = {'mode': 'offline_fixed_replay', 'fixture': 'admission', 'model_called': False,
              'source_hashes': hashes, 'runs': [{'variant': 'baseline', 'suites': {'original': failure}}]}
    (ROOT / 'examples/admission.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('Reproduced original failure:', failure['output'])


if __name__ == '__main__':
    replay()
