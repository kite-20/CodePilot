"""On-demand execution. Importing this module never initializes a database or contacts services."""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
from contextlib import closing

from cases import ROOT
from m5.archive import TITLES, STRATEGY, project

HOME = ROOT / '.codepilot' / 'm5'
FLOOR = 5 * 1024**3
GLOBAL = '0' * 32


class Unavailable(Exception):
    pass


def check_space():
    if shutil.disk_usage(ROOT).free < FLOOR:
        raise Unavailable('磁盘可用空间不足 5 GiB，仅开放历史回放。')


def preflight():
    check_space()
    from m2 import ollama, sandbox
    from m44.run import CONFIG, version
    if version() != STRATEGY:
        raise Unavailable('策略版本与验收基线不一致。')
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith('DOCKER_')}
    try:
        # Local inspection only, not a pull or a container launch.
        result = subprocess.run(['docker','--host',sandbox.HOST,'image','inspect','--format','{{.Id}}',sandbox.IMAGE],
                                env=env, capture_output=True, timeout=3)
    except subprocess.TimeoutExpired:
        raise Unavailable('Docker 引擎 3 秒内未响应，已停止检查。') from None
    except OSError:
        raise Unavailable('无法访问本地 Docker。') from None
    if result.returncode or result.stdout.strip() != sandbox.IMAGE.encode():
        raise Unavailable('本地引擎或指定的隔离镜像不可用。')
    if not shutil.which('java') or not shutil.which('javac'):
        raise Unavailable('未找到本地 Java 开发工具。')
    try:
        ollama.check_local(CONFIG['model'], time.monotonic()+3)
    except (ollama.ModelError, TimeoutError):
        raise Unavailable('本地 Ollama 或已审核的 Qwen2 模型不可用。') from None


def validate(body):
    if not isinstance(body,dict) or set(body) != {'task','arm','request'}:
        raise ValueError('invalid fields')
    if (not isinstance(body['task'],str) or body['task'] not in TITLES or body['arm'] not in ('C','D')
            or not isinstance(body['request'],str) or not re.fullmatch('[a-f0-9]{32}',body['request'])):
        raise ValueError('invalid selection')


class Live:
    def __init__(self, folder=HOME):
        self.folder = folder
        self.lock = threading.Lock()
        self.active = None
        self.ready_until = 0
        self.stopped = set()

    def check(self):
        with self.lock:
            if self.active:
                raise Unavailable('已有任务运行中。')
            self.ready_until = 0
            preflight()
            self.ready_until = time.monotonic()+60

    def _read(self, tid=None):
        path = self.folder/'tasks.sqlite3'
        if not path.is_file():
            return None
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
            db.execute('BEGIN')
            if tid:
                row = db.execute('SELECT snapshot FROM tasks WHERE id=?',(tid,)).fetchone()
            else:
                row = db.execute('SELECT snapshot FROM tasks ORDER BY rowid DESC LIMIT 1').fetchone()
            if not row:
                return None
            t = json.loads(row[0])
            t['events'] = [json.loads(e[0]) for e in db.execute(
                'SELECT event FROM events WHERE id=? ORDER BY seq',(t['task_id'],))]
            return t

    def status(self, tid=None):
        with self.lock:
            t = self._read(tid)
            if not t:
                return None
            view = project(t,live=True)
            view['running'] = self.active == t['task_id']
            view['recoverable'] = not view['running'] and view['status']=='active'
            view['worker_error'] = t['task_id'] in self.stopped
            return view

    def start(self, body, resume=False):
        if not resume:
            validate(body)
        elif not isinstance(body,dict) or set(body)!={'id'} or not re.fullmatch('[a-f0-9]{32}',str(body['id'])):
            raise ValueError('invalid id')
        with self.lock:
            check_space()
            from m3.store import Busy, TERMINAL
            from m43.probe import Ledger
            from m44.run import register, previous, version
            if not resume and (self.folder/'tasks.sqlite3').is_file():
                with closing(sqlite3.connect((self.folder/'tasks.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
                    row=db.execute('SELECT id FROM tasks WHERE json_extract(snapshot,\'$.submission\')=?',
                                   (body['request'],)).fetchone()
                if row:
                    existing=self._read(row[0])
                    if (existing['fixture'],existing['arm'])!=(body['task'],body['arm']):
                        raise ValueError('idempotency conflict')
                    return row[0]
            if self.active or time.monotonic() >= self.ready_until:
                raise Unavailable('请先检查环境，并确认没有其他运行中的任务。')
            self.ready_until = 0
            preflight()
            store = Ledger(self.folder)
            # Serialize admission across local servers; unfinished tasks also block new submissions.
            try:
                with store.owner(GLOBAL):
                    latest = self._read()
                    if resume:
                        if not latest or latest['task_id']!=body['id'] or latest['state'] in TERMINAL:
                            raise Unavailable('此任务不可恢复。')
                        name,arm=latest['fixture'],latest['arm']
                        if name not in TITLES or arm not in ('C','D') or latest['strategy']!=STRATEGY:
                            raise Unavailable('检查点版本或任务范围不符。')
                    else:
                        if latest and latest['state'] not in TERMINAL:
                            raise Unavailable('请先处理未结束的任务。')
                        name,arm=body['task'],body['arm']
                    tasks=register()
                    meta=tasks[name]
                    check_space()
                    if resume:
                        tid=body['id']
                    else:
                        class Tagged:
                            def create(self, data):
                                return store.create(dict(data,submission=body['request']))
                        tid=previous.new(Tagged(),name,arm,0,meta,STRATEGY)
                    self.active=tid
                    self.stopped.discard(tid)
                    thread=threading.Thread(target=self._execute,args=(store,tid,arm,meta,version),daemon=True)
                    try:
                        thread.start()
                    except RuntimeError:
                        self.active=None
                        self.stopped.add(tid)
                        raise
                    return tid
            except Busy:
                raise Unavailable('其他进程正在提交任务。') from None

    def _execute(self,store,tid,arm,meta,current):
        from m44.trial import Trial

        def guard(state):
            if state != 'INTERRUPTED' and shutil.disk_usage(ROOT).free < FLOOR:
                raise KeyboardInterrupt  # M3 persists INTERRUPTED; never dispatch the next operation.
        try:
            check_space()
            Trial(store,arm,STRATEGY,current,spec=meta['spec'],expr=meta['expr'],on_checkpoint=guard).run(tid)
        except Exception:
            # Never substitute a replay or return exception text (which may contain local paths).
            self.stopped.add(tid)
        finally:
            with self.lock:
                self.active=None
