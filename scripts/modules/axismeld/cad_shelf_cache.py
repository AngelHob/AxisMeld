# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Prepare the bundled CAD bytecode outside Blender's UI thread on first shelf use."""
from importlib.util import cache_from_source
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic


def _command(binary, prefix, package):
    """Only compile the application's own distribution. Never load an add-on."""
    root = Path(binary).resolve(strict=True).parent
    python = Path(prefix).resolve(strict=True)
    executable = python / 'bin' / 'python.exe'
    package = package.resolve(strict=True)
    if (python.parent.parent != root or python.name != 'python' or
            package != python / 'lib/site-packages/axismeld_nurbs' or
            not executable.is_file() or executable.resolve() != executable or
            not os.access(package, os.W_OK)):
        return None
    init = package / '__init__.py'
    if not init.is_file() or init.resolve() != init or Path(cache_from_source(str(init))).is_file():
        return None
    return [str(executable), '-I', '-S', '-m', 'compileall', '-q', '-j', '1',
            '--invalidation-mode', 'checked-hash', '-e', str(package), str(package)]


class ShelfCache:
    """At most one optional job per application session, never a dependency of ensure()."""

    def __init__(self):
        self.attempted = False
        self.process = None

    def prepare(self, binary, prefix, package, timers):
        if self.attempted or sys.dont_write_bytecode or sys.platform != 'win32':
            return
        self.attempted = True
        try:
            args = _command(binary, prefix, package)
            if args is None:
                return
            self.process = subprocess.Popen(args, cwd=prefix, stdin=subprocess.DEVNULL,
                                            creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, ValueError, RuntimeError) as exc:
            print('AxisMeld CAD cache preparation unavailable:', exc, file=sys.stderr)
            return
        # Keep a stable callable for bpy's timer identity check, including across file loads.
        self.timer = self._poll
        self.deadline = monotonic() + 60.0
        try:
            timers.register(self.timer, first_interval=.5, persistent=True)
        except Exception:
            self._terminate()
            raise

    def _poll(self):
        code = self.process.poll()
        if code is not None:
            self.process = None
            if code:
                print('AxisMeld CAD cache preparation exited with', code, file=sys.stderr)
            return None
        if monotonic() < self.deadline:
            return .5
        print('AxisMeld CAD cache preparation timed out', file=sys.stderr)
        self._terminate()
        return None

    def _terminate(self):
        process = self.process
        self.process = None
        try:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired) as exc:
            # Registration cleanup must still proceed if the short-lived worker
            # is already closing or the OS denies a termination request.
            print('AxisMeld CAD cache worker cleanup failed:', exc, file=sys.stderr)

    def close(self, timers):
        if self.process is not None:
            if timers.is_registered(self.timer):
                timers.unregister(self.timer)
            self._terminate()
