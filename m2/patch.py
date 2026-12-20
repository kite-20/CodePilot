"""Parse and apply one versioned expression edit. No filesystem operations."""
import difflib
import json
import re
from dataclasses import dataclass

from cases import FIXTURES, digest


@dataclass(frozen=True)
class Change:
    filename: str
    base: str
    updated: str
    diff: str
    plan: str


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('duplicate edit field')
    return dict(pairs)


def apply(case, request, raw):
    if not isinstance(raw, str) or len(raw) > 2048:
        raise ValueError('invalid proposal size')
    obj = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(obj, dict) or set(obj) != {'file', 'base', 'line', 'before', 'after', 'plan'}:
        raise ValueError('expected exactly one edit')
    if type(obj['line']) is not int or any(not isinstance(v, str) for k, v in obj.items() if k != 'line'):
        raise ValueError('invalid edit fields')
    file, line, before, after = (obj[k] for k in ('file', 'line', 'before', 'after'))
    if file not in FIXTURES[case.name][1:] or file in case.tests:
        raise ValueError('production files only')
    if not any((t.file, t.line, t.before, t.base) == (file, line, before, obj['base']) for t in request.targets):
        raise ValueError('outside evidence or stale patch')
    text = case.sources[file]
    lines = text.splitlines(keepends=True)
    if digest(text) != obj['base'] or not 1 <= line <= len(lines) or lines[line-1].strip() != before:
        raise ValueError('source version mismatch')
    # Narrow grammar by design. No new identifiers, strings, escapes, blocks or extra statements.
    match = re.fullmatch(r'return ([a-zA-Z_]\w*)\s*[/<>]\s*\d+;', before)
    if not match or before == after or len(after) > 180:
        raise ValueError('unsupported or unchanged return')
    var = re.escape(match[1])
    expression = rf'(?:{var} [<>]=? [0-9]+|\({var} [+-] [0-9]+\) / [0-9]+|Math\.ceilDiv\({var}, [0-9]+\)|{var} / [0-9]+)'
    if not re.fullmatch(rf'return {expression};', after):
        raise ValueError('outside pure expression grammar')
    updated = lines.copy()
    updated[line-1] = lines[line-1].replace(before, after, 1)
    path = f'fixtures/{case.name}/{file}'
    diff = ''.join(difflib.unified_diff(lines, updated, 'a/' + path, 'b/' + path))
    return Change(file, obj['base'], ''.join(updated), diff, obj['plan'])
