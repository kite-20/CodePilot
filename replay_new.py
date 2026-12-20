"""Collect public failures for new tasks through the same Docker judge as repair.py."""
import json
import time

from cases import FIXTURES, ROOT
from m2.judge import Judge


def replay(name):
    result = Judge(name, time.monotonic() + 45).verify()
    if result['status'] != 'test_failed' or result['steps']['original'].get('passed') is not False:
        raise RuntimeError(f'{name}: could not reproduce original failure')
    public = result['steps']['original']
    report = {'mode': 'isolated_original', 'fixture': name, 'model_called': False,
              'source_hashes': {k: result['hashes'][k] for k in FIXTURES[name]},
              'runs': [{'variant': 'baseline', 'suites': {'original': public}}]}
    (ROOT / 'examples' / f'{name}.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(name, public['output'])


if __name__ == '__main__':
    for task in ('duration', 'humidity'):
        replay(task)
