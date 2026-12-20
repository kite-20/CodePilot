"""Loopback-only structured proposals. Model text never enters a command or a path."""
import http.client
import json
import re
import socket
import threading
import time

from cases import digest
from m2.patch import unique
from m2.sandbox import remaining

MODELS = {
    'qwen2:1.5b': 'f6daf2b25194025ae2d5288f2afd041997ce48116807a3b612c1a96b09bec03a',
    'deepseek-r1:1.5b': 'e0979632db5a88d1a53884cb2a941772d10ff5d055aabaa6801c4e36f3a6c2d7',
    'qwen2:0.5b': '6f48b936a09f7743c7dd30e72fdb14cba296bc5861902e4d0c387e8fb5050b39',
}
PUBLIC = {
    'duration': '0d7e23fde7f2b454e4f2ccdb76dac0adc27ec67eaa43e7175824ecf07632a8c9',
    'humidity': 'd7678ff83c7ad7c08ccbaddf3e388d3d27c67fde3e41eaf69527c26cd761642f',
    'postage': '96d0bea84f5a3e6fda2d8cca6969539c3ec50be02038de06b282402d9d3cd921',
    'admission': '89604ed02246e48eeec5dae66216199e7e8ea62f27cfd6c11156af95d7570c8a',
}
OPTIONS = {'temperature': 0, 'seed': 42, 'num_predict': 256, 'num_ctx': 2048}
INSTRUCTION = '''你是 Java 21 修复工程师。根据业务约定和公开失败，选择一个候选方法，只修改其标出的 return 行。
返回 JSON：target 是候选编号，cause 是简短的故障原因，plan 是具体修改方案，after 是完整的一行新 Java 代码，从 return 开始，以分号结束。
保留变量名和返回类型。只用整数常量、参数、算术或比较运算，运算符两侧留空格。不要增加语句、注释、硬编码个例或重复原行。只输出 JSON。'''


class ModelError(RuntimeError):
    pass


class ParseError(ValueError):
    pass


def local_api(path, timeout, payload=None):
    # http.client does not follow redirects, discover proxy settings or auto-pull models.
    conn = http.client.HTTPConnection('127.0.0.1', 11434, timeout=timeout)
    # A socket inactivity timeout alone can be prolonged by partial reads.
    expired = threading.Event()

    def cancel():
        expired.set()
        sock = conn.sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    timer = threading.Timer(timeout, cancel)
    timer.daemon = True
    timer.start()
    try:
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        conn.request('GET' if body is None else 'POST', '/api/' + path, body,
                     {'Content-Type': 'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            raise ModelError(f'local Ollama {path} HTTP {response.status}')
        data = response.read(524289)
        if len(data) > 524288:
            raise ModelError('oversize Ollama response')
        result = json.loads(data)
        if not isinstance(result, dict) or 'error' in result:
            raise ModelError('invalid Ollama envelope')
        return result
    except TimeoutError:
        raise
    except (http.client.HTTPException, OSError, ValueError, RecursionError) as exc:
        raise ModelError('local Ollama transport: ' + type(exc).__name__) from exc
    finally:
        timer.cancel()
        conn.close()
        if expired.is_set():
            raise TimeoutError('Ollama request deadline')


def check_local(model, deadline):
    tags = local_api('tags', min(5, remaining(deadline)))
    if not isinstance(tags.get('models'), list):
        raise ModelError('invalid model inventory')
    for item in tags['models']:
        if not isinstance(item, dict) or not isinstance(item.get('details'), dict):
            continue
        if (item.get('name') == model and item.get('digest') == MODELS[model]
                and item.get('details', {}).get('format') == 'gguf' and item.get('size', 0) > 0
                and not item.get('remote_host') and not item.get('remote_model')):
            return
    raise ModelError('approved local GGUF not installed or digest changed; no pull')


def prompt(request, previous):
    data = {'业务约定': request.problem, '公开失败': request.failure,
            '候选': [{'target': i, '方法源码': t.snippet, '原行': t.before}
                   for i, t in enumerate(request.targets, 1)]}
    if previous:
        data['上次提案'] = json.loads(previous[-1])['after']
    if request.feedback:
        data['反馈'] = request.feedback
    return INSTRUCTION + '\n' + json.dumps(data, ensure_ascii=False)


def line_pattern(request):
    # Encode only syntax and types. No candidate numeric values or expected answers.
    patterns = []
    for t in request.targets:
        match = re.fullmatch(r'return ([a-zA-Z_]\w*)\s*[/<>]\s*\d+;', t.before)
        if not match:
            continue
        var = re.escape(match[1])
        if re.search(r'\bboolean\s+\w+\(', t.snippet):
            patterns.append(rf'{var} (>|<|>=|<=) [0-9]+')
        elif re.search(r'\bint\s+\w+\(', t.snippet):
            patterns.extend([rf'{var} / [0-9]+', rf'\({var} [+-] [0-9]+\) / [0-9]+',
                             rf'Math\.ceilDiv\({var}, [0-9]+\)'])
    return '^return (' + '|'.join(patterns) + ');$' if patterns else None


def schema(request, structured):
    size = len(request.targets)
    fields = {'target': {'type': 'integer', 'enum': list(range(1, size + 1))},
              'cause': {'type': 'string'}, 'plan': {'type': 'string'}, 'after': {'type': 'string'}}
    if structured and (pattern := line_pattern(request)):
        fields['after']['pattern'] = pattern
    return {'type': 'object', 'properties': fields, 'required': list(fields), 'additionalProperties': False}


def parse_answer(text, request):
    try:
        obj = json.loads(text, object_pairs_hook=unique)
    except (ValueError, TypeError, RecursionError) as exc:
        raise ParseError('invalid or duplicate JSON') from exc
    if not isinstance(obj, dict) or set(obj) != {'target', 'cause', 'plan', 'after'}:
        raise ParseError('expected target/cause/plan/after')
    if type(obj['target']) is not int or not 1 <= obj['target'] <= len(request.targets):
        raise ParseError('unknown target')
    for key in ('cause', 'plan', 'after'):
        value = obj[key]
        if not isinstance(value, str) or not value.strip() or len(value) > 400:
            raise ParseError('missing or oversized ' + key)
    target = request.targets[obj['target'] - 1]
    # Bind immutable metadata, never synthesize or fix the proposed source line.
    edit = {'file': target.file, 'line': target.line, 'base': target.base, 'before': target.before,
            'after': obj['after'], 'plan': obj['plan']}
    return obj, json.dumps(edit, ensure_ascii=False)


class Ollama:
    mode = 'ollama'

    def __init__(self, model, *, structured=True):
        self.structured = structured
        if model not in MODELS:
            raise ValueError('only approved installed Ollama models allowed')
        self.model = model
        self.calls = []
        self.version = None

    def propose(self, request, previous, timeout, *, before_send=None):
        deadline = time.monotonic() + timeout
        check_local(self.model, deadline)
        if self.version is None:
            self.version = local_api('version', min(5, remaining(deadline))).get('version')
            if not self.version:
                raise ModelError('missing local server version')
        message = prompt(request, previous)
        body = {'model': self.model, 'stream': False, 'prompt': message, 'options': OPTIONS,
                'format': schema(request, self.structured)}
        call = {'format': body['format'], 'prompt': message, 'prompt_sha256': digest(message), 'input_tokens': None,
                'output_tokens': None, 'received': False}
        if before_send is not None:
            before_send(call, self.version)
        start = time.monotonic()
        limit = remaining(deadline)
        self.calls.append(call)
        try:
            reply = local_api('generate', limit, body)
            if reply.get('model') != self.model or reply.get('remote_host') or reply.get('remote_model'):
                raise ModelError('wrong model response')
            call.update(received=True, input_tokens=reply.get('prompt_eval_count'),
                        output_tokens=reply.get('eval_count'), total_ns=reply.get('total_duration'),
                        load_ns=reply.get('load_duration'), done_reason=reply.get('done_reason'))
            text = reply.get('response')
            if not isinstance(text, str) or not reply.get('done'):
                raise ModelError('incomplete model response')
            call['response'] = text
            if reply.get('done_reason') == 'length':
                raise ParseError('generation token limit reached')
            call['proposal'], edit = parse_answer(text, request)
            return edit
        except (ModelError, ParseError, TimeoutError) as exc:
            call['failure'] = type(exc).__name__
            raise
        finally:
            call['elapsed_ms'] = round((time.monotonic() - start) * 1000)

    def metrics(self):
        def total(key):
            values = [c[key] for c in self.calls]
            return sum(values) if all(type(n) is int and n >= 0 for n in values) else None
        return {'decoding': 'typed' if self.structured else 'plain',
                'model': self.model, 'model_digest': MODELS[self.model], 'ollama_version': self.version,
                'options': OPTIONS, 'calls': self.calls, 'call_count': len(self.calls),
                'input_tokens': total('input_tokens'), 'output_tokens': total('output_tokens'),
                'model_called': any(c['received'] for c in self.calls)}
