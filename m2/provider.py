"""Provider-facing values and a deterministic offline generator. No judge or replay access."""
import json
import re
from dataclasses import dataclass
from typing import Protocol

from cases import digest


@dataclass(frozen=True)
class Target:
    file: str
    base: str
    method: str
    snippet: str
    line: int
    before: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Request:
    problem: str
    failure: str
    targets: tuple[Target, ...]
    feedback: str = ''


class Provider(Protocol):
    mode: str

    def propose(self, request: Request, previous: tuple[str, ...], timeout: float) -> str | None:
        """Return one JSON edit or abstain. previous contains only this provider's earlier proposals."""
        ...


def context(case, location):
    targets = []
    for row in location['candidates']:
        file = row['file'].rsplit('/', 1)[-1]
        if file in case.tests or row['file'] != f'fixtures/{case.name}/{file}':
            raise ValueError('invalid production target')
        text = case.sources[file]
        lines = text.splitlines()
        start, end, line = row['start_line'], row['end_line'], row['evidence_line']
        if not start <= line <= end or digest(text) != location['visible_source_hashes'][file]:
            raise ValueError('stale localization evidence')
        targets.append(Target(file, digest(text), row['method'], '\n'.join(lines[start-1:end]),
                              line, lines[line-1].strip(), tuple(row['reasons'])))
    return Request(case.problem, case.failure, tuple(targets))


def edit(target, expression, plan):
    return json.dumps({'file': target.file, 'base': target.base, 'line': target.line,
                       'before': target.before, 'after': f'return {expression};', 'plan': plan},
                      ensure_ascii=False)


class OfflineRules:
    """Enumerate local mutations using the visible contract, not a fixture/answer lookup."""
    mode = 'offline_rules'

    def propose(self, request, previous, timeout):
        numbers = re.findall(r'\d+', request.problem)
        for target in request.targets:
            match = re.fullmatch(r'return (\w+)\s*([/<>])\s*([1-9]\d*);', target.before)
            if not match:
                continue
            var, op, n = match.groups()
            if n not in numbers:
                continue
            options = []
            if op == '/' and re.search(r'每开始|不足|向上取整|round up', request.problem):
                options = [(f'({var} + {int(n)-1}) / {n}', '尝试正整数偏移取整，需验证加法溢出风险'),
                           (f'Math.ceilDiv({var}, {n})', '改用 JDK 整数上取整，避免中间加法溢出')]
            elif op in '<>' and re.search(r'含|年满|至少|最多|inclusive', request.problem):
                options = [(f'{var} {op}= {n}', '按业务约定将临界值纳入范围')]
            for expr, plan in options:
                proposal = edit(target, expr, plan)
                if proposal not in previous:
                    return proposal
        return None
