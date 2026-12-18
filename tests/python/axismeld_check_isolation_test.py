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
        self.assertEqual(checks.parse(['--list', '--group', 'isolation']).plan, list(checks.ISOLATION))
        self.assertEqual(checks.parse(['--list', '--group', 'join']).plan, list(checks.JOIN))
        self.assertEqual(checks.parse(['--list', '--only', 'join-scale', 'menu', 'join-scale']).plan,
                         ['join-scale', 'menu'])
        for bad in (['--only', 'bogus'], ['--only', 'menu', '--all'], ['--group', 'join', '--all'],
                    ['--group', 'join', '--only', 'join-members']):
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

    def test_join_receipts(self):
        def check(name, **fields):
            checks.verify('join-' + name, dict(OK, binary='exe', script='script', **fields), 'exe', 'script')

        members = dict(mode='candidate', candidate_passed=True, failures={},
                       steps=['initial', 'split', 'joined', 'reopen'])
        history = dict(stages=['initial', 'join', 'undo', 'redo', 'undo-again', 'branch',
                               'branch-undo', 'branch-redo'], errors={})
        external = dict(OK, steps=['before', 'join', 'joined', 'reopen', 'done'], errors={}, blend='1'*64)
        runs = {k: dict(OK, status=['ERROR'], trace=[v], errors=[]) for k, v in
                [('label', 'LABEL'), ('bookmark', 'LABEL'), ('shared', 'SHARED'),
                 ('damaged', 'DATA'), ('damaged-prefix', 'DATA')]}
        for case in ('unrelated', 'tagged', 'artist'):
            runs[case] = dict(OK, status=['FINISHED'], errors=[],
                              trace=['READY', 'COMMITTED'] if case == 'tagged' else [])
        after = dict(sha256='c'*64, layers=6)
        measurement = dict(pieces=64, columns=1, joined=after, reopened=after,
                           handoff=dict(old=0, layers=0, unexpected=0, payload_bytes=0), file_sha256='0'*64)
        scale = dict(pieces=64, columns=1, measurement=measurement)
        check('members', **members)
        check('history', **history)
        check('external', cases=dict(external=external, collision=external))
        check('limits', runs=runs)
        check('scale', **scale)
        for key in measurement['handoff']:
            for value in (False, 1):
                bad = dict(measurement['handoff'], **{key: value})
                with self.subTest(key=key), self.assertRaises(ValueError):
                    check('scale', **dict(scale, measurement=dict(measurement, handoff=bad)))
        for left, right in [(6.0, 6), (6, 6.0), (5, 5)]:
            bad = dict(measurement, joined=dict(after, layers=left), reopened=dict(after, layers=right))
            with self.assertRaises(ValueError):
                check('scale', **dict(scale, measurement=bad))
        for name, fields in [
                ('members', dict(members, mode='baseline')),
                ('members', dict(members, candidate_passed=False)),
                ('members', dict(members, failures={'split': ['bad']})),
                ('history', dict(history, stages=history['stages'][:-1])),
                ('external', dict(cases={'external': external})),
                ('external', dict(cases=dict(external=external, collision=dict(external, samples=False)))),
                ('limits', dict(runs={k: v for k, v in runs.items() if k != 'damaged-prefix'})),
                ('limits', dict(runs=dict(runs, shared=runs['artist']))),
                ('limits', dict(runs=dict(runs, tagged=dict(runs['tagged'], foreground=1)))),
                ('scale', dict(scale, columns=True)),
                ('scale', dict(scale, measurement=dict(measurement, pieces=256))),
                ('scale', dict(scale, measurement=dict(measurement, reopened={'sha256': 'd'*64})))]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                check(name, **fields)

    def test_join_host_files(self):
        def supply(row):
            work = self.output / 'join-history'
            row.update(stages=['initial', 'join', 'undo', 'redo', 'undo-again', 'branch',
                               'branch-undo', 'branch-redo'], errors={})
            (work / 'events.log').write_bytes(b'JOIN_HISTORY_DONE\nBlender quit\n')
            rows = [dict(stage=step, errors=[]) for step in row['stages']]
            if self.output.name == 'partial':
                rows.pop()
            (work / 'states.jsonl').write_text('\n'.join(map(json.dumps, rows)), encoding='utf8')

        self.transform = supply
        args = checks.parse([*self.args, '--only', 'join-history'])
        self.assertTrue(checks.run(args))
        args.output = self.output = self.output.parent / 'partial'
        self.calls.clear()
        self.assertFalse(checks.run(args))
        self.assertIn('invalid host stages', self.report()['runs'][0]['error'])

    def test_chain_evidence(self):
        root = self.output
        root.mkdir()
        origin = 'a' * 32
        ids = {'A': [1, 2], 'B': [3, 4], 'D': [5, 6]}
        hashes = {}
        for name, file in [('source', 'synthetic.ma'), ('blend', 'restored.blend')]:
            (root / file).write_bytes(file.encode())
            hashes[name] = checks.digest(root / file)
        runs = {}
        for phase in ('window', 'reopen'):
            (root / phase).mkdir()
            (root / phase / 'events.log').write_bytes(f'JOIN_CHAIN_DONE {phase}\nBlender quit\n'.encode())
            runs[phase] = dict(OK, **hashes)
        data = dict(passed=True, binary='b', script='s', stages=checks.CHAIN, runs=runs, errors={})
        rows = []
        for step, index in zip(checks.CHAIN, [0, 1, 2, 3, 2, 1, 0, 1, 2, 3, 2, 1, 0, 0, 0], strict=True):
            labels = ('AB', 'A', 'AD', 'A')[index]
            token = 'abbc'[index] * 32
            actual = {k: ids[k] for k in labels} if step != 'reopen' else {'A': [7, 8], 'B': [9, 10]}
            state = dict(objects={k: {} for k in labels}, links={token: origin},
                         rows=[[token, 'Pair', ['Panel', 'Panel.001'][:len(labels)]]])
            rows.append(dict(stage=step, state=state, ids=actual, members=[v[0] for v in actual.values()], errors=[]))
        ref = [dict(origin=origin, checksum=hashes['source'], ids=ids), rows[0]['state']]
        (root / 'reference.json').write_text(json.dumps(ref), encoding='utf8')

        def check():
            (root / 'states.jsonl').write_text('\n'.join(map(json.dumps, rows)), encoding='utf8')
            checks.verify('join-chain', data, 'b', 's')
            checks.verify_join_files('join-chain', data, root, fixtures)

        check()
        for obj, change in [(runs['reopen'], dict(foreground=1)), (runs['window'], dict(source='c'*64)),
                            (rows[6], dict(members=[1, 5])), (rows[-1], dict(state=rows[2]['state'])),
                            (rows[10], dict(errors=['bad']))]:
            with patch.dict(obj, change), self.assertRaises(ValueError):
                check()
        (root / 'restored.blend').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            check()

    def test_active_cases(self):
        self.assertEqual(checks.parse(['--list', '--group', 'active']).plan,
                         ['copy-active', 'separate-active-plain', 'separate-active-tagged', 'separate-active-selected'])
        self.assertEqual(checks.parse(['--list', '--only', 'copy-active', 'join-chain', 'copy-active']).plan,
                         ['copy-active', 'join-chain'])
        self.output.mkdir()
        artist = dict(edit=True, active='ArtistFace', index=1, names=['ArtistPoint', 'ArtistFace'])
        copy = dict(OK, mode='candidate', case='all', candidate_passed=True, differences=[], binary='b', script='s')
        checks.verify('copy-active', copy, 'b', 's')
        with self.assertRaises(ValueError):
            checks.verify('copy-active', dict(copy, mode='baseline'), 'b', 's')
        record = dict(case='existing', path='copy', source=artist, target=dict(artist, edit=False),
                      expected='ArtistFace', expected_index=1, values=dict(ArtistPoint=list(range(6)), ArtistFace=[101, 202]))
        checks.verify_copy(record, 'existing')
        with self.assertRaises(ValueError):
            checks.verify_copy(dict(record, target=dict(artist, edit=False, index=0)), 'existing')
        for name in list(checks.ACTIVE)[1:]:
            _, _, case, _, mode = checks.ACTIVE[name]
            steps = [s for s in checks.SEPARATE if case == 'tagged' or not s.startswith('create-')]
            data = dict(OK, binary='b', script='s', case=case, stages=steps, errors=[], separate=mode,
                        active='ArtistFace', inspect_only=False, separation_verified=True)
            checks.verify(name, data, 'b', 's')
            for bad in [dict(inspect_only=True), dict(separate='MATERIAL'), dict(stages=steps[:-1])]:
                with self.assertRaises(ValueError):
                    checks.verify(name, dict(data, **bad), 'b', 's')
            log = self.output / 'events.log'
            log.write_bytes(f'SEPARATE_ACTIVE_OK {case} run\nBlender quit\n'.encode())
            states = []
            for step in steps:
                edit = step not in ('object-before', 'object-after')
                panel = dict(active='ArtistFace', indexed='ArtistFace', index=1, order=artist['names'], edit=edit)
                objects = {'Panels': panel}
                if step in steps[-2:]:
                    objects['Panels.001'] = dict(panel, edit=False)
                states.append(dict(step=step, mode='EDIT_MESH' if edit else 'OBJECT', objects=objects, errors=[]))
            path = self.output / 'states.jsonl'
            path.write_text('\n'.join(map(json.dumps, states)), encoding='utf8')
            checks.verify_join_files(name, data, self.output, fixtures)
            states[-1]['objects']['Panels.001']['indexed'] = 'ArtistPoint'
            path.write_text('\n'.join(map(json.dumps, states)), encoding='utf8')
            with self.assertRaises(ValueError):
                checks.verify_join_files(name, data, self.output, fixtures)

    def test_checkout_contract(self):
        # Parse the static CLI without importing modules that auto-launch outside bpy.
        self.assertEqual(len(checks.ISOLATION), 41)
        self.assertEqual(len({spec[0] for spec in checks.ISOLATION.values()}), 25)
        self.assertEqual(list(checks.JOIN), ['join-members', 'join-external', 'join-history',
                                             'join-limits', 'join-scale', 'join-chain'])
        self.assertEqual(list(checks.CHECKS), [*checks.ISOLATION, *checks.JOIN, *checks.ACTIVE])
        self.assertEqual(len({spec[0] for spec in checks.CHECKS.values()}), 33)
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
                            arg = flags[flags.index(option)+1]
                            if any(k.arg == 'type' and isinstance(k.value, ast.Name) and k.value.id == 'int'
                                   for k in call.keywords):
                                arg = int(arg)
                            self.assertIn(arg, choices(kw.value))
                self.assertLessEqual(opts, known)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--fixtures', type=Path, default=checks.TESTS)
    args, rest = parser.parse_known_args()
    fixtures = args.fixtures.resolve(strict=True)
    unittest.main(argv=[sys.argv[0], *rest])
