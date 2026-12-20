"""M3 single-worker task CLI. JSON on stdout, progress/task identity on stderr."""
import argparse
import json
import sqlite3
import sys

from cases import FIXTURES
from m2.ollama import MODELS, ModelError
from m3.policy import Limits, Stale, create
from m3.store import Busy, Store, TERMINAL, now_ms
from m3.worker import Worker


def summary(task):
    keys = ('task_id', 'fixture', 'provider', 'state', 'resume_from', 'rev', 'accepted', 'accepted_attempt',
            'limits', 'usage', 'elapsed_ms', 'reason', 'error', 'budget')
    result = {key: task[key] for key in keys if key in task}
    if task['state'] not in TERMINAL and 'started_ms' in task:
        result['elapsed_ms'] = max(task['elapsed_ms'], now_ms() - task['started_ms'])
    if task['attempts']:
        result['last_failure'] = task['attempts'][-1].get('failure')
    return result


def status(store, tid):
    try:
        with store.owner(tid):
            data = summary(store.read(tid))
            data['worker_active'] = False
            if data['state'] not in TERMINAL | {'CREATED', 'INTERRUPTED'}:
                data.update(resume_from=data['state'], state='INTERRUPTED')
    except Busy:
        data = summary(store.read(tid))
        data['worker_active'] = True
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for cmd in ('create', 'run', 'resume', 'status', 'trace', 'report'):
        p = sub.add_parser(cmd)
        if cmd in ('create', 'run'):
            p.add_argument('fixture', choices=sorted(FIXTURES))
            p.add_argument('--provider', choices=['offline_rules', *MODELS], default='offline_rules')
            for key, value in vars(Limits()).items():
                p.add_argument('--' + key, type=int, default=value)
        else:
            p.add_argument('task_id')
        if cmd in ('run', 'resume'):
            p.add_argument('--pause-after', choices=['LOCATED', 'PROPOSED', 'VALIDATED', 'READY', 'VERIFIED', 'FEEDBACK'])
    args = parser.parse_args()
    store = Store()
    if args.command in ('run', 'create'):
        tid = create(store, args.fixture, args.provider, Limits(**{k: getattr(args, k) for k in vars(Limits())}))
    else:
        tid = args.task_id
    if args.command in ('run', 'resume'):
        print('task_id:', tid, file=sys.stderr, flush=True)

        def pause(state):
            if state == args.pause_after:
                raise KeyboardInterrupt

        result = summary(Worker(store, on_checkpoint=pause).run(tid))
    elif args.command in ('status', 'create'):
        result = status(store, tid)
    else:
        result = store.read(tid, events=True)
        if args.command == 'trace':
            result = result['events']
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.command in ('run', 'resume') and not result['accepted']:
        return 3 if result['state'] == 'INTERRUPTED' else 1
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        sys.exit(main())
    except (Busy, Stale, ModelError, ValueError, OSError, sqlite3.Error) as exc:
        print(json.dumps({'error': type(exc).__name__, 'detail': str(exc)}, ensure_ascii=False))
        sys.exit(4 if isinstance(exc, Busy) else 2)
