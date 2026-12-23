# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the isolated endurance launcher without starting a desktop or a process."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import axismeld_tool_endurance as endurance


class EnduranceLauncherTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.out = root / 'output'
        binary = root / 'not-executable'
        binary.write_bytes(b'test only')
        self.enterContext(patch.object(sys, 'argv', ['test', '--blender', str(binary), '--output',
                                                     str(self.out), '--seconds', '1', '--min-rounds', '2']))
        self.enterContext(patch.object(sys, 'platform', 'win32'))
        self.window = self.enterContext(patch('axismeld_monitor_runner.run_private', side_effect=self.replay))
        self.background = self.enterContext(patch('subprocess.run', side_effect=self.reopen))
        self.console = self.enterContext(redirect_stdout(io.StringIO()))
        self.scenario = 'normal'

    def replay(self, command, env, log, timeout):
        self.assertIn('--console-crash-handler', command)
        self.assertEqual((env['AXISMELD_MIN_ROUNDS'], env['AXISMELD_RUN_SECONDS'], timeout), ('2', '1', 201))
        if self.scenario == 'startup':
            raise OSError('No private desktop')
        self.profile = Path(env['AXISMELD_TEST_ROOT'])
        text = 'ENDURANCE_GRAPHICS 81 VULKAN 0\nENDURANCE_ROUND 1\nENDURANCE_ROUND 2\n'
        log.write_text(text, encoding='utf8')
        sample = dict(pid=81, round=1, elapsed=.6, cycleMs=600, switchMs=40, privateMiB=100, rssMiB=100,
                      handles=8, gdi=1, user=1, handoffs=3, undos=6, redos=3, cancels=1, overlaps=0)
        with (self.out / 'samples.jsonl').open('w', encoding='utf8') as stream:
            print(json.dumps(sample), file=stream)
            if self.scenario == 'timeout':
                stream.write('{"round":2,')
                raise RuntimeError('GUI timed out')
            print(json.dumps(dict(sample, round=2, elapsed=1.2)), file=stream)
        for i in (1, 2):
            (self.out / f'check-{i}.blend').touch()
        if self.scenario == 'legacy':
            (self.profile / 'blender.crash.txt').write_bytes(b'report')
        if self.scenario in ('crash', 'badlog'):
            text += '# backtrace\nnative stack\n# Python backtrace\n'
        log.write_text(text + 'ENDURANCE_COMPLETE 2\n', encoding='utf8')
        return dict(returncode=0xC0000005 if self.scenario == 'crash' else 0, foreground=0, samples=2)

    def reopen(self, command, *, stdout, stderr, check, **kwargs):
        self.assertIn('--console-crash-handler', command)
        self.assertEqual(stderr, subprocess.STDOUT)
        self.assertTrue(check)
        if self.scenario == 'reopen':
            (self.profile / 'check-1.crash.txt').write_bytes(b'partial')
            raise subprocess.TimeoutExpired(command, 120)
        name = Path(command[command.index('--python')-1]).name
        stdout.write(('REOPEN_PASS ' + name + '\n').encode())
        if self.scenario == 'late':
            stdout.write(b'# backtrace\n')

    def failure(self, scenario, error):
        self.scenario = scenario
        with self.assertRaises(error):
            endurance.launch()
        self.assertNotIn('AXISMELD_ENDURANCE_PASS', self.console.getvalue())
        self.assertFalse((self.out / 'summary.json').exists())
        self.assertFalse(list(self.out.glob('profile-*')))
        report = json.loads((self.out / 'failure.json').read_bytes())
        self.assertEqual(report['status'], 'FAIL')
        self.assertEqual(report['error'], error.__name__)
        return report

    def test_crash_exit_and_console_trace(self):
        report = self.failure('crash', SystemExit)
        self.assertEqual(report['window']['returncode'], 0xC0000005)
        self.assertIn('native stack', (self.out / report['log']).read_text())
        self.background.assert_not_called()

    def test_console_trace_even_on_zero_exit(self):
        self.failure('badlog', RuntimeError)
        self.background.assert_not_called()

    def test_file_preserved_before_profile_cleanup(self):
        report = self.failure('legacy', RuntimeError)
        self.assertEqual((self.out / report['reports'][0]).read_bytes(), b'report')
        self.background.assert_not_called()

    def test_private_timeout_partial_sample(self):
        report = self.failure('timeout', RuntimeError)
        self.assertEqual((report['pid'], report['lastCompletedRound'], report['lastStartedRound']), (81, 1, 2))
        self.assertTrue(report['incompleteSample'])

    def test_startup_error(self):
        report = self.failure('startup', OSError)
        self.assertNotIn('pid', report)
        self.assertEqual(report['lastCompletedRound'], 0)

    def test_reopen_timeout(self):
        report = self.failure('reopen', subprocess.TimeoutExpired)
        self.assertEqual((report['stage'], report['log']), ('reopen', 'check-1.log'))
        self.assertEqual((self.out / report['reports'][0]).read_bytes(), b'partial')

    def test_late_reopen_crash(self):
        report = self.failure('late', RuntimeError)
        self.assertEqual(report['stage'], 'reopen')
        self.assertEqual(self.background.call_count, 1)

    def test_normal(self):
        endurance.launch()
        report = json.loads((self.out / 'summary.json').read_bytes())
        self.assertEqual((report['status'], report['rounds'], report['copies']), ('PASS', 2, 2))
        self.assertEqual(self.background.call_count, 2)
        self.assertFalse((self.out / 'failure.json').exists())


if __name__ == '__main__':
    unittest.main()
