# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline isolation runner tests. Never launch Blender or the acceptance scripts."""
import argparse
import ast
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/axismeld'))
import check_isolation as checks


OK = dict(passed=True, foreground=0, samples=12, returncode=0)


class Isolation(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stderr(io.StringIO()))
        self.enterContext(redirect_stdout(io.StringIO()))
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.exe = root / 'Program' / 'Test.exe'
        self.exe.parent.mkdir()
        self.exe.write_bytes(b'not an executable')
        self.output = root / 'fresh'
        self.args = ['--blender', str(self.exe), '--output', str(self.output), '--fixtures', str(fixtures)]
        self.calls = []
        self.child = self.enterContext(patch.object(checks.subprocess, 'run', side_effect=self.simulate))

    def simulate(self, cmd, **options):
        self.assertEqual(cmd[:5], [sys.executable, '-I', '-B', '-X', 'utf8'])
        path = Path(cmd[5])
        self.assertEqual(path.parent, fixtures)
        self.assertEqual(cmd[6:9], ['--blender', str(self.exe), '--output'])
        folder = Path(cmd[9])
        self.assertEqual(folder.parent, self.output)
        if self.calls:
            last = self.report()['runs'][-2]
            self.assertTrue(last['passed'] and last['name'] == self.calls[-1])
        self.calls.append(folder.name)
        folder.mkdir()
        row = dict(OK, binary=checks.digest(self.exe), script=checks.digest(path))
        self.transform(row)
        if row:
            (folder / 'result.json').write_text(json.dumps(row), encoding='utf8')
        return SimpleNamespace(returncode=0)

    def transform(self, row):
        pass

    def report(self):
        return json.loads((self.output / 'result.json').read_text('utf8'))

    def test_selection(self):
        self.assertEqual(checks.main(['--list']), 0)
        self.assertFalse(self.output.exists())
        self.assertEqual(checks.parse(self.args).plan, list(checks.QUICK))
        self.assertEqual(checks.parse(self.args + ['--all']).plan, list(checks.CHECKS))
        for bad in (['--only', 'bogus'], ['--only', 'menu', '--all']):
            with self.assertRaises(SystemExit):
                checks.parse(self.args + bad)
        self.child.assert_not_called()
        args = checks.parse(self.args + ['--only', 'partition-history', 'menu', '--only', 'partition-history'])
        self.assertTrue(checks.run(args))
        self.assertEqual(self.calls, ['partition-history', 'menu'])
        self.assertTrue(self.report()['passed'])
        with self.assertRaises(FileExistsError):
            checks.run(args)
        self.assertEqual(self.child.call_count, 2)

    def test_launcher_failure(self):
        def fail(*args, **kwargs):
            self.simulate(*args, **kwargs)
            return SimpleNamespace(returncode=7)

        self.child.side_effect = fail
        self.assertFalse(checks.run(checks.parse(self.args + ['--only', 'menu', 'partition-members'])))
        self.assertEqual(self.calls, ['menu'])
        self.assertEqual(self.report()['runs'][0]['returncode'], 7)
        self.assertFalse(self.report()['passed'])
        self.assertTrue((self.output / 'menu/result.json').is_file())

    def test_invalid_receipts_stop(self):
        for i, bad in enumerate([None, {'passed': 1}, {'passed': False}, {'binary': 'wrong'}, {'script': 'wrong'},
                                 {'foreground': 1}, {'samples': 0}, {'returncode': 1}, {'samples': True}]):
            with self.subTest(bad=bad):
                self.calls.clear()
                self.output = self.exe.parent.parent / str(i)
                self.transform = lambda row: row.clear() if bad is None else row.update(bad)
                args = checks.parse([*self.args, '--only', 'menu', 'partition-members'])
                args.output = self.output
                self.assertFalse(checks.run(args))
                self.assertEqual(self.calls, ['menu'])
                self.assertIn('error', self.report()['runs'][0])
                self.assertFalse(self.report()['passed'])

    def test_nested_and_roles(self):
        def check(name, **fields):
            checks.verify(name, dict(OK, binary='exe', script='script', **fields), 'exe', 'script')

        check('directories-data-shared', shared=True, stages={'save': OK, 'reload': OK})
        check('reopen', stages={'save': OK, 'reopen': OK})
        check('separate-selected', candidate_passed=True, cases={'selected': dict(OK, matched=True)})
        check('partition-object-loose', cases={'loose': OK})
        check('loopcut-members', runs={k: dict(OK, blend='same') for k in ('save', 'reopen')})
        check('cache', cases={'loop': OK, 'skin': OK})
        check('materials-vk', requested='vulkan', backend='vulkan')
        check('knife-control', case='through', control=True)
        for name, fields in [
                ('reopen', dict(stages={'save': OK})),
                ('loopcut-members', dict(runs={'save': dict(OK, blend='a'), 'reopen': dict(OK, blend='b')})),
                ('cache', dict(cases={'loop': OK, 'skin': dict(OK, foreground=1)})),
                ('directories-window-shared', dict(shared=False, stages={'window': OK})),
                ('loopcut', dict(candidate_passed=False)),
                ('materials-vk', dict(requested='vulkan', backend='opengl')),
                ('knife-control', dict(case='through', control=False)),
                ('partition-shared-linked', dict(owner='source'))]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                check(name, **fields)
        with self.assertRaises(ValueError):
            json.loads('{"passed":false,"passed":true}', object_pairs_hook=checks.unique)

    def test_checkout_contract(self):
        # Parse the static CLI without importing modules that auto-launch outside bpy.
        self.assertEqual(len(checks.CHECKS), 41)
        self.assertEqual(len({spec[0] for spec in checks.CHECKS.values()}), 25)
        for name, (module, *flags) in checks.CHECKS.items():
            with self.subTest(name=name):
                source = (fixtures / ('axismeld_' + module + '.py')).read_text('utf-8-sig')
                tree = ast.parse(source)
                self.assertIn('result.json', source)
                self.assertIn('run_private(', source)
                self.assertIn('isolated_environment(', source)
                self.assertNotIn('--baseline', flags)
                self.assertNotIn('--observe', flags)
                if '--shared' in flags:
                    self.assertEqual(module, 'face_bookmark_directories')
                    self.assertIn(flags[1], ('data', 'window'))
                opts = {'--blender', '--output', *(flag for flag in flags if flag.startswith('--'))}
                constants = {s.targets[0].id: s.value for s in tree.body if isinstance(s, ast.Assign)
                             and isinstance(s.targets[0], ast.Name)}

                def choices(node):
                    if isinstance(node, ast.Name):
                        return choices(constants[node.id])
                    if isinstance(node, ast.Dict):
                        return [ast.literal_eval(k) for k in node.keys]
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'dict':
                        return [kw.arg for kw in node.keywords]
                    values = []
                    for item in node.elts:
                        if isinstance(item, ast.Starred):
                            values.extend(choices(item.value))
                        else:
                            values.append(ast.literal_eval(item))
                    return values

                known = set()
                for call in ast.walk(tree):
                    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                            and call.func.attr == 'add_argument'):
                        continue
                    option = ast.literal_eval(call.args[0])
                    known.add(option)
                    for kw in call.keywords:
                        if kw.arg == 'required' and ast.literal_eval(kw.value):
                            self.assertIn(option, opts)
                        if kw.arg == 'choices' and option in opts:
                            self.assertIn(flags[flags.index(option)+1], choices(kw.value))
                self.assertLessEqual(opts, known)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--fixtures', type=Path, default=checks.TESTS)
    args, rest = parser.parse_known_args()
    fixtures = args.fixtures.resolve(strict=True)
    unittest.main(argv=[sys.argv[0], *rest])
