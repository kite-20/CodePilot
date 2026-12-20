"""Register only pinned public inputs and judge digests, scoped to this evaluator process."""
import json
from pathlib import Path

from cases import FIXTURES, ROOT, digest, load_case
from m2.judge import PINNED, SUITES, reviewed_sources
from m2.ollama import PUBLIC
from benchmark.audit import DATA, catalog, text


def register():
    pins = json.loads(text(DATA/'public.json'))
    for row in catalog():
        name = row['id']
        test = row['test']
        if row['split'] != 'history':
            FIXTURES[name] = (test, *row['sources'])
            SUITES[name] = (Path(test).stem, Path(row['regression']).stem)
            source_pins = {f:row['input'][f] for f in FIXTURES[name]}
            source_pins[row['regression']] = row['acceptance']['regression']
            for file, value in source_pins.items():
                if PINNED.setdefault(file, value) != value:
                    raise ValueError('conflicting file pin')
            PUBLIC[name] = pins[name]['public']
        if digest(text(ROOT/'examples'/f'{name}.json')) != pins[name]['report']:
            raise ValueError('report drift: ' + name)
        case = load_case(name)
        if digest(case.problem+'\n'+case.failure) != PUBLIC[name]:
            raise ValueError('unapproved diagnostic context: ' + name)
        reviewed_sources(name)
