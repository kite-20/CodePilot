"""Project trusted replay artifacts into the much smaller M1 diagnostic input."""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# The test file is explicit metadata, not inferred from names or stack position.
FIXTURES = {
    'duration': ('PlaybackTest.java', 'Playback.java'),
    'humidity': ('HumidityTest.java', 'Humidity.java'),
    'postage': ('Check.java', 'Shipping.java', 'Parcel.java'),
    'admission': ('AdmissionTest.java', 'Gate.java', 'AgeRule.java'),
}


@dataclass(frozen=True)
class Case:
    name: str
    problem: str
    failure: str
    sources: dict[str, str]
    tests: frozenset[str]


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def project(name, report, readme, sources):
    test, *production = FIXTURES[name]
    original = {f: sources[f] for f in [test, *production]}
    if report['fixture'] != name or report['source_hashes'] != {k: digest(v) for k, v in original.items()}:
        raise ValueError('报告与原版源码不匹配，请重新回放')
    baselines = [r for r in report['runs'] if r['variant'] == 'baseline']
    if len(baselines) != 1:
        raise ValueError('需要唯一的 baseline 记录')
    suite = baselines[0]['suites']['original']
    if suite['passed'] is not False or not isinstance(suite['output'], str):
        raise ValueError('没有原始失败日志')

    # Keep only the business paragraph. The postage README ends with a repair hint.
    problem = readme.split('\n\n')[1].strip()
    if name == 'postage':
        # L1-11 contain the assertion helper and original branch. Preserve line numbers,
        # close the scopes, and never send the regression branch to the compiler.
        if digest(original[test]) != '2bc464d66ce04595bd8a6dc8bea22cf9126d22e5119252d95232b191562bc513':
            raise ValueError('原测试结构已变化，需重新审核可见范围')
        original[test] = '\n'.join(original[test].splitlines()[:11]) + '\n        }\n    }\n}\n'
    return Case(name, problem, suite['output'].strip(), original, frozenset([test]))


def load_case(name):
    folder = ROOT / 'fixtures' / name
    sources = {f: (folder / f).read_text(encoding='utf-8') for f in FIXTURES[name]}
    report = json.loads((ROOT / 'examples' / f'{name}.json').read_text(encoding='utf-8'))
    return project(name, report, (folder / 'README.md').read_text(encoding='utf-8'), sources)
