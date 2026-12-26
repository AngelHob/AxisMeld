# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""No app, process creation, or changes to the installed interpreter."""
from importlib.util import cache_from_source
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import contextlib
import io
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import cad_shelf_cache as cache


class ShelfCacheTest(unittest.TestCase):
    def setUp(self):
        stage = TemporaryDirectory()
        self.addCleanup(stage.cleanup)
        home = Path(stage.name).resolve()
        self.exe = home / 'AxisMeld.exe'
        self.exe.touch()
        self.prefix = home / '5.4/python'
        self.package = self.prefix / 'lib/site-packages/axismeld_nurbs'
        self.package.mkdir(parents=True)
        self.init = self.package / '__init__.py'
        self.init.touch()
        (self.prefix / 'bin').mkdir()
        (self.prefix / 'bin/python.exe').touch()
        self.cache = cache.ShelfCache()
        self.timers = Mock()
        self.args = self.exe, self.prefix, self.package, self.timers

    def test_distributed_paths_only_and_skip_existing(self):
        self.assertIsNone(cache._command(self.exe, self.prefix, self.init.parent.parent))
        other = self.package / 'unrelated.exe'
        other.touch()
        self.assertIsNone(cache._command(other, self.prefix, self.package))
        with patch.object(cache.os, 'access', return_value=False):
            self.assertIsNone(cache._command(*self.args[:3]))
        command = cache._command(*self.args[:3])
        self.assertEqual(command[1:5], ['-I', '-S', '-m', 'compileall'])
        self.assertEqual(command[-3:], ['-e', str(self.package), str(self.package)])
        pyc = Path(cache_from_source(str(self.init)))
        pyc.parent.mkdir()
        pyc.touch()
        self.assertIsNone(cache._command(*self.args[:3]))

    def prepare(self, *, skip=False, error=None):
        system = SimpleNamespace(platform='win32', dont_write_bytecode=skip, stderr=sys.stderr)
        with (patch.object(cache, 'sys', system),
              patch.object(cache.subprocess, 'CREATE_NO_WINDOW', 1, create=True),
              patch.object(cache.subprocess, 'Popen', side_effect=error) as launch):
            self.cache.prepare(*self.args)
            self.cache.prepare(*self.args)
        return launch

    def test_protected_and_unavailable(self):
        self.prepare(skip=True).assert_not_called()
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.prepare(error=PermissionError('denied')).assert_called_once()
        self.assertIn('denied', errors.getvalue())
        self.assertIsNone(self.cache.process)
        self.timers.register.assert_not_called()

    def test_exit_and_unload(self):
        launch = self.prepare()
        launch.assert_called_once()
        process = launch.return_value
        process.poll.return_value = None
        timer = self.timers.register.call_args.args[0]
        self.assertGreater(timer(), 0)
        self.cache.close(self.timers)
        self.timers.unregister.assert_called_once_with(timer)
        process.terminate.assert_called_once()
        process.wait.assert_called_once()
        self.cache.close(self.timers)
        process.terminate.assert_called_once()

    def test_bad_exit_recovers(self):
        process = self.prepare().return_value
        process.poll.return_value = 1
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertIsNone(self.cache._poll())
        self.assertIn('exited with 1', errors.getvalue())
        self.assertIsNone(self.cache.process)
        process.terminate.assert_not_called()

    def test_timeout_stops_only_child(self):
        process = self.prepare().return_value
        process.poll.return_value = None
        with patch.object(cache, 'monotonic', return_value=self.cache.deadline), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertIsNone(self.cache._poll())
        self.assertIn('timed out', errors.getvalue())
        process.terminate.assert_called_once()
        self.assertIsNone(self.cache.process)


if __name__ == '__main__':
    unittest.main()
