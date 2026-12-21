# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline shelf persistence and insertion tests. No bpy or user profile."""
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
from axismeld import shelf_config as config


class ShelfConfigTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'axismeld/shelves.json'
        self.backup = self.path.with_suffix('.json.bak')
        self.defaults = {'Poly Modeling': ['move', '|', '|', 'knife'], 'Custom': ['@UV']}
        self.allowed = {'move', 'knife', 'rotate', '|', '@UV', 'menu:edit.bevel'}

    def load(self):
        return config.load(self.path, self.defaults, self.allowed)

    def save(self, shelves):
        return config.save(self.path, shelves, self.defaults, self.allowed)

    def test_fresh_profile_is_detached_and_read_only(self):
        initial = self.load()
        initial['Custom'].append('move')
        self.assertEqual(self.load()['Custom'], ['@UV'])
        self.assertFalse(self.path.parent.exists())

    def test_stock_sculpting_page_only_is_retired(self):
        self.allowed.update({'@ASSETS', '@PROPERTIES'})
        self.path.parent.mkdir()
        for items in (['@ASSETS', '@PROPERTIES'], [], ['knife', '|', 'move'],
                      [config.appearance('@ASSETS', label='Browse'), '@PROPERTIES']):
            with self.subTest(items=items):
                pages = dict(self.defaults, Sculpting=items)
                version = 2 if any(isinstance(item, dict) for item in items) else 1
                raw = json.dumps(dict(schema_version=version, shelves=pages)).encode()
                self.path.write_bytes(raw)
                self.assertEqual(self.load(), self.defaults if items == ['@ASSETS', '@PROPERTIES'] else pages)
                self.assertEqual(self.path.read_bytes(), raw)

    def test_retired_sculpt_buttons_preserve_custom_page_and_polygon_knife(self):
        self.path.parent.mkdir()
        retired = sorted(config._retired_sculpt_keys())
        self.assertEqual(len(set(retired)), 44)
        prefix = 'maya.modeling.mesh_tools.sculpting_tools.'
        self.assertIn('#' + prefix + 'knife_tool', retired)
        self.assertIn('#axismeld.option:' + prefix + 'amplify_tool:command:sculpt.detail_filter.options', retired)
        old = config.appearance(retired[0], label='Old')
        keep = config.appearance('knife', label='Cuts')
        pages = dict(self.defaults, Sculpting=[keep, *retired, '|', old, 'move'])
        raw = json.dumps(dict(schema_version=2, shelves=pages)).encode()
        self.path.write_bytes(raw)
        self.assertEqual(self.load(), dict(self.defaults, Sculpting=[keep, '|', 'move']))
        self.assertEqual(self.path.read_bytes(), raw)
        with self.assertRaises(ValueError):
            self.save(pages)
        pages['Sculpting'].append('#' + prefix + 'unknown_tool')
        self.path.write_text(json.dumps(dict(schema_version=2, shelves=pages)))
        with self.assertRaises(ValueError):
            self.load()

    def test_save_load_tabs_order_and_repeated_separators(self):
        shelves = self.load()
        shelves['自定义一'] = ['move', 'move', '|', '|', 'menu:edit.bevel']
        shelves['自定义二'] = []
        self.save(shelves)
        self.assertEqual(self.load(), shelves)
        self.assertEqual(list(self.load()), list(shelves))
        self.assertEqual(json.loads(self.path.read_bytes()), {'schema_version': 1, 'shelves': shelves})
        self.assertFalse(self.backup.exists())

    def test_last_good_backup_survives_repeated_save(self):
        shelves = self.load()
        self.save(shelves)
        previous = self.path.read_bytes()
        shelves['Custom'].append('move')
        self.save(shelves)
        self.assertEqual(self.backup.read_bytes(), previous)
        self.save(self.load())
        self.assertEqual(self.backup.read_bytes(), previous)

    def test_reject_invalid_tabs_actions_and_script_data(self):
        self.save(self.defaults)
        before = self.path.read_bytes()
        for invalid in ({}, {'Custom': []}, {'Custom': 'move'}, None, [],
                        dict(self.defaults, Custom=[None]), dict(self.defaults, Custom=[{"op": "move"}]),
                        dict(self.defaults, Custom=['exec("bad")']), dict(self.defaults, Custom=['|'] * 161),
                        {**self.defaults, ' ': []}, {**self.defaults, 'a\nb': []},
                        {**self.defaults, 'custom': []}, {**self.defaults, 'a' * 65: []},
                        {**self.defaults, **{str(i): [] for i in range(31)}}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.save(invalid)
            self.assertEqual(self.path.read_bytes(), before)
            self.assertFalse(self.backup.exists())

    def test_size_limits_inclusive(self):
        shelves = {**self.defaults, **{str(i): ['move'] * 160 for i in range(30)}}
        self.save(shelves)
        self.assertEqual(self.load(), shelves)

    def test_compact_profile_can_be_saved_and_edited_at_size_limit(self):
        item = config.appearance('move', tip='x' * 120)
        pages = dict(self.defaults, Custom=[item, item])
        raw = json.dumps(dict(schema_version=2, shelves=pages), separators=(',', ':')).encode()
        self.path.parent.mkdir()
        self.path.write_bytes(raw)
        with patch.object(config, 'MAX_BYTES', len(raw)):
            loaded, revision = config.load_snapshot(self.path, self.defaults, self.allowed)
            self.assertEqual(self.save(loaded), revision)
            self.assertFalse(self.backup.exists())
            loaded['Custom'].pop()
            self.save(loaded)
            self.assertEqual(self.load(), loaded)
            self.assertEqual(self.backup.read_bytes(), raw)
            saved = self.path.read_bytes()
            with self.assertRaises(config.ShelfChangedError):
                config.save(self.path, loaded, self.defaults, self.allowed, expected=revision)
            with self.assertRaises(ValueError):
                self.save(dict(pages, Custom=[item] * 3))
            self.assertEqual(self.path.read_bytes(), saved)
            self.assertEqual(self.backup.read_bytes(), raw)

    def test_invalid_config_is_never_overwritten(self):
        self.save(self.defaults)
        self.save({**self.defaults, 'Other': ['rotate']})
        backup = self.backup.read_bytes()
        for invalid in (b'broken', b'\xff', b'{}', b'[]', b'{"schema_version":true,"shelves":{}}',
                        b'{"schema_version":1,"schema_version":1,"shelves":{}}',
                        b'{"schema_version":2,"shelves":{}}', b'[' * 5000,
                        json.dumps({'schema_version': 1, 'shelves': self.defaults, 'script': 'x'}).encode(),
                        b' ' * (config.MAX_BYTES + 1)):
            self.path.write_bytes(invalid)
            with self.subTest(prefix=invalid[:16]):
                with self.assertRaises(ValueError):
                    self.load()
                with self.assertRaises(ValueError):
                    self.save(self.defaults)
                self.assertEqual(self.path.read_bytes(), invalid)
                self.assertEqual(self.backup.read_bytes(), backup)

    def test_compare_against_snapshot_inside_write_lock(self):
        # A previously accepted write must survive a later save from a stale window.
        _, missing = config.load_snapshot(self.path, self.defaults, self.allowed)
        self.assertFalse(self.path.parent.exists())
        first = config.save(self.path, self.defaults, self.defaults, self.allowed, expected=missing)
        self.assertIsNotNone(first)
        with self.assertRaises(config.ShelfChangedError):
            config.save(self.path, self.defaults, self.defaults, self.allowed, expected=missing)
        self.assertFalse(self.backup.exists())
        tabs, revision = config.load_snapshot(self.path, self.defaults, self.allowed)
        self.assertEqual(revision, first)
        external = dict(reversed(list(tabs.items())))
        latest = config.save(self.path, external, self.defaults, self.allowed, expected=revision)
        self.assertNotEqual(latest, first)
        saved = self.path.read_bytes(), self.backup.read_bytes()
        with self.assertRaises(config.ShelfChangedError):
            config.save(self.path, {**tabs, 'New': ['move']}, self.defaults, self.allowed, expected=revision)
        self.assertEqual((self.path.read_bytes(), self.backup.read_bytes()), saved)
        self.assertEqual(config.save(self.path, external, self.defaults, self.allowed, expected=latest), latest)
        self.assertEqual((self.path.read_bytes(), self.backup.read_bytes()), saved)
        self.path.unlink()
        with self.assertRaises(config.ShelfChangedError):
            config.save(self.path, external, self.defaults, self.allowed, expected=latest)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.backup.read_bytes(), saved[1])

    def test_other_writer_releases_lock_without_changing_shelves(self):
        self.save(self.defaults)
        self.save({**self.defaults, 'Other': ['move']})
        snapshot = self.path.read_bytes(), self.backup.read_bytes()
        lock, release = config.mutex_lock_and_open(self.path.with_name('shelves.json.lock'), 'ab')
        self.assertIsNotNone(lock)
        try:
            subprocess.run([sys.executable, '-B', '-I', '-c', """
import sys
sys.path.insert(0, sys.argv[1])
from axismeld import shelf_config as config
defaults = {'Custom': []}
allowed = {'move', 'knife', '|', '@UV'}
shelves, revision = config.load_snapshot(sys.argv[2], defaults, allowed)
shelves['Another'] = ['move']
try:
    config.save(sys.argv[2], shelves, defaults, allowed, expected=revision)
except config.ShelfBusyError:
    pass
else:
    raise AssertionError('Another process holds the lock')
""", str(MODULES), str(self.path)], check=True, timeout=30)
            self.assertEqual((self.path.read_bytes(), self.backup.read_bytes()), snapshot)
        finally:
            release(lock)
        self.save(self.defaults)
        self.assertEqual(self.load(), self.defaults)
        self.assertEqual(self.backup.read_bytes(), snapshot[0])

    def test_read_only_backup_or_primary_prevents_partial_update(self):
        self.save(self.defaults)
        self.save({**self.defaults, 'Other': ['rotate']})
        snapshot = self.path.read_bytes(), self.backup.read_bytes()
        for target in (self.path, self.backup):
            target.chmod(stat.S_IREAD)
            try:
                with self.assertRaises(PermissionError):
                    self.save(self.defaults)
                self.assertEqual((self.path.read_bytes(), self.backup.read_bytes()), snapshot)
            finally:
                target.chmod(stat.S_IWRITE | stat.S_IREAD)

    def test_interrupted_replace_preserves_primary_and_cleans_staging(self):
        self.save(self.defaults)
        before = self.path.read_bytes()
        original = config.os.replace

        def fail_primary(src, dst):
            if Path(dst) == self.path:
                raise OSError('simulated permission error')
            original(src, dst)

        with patch.object(config.os, 'replace', side_effect=fail_primary), self.assertRaises(OSError):
            self.save({**self.defaults, 'Modeling': ['rotate']})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.load(), self.defaults)
        self.assertEqual(set(self.path.parent.iterdir()), {
            self.path, self.backup, self.path.with_name('shelves.json.lock')})
        self.save({**self.defaults, 'Modeling': ['rotate']})
        self.assertEqual(self.load()['Modeling'], ['rotate'])

    def test_insert_copy_move_and_same_tab_original_indices(self):
        tabs = self.defaults
        result = config.insert(tabs, 'Custom', 1, 'move')
        self.assertEqual(result['Custom'], ['@UV', 'move'])
        self.assertEqual(tabs['Custom'], ['@UV'])
        result['Poly Modeling'].clear()
        self.assertEqual(len(tabs['Poly Modeling']), 4)
        moved = config.insert(tabs, 'Custom', 0, 'knife', ('Poly Modeling', 3))
        self.assertEqual(moved, {'Poly Modeling': ['move', '|', '|'], 'Custom': ['knife', '@UV']})
        page = 'Poly Modeling'
        self.assertEqual(config.insert(tabs, page, 4, 'move', (page, 0))[page], ['|', '|', 'knife', 'move'])
        self.assertEqual(config.insert(tabs, page, 0, 'knife', (page, 3))[page], ['knife', 'move', '|', '|'])
        for index in (0, 1):
            self.assertEqual(config.insert(tabs, page, index, 'move', (page, 0)), tabs)

    def test_invalid_drop_or_stale_drag_is_not_applied(self):
        for tab, index, key, source in [('Unknown', 0, 'move', None), ('Custom', -1, 'move', None),
                                        ('Custom', True, 'move', None), ('Custom', 2, 'move', None),
                                        ('Custom', 1, 'knife', ('Custom', 0)),
                                        ('Custom', 1, 'knife', ('Unknown', 0)),
                                        ('Custom', 1, '|', ('Poly Modeling', 6))]:
            with self.assertRaises(ValueError):
                config.insert(self.defaults, tab, index, key, source)
        self.assertEqual(self.defaults['Custom'], ['@UV'])

    def test_full_tab_allows_reorder_but_not_copy(self):
        shelves = {'Custom': ['move'] * 159 + ['rotate']}
        self.assertEqual(config.insert(shelves, 'Custom', 0, 'rotate', ('Custom', 159))['Custom'][0],
                         'rotate')
        with self.assertRaises(ValueError):
            config.insert(shelves, 'Custom', 160, 'move')

    def test_reorder_tabs_keeps_contents_and_rotates_backup_once(self):
        tabs = {**self.defaults, '临时页': ['move', '|', '|', 'move']}
        self.save(tabs)
        before = self.path.read_bytes()
        moved = config.position_tab(tabs, '临时页', 0)
        self.assertEqual(list(moved), ['临时页', 'Poly Modeling', 'Custom'])
        self.assertEqual(moved, tabs)
        self.assertEqual(list(tabs), ['Poly Modeling', 'Custom', '临时页'])
        self.save(moved)
        self.assertEqual(list(self.load().items()), list(moved.items()))
        self.assertEqual(self.backup.read_bytes(), before)
        self.save(config.position_tab(moved, '临时页', 0))
        self.assertEqual(self.backup.read_bytes(), before)
        self.assertEqual(list(config.position_tab(moved, '临时页', 2)), list(tabs))
        moved['临时页'].clear()
        self.assertEqual(tabs['临时页'], ['move', '|', '|', 'move'])

    def test_invalid_tab_positions_are_rejected(self):
        for tab, index in [('Custom', -1), ('Custom', 2), ('Poly Modeling', True), ('Unknown', 0)]:
            with self.subTest(tab=tab, index=index), self.assertRaises(ValueError):
                config.position_tab(self.defaults, tab, index)


if __name__ == '__main__':
    unittest.main()
