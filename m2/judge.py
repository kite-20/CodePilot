"""Judge side only. Original fixtures and acceptance code are pinned, never provider inputs."""
import base64
import re

from cases import FIXTURES, ROOT, digest
from m2 import sandbox

PINNED = {
    'Playback.java': 'e50b476b45cae413354dd08d4d1175d07daf514ff3e4062f1548988af457d5db',
    'PlaybackTest.java': 'af3604c5008f6256fe9fbd6c65e0e7b1d210b3cecf1e354a1436f43189e3b0c7',
    'Humidity.java': '851e1337e8ca10080e33e8b321ea1e942b0e72a6603866b247253088b89a153a',
    'HumidityTest.java': '392d56953ef5d209c9468215cf2e6882def6711c51c06eb94e19bfe7f15cebef',
    'HumidityRegression.java': '2dbf80533ce1180f9bbe6774458274d80f8891dab08868b14787fd844f4117a1',
    'PlaybackRegression.java': '4596a06c534a1018d3cd8bf8cda151b92b664b23945bd494035721b2c8c2c3d0',
    'Check.java': '2bc464d66ce04595bd8a6dc8bea22cf9126d22e5119252d95232b191562bc513',
    'Parcel.java': 'ce57ac4f55c5ff1d87ff5325ae9ea8a9771c734577a86e2894cfe7e90684cef2',
    'Shipping.java': 'aac570cb09d7efc4611036fafe188d4694b79a4213cf11b56053d95a67948ef7',
    'AdmissionTest.java': 'a75ced07d60753d804c3008ffe22471415b4d45ccf853e993e471b2237e8d53f',
    'AgeRule.java': 'f5ade478be7e6af9f0a7a8642b5e9603b573f504b5a2252b5a4c19139d16f7ee',
    'Gate.java': 'a4c01fcf3737f73ac851ecaf6a1dfbc1a394c92bf9a8476050248e802ce02c0f',
    'AdmissionRegression.java': 'f1a2c48252b13396b900f7482e28b37e9166020f64eb81735ce9fc82044c9eae',
}
SUITES = {
    'duration': ('PlaybackTest', 'PlaybackRegression'),
    'humidity': ('HumidityTest', 'HumidityRegression'),
    'postage': ('Check original', 'Check regression'),
    'admission': ('AdmissionTest', 'AdmissionRegression'),
}


def reviewed_sources(name):
    paths = [ROOT / 'fixtures' / name / file for file in FIXTURES[name]]
    if name != 'postage':
        paths.append(ROOT / 'judge' / (SUITES[name][1] + '.java'))
    files = {p.name: p.read_text(encoding='utf-8') for p in paths}
    if any(digest(text) != PINNED[f] for f, text in files.items()):
        raise ValueError('unreviewed source or acceptance test version')
    return files


# Only fixed suite names enter the shell. Sources enter as data on stdin, never as commands.
BUILD = sandbox.CHECK + r'''
tar -xf -
step() {
    label=$1; shift
    rc=0
    timeout -k 1 5 "$@" >result.log 2>&1 || rc=$?
    printf '%s:%s:' "$label" "$rc"
    head -c 2048 result.log | base64 -w0
    echo
}
step compile javac -J-Xmx128m -proc:none -encoding UTF-8 -cp . -d . *.java
[ "$rc" = 0 ] || exit 0
'''


def parse_result(name, output):
    steps = {}
    for line in output.decode('ascii').splitlines():
        label, code, encoded = line.split(':', 2)
        if label in steps or not code.isdigit():
            raise ValueError('invalid judge record')
        text = base64.b64decode(encoded, validate=True).decode('utf-8', errors='replace').strip()
        steps[label] = {'exit': int(code), 'output': text}
    if list(steps) not in (['compile'], ['compile', 'original', 'regression']):
        raise ValueError('incomplete judge protocol')
    build = steps['compile']
    if any(step['exit'] in (124, 137) for step in steps.values()):
        status = 'timeout' if any(s['exit'] == 124 for s in steps.values()) else 'environment_error'
    elif build['exit']:
        status = 'compile_failed' if build['exit'] == 1 and 'error:' in build['output'] else 'environment_error'
    elif len(steps) != 3:
        status = 'environment_error'
    else:
        status = 'passed'
        for label in ('original', 'regression'):
            step = steps[label]
            marker = '' if (name, label) == ('admission', 'original') else 'PASS ' + label
            if step['exit'] == 0 and step['output'] == marker:
                step['passed'] = True
            elif step['exit'] == 1 and re.search(r'Exception in thread "main" java\.lang\.(?:AssertionError|\w+Exception)', step['output']):
                step['passed'] = False
                if status == 'passed':
                    status = 'test_failed'
            else:
                status = 'environment_error'
    return {'status': status, 'steps': steps}


class Judge:
    def __init__(self, name, deadline):
        self.name = name
        self.deadline = deadline
        self.proof = sandbox.probe(deadline)

    def verify(self, change=None, *, job=None):
        files = reviewed_sources(self.name)
        if change is not None:
            if change.filename not in FIXTURES[self.name][1:] or digest(files[change.filename]) != change.base:
                raise ValueError('outside original production snapshot')
            files[change.filename] = change.updated
        original, regression = SUITES[self.name]
        script = BUILD + f'step original java -Xmx64m -cp . {original}\nstep regression java -Xmx64m -cp . {regression}\n'
        run = sandbox._run(script, self.deadline, sandbox.bundle(files), seconds=18, job=job)
        if run.returncode == 124:
            raise TimeoutError('container watchdog timeout')
        if run.returncode:
            raise sandbox.SandboxError(f'container exit {run.returncode}: ' + run.stderr.decode(errors='replace')[:240])
        try:
            result = parse_result(self.name, run.stdout)
        except ValueError as exc:
            raise sandbox.SandboxError('invalid judge output') from exc
        result['hashes'] = {f: digest(text) for f, text in files.items()}
        return result
