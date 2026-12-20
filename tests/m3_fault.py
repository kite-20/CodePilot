"""Fault-only child process for the M3 experiments. No substitute generations or verdicts."""
import http.client
import os
import socket
import sys
import time
from pathlib import Path

from cases import ROOT, digest
from m2 import ollama, sandbox
from m3.store import Store
from m3.worker import Worker


def fault(kind, tid):
    def checkpoint(state):
        if state == kind:
            os._exit(73)  # no exception handlers, no final checkpoint
        if kind == 'hold' and state == 'PROPOSING':
            time.sleep(3)
        if kind == 'version' and state == 'LOCATED':
            if ROOT.parent.name != '.codepilot':
                raise RuntimeError('version test requires a private fixture copy')
            path = ROOT / 'fixtures/admission/README.md'
            path.write_text(path.read_text(encoding='utf-8') + '\ninput revision changed\n', encoding='utf-8')

    if kind == 'unknown':
        real = ollama.local_api

        def interrupt(path, timeout, payload=None):
            response = real(path, timeout, payload)
            if path == 'generate':
                # Parent gets only proof the real request returned, never the response or its usage.
                print('received_sha256=' + digest(response['response']), flush=True)
                os._exit(74)
            return response
        ollama.local_api = interrupt
    if kind == 'no-docker':
        sandbox.HOST = ('npipe:////./pipe/codepilot-missing-engine' if os.name == 'nt'
                        else 'unix:///var/run/codepilot-missing-engine.sock')
    if kind == 'no-model':
        # Bind but never listen; no address outside loopback is used.
        closed = socket.socket()
        closed.bind(('127.0.0.1', 0))
        client = http.client.HTTPConnection
        http.client.HTTPConnection = lambda host, port, timeout: client('127.0.0.1', closed.getsockname()[1], timeout=timeout)
    result = Worker(Store(), on_checkpoint=checkpoint).run(tid)
    print(result['state'], result.get('reason'))


if __name__ == '__main__':
    fault(*sys.argv[1:])
