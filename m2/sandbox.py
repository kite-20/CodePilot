"""Local Docker only. No repository mount, image pulls, user-supplied commands or host fallback."""
import io
import os
import re
import subprocess
import tarfile
import tempfile
import time
import uuid

from cases import ROOT

# Locally reviewed maven:3.9-eclipse-temurin-21 image. Never run a mutable tag.
IMAGE = 'sha256:99e61abcff91a9b1333463bd8451fb18495d6eba9250ac66a338b518f8278320'
HOST = 'npipe:////./pipe/dockerDesktopLinuxEngine' if os.name == 'nt' else 'unix:///var/run/docker.sock'
FLAGS = ['--pull=never', '--rm', '-i', '--network=none', '--read-only', '--cap-drop=ALL',
         '--security-opt=no-new-privileges', '--user=65534:65534', '--cpus=1', '--memory=384m',
         '--memory-swap=384m', '--pids-limit=64', '--ulimit=nofile=256:256', '--ulimit=core=0',
         '--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=32m,mode=1777', '--workdir=/tmp',
         '--ipc=none', '--log-driver=none', '--entrypoint=/usr/bin/timeout']

# Check the *effective* limits, not just the options passed to the Docker CLI.
CHECK = r'''
set -eu
[ "$(id -u)" = 65534 ]
[ "$(ls /sys/class/net)" = lo ]
[ ! -e /var/run/docker.sock ]
[ "$(awk '$2=="/" {print substr($4,1,3)}' /proc/mounts)" = ro, ]
grep -q ' /tmp tmpfs rw,nosuid,nodev,noexec,.*size=32768k ' /proc/mounts
[ "$(cat /sys/fs/cgroup/memory.max)" = 402653184 ]
[ "$(cat /sys/fs/cgroup/memory.swap.max)" = 0 ]
[ "$(cat /sys/fs/cgroup/pids.max)" = 64 ]
[ "$(cat /sys/fs/cgroup/cpu.max)" = '100000 100000' ]
grep -Eq '^CapBnd:[[:space:]]+0+$' /proc/self/status
grep -Eq '^CapEff:[[:space:]]+0+$' /proc/self/status
grep -Eq '^NoNewPrivs:[[:space:]]+1$' /proc/self/status
grep -Eq '^Seccomp:[[:space:]]+2$' /proc/self/status
if touch /var/tmp/not-allowed 2>/dev/null; then exit 90; fi
touch /tmp/work-ok
'''
PROBE = CHECK + r'''
javac -version | grep '^javac 21\.'
command -v tar >/dev/null
command -v base64 >/dev/null
echo BOUNDARY_OK
'''


class SandboxError(RuntimeError):
    pass


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError('execution budget exhausted')
    return seconds


def bundle(sources):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w') as tar:
        for name, text in sources.items():
            if not re.fullmatch(r'[A-Za-z]+\.java', name):
                raise ValueError('invalid sandbox filename')
            data = text.encode('utf-8')
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o444
            tar.addfile(info, io.BytesIO(data))
    return stream.getvalue()


def _run(script, deadline, data=b'', *, seconds=15, job=None):
    if job is not None and not re.fullmatch(r'[0-9a-f]{32}-(base|candidate)', job):
        raise ValueError('invalid execution id')
    name = 'codepilot-m3-' + job if job else 'codepilot-m2-' + uuid.uuid4().hex
    # Do not inherit Docker contexts, remote hosts, proxy injection or registry credentials.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('DOCKER_')}
    if job:
        (ROOT / '.codepilot').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / '.codepilot' if job else ROOT) as config:
        docker = ['docker', '--config', config, '--host', HOST]
        # A dead worker's bounded container may still be running. Do not overlap it.
        if job:
            while True:
                old = subprocess.run([*docker, 'ps', '-aq', '--filter', f'name=^/{name}$'],
                                     env=env, capture_output=True, timeout=min(5, remaining(deadline)))
                if old.returncode:
                    raise SandboxError('cannot check previous container')
                if not old.stdout.strip():
                    break
                time.sleep(min(0.2, remaining(deadline)))
        command = [*docker, 'run', '--name', name, *FLAGS, IMAGE,
                   '-k', '1', str(seconds), '/bin/sh', '-c', script]
        try:
            return subprocess.run(command, input=data, capture_output=True, env=env,
                                  timeout=min(seconds + 8, remaining(deadline)))
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            # Killing a CLI is not equivalent to killing the daemon-side process.
            cleanup = subprocess.run([*docker, 'rm', '-f', name], env=env, capture_output=True, timeout=5)
            if cleanup.returncode and b'No such container' not in cleanup.stderr:
                raise SandboxError('could not confirm container cleanup: ' + name) from exc
            if isinstance(exc, KeyboardInterrupt):
                raise
            raise TimeoutError('Docker deadline reached; cleanup requested') from exc


def probe(deadline):
    result = _run(PROBE, deadline)
    lines = result.stdout.decode(errors='replace').splitlines()
    if result.returncode or len(lines) != 2 or lines[-1] != 'BOUNDARY_OK':
        detail = result.stderr.decode(errors='replace')[:240]
        raise SandboxError(f'boundary check failed (exit {result.returncode}) {detail}')
    # A real deadline test with no candidate code. Requires the in-container watchdog.
    stall = _run('sleep 4', deadline, seconds=1)
    if stall.returncode != 124:
        raise SandboxError('watchdog did not interrupt sleep')
    return {'image': IMAGE, 'compiler': lines[0], 'boundary': 'passed', 'watchdog_exit': stall.returncode,
            'flags': FLAGS}


if __name__ == '__main__':
    print(probe(time.monotonic() + 30))
