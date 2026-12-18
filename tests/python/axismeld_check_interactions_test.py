# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline routing checks for selected interactions. No window or executable is used."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/axismeld'))
import check_interactions as checks


def lasso():
    empty = dict(POINT=[], EDGE=[], FACE=[])
    full = dict(POINT=list(range(24)), EDGE=list(range(37)), FACE=list(range(14)))
    for label, points, tool, active, undo in (
            ('line', [[x, 0] for x in range(5)], 'move', full, empty),
            ('triangle', [[0, 0], [1, 0], [2, 0], [1, 1], [0, 0]], 'rotate', dict(empty, POINT=[11]), empty)):
        for stage in ('drag', 'key', 'release', 'undo'):
            drag = stage == 'drag'
            selection = undo if stage == 'undo' or (drag and label == 'triangle') else active
            yield dict(mode='candidate', stage=label+'-'+stage, points=points, actual=selection, expected=selection,
                       modal=['VIEW3D_OT_select_lasso'] if drag else [], tool='builtin.'+('select_box' if drag else tool))


def late():
    common = dict(stereo=False, bounds=[0, 0, 400, 400], editors=['VIEW_3D'])
    original = dict(common, labels=['Original'], window=1, screen=10, workspace='General')
    old = dict(original, screen=11, workspace='Modeling')
    saved = dict(old, labels=['Opened after activation'], window=2, screen=12)
    for stage, children in zip('original activated opened settled general modeling'.split(),
                               ([original], [old], [old, saved], [saved], [original], [saved]), strict=True):
        yield dict(stage=stage, children=children, pending=stage in ('activated', 'opened'),
                   main=dict(common, workspace=children[0]['workspace'], screen=children[0]['workspace']))


class Routing(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.tests = self.root / 'fixtures'
        self.tests.mkdir()
        for name in ('monitor_runner', 'test_environment', 'handoff_lasso', 'workspace_late_window',
                     'isolate_loop_events', 'panel_isolate_window'):
            (self.tests / f'axismeld_{name}.py').write_bytes(name.encode())
        self.exe = self.root / 'app/AxisMeld.exe'
        runtime = self.exe.parent / '5.4/scripts/init.py'
        runtime.parent.mkdir(parents=True)
        runtime.write_bytes(b'fixture')
        self.exe.write_bytes(b'unused')
        self.flags = ['--blender', str(self.exe), '--fixtures', str(self.tests)]
        self.calls = []
        self.fail = None
        self.enterContext(patch.object(checks.sys, 'platform', 'win32'))
        self.enterContext(patch.object(checks.serial, 'exclusive', nullcontext))
        self.enterContext(patch.object(checks.serial.subprocess, 'run', side_effect=self.simulate))

    def simulate(self, command, **kwargs):
        folder = Path(command[command.index('--output') + 1])
        key = folder.name
        self.calls.append(key)
        if self.fail == key:
            return SimpleNamespace(returncode=2)
        folder.mkdir()
        rows = list(lasso() if key == 'lasso' else late())
        report = dict(mode='candidate', passed=True, returncode=0, foreground=0, samples=3,
                      binary=checks.digest(self.exe), script=checks.digest(Path(command[5])))
        if key == 'lasso':
            report.update(candidate_passed=True, baseline_reproduced=False, helpers={
                name: checks.digest(self.tests / f'axismeld_{name}.py')
                for name in ('panel_isolate_window', 'isolate_loop_events')})
            marker = 'LASSO_HANDOFF_OK candidate'
        else:
            report.update(reproduced=False, stages=[r['stage'] for r in rows])
            marker = 'LATE_WINDOW_OK candidate'
        (folder / 'events.log').write_text(marker+'\nBlender quit\n', encoding='utf8')
        (folder / 'states.jsonl').write_text('\n'.join(map(json.dumps, rows)), encoding='utf8')
        (folder / 'result.json').write_text(json.dumps(report), encoding='utf8')
        return SimpleNamespace(returncode=0)

    def launch(self, name, *keys, previous=None, code=0):
        output = self.root / name
        args = self.flags + ['--output', str(output)]
        if keys:
            args.extend(['--only', *keys])
        if previous:
            args.extend(['--reuse', str(previous)])
        self.assertEqual(checks.main(args), code)
        return output

    def audit(self, folder, *keys, code=0):
        args = ['audit', '--batch', str(folder), *self.flags]
        if keys:
            args.extend(['--only', *keys])
        def snapshot():
            return {p: checks.digest(p) for p in self.root.rglob('*') if p.is_file()}
        before = snapshot()
        with patch.object(checks.serial, 'run', side_effect=AssertionError('audit launched runner')):
            self.assertEqual(checks.main(args), code)
        self.assertEqual(snapshot(), before)

    def test_selection(self):
        self.assertEqual(len(checks.CHECKS), 18)
        self.assertCountEqual([k for group in checks.GROUPS.values() for k in group], checks.CHECKS)
        self.assertFalse(self.launch('empty', code=1).exists())
        first = self.launch('first', 'lasso', 'late', 'lasso')
        self.audit(first)
        self.assertEqual(self.calls, ['lasso', 'late'])
        (self.tests / 'axismeld_isolate_loop_events.py').write_bytes(b'changed')
        self.audit(first, 'lasso', code=1)
        self.audit(first, 'late')
        second = self.launch('second', 'late', previous=first)
        self.audit(second)
        self.assertEqual(self.calls, ['lasso', 'late'])
        third = self.launch('third', 'late', 'lasso', previous=first)
        rows = json.loads((third / 'result.json').read_bytes())['runs']
        self.assertEqual([(r['name'], r['reused']) for r in rows], [('late', True), ('lasso', False)])
        self.assertEqual(rows[0]['source'], str(first / 'late'))
        self.assertEqual(self.calls, ['lasso', 'late', 'lasso'])
        self.audit(third)

    def test_changed_bytes(self):
        first = self.launch('first', 'late', 'lasso')
        (first / 'late.log').write_bytes(b'different launcher output')
        self.audit(first, code=1)
        self.audit(first, 'lasso')
        second = self.launch('second', 'late', previous=first)
        self.audit(second)
        with (second / 'late/states.jsonl').open('ab') as stream:
            stream.write(b' ')
        self.audit(second, code=1)
        self.assertEqual(self.calls, ['late', 'lasso', 'late'])

    def test_partial_and_duplicate(self):
        self.fail = 'late'
        first = self.launch('first', 'lasso', 'late', code=1)
        self.audit(first, code=1)
        self.audit(first, 'late', code=1)
        self.audit(first, 'lasso')
        self.fail = None
        self.audit(self.launch('second', 'lasso', 'late', previous=first))
        self.assertEqual(self.calls, ['lasso', 'late', 'late'])
        path = first / 'result.json'
        batch = json.loads(path.read_bytes())
        batch['runs'].append(batch['runs'][0])
        path.write_text(json.dumps(batch), encoding='utf8')
        self.audit(first, 'lasso', code=1)
        self.assertFalse(self.launch('duplicate', 'lasso', previous=first, code=1).exists())
        self.assertEqual(self.calls, ['lasso', 'late', 'late'])


if __name__ == '__main__':
    unittest.main()
