"""Seed the real acceptance fixture and identify the processes it starts."""
import inspect
import json
import os
import signal
from pathlib import Path
import subprocess
import sys
import time


def _windows_birth(pid, stop=None):
    from ctypes import POINTER, WinDLL, WinError, byref, get_last_error
    from ctypes import wintypes

    kernel = WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, POINTER(wintypes.DWORD)]
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [POINTER(wintypes.FILETIME)] * 4
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    access = 0x1000 | (1 if stop is not None else 0)
    handle = kernel.OpenProcess(access, False, pid)
    if not handle:
        if get_last_error() in (5, 87):
            return None
        raise WinError()
    try:
        status = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(handle, byref(status)):
            raise WinError()
        if status.value != 259:
            return None
        birth, exit_time, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
        if not kernel.GetProcessTimes(handle, byref(birth), byref(exit_time),
                                      byref(kernel_time), byref(user_time)):
            raise WinError()
        identity = f'{birth.dwHighDateTime:08x}{birth.dwLowDateTime:08x}'
        if identity == stop and not kernel.TerminateProcess(handle, 1):
            if kernel.GetExitCodeProcess(handle, byref(status)) and status.value == 259:
                raise WinError()
        return identity
    finally:
        kernel.CloseHandle(handle)


def _birth(pid):
    if os.name == 'nt':
        return _windows_birth(pid)
    if Path('/proc/self/stat').is_file():
        try:
            source = Path('/proc', str(pid), 'stat').read_text(encoding='utf-8', errors='replace')
        except (FileNotFoundError, ProcessLookupError):
            return None
        fields = source.rpartition(') ')[2].split()
        return None if fields[0] in ('Z', 'X') else fields[19]
    result = subprocess.run(['ps', '-o', 'lstart=', '-o', 'stat=', '-p', str(pid)],
                            capture_output=True, text=True, timeout=5)
    if not result.stdout:
        return None
    birth, state = result.stdout.strip().rsplit(maxsplit=1)
    return None if state.startswith('Z') else birth


def _owned(records):
    return any(row['birth'] is not None and _birth(row['pid']) == row['birth'] for row in records)


def _wait_owned(records):
    deadline = time.monotonic() + 90
    while _owned(records):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def _stop_owned(records):
    for record in records:
        pid, birth = record['pid'], record['birth']
        if birth is None or _birth(pid) != birth:
            continue
        if os.name == 'nt':
            _windows_birth(pid, stop=birth)
            continue
        # Retain a kernel reference while comparing identity and sending the signal.
        try:
            descriptor = os.pidfd_open(pid)
        except ProcessLookupError:
            continue
        try:
            if _birth(pid) == birth:
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
        except ProcessLookupError:
            pass
        finally:
            os.close(descriptor)
    return _wait_owned(records)


def prepare(root):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from tests.fixtures import board_finish_acceptance as fixture

    probe = fixture.PROBE_SOURCE
    anchor = "{'kind': kind, 'head': head}"
    barrier = "while not (area / 'release').exists():"
    definitions = '\n\n'.join(inspect.getsource(function).strip() for function in (_windows_birth, _birth))
    if probe.count(anchor) != 1 or probe.count(barrier) != 1 or probe.count('def observe(kind):') != 1:
        raise ValueError('The base probe changed')
    probe = probe.replace('def observe(kind):', definitions + '\n\n\ndef observe(kind):')
    probe = probe.replace("    with (area / 'runs.jsonl').open", "    birth = _birth(os.getpid())\n    with (area / 'runs.jsonl').open")
    probe = probe.replace(anchor, "{'kind': kind, 'head': head, 'pid': os.getpid(), 'birth': birth}")
    fixture.PROBE_SOURCE = probe.replace(barrier, (
        "while not (area / 'release').exists() and "
        "not (area / ('release-' + str(os.getpid()) + '-' + birth)).exists():"
    ))
    return fixture.prepare(root, False, True)


def main(argv):
    if argv[0] == '--birth':
        return _birth(int(argv[1]))
    if argv[0] == '--owns':
        return _owned(json.loads(argv[1]))
    if argv[0] == '--stop':
        return _stop_owned(json.loads(argv[1]))
    if argv[0] == '--wait':
        return _wait_owned(json.loads(argv[1]))
    return prepare(Path(argv[0]))


if __name__ == '__main__':
    print(json.dumps(main(sys.argv[1:])))
