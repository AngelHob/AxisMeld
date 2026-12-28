# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with ordinary Python, no Blender installation or real user settings required."""
from copy import deepcopy
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

MODULES = Path(__file__).resolve().parents[2] / 'scripts/modules'
sys.path.insert(0, str(MODULES))
from axismeld import workspace_config as config


class WorkspaceConfigTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / '配置' / 'axismeld'
        self.path = self.root / 'workspaces.json'
        self.backup = self.root / 'workspaces.json.bak'
        self.state = config.load(self.root)
        self.layout = {'areas': [{'type': 'VIEW_3D', 'ratio': 0.75, 'collapsed': False}], 'tab': None}

    def save(self):
        config.save(self.root, self.state)

    def test_missing_profile_has_no_side_effects(self):
        self.assertEqual(self.state, {'version': 1, 'profiles': {}, 'last': '', 'session': None})
        config.put(self.state, '工作区', self.layout)
        self.assertEqual(config.load(self.root)['profiles'], {})
        self.assertFalse(self.root.exists())

    def test_release_boundary_is_only_for_automatic_resume(self):
        layout = dict(self.layout, shelf='My buttons')
        config.put(self.state, 'Explicit', layout)
        self.state['session'] = layout
        self.save()
        old = config.load(self.root)
        self.assertFalse(config.may_resume(old['session'], '0.1.6'))
        self.assertEqual(old['profiles']['Explicit'], layout)
        self.assertEqual(old['session']['shelf'], 'My buttons')

        old['session'] = config.session_for_release(layout, '0.1.6')
        config.save(self.root, old)
        saved = config.load(self.root)
        self.assertTrue(config.may_resume(saved['session'], '0.1.6'))
        self.assertFalse(config.may_resume(saved['session'], '0.1.7'))
        self.assertEqual(config.session_layout(saved['session']), layout)
        self.assertEqual(saved['profiles']['Explicit'], layout)
        self.assertNotIn('layout_release', saved['profiles']['Explicit'])
        self.assertFalse(config.may_resume(None, '0.1.6'))
        self.assertFalse(config.may_resume(dict(layout, layout_release=True), '0.1.6'))

    def test_profile_split_resumes_only_the_previous_compatible_release(self):
        for version in ('0.1.18', '0.1.19', '0.1.20', '0.1.21', '', None):
            with self.subTest(version=version):
                session = dict(self.layout, layout_release=version)
                self.assertEqual(config.may_resume(session, '0.1.20'), version in {'0.1.19', '0.1.20'})
        self.assertFalse(config.may_resume(dict(self.layout, layout_release='0.1.19'), '0.1.23'))
        self.assertFalse(config.may_resume(dict(self.layout, layout_release='0.1.20'), '0.1.19'))

    def test_preview_021_accepts_only_compatible_sessions(self):
        for version in ('0.1.18', '0.1.19', '0.1.20', '0.1.21', '0.1.22', None, '', False, []):
            with self.subTest(version=version):
                saved = dict(self.layout, layout_release=version)
                self.assertEqual(config.may_resume(saved, '0.1.21'), version in ('0.1.19', '0.1.20', '0.1.21'))
        self.assertFalse(config.may_resume(dict(self.layout, layout_release='0.1.21'), '0.1.20'))

    def test_preview_022_resumes_only_matching_or_older_compatible_sessions(self):
        compatible = ('0.1.19', '0.1.20', '0.1.21', '0.1.22')
        for previous in (*compatible, '0.1.18', '0.1.23', '', None, [], {}):
            with self.subTest(previous=previous):
                saved = config.session_for_release(self.layout, previous)
                self.assertEqual(config.may_resume(saved, '0.1.22'), previous in compatible)
                self.assertEqual(config.session_layout(saved), self.layout)
        for release in (*compatible[:-1], '0.1.23'):
            self.assertFalse(config.may_resume(config.session_for_release(self.layout, '0.1.22'), release))

    def test_naming_order_and_session_survive_round_trip(self):
        self.state['session'] = self.layout
        self.assertEqual(config.put(self.state, ' 缩放 ', self.layout), '缩放')
        self.layout['areas'][0]['collapsed'] = True
        config.put(self.state, '材质', self.layout)
        config.rename(self.state, '缩放', '新布局')
        self.assertEqual(self.state['last'], '材质')
        self.save()
        self.assertIn('新布局', self.path.read_text(encoding='utf-8'))
        self.assertEqual(json.loads(self.path.read_bytes()), self.state)
        loaded = config.load(self.root)
        self.assertEqual(list(loaded['profiles']), ['新布局', '材质'])
        self.assertFalse(loaded['profiles']['新布局']['areas'][0]['collapsed'])
        self.assertTrue(loaded['session']['areas'][0]['collapsed'])
        self.assertEqual(config.rename(loaded, '材质', 'Preview'), 'Preview')
        self.assertEqual(loaded['last'], 'Preview')
        config.remove(loaded, '新布局')
        self.assertEqual(loaded['last'], 'Preview')
        config.remove(loaded, 'Preview')
        self.assertEqual(loaded['last'], '')
        config.save(self.root, loaded)
        self.assertEqual(config.load(self.root)['session'], self.layout)

    def test_names_are_labels_not_paths(self):
        config.put(self.state, '../layout', self.layout)
        config.put(self.state, '中文' * 10, {})
        self.save()
        self.assertFalse((self.root.parent / 'layout').exists())
        self.assertEqual(config.load(self.root), self.state)
        for invalid in ('中文' * 10 + 'x', '', '   ', 'tabs\t', '\u200b', '\ud800', 'a\u2028b', 1, None):
            with self.subTest(invalid=invalid), self.assertRaises(config.WorkspaceError):
                config.clean_name(invalid)

    def test_update_requires_exact_name_and_explicit_replace(self):
        self.assertEqual(config.put(self.state, 'e\u0301', {}), 'é')
        config.put(self.state, 'Other', {})
        for action, args, kwargs in (
                (config.put, ('É', {}), {}), (config.put, ('é', {}), {}),
                (config.put, ('É', {}), {'replace': True}),
                (config.put, ('Missing', {}), {'replace': True}),
                (config.rename, ('Other', 'É'), {}), (config.rename, ('Missing', 'New'), {}),
                (config.remove, ('Missing',), {})):
            before = deepcopy(self.state)
            with self.subTest(args=args), self.assertRaises(config.WorkspaceError):
                action(self.state, *args, **kwargs)
            self.assertEqual(before, self.state)
        config.rename(self.state, 'Other', 'OTHER')
        config.put(self.state, 'é', self.layout, replace=True)
        self.assertEqual(list(self.state['profiles']), ['é', 'OTHER'])
        self.assertEqual(self.state['profiles']['é'], self.layout)

    def test_limit_profile_count_and_layout_size(self):
        for i in range(config.MAX_PROFILES):
            config.put(self.state, str(i), {})
        with self.assertRaises(config.WorkspaceError):
            config.put(self.state, 'extra', {})
        self.state['last'] = 'Built-in'
        self.save()
        before = self.path.read_bytes()
        config.put(self.state, '0', {'a': 'b' * (config.MAX_LAYOUT_BYTES - 8)}, replace=True)
        with self.assertRaises(config.WorkspaceError):
            config.put(self.state, '0', {'a': 'b' * (config.MAX_LAYOUT_BYTES - 7)}, replace=True)
        with patch.object(config, 'MAX_BYTES', 2048), self.assertRaises(config.WorkspaceError):
            self.save()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.backup.exists())

    def test_noop_and_same_size_edit_at_byte_limit(self):
        self.root.mkdir(parents=True)
        raw = b'{"version":1,"profiles":{},"last":"A","session":{"n":1e9}}'
        self.path.write_bytes(raw)
        with patch.object(config, 'MAX_BYTES', len(raw)):
            state = config.load(self.root)
            config.save(self.root, state)
            self.assertEqual(self.path.read_bytes(), raw)
            self.assertFalse(self.backup.exists())
            state['session']['n'] = 123
            config.save(self.root, state)
            self.assertEqual(self.path.read_bytes(), raw.replace(b'1e9', b'123'))
            self.assertEqual(config.load(self.root), state)
            self.assertEqual(self.backup.read_bytes(), raw)

    def test_non_json_layout_is_never_saved(self):
        self.save()
        previous = self.path.read_bytes()
        cycle = {}
        cycle['nested'] = cycle
        for bad in ([], False, {1: 'x'}, {'t': ()}, {'n': float('nan')}, {'n': float('inf')},
                    {'s': '\ud800'}, {'p': self.root}, cycle):
            with self.subTest(value=repr(bad)), self.assertRaises(config.WorkspaceError):
                config.put(self.state, 'Bad', bad)
            self.assertEqual(self.state['profiles'], {})
            self.state['session'] = bad
            with self.assertRaises(config.WorkspaceError):
                self.save()
            self.assertEqual(self.path.read_bytes(), previous)
            self.assertFalse(self.backup.exists())

    def test_read_rejects_ambiguous_or_unsupported_data_and_never_replaces_it(self):
        self.save()
        self.state['session'] = self.layout
        self.save()
        backup = self.backup.read_bytes()
        for raw in (b'broken', b'\xff', b'{}', b'[]', b'[' * 5000,
                    b'{"version":1,"profiles":{"A":{},"A":{}},"last":"","session":null}',
                    b'{"version":1,"profiles":{"A":{},"a":{}},"last":"","session":null}',
                    b'{"version":1,"profiles":{},"last":"","session":{"x":1e999}}',
                    b'{"version":1,"profiles":{},"last":"","session":{"x":NaN}}',
                    b'{"version":1,"profiles":{},"last":"","session":{"x":"\\ud800"}}',
                    json.dumps(dict(self.state, version=True)).encode(),
                    json.dumps(dict(self.state, version=2)).encode(),
                    json.dumps(dict(self.state, session=[])).encode(),
                    json.dumps(dict(self.state, last=None)).encode(),
                    json.dumps(dict(self.state, unknown={})).encode(),
                    b' ' * (config.MAX_BYTES + 1)):
            with self.subTest(prefix=raw[:32]):
                self.path.write_bytes(raw)
                with self.assertRaises(config.WorkspaceError):
                    config.load(self.root)
                with self.assertRaises(config.WorkspaceError):
                    self.save()
                self.assertEqual(self.path.read_bytes(), raw)
                self.assertEqual(self.backup.read_bytes(), backup)

    def test_backup_is_the_last_valid_snapshot_and_noop_does_not_rotate(self):
        self.save()
        first = self.path.read_bytes()
        self.assertFalse(self.backup.exists())
        self.state['session'] = self.layout
        self.save()
        second = self.path.read_bytes()
        self.save()
        config.save(self.root, config.load(self.root))
        self.assertEqual(self.backup.read_bytes(), first)
        next_state = deepcopy(self.state)
        config.put(next_state, 'A', self.layout)
        config.save(self.root, next_state)
        self.assertEqual(self.backup.read_bytes(), second)
        self.assertEqual(config.load(self.root), next_state)
        formatted = json.dumps(next_state, indent=2).encode('utf-8-sig')
        self.path.write_bytes(formatted)
        config.save(self.root, config.load(self.root))
        self.assertEqual(self.path.read_bytes(), formatted)
        self.assertEqual(self.backup.read_bytes(), second)

    def test_stale_process_cannot_overwrite_create_update_or_delete(self):
        before_create = config.load(self.root)
        self.save()
        before_update = config.load(self.root)
        self.state['session'] = self.layout
        self.save()
        original = self.path.read_bytes(), self.backup.read_bytes()
        for snapshot in (before_create, before_update, dict(self.state)):
            with self.assertRaises(config.WorkspaceError):
                config.save(self.root, snapshot)
            self.assertEqual((self.path.read_bytes(), self.backup.read_bytes()), original)
        self.path.unlink()
        with self.assertRaises(config.WorkspaceError):
            self.save()
        self.assertFalse(self.path.exists())
        self.assertEqual(self.backup.read_bytes(), original[1])

    def test_busy_writer_in_another_process(self):
        self.save()
        lock, release = config.mutex_lock_and_open(self.root / 'workspaces.json.lock', 'ab')
        self.assertIsNotNone(lock)
        try:
            subprocess.run([sys.executable, '-B', '-I', '-c', """
import sys
sys.path.insert(0, sys.argv[1])
from axismeld import workspace_config as config
state = config.load(sys.argv[2])
config.put(state, 'B', {})
try:
    config.save(sys.argv[2], state)
except config.WorkspaceError as exc:
    if 'busy' not in str(exc):
        raise
else:
    raise AssertionError('wrote under another process lock')
""", str(MODULES), str(self.root)], check=True, timeout=30)
            self.assertEqual(config.load(self.root), self.state)
        finally:
            release(lock)
        config.put(self.state, 'A', {})
        self.save()

    def test_read_only_main_or_backup_preserves_both(self):
        self.save()
        self.state['session'] = self.layout
        self.save()
        before = self.path.read_bytes(), self.backup.read_bytes()
        config.put(self.state, 'A', self.layout)
        for target in (self.path, self.backup):
            target.chmod(stat.S_IREAD)
            try:
                with self.assertRaises(config.WorkspaceError):
                    self.save()
                self.assertEqual((self.path.read_bytes(), self.backup.read_bytes()), before)
            finally:
                target.chmod(stat.S_IWRITE | stat.S_IREAD)

    def test_interruption_releases_lock_and_cleans_temporary_files(self):
        self.save()
        before = self.path.read_bytes()
        self.state['session'] = self.layout
        replace = config.os.replace
        for target in (self.backup, self.path):
            def fail(source, destination):
                if destination == target:
                    raise PermissionError('simulated write failure')
                replace(source, destination)

            with patch.object(config.os, 'replace', side_effect=fail), self.assertRaises(config.WorkspaceError):
                self.save()
            self.assertEqual(self.path.read_bytes(), before)
            self.assertEqual(list(self.root.glob('*.tmp')), [])
        self.save()
        self.assertEqual(config.load(self.root), self.state)


if __name__ == '__main__':
    unittest.main()
