"""M1: deterministic localization for the reviewed Java fixtures. No model or patch execution."""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from cases import Case, FIXTURES, ROOT, digest, load_case

FRAME = re.compile(r'^\s*at ([\w.$]+)\(([^():]+\.java):(\d+)\)\s*$', re.MULTILINE)


@dataclass(frozen=True)
class Fact:
    kind: str
    start: int  # range of the consuming statement (e.g. if enclosing the throw)
    end: int
    line: int   # location of the expression, possibly an earlier initializer
    value: str


@dataclass
class Method:
    file: str
    start: int
    end: int
    facts: list[Fact] = field(default_factory=list)


def index_sources(sources, *, timeout=25):
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        for name, text in sources.items():
            if not re.fullmatch(r'[\w$]+\.java', name):
                raise ValueError('只支持样例目录内的 Java 文件名')
            (Path(tmp) / name).write_text(text, encoding='utf-8')
        result = subprocess.run(['java', '-Dstdout.encoding=UTF-8', str(ROOT / 'tools/SourceIndex.java'),
                                 *sorted(sources)], cwd=tmp, capture_output=True, timeout=timeout,
                                encoding='utf-8', errors='replace')
    if result.returncode:
        raise RuntimeError('Java 索引失败: ' + result.stderr[:500])
    methods = {}
    for row in result.stdout.splitlines():
        kind, key, *data = row.split('\t')
        if kind == 'method':
            file, start, end = data
            methods[key] = Method(file, int(start), int(end))
        else:
            start, end, line, value = data
            methods[key].facts.append(Fact(kind, int(start), int(end), int(line), value))
    return methods


def resolve_frames(failure, methods):
    frames = {}
    for name, file, line in FRAME.findall(failure):
        matches = [key for key, m in methods.items() if key.partition('(')[0] == name
                   and m.file == file and m.start <= int(line) <= m.end]
        if len(matches) == 1:
            frames.setdefault(matches[0], int(line))
    return frames


def trace(frames, methods, tests):
    """Shortest evidence path per method; bound cycles and restrict stack frames to the failing use."""
    queue = deque((key, [f'{key}:{line}']) for key, line in frames.items())
    seen = set()
    while queue:
        key, path = queue.popleft()
        if key in seen:
            continue
        seen.add(key)
        method = methods[key]
        if method.file not in tests:
            yield key, path
        for fact in method.facts:
            if fact.kind not in ('call', 'statement_call') or fact.value not in methods:
                continue
            if key in frames:
                line = frames[key]
                if line != fact.line and not fact.start <= line <= fact.end:
                    continue
            elif fact.kind == 'statement_call':
                continue
            queue.append((fact.value, [*path, f'L{fact.line} → {fact.value}']))


def rank(case, methods, frames):
    contract = set(re.findall(r'\d+', case.problem))
    observed = set(re.findall(r'\d+', case.failure.splitlines()[0]))
    results = []
    for key, path in trace(frames, methods, case.tests):
        method = methods[key]
        reasons = ['生产方法出现在异常栈' if key in frames else f'从失败栈沿源码调用 {len(path)-1} 跳可达']
        literals = [f for f in method.facts if f.kind == 'number' and f.value in contract]
        if literals:
            reasons.append('与业务说明共有常量：' + '、'.join(sorted({f.value for f in literals})))
        call_line = next((f.line for f in method.facts if f.kind == 'call'), method.start)
        operation = next((f.line for f in method.facts if f.kind in ('divisor', 'strict')), call_line)
        evidence = frames.get(key, literals[0].line if literals else operation)
        boundary = False
        for fact in method.facts:
            if fact.value not in contract:
                continue
            if fact.kind == 'divisor':
                reasons.append(f'整数除法以业务常量 {fact.value} 为除数，需核对余数如何计入结果')
            elif fact.kind == 'strict' and fact.value in observed:
                reasons.append(f'失败日志和业务说明都含边界值 {fact.value}，严格比较不含等号')
            else:
                continue
            boundary = True
            evidence = fact.line
            break
        priority = (key not in frames, not boundary, not literals, len(path), key)
        results.append((priority, {
            'file': f'fixtures/{case.name}/{method.file}', 'method': key,
            'start_line': method.start, 'end_line': method.end,
            'evidence_line': evidence, 'source': case.sources[method.file].splitlines()[evidence-1].strip(),
            'trace': path, 'reasons': reasons,
        }))
    return [dict(rank=i, **row) for i, (_, row) in enumerate(sorted(results)[:3], 1)]


def diagnose(case: Case, *, timeout=25):
    report = {
        'mode': 'static_java_m1', 'fixture': case.name, 'model_called': False,
        'problem': case.problem, 'failure': case.failure,
        'visible_source_hashes': {name: digest(text) for name, text in case.sources.items()},
        'status': 'insufficient_evidence', 'candidates': [], 'uncertainties': [],
    }
    if not FRAME.search(case.failure):
        report['uncertainties'].append('没有带源码行号的 Java 栈帧')
        return report
    methods = index_sources(case.sources, timeout=timeout)
    frames = resolve_frames(case.failure, methods)
    if not any(methods[k].file in case.tests for k in frames):
        report['uncertainties'].append('无法将失败栈唯一映射到可见的测试方法和行号')
        return report
    report['candidates'] = rank(case, methods, frames)
    if not report['candidates']:
        report['uncertainties'].append('失败位置没有可解析的生产调用，不按关键词猜测')
        return report
    report['status'] = 'candidates'
    if all(methods[k].file in case.tests for k in frames):
        report['uncertainties'].append('只匹配到测试栈，生产方法由静态调用推断，未确认运行时分支')
    report['uncertainties'].append('常量和运算符只用于排序，未验证因果关系或补丁')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture', nargs='?', default='postage', choices=sorted(FIXTURES))
    parser.add_argument('--json', action='store_true', help='print the full JSON report to stdout')
    args = parser.parse_args()
    target = ROOT / 'examples' / f'{args.fixture}.location.json'
    report = diagnose(load_case(args.fixture))
    payload = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    target.write_text(payload, encoding='utf-8')
    if args.json:
        print(payload, end='')
        return
    print(f"{args.fixture} | {report['status']} | {report['failure'].splitlines()[0] if report['failure'] else ''}")
    for row in report['candidates']:
        print(f"#{row['rank']} {row['file']}:{row['start_line']}-{row['end_line']} {row['method']}")
        print(f"   L{row['evidence_line']} {row['source']} | {'；'.join(row['reasons'])}")
        print('   ' + ' / '.join(row['trace']))
    for note in report['uncertainties']:
        print('注意：' + note)
    print('JSON:', target.relative_to(ROOT).as_posix())


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, LookupError, TypeError) as err:
        sys.exit(f'LOCATION ERROR: {err}')
