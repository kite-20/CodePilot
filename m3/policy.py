"""Immutable run inputs, conservative model accounting and independent verdict checks."""
import sys
from dataclasses import asdict, dataclass

from cases import FIXTURES, ROOT, digest, load_case
from m2 import ollama, sandbox
from m2.judge import reviewed_sources
from m3.store import encode


@dataclass(frozen=True)
class Limits:
    attempts: int = 2
    calls: int = 2
    tokens: int = 5000
    seconds: int = 300
    operation: int = 45

    def __post_init__(self):
        for key, upper in dict(attempts=4, calls=4, tokens=100000, seconds=86400, operation=180).items():
            value = getattr(self, key)
            if type(value) is not int or not (0 if key in ('tokens', 'calls') else 1) <= value <= upper:
                raise ValueError('invalid budget: ' + key)


class Stale(Exception):
    pass


class Budget(Exception):
    pass


def snapshot(name, provider, limits):
    if name not in FIXTURES or provider not in ('offline_rules', *ollama.MODELS):
        raise ValueError('unapproved fixture or provider')
    files = reviewed_sources(name)
    case = load_case(name)
    public = digest(case.problem + '\n' + case.failure)
    if public != ollama.PUBLIC[name] or any(files[f] != case.sources[f] for f in FIXTURES[name][1:]):
        raise ValueError('unreviewed task input')
    paths = ['cases.py', 'tools/SourceIndex.java', 'locate.py', 'repair.py', 'task.py',
             f'fixtures/{name}/README.md', f'examples/{name}.json']
    paths.extend(p.relative_to(ROOT).as_posix() for folder in ('m2', 'm3') for p in (ROOT/folder).glob('*.py'))
    meta = {'files': {k: digest(v) for k, v in files.items()}, 'public': public,
            'dependencies': {k: digest((ROOT/k).read_text(encoding='utf-8')) for k in paths},
            'provider': provider, 'model': ollama.MODELS.get(provider), 'options': dict(ollama.OPTIONS),
            'instruction': digest(ollama.INSTRUCTION), 'image': sandbox.IMAGE, 'flags': list(sandbox.FLAGS),
            'config': digest(encode(limits)), 'python': sys.version.split()[0]}
    return case, meta


def create(store, name, provider='offline_rules', limits=Limits()):
    config = asdict(limits)
    case, meta = snapshot(name, provider, config)
    return store.create({'schema': 'codepilot.m3.v1', 'fixture': name, 'provider': provider,
                         'versions': meta, 'limits': config, 'problem': case.problem, 'failure': case.failure,
                         'usage': {'attempts': 0, 'calls': 0, 'input_tokens': 0, 'output_tokens': 0,
                                   'known_input': 0, 'known_output': 0, 'unknown_calls': 0,
                                   'charged_tokens': 0, 'verifications': 0},
                         'attempts': [], 'accepted': False})


def reservation():
    return ollama.OPTIONS['num_ctx'] + ollama.OPTIONS['num_predict']


def admit(task):
    usage, limits = task['usage'], task['limits']
    if usage['attempts'] >= limits['attempts']:
        raise Budget('attempts')
    if task['provider'] != 'offline_rules':
        if usage['calls'] >= limits['calls']:
            raise Budget('calls')
        if usage['charged_tokens'] + reservation() > limits['tokens']:
            raise Budget('tokens')


def reserve(usage):
    usage['calls'] += 1
    usage['unknown_calls'] += 1
    usage['input_tokens'] = usage['output_tokens'] = None
    usage['charged_tokens'] += reservation()


def settle(usage, call):
    amounts = [call.get(k) for k in ('input_tokens', 'output_tokens')]
    for key, n in zip(('known_input', 'known_output'), amounts):
        if type(n) is int and n >= 0:
            usage[key] += n
    if all(type(n) is int and n >= 0 for n in amounts):
        usage['unknown_calls'] -= 1
        if usage['unknown_calls'] == 0:
            usage['input_tokens'] = usage['known_input']
            usage['output_tokens'] = usage['known_output']
        usage['charged_tokens'] += sum(amounts) - reservation()
    else:
        usage['charged_tokens'] += max(0, sum(n for n in amounts if type(n) is int and n > 0) - reservation())


def verdict(task):
    attempt = task['attempts'][-1]
    result = attempt['verification']
    expected = {**task['versions']['files'], attempt['file']: attempt['updated']}
    if result.get('hashes') != expected:
        return 'evidence_mismatch'
    steps = result.get('steps', {})
    if result['status'] == 'compile_failed':
        return 'compile_failed'
    if result['status'] == 'test_failed':
        if steps.get('original', {}).get('passed') is False:
            return 'public_failed'
        if steps.get('regression', {}).get('passed') is False:
            return 'regression_failed'
    if result['status'] == 'passed':
        if (task.get('probes') and all(p.get('boundary') == 'passed' and p.get('image') == sandbox.IMAGE
                                       and p.get('watchdog_exit') == 124 for p in task['probes'])
                and task['baseline']['status'] == 'test_failed'
                and task['baseline']['steps']['original']['passed'] is False
                and task['baseline']['hashes'] == task['versions']['files']
                and task['baseline']['steps']['original']['output'] == task['failure']
                and steps.get('compile', {}).get('exit') == 0
                and all(steps.get(k, {}).get('passed') is True and steps[k]['exit'] == 0
                        for k in ('original', 'regression'))):
            return 'accepted'
        return 'evidence_mismatch'
    return 'timeout' if result['status'] == 'timeout' else 'environment_error'
