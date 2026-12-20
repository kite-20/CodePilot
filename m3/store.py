"""Single-machine checkpoints. Each transition writes its snapshot and event atomically."""
import json
import os
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager, closing

from cases import ROOT

TERMINAL = {'SUCCEEDED', 'FAILED', 'UNCERTAIN', 'STALE'}
EDGES = {
    'CREATED': {'LOCATING'}, 'LOCATING': {'LOCATED'}, 'LOCATED': {'PROPOSING'},
    'PROPOSING': {'CALLING', 'PROPOSED'}, 'CALLING': {'PROPOSED', 'FEEDBACK', 'UNCERTAIN'},
    'PROPOSED': {'VALIDATED', 'FEEDBACK'}, 'VALIDATED': {'BASELINING', 'READY'},
    'BASELINING': {'READY'}, 'READY': {'VERIFYING'}, 'VERIFYING': {'VERIFIED'},
    'VERIFIED': {'SUCCEEDED', 'FEEDBACK'}, 'FEEDBACK': {'RETRY'}, 'RETRY': {'PROPOSING'},
}


class Busy(RuntimeError):
    pass


def now_ms():
    return time.time_ns() // 1_000_000


def encode(value):
    return json.dumps(value, separators=(',', ':'), sort_keys=True)


def legal(task, dest):
    src = task['state']
    if src in TERMINAL:
        return False
    if dest in ('FAILED', 'STALE'):
        return True
    if src == 'INTERRUPTED':
        return dest == task['resume_from']
    if src not in EDGES:
        return False
    return dest in EDGES[src] or dest == 'INTERRUPTED'


class Store:
    def __init__(self, folder=ROOT / '.codepilot'):
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder
        self.db = folder / 'tasks.sqlite3'
        with closing(self.connect()) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS tasks(
                    id TEXT PRIMARY KEY, rev INTEGER NOT NULL, state TEXT NOT NULL, snapshot TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events(
                    id TEXT REFERENCES tasks(id), seq INTEGER, event TEXT NOT NULL, PRIMARY KEY(id, seq));
            ''')

    def connect(self):
        db = sqlite3.connect(self.db, timeout=5, isolation_level=None)
        db.execute('PRAGMA synchronous=FULL')
        db.execute('PRAGMA foreign_keys=ON')
        return db

    @contextmanager
    def owner(self, tid):
        # The kernel releases the byte lock on process death. Never unlink lock files.
        if not re.fullmatch('[0-9a-f]{32}', tid):
            raise ValueError('invalid task id')
        with (self.folder / (tid + '.lock')).open('a+b') as f:
            f.seek(0)
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise Busy('another process owns this task') from exc
            yield

    def read(self, tid, *, events=False):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN')
            row = db.execute('SELECT snapshot FROM tasks WHERE id=?', (tid,)).fetchone()
            if not row:
                raise ValueError('unknown task id')
            data = json.loads(row[0])
            if events:
                data['events'] = [json.loads(x[0]) for x in db.execute(
                    'SELECT event FROM events WHERE id=? ORDER BY seq', (tid,))]
            return data

    def create(self, data):
        task = dict(data, task_id=uuid.uuid4().hex, state=None, rev=0, created_ms=now_ms(), elapsed_ms=0)
        self.save(task, 'CREATED', 'created')
        return task['task_id']

    def save(self, task, dest, event, **detail):
        src, rev, tid = task['state'], task['rev'], task['task_id']
        if not (rev == 0 and src is None and dest == 'CREATED') and not legal(task, dest):
            raise ValueError(f'illegal transition: {src} -> {dest}')
        ts = now_ms()
        next_task = dict(task, state=dest, rev=rev+1, updated_ms=ts)
        if dest == 'INTERRUPTED':
            next_task['resume_from'] = src
        elif src == 'INTERRUPTED':
            next_task.pop('resume_from', None)
        item = {'seq': rev+1, 'at_ms': ts, 'from': src, 'to': dest, 'event': event,
                'pid': os.getpid(), 'elapsed_ms': task['elapsed_ms'], 'usage': task['usage'], **detail}
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if not rev:
                db.execute('INSERT INTO tasks VALUES(?,?,?,?)', (tid, 1, dest, encode(next_task)))
            else:
                changed = db.execute('UPDATE tasks SET rev=?,state=?,snapshot=? WHERE id=? AND rev=? AND state=?',
                                     (rev+1, dest, encode(next_task), tid, rev, src))
                if changed.rowcount != 1:
                    raise Busy('checkpoint revision conflict')
            db.execute('INSERT INTO events VALUES(?,?,?)', (tid, rev+1, encode(item)))
        task.clear()
        task.update(next_task)
