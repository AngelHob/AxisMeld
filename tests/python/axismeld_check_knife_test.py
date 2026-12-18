# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the serial multi-cut runner with synthetic receipts, without starting a host."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zlib
from unittest.mock import patch
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/axismeld'))
import check_knife as checks


class KnifeBatch(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.exe = root / 'app' / 'AxisMeld.exe'
        self.exe.parent.mkdir()
        self.exe.write_bytes(b'unused')
        self.script = self.exe.parent / '5.4/scripts/startup/test.py'
        self.script.parent.mkdir(parents=True)
        self.script.write_bytes(b'first')
        self.first, self.second = root / 'batch', root / 'again'
        self.flags = ['--blender', str(self.exe), '--only', 'pick-material', 'pick-object', 'pick-material']
        self.calls = []
        self.enterContext(patch.object(checks.serial.subprocess, 'run', side_effect=self.simulate))

    def simulate(self, command, **kwargs):
        def option(key):
            return command[command.index(key) + 1]
        fixtures = Path(option('--fixtures'))
        folder = Path(option('--output'))
        folder.mkdir()
        case = option('--case')
        self.calls.append(case)
        result = dict(case=case, baseline=False, binary=checks.digest(self.exe), passed=True,
                      reproduced=False, samplesChecked=11, samples=32, mismatches=[],
                      foreground=0, returncode=0, script=checks.digest(fixtures / 'axismeld_masked_pick.py'),
                      helper=checks.digest(fixtures / 'axismeld_panel_isolate_window.py'))
        (folder / 'result.json').write_text(json.dumps(result), encoding='utf8')
        (folder / 'events.log').write_text(f'MASKED_PICK_DONE {case} False\nBlender quit\n', encoding='utf8')
        samples = []
        for side, site in checks.pick.SAMPLES:
            value = checks.pick.wanted(case, side, site, False)
            samples.append(dict(stage='sample', side=side, site=site, actual=value, expected=value))
        (folder / 'diagnostics.jsonl').write_text('\n'.join(map(json.dumps, samples)), encoding='utf8')

        def chunk(tag, data):
            return len(data).to_bytes(4) + tag + data + zlib.crc32(tag + data).to_bytes(4)

        image = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', b'\0\0\0\1' * 2 + b'\10\2\0\0\0') +
                 chunk(b'IDAT', zlib.compress(bytes(4))) + chunk(b'IEND', b''))
        for name in ('isolated.png', 'restored.png'):
            (folder / name).write_bytes(image)
        return SimpleNamespace(returncode=0)

    def batch(self, again=False):
        flags = (['--output', str(self.second), '--reuse', str(self.first)]
                 if again else ['--output', str(self.first)])
        return checks.run(checks.parse(self.flags + flags))

    def test_plan(self):
        self.assertEqual(len(checks.CHECKS), 42)
        self.assertEqual(len(set(checks.CHECKS.values())), 42)
        self.assertCountEqual(checks.GROUPS['window-safety'], (
            'occupied-layout', 'repeat-guard', 'rejected-fresh', 'rejected-cached'))
        self.assertCountEqual([k for group in checks.GROUPS.values() for k in group], checks.CHECKS)
        self.assertEqual(set(checks.parse(['--list']).plan), set(checks.CHECKS))
        self.assertEqual(len(checks.parse(['--blender', 'a.exe', '--output', 'x']).plan), 4)
        for name, (module, *flags) in checks.CHECKS.items():
            self.assertTrue((ROOT / f'tests/python/axismeld_{module}.py').is_file(), name)
            self.assertNotIn('--baseline', flags)
        self.assertEqual(self.calls, [])

    def test_reuse(self):
        self.assertTrue(self.batch() and self.batch(True))
        self.assertEqual(self.calls, ['material', 'object'])
        report = json.loads((self.second / 'result.json').read_bytes())
        self.assertTrue(all(r['reused'] for r in report['runs']))
        self.assertEqual(report['plan'], ['pick-material', 'pick-object'])

    def test_modified_image(self):
        self.assertTrue(self.batch())
        (self.first / 'pick-material/isolated.png').write_bytes(b'changed')
        self.assertTrue(self.batch(True))
        self.assertEqual(self.calls, ['material', 'object', 'material'])

    def test_runtime_change(self):
        self.assertTrue(self.batch())
        self.script.write_bytes(b'second')
        self.assertTrue(self.batch(True))
        self.assertEqual(self.calls, ['material', 'object'] * 2)

    def test_missing_and_wrong_mode(self):
        self.assertTrue(self.batch())
        for name in ('material', 'object'):
            folder = self.first / ('pick-' + name)
            if name == 'material':
                path = folder / 'result.json'
                data = json.loads(path.read_bytes())
                data['case'] = 'object'
                path.write_text(json.dumps(data), encoding='utf8')
            else:
                (folder / 'events.log').unlink()
        self.assertTrue(self.batch(True))
        self.assertEqual(self.calls, ['material', 'object'] * 2)

    def test_hidden_sample_corruption(self):
        self.assertTrue(self.batch())
        folder = self.first / 'pick-material'
        path = folder / 'diagnostics.jsonl'
        rows = [json.loads(s) for s in path.read_text('utf8').splitlines()]
        rows[5].update(actual='PickFront', expected='PickFront')
        path.write_text('\n'.join(map(json.dumps, rows)), encoding='utf8')
        with self.assertRaisesRegex(ValueError, 'pick evidence'):
            checks.evidence('pick-material', folder, checks.serial.TESTS, checks.digest(self.exe),
                            checks.digest(checks.serial.TESTS / 'axismeld_masked_pick.py'), exe=self.exe.name)

    def test_stop_at_first_failure(self):
        with patch.object(checks.serial.subprocess, 'run', return_value=SimpleNamespace(returncode=2)) as child:
            self.assertFalse(self.batch())
            self.assertEqual(child.call_count, 1)
        report = json.loads((self.first / 'result.json').read_bytes())
        self.assertFalse(report['passed'])
        self.assertEqual(report['runs'][0]['returncode'], 2)


if __name__ == '__main__':
    unittest.main()
