"""One durable worker per task. External operations never run in the checkpoint transaction."""
import copy
import json
import subprocess
import time
from dataclasses import replace

from cases import digest
from locate import diagnose
from m2 import ollama
from m2.judge import Judge
from m2.patch import apply
from m2.provider import OfflineRules, context
from m2.sandbox import SandboxError
from m3.policy import Budget, Stale, admit, reserve, settle, snapshot, verdict
from m3.store import TERMINAL, now_ms
from repair import feedback


class Worker:
    def __init__(self, store, *, on_checkpoint=None):
        self.store = store
        self.on_checkpoint = on_checkpoint
        self.judge = None

    def tick(self):
        t = self.t
        t['elapsed_ms'] = max(t['elapsed_ms'], now_ms() - t['started_ms'],
                              self.offset + (time.monotonic_ns() - self.origin) // 1_000_000)
        return t['limits']['seconds'] - t['elapsed_ms'] / 1000

    def allowance(self):
        left = self.tick()
        if left <= 0:
            raise Budget('seconds')
        return min(left, self.t['limits']['operation'])

    def move(self, dest, event, **detail):
        self.tick()
        self.store.save(self.t, dest, event, **detail)
        if self.on_checkpoint and dest not in TERMINAL:
            self.on_checkpoint(dest)

    def stop(self, reason, state='FAILED', **detail):
        self.t.update(reason=reason, accepted=False, **detail)
        self.move(state, reason, **detail)

    def check_version(self):
        t = self.t
        try:
            case, versions = snapshot(t['fixture'], t['provider'], t['limits'])
        except (OSError, ValueError, LookupError, TypeError) as exc:
            raise Stale('inputs unreadable or no longer approved') from exc
        if (versions != t['versions'] or case.problem != t['problem'] or case.failure != t['failure']):
            raise Stale('snapshot changed')
        self.case = case

    def checked_patch(self):
        a = self.t['attempts'][-1]
        req = self.request()
        if self.t['provider'] != 'offline_rules':
            _, bound = ollama.parse_answer(a['call']['response'], req)
            if bound != a['raw']:
                raise Stale('model proposal differs')
        change = apply(self.case, req, a['raw'])
        if (a['proposal_sha256'] != digest(a['raw']) or change.filename != a['file']
                or change.diff != a['diff'] or digest(change.updated) != a['updated']):
            raise Stale('candidate digest differs')
        return change

    def check_model(self, timeout):
        deadline = time.monotonic() + timeout
        try:
            ollama.check_local(self.t['provider'], deadline)
        except ollama.ModelError as exc:
            if 'digest changed' in str(exc):
                raise Stale('installed model changed') from exc
            raise
        version = ollama.local_api('version', min(5, ollama.remaining(deadline))).get('version')
        if version != self.t['server_version']:
            raise Stale('Ollama version changed')

    def run(self, tid):
        with self.store.owner(tid):
            t = self.t = self.store.read(tid)
            self.judge = None
            if t['state'] in TERMINAL:
                # Do not rewrite accepted history or spend a new generation budget.
                if t['accepted']:
                    self.check_version()
                    self.checked_patch()
                    if verdict(t) != 'accepted':
                        raise Stale('inconsistent accepted checkpoint')
                    if t['provider'] != 'offline_rules':
                        self.check_model(5)
                return t
            t.setdefault('started_ms', now_ms())
            self.offset = max(t['elapsed_ms'], now_ms() - t['started_ms'])
            self.origin = time.monotonic_ns()
            try:
                if t['state'] not in ('CREATED', 'INTERRUPTED'):
                    self.move('INTERRUPTED', 'owner_lost')
                if t['state'] == 'INTERRUPTED':
                    src = t['resume_from']
                    # A CALLING checkpoint cannot prove whether the server completed a request.
                    if src == 'VERIFYING':
                        t['usage']['verifications'] += 1
                    self.move(src, 'resume', reused_attempts=len(t['attempts']))
                    if src == 'CALLING':
                        self.stop('model_outcome_unknown', 'UNCERTAIN')
                        return t
                    self.allowance()
                    self.check_version()
                    if 'server_version' in t:
                        self.check_model(self.allowance())
                while t['state'] not in TERMINAL:
                    if t['usage']['charged_tokens'] > t['limits']['tokens']:
                        raise Budget('tokens')
                    self.allowance()
                    self.check_version()
                    self.step()
            except KeyboardInterrupt:
                # Drop uncommitted in-memory mutations, including any partial response.
                t = self.t = self.store.read(tid)
                t.setdefault('started_ms', now_ms())
                if t['state'] not in TERMINAL | {'INTERRUPTED'}:
                    self.move('INTERRUPTED', 'keyboard_interrupt')
            except Stale as exc:
                self.stop('version_invalid', 'STALE', error=str(exc))
            except Budget as exc:
                self.stop('budget_exhausted', budget=str(exc))
            except (TimeoutError, subprocess.TimeoutExpired):
                if t['state'] == 'CALLING':
                    self.stop('model_outcome_unknown', 'UNCERTAIN', error='timeout')
                elif self.tick() <= 0:
                    self.stop('budget_exhausted', budget='seconds')
                else:
                    self.stop('timeout')
            except ollama.ModelError as exc:
                if t['state'] == 'CALLING':
                    self.stop('model_outcome_unknown', 'UNCERTAIN', error=str(exc))
                else:
                    self.stop('model_unavailable', error=str(exc))
            except (SandboxError, OSError, subprocess.SubprocessError) as exc:
                self.stop('environment_error', error=str(exc)[:300])
            except (ValueError, KeyError) as exc:
                self.stop('invalid_evidence', error=str(exc)[:300])
            return t

    def step(self):
        t = self.t
        state = t['state']
        if state == 'CREATED':
            self.move('LOCATING', 'locate_start')
        elif state == 'LOCATING':
            try:
                t['location'] = diagnose(self.case, timeout=min(25, self.allowance()))
            except RuntimeError as exc:
                return self.stop('environment_error', error=str(exc)[:300])
            if not t['location']['candidates']:
                return self.stop('insufficient_evidence')
            self.move('LOCATED', 'location_saved')
        elif state in ('LOCATED', 'RETRY'):
            admit(t)
            t['usage']['attempts'] += 1
            t['attempts'].append({'number': t['usage']['attempts']})
            self.move('PROPOSING', 'attempt_started')
        elif state == 'PROPOSING':
            self.propose()
        elif state == 'PROPOSED':
            self.validate()
        elif state == 'VALIDATED':
            if 'baseline' in t:
                self.move('READY', 'baseline_reused')
            else:
                self.move('BASELINING', 'baseline_start')
        elif state == 'BASELINING':
            self.baseline()
        elif state == 'READY':
            t['usage']['verifications'] += 1
            self.move('VERIFYING', 'verification_intent')
        elif state == 'VERIFYING':
            self.verify()
        elif state == 'VERIFIED':
            self.decide()
        elif state == 'FEEDBACK':
            if t['usage']['attempts'] >= t['limits']['attempts']:
                self.stop('budget_exhausted', budget='attempts')
            else:
                self.move('RETRY', 'retry_scheduled')
        else:
            raise ValueError('unhandled checkpoint: ' + state)

    def request(self):
        return replace(context(self.case, self.t['location']), feedback=self.t.get('feedback', ''))

    def before_send(self, call, version):
        self.check_version()
        t = self.t
        if t.setdefault('server_version', version) != version:
            raise Stale('Ollama version changed')
        reserve(t['usage'])
        t['attempts'][-1]['call'] = copy.deepcopy(call)
        self.move('CALLING', 'generation_reserved', prompt_sha256=call['prompt_sha256'])

    def propose(self):
        t = self.t
        a = t['attempts'][-1]
        previous = tuple(x['raw'] for x in t['attempts'][:-1] if 'raw' in x)
        req = self.request()
        if t['provider'] == 'offline_rules':
            raw = OfflineRules().propose(req, previous, self.allowance())
        else:
            model = ollama.Ollama(t['provider'])
            try:
                raw = model.propose(req, previous, self.allowance(), before_send=self.before_send)
            except ollama.ParseError as exc:
                a['call'] = model.calls[-1]
                settle(t['usage'], a['call'])
                a['error'] = str(exc)
                return self.reject('format_error', '上次输出格式无效，请按指定 JSON 格式生成。')
            except ollama.ModelError as exc:
                if model.calls:
                    a['call'] = model.calls[-1]
                    if a['call']['received']:
                        settle(t['usage'], a['call'])
                        return self.stop('model_error', error=str(exc))
                if 'digest changed' in str(exc):
                    raise Stale('local model missing or changed') from exc
                raise
            a['call'] = model.calls[-1]
            settle(t['usage'], a['call'])
        if raw is None:
            return self.stop('no_proposal')
        a.update(raw=raw, proposal_sha256=digest(raw))
        self.move('PROPOSED', 'proposal_saved', sha256=a['proposal_sha256'])

    def reject(self, kind, notice):
        t = self.t
        a = t['attempts'][-1]
        a['failure'] = kind
        t['feedback'] = notice
        self.move('FEEDBACK', kind, public_feedback=notice)

    def validate(self):
        t = self.t
        a = t['attempts'][-1]

        def key(raw):
            obj = json.loads(raw)
            return obj['file'], obj['line'], obj['after']

        if any(key(x['raw']) == key(a['raw']) for x in t['attempts'][:-1] if 'raw' in x):
            return self.stop('repeated_patch')
        try:
            change = apply(self.case, self.request(), a['raw'])
        except (ValueError, RecursionError) as exc:
            a['error'] = str(exc)
            return self.reject('invalid_patch', '请返回一个不同于原行且合法的单行 return 语句。')
        a.update(diff=change.diff, file=change.filename, base=change.base, updated=digest(change.updated))
        if any(x.get('updated') == a['updated'] for x in t['attempts'][:-1]):
            return self.stop('repeated_patch')
        self.move('VALIDATED', 'patch_saved', sha256=a['updated'])

    def get_judge(self):
        if self.judge is None:
            self.judge = Judge(self.t['fixture'], time.monotonic() + self.allowance())
            self.t.setdefault('probes', []).append(self.judge.proof)
        self.judge.deadline = time.monotonic() + self.allowance()
        return self.judge

    def baseline(self):
        t = self.t
        result = t['baseline'] = self.get_judge().verify(job=t['task_id'] + '-base')
        self.check_version()
        if result['status'] in ('timeout', 'environment_error'):
            return self.stop(result['status'])
        if (result['status'] != 'test_failed' or result['hashes'] != t['versions']['files']
                or result['steps']['original'].get('passed') is not False
                or result['steps']['original']['output'] != t['failure']):
            return self.stop('baseline_mismatch')
        self.move('READY', 'baseline_saved')

    def verify(self):
        t = self.t
        a = t['attempts'][-1]
        change = self.checked_patch()
        judge = self.get_judge()
        result = a['verification'] = judge.verify(change, job=t['task_id'] + '-candidate')
        self.move('VERIFIED', 'verification_saved', result=result['status'])

    def decide(self):
        t = self.t
        code = verdict(t)
        if code == 'accepted':
            self.checked_patch()
            if 'server_version' in t:
                self.check_model(self.allowance())
            self.check_version()
            self.allowance()
            t.update(accepted=True, accepted_attempt=len(t['attempts']), reason='both_suites_passed')
            self.move('SUCCEEDED', 'both_suites_passed')
        elif code in ('compile_failed', 'public_failed', 'regression_failed'):
            a = t['attempts'][-1]
            self.reject(code, feedback(a['verification'], a['file']))
        else:
            self.stop(code)
