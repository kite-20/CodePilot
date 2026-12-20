"""One fixed M2.5 comparison. Never overwrite an earlier run or select the best trial."""
import argparse
import json
from datetime import datetime, timezone

from cases import ROOT
from m2.ollama import Ollama
from repair import repair

TASKS = ('duration', 'humidity', 'admission', 'postage')
ARMS = ('offline_rules', 'qwen2:1.5b', 'deepseek-r1:1.5b')


def compare(structured=True):
    folder = ROOT / 'experiments' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True)
    rows = []
    print(folder, flush=True)
    for arm in ARMS:
        for task in TASKS:
            provider = None if arm == 'offline_rules' else Ollama(arm, structured=structured)
            result = repair(task, seconds=90, retries=1, provider=provider)
            path = folder / f"{task}.{arm.replace(':', '-')}.json"
            path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
            row = {k: result[k] for k in ('fixture', 'status', 'stop', 'accepted', 'call_count',
                                          'input_tokens', 'output_tokens', 'elapsed_ms')}
            rows.append(dict(arm=arm, report=path.name, **row))
            print(arm, row, flush=True)
    (folder / 'summary.json').write_text(json.dumps(rows, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plain', action='store_true', help='reproduce first, unconstrained string schema')
    compare(not parser.parse_args().plain)
