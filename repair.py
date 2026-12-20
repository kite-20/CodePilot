"""M2.5: bounded offline rules or a pinned local Ollama model."""
import argparse
import json
import subprocess
import sys
import time
from dataclasses import asdict, replace

from cases import FIXTURES, ROOT, digest, load_case
from locate import diagnose
from m2.judge import Judge, reviewed_sources
from m2.patch import apply
from m2.ollama import MODELS, PUBLIC, Ollama, ParseError, ModelError
from m2.provider import OfflineRules, Provider, context
from m2.sandbox import remaining


def feedback(result, filename):
    # Project one public error line. Do not include suite metadata or inspect private logs.
    steps = result['steps']
    if result['status'] == 'compile_failed':
        message = steps['compile']['output'].splitlines()[0]
        if message.startswith(filename + ':') and 'error:' in message:
            return message[:240]
    elif steps.get('original', {}).get('passed') is False:
        return steps['original']['output'].splitlines()[0][:240]
    return ''


def repair(name, retries=1, seconds=60, *, provider: Provider | None = None, judge_factory=Judge):
    if name not in FIXTURES or not 0 <= retries <= 3 or not 1 <= seconds <= 180:
        raise ValueError('invalid fixture or budget')
    provider = provider or OfflineRules()
    local = isinstance(provider, Ollama)
    if not local and provider.mode not in ('offline_rules', 'test_double'):
        raise ValueError('only offline rules or local Ollama allowed')
    if local and provider.calls:
        raise ValueError('create a fresh provider per task')
    start = time.monotonic()
    deadline = start + seconds
    report = {'schema': 'codepilot.m2.5.v1', 'fixture': name, 'provider': provider.mode,
              'model_called': False, 'call_count': 0, 'input_tokens': 0, 'output_tokens': 0,
              'budget': {'max_attempts': retries + 1, 'seconds': seconds},
              'attempts': [], 'status': 'not_executed', 'accepted': False}
    previous = []
    seen = set()
    judge = None
    phase = 'input'
    try:
        reviewed = reviewed_sources(name)
        case = load_case(name)
        if local and (digest(case.problem + '\n' + case.failure) != PUBLIC[name]
                      or any(case.sources[f] != reviewed[f] for f in FIXTURES[name][1:])):
            raise ValueError('unreviewed public input')
        phase = 'locate'
        location = diagnose(case, timeout=min(25, remaining(deadline)))
        request = context(case, location)
        report['input'] = asdict(request)
        report['location'] = location
        if not request.targets:
            report['stop'] = 'insufficient_evidence'
            return report
        for number in range(1, retries + 2):
            phase = 'propose'
            try:
                raw = provider.propose(request, tuple(previous), remaining(deadline))
            except ParseError as exc:
                report['attempts'].append({'number': number, 'status': 'parse_error', 'reason': str(exc)})
                report['status'] = 'parse_error'
                request = replace(request, feedback='上次输出格式无效，请严格按 JSON 字段和类型重新生成。')
                continue
            except ModelError as exc:
                report['attempts'].append({'number': number, 'status': 'model_error', 'reason': str(exc)})
                report.update(status='model_error', stop='model_error', error=str(exc))
                break
            remaining(deadline)
            if raw is None:
                report['stop'] = 'no_more_proposals'
                break
            attempt = {'number': number, 'status': 'not_executed'}
            report['attempts'].append(attempt)
            if local:
                attempt['proposal'] = provider.calls[-1]['proposal']
            try:
                change = apply(case, request, raw)
            except (ValueError, RecursionError) as exc:
                attempt.update(status='rejected', reason=str(exc))
                if local:
                    report['status'] = 'rejected'
                    previous.append(raw)
                    request = replace(request, feedback='需要不同于原行的单条 return 语句，只能使用原参数及允许的整数运算。')
                    continue
                report.update(status='rejected', stop='invalid_patch')
                break
            fingerprint = digest(change.updated)
            attempt.update(plan=change.plan, diff=change.diff, base=change.base, updated=fingerprint)
            if fingerprint in seen:
                attempt['status'] = 'repeated_patch'
                report['stop'] = 'repeated_patch'
                break
            seen.add(fingerprint)
            if judge is None:
                phase = 'isolation'
                judge = judge_factory(name, deadline)
                report['isolation'] = judge.proof
                phase = 'baseline'
                baseline = report['baseline'] = judge.verify()
                original = baseline['steps'].get('original', {})
                if baseline['status'] != 'test_failed' or original.get('output') != case.failure:
                    status = baseline['status']
                    report.update(stop='baseline_not_reproduced', error=status,
                                  status=status if status in ('environment_error', 'timeout') else 'not_executed')
                    break
            phase = 'verify'
            result = judge.verify(change)
            status = result['status']
            attempt.update(status=status, verification=result)
            report['status'] = status
            remaining(deadline)
            if status == 'passed':
                steps = result.get('steps', {})
                expected = {**baseline.get('hashes', {}), change.filename: fingerprint}
                if (steps.get('compile', {}).get('exit') != 0 or result.get('hashes') != expected
                        or not all(steps.get(k, {}).get('passed') is True for k in ('original', 'regression'))):
                    report.update(status='environment_error', stop='inconsistent_verification')
                    break
                report.update(accepted=True, stop='both_suites_passed', accepted_attempt=number)
                break
            if status not in ('compile_failed', 'test_failed'):
                report['stop'] = status
                break
            previous.append(raw)
            if local:
                request = replace(request, feedback=feedback(result, change.filename))
        else:
            report['stop'] = 'attempt_budget'
    except (TimeoutError, subprocess.TimeoutExpired) as exc:
        if phase == 'verify':
            attempt['status'] = 'timeout'
        elif phase == 'propose':
            report['attempts'].append({'number': number, 'status': 'timeout'})
        report.update(error=type(exc).__name__, status='timeout', stop='time_budget', phase=phase)
    except (OSError, RuntimeError, ValueError, LookupError, TypeError) as exc:
        status = {'input': 'input_error', 'isolation': 'not_executed', 'propose': 'provider_error'}.get(
            phase, 'environment_error')
        if phase == 'verify':
            attempt['status'] = status
        report.update(status=status, stop='failure', phase=phase, error=str(exc)[:400])
    finally:
        if local:
            report.update(provider.metrics())
        report['elapsed_ms'] = round((time.monotonic() - start) * 1000)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture', choices=sorted(FIXTURES), nargs='?', default='postage')
    parser.add_argument('--provider', choices=('offline_rules', *MODELS), default='offline_rules')
    parser.add_argument('--retries', type=int, choices=range(4), default=1)
    parser.add_argument('--seconds', type=int, default=60)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.seconds <= 180:
        parser.error('--seconds must be 1..180')
    provider = None if args.provider == 'offline_rules' else Ollama(args.provider)
    report = repair(args.fixture, args.retries, args.seconds, provider=provider)
    suffix = '' if provider is None else '.' + args.provider.replace(':', '-')
    output = ROOT / 'examples' / f'{args.fixture}{suffix}.repair.json'
    payload = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    output.write_text(payload, encoding='utf-8')
    if args.json:
        print(payload, end='')
    else:
        print(args.fixture, args.provider, 'calls:', report['call_count'], 'tokens:', report['input_tokens'], report['output_tokens'])
        for attempt in report['attempts']:
            print(f"#{attempt['number']} {attempt['status']} {attempt.get('plan', '')}")
            if 'proposal' in attempt:
                print('cause:', attempt['proposal']['cause'])
                print('after:', attempt['proposal']['after'])
            print(attempt.get('diff', attempt.get('reason', '')).rstrip())
        print(report['status'], report['stop'], report.get('error', ''), f"{report['elapsed_ms']} ms")
        print('JSON:', output.relative_to(ROOT).as_posix())
    return 0 if report['accepted'] else 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
