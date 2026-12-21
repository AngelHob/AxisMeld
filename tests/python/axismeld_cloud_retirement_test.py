# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline cloud retirement boundaries. Only use synthetic shelves under a temporary path."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import hotbox_catalog, hotbox_generate, hotbox_workflow, maya_menu_catalog
from axismeld import menubar_catalog, shelf_config as shelf, workspace_menu_catalog
from axismeld.translations_reasons import ZH_HANS

GENERATE = 'maya.modeling.generate.'
RETIRED = (
    GENERATE + 'character_generator', GENERATE + 'recap',
    'maya.menubar.flow.open_web_monitor',
    'maya.menubar.flow.flow_wedging.create_new_job',
    'maya.menubar.flow.flow_wedging.open_job_monitor',
)
REMOVED = {*RETIRED, GENERATE + 'cloud_services', 'menubar.flow', 'maya.menubar.flow.flow_wedging'}
MUSCLE = 'maya.modeling.deform.muscle.'
HELD = {
    MUSCLE + 'caching.delete_per_point_skin_jiggle_cache': 'per-point skin jiggle',
    MUSCLE + 'muscles_bones.delete_muscle_jiggle_cache': 'muscle jiggle',
    MUSCLE + 'skin_setup.auto_fix_invalid_sticky_bind_points': 'individual bind points',
    MUSCLE + 'skin_setup.re_initialize_setup_data_on_muscle_system': 'smoothing or relaxation',
    'maya.common.windows.animation_editors.motionmaker_editor': 'local motion model',
}


def walk(nodes):
    for node in nodes:
        yield node
        if node.get('options'):
            yield node['options']
        yield from walk(node.get('children', ()))


class CloudRetirement(unittest.TestCase):
    def test_public_trees(self):
        for surface, roots in (
                ('menubar', menubar_catalog.build_menubar()['menus']),
                ('workspace', workspace_menu_catalog.build_workspace_menubar()['menus']),
                ('hotbox', hotbox_catalog.default_catalog())):
            with self.subTest(surface=surface):
                rows = {n['id']: n for n in walk(roots)}
                self.assertFalse(REMOVED.intersection(rows))
                self.assertFalse({'generate.recap', 'generate.character_generator'}.intersection(
                    n.get('command') for n in rows.values()))
                group = [n['id'] for n in rows['modeling.generate']['children']]
                start = group.index(GENERATE + 'paint_effects')
                self.assertEqual(group[start + 1], GENERATE + 'paint_effects_tool')
                if surface != 'hotbox':  # XGen HUD only exists in the top menu capture.
                    self.assertGreater(start, 0)
                    self.assertEqual(group[start - 1], GENERATE + 'display_hud')
                for key, phrase in HELD.items():
                    # The hotbox reconstructs the missing Muscle branch from bound leaves only.
                    if surface == 'hotbox' and key.startswith(MUSCLE) and key not in rows:
                        self.assertNotIn(key, maya_menu_catalog.MAYA_ROW_IDS)
                        continue
                    item = rows[key]
                    self.assertEqual(item['kind'], 'disabled', key)
                    self.assertFalse(item.get('command') or item.get('action_key') or item.get('enabled'), key)
                    self.assertIn(phrase, item['reason'])
                    self.assertTrue(ZH_HANS[item['reason']])
                if surface != 'hotbox':
                    self.assertIn('maya.menubar.help.feedback.report_a_problem', rows)
                    self.assertIn('maya.menubar.help.scripting_reference.mel_command_reference', rows)
                else:
                    self.assertIn('deform.muscle_builder', {n.get('command') for n in rows.values()})
                    self.assertEqual(rows[GENERATE + 'paint_effects_tool']['command'], 'generate.paint_effects_tool')
                    self.assertEqual(rows[GENERATE + 'paint_effects_tool.options']['command'],
                                     'generate.paint_effects_tool.options')

    def test_projections(self):
        self.assertFalse(REMOVED.intersection(hotbox_generate.ROWS))
        self.assertFalse(REMOVED.intersection(maya_menu_catalog.MAYA_ROW_IDS))
        self.assertFalse(REMOVED.intersection(row[1] for row in maya_menu_catalog.MAYA_SHELF_ROWS.values()))
        self.assertFalse({'generate.recap', 'generate.character_generator'} & hotbox_generate.COMMANDS)
        groups = hotbox_workflow.groups(None, {'rows': hotbox_workflow.EXTRA_ROWS})
        self.assertEqual([r['id'] for r in groups], ['rigging', 'animation', 'fx', 'rendering'])
        for group in groups:
            self.assertTrue(group['children'])
            reasons = {n['reason'] for n in walk([group]) if n['kind'] == 'disabled'}
            if group['id'] in {'rigging', 'animation'}:
                for key, phrase in HELD.items():
                    if key.startswith(MUSCLE):
                        self.assertTrue(any(phrase in reason for reason in reasons), key)
        for _, binding in hotbox_workflow.bindings():
            self.assertNotIn(binding.item.get('id'), REMOVED)
            self.assertNotIn(binding.key, {'generate.character_generator', 'generate.recap'})


class LegacySlots(unittest.TestCase):
    class Allowed(set):
        @staticmethod
        def popup_choices(key):
            return {'selection.clear'}

        @staticmethod
        def double_choices(key):
            return {'selection.grow'} if key == 'move' else set()

    def test_profile_and_single_page(self):
        allowed = self.Allowed({'move', 'rotate', '|'})
        retired = ['#' + key for key in RETIRED]
        self.assertEqual(set(retired), shelf.RETIRED_KEYS.difference(shelf._retired_sculpt_keys()))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            profile, page = root / 'shelves.json', root / 'Local.axmshelf'
            for version in (1, 2, 3, 4):
                with self.subTest(version=version):
                    old = retired.copy()
                    if version >= 2:
                        old[0] = shelf.appearance(old[0], label='Move')
                    if version >= 3:
                        old[0]['popup'] = ['selection.clear']
                    keep = 'move'
                    if version == 4:
                        keep = shelf.with_double_click(shelf.appearance('move', label='ReCap'),
                                                       'selection.grow', allowed)
                    items = [keep, '|', *old, '|', 'rotate', keep]
                    expected = [keep, '|', '|', 'rotate', keep]
                    raw = json.dumps(dict(schema_version=version, shelves={'Local': items, 'Empty': old})).encode()
                    profile.write_bytes(raw)
                    pages, revision = shelf.load_snapshot(profile, {}, allowed)
                    self.assertEqual(pages, {'Local': expected, 'Empty': []})
                    self.assertEqual(revision, hashlib.sha256(raw).digest())
                    self.assertEqual(profile.read_bytes(), raw)
                    data = json.dumps(dict(schema_version=version, name='Local', items=items)).encode()
                    page.write_bytes(data)
                    self.assertEqual(shelf.read_page(page, allowed),
                                     ('Local', expected, hashlib.sha256(data).hexdigest()))
                    self.assertEqual(page.read_bytes(), data)
                    self.assertEqual(shelf.save(profile, pages, {}, allowed, expected=revision), revision)
                    self.assertEqual(profile.read_bytes(), raw)
                    pages['Local'].append('move')
                    shelf.save(profile, pages, {}, allowed, expected=revision)
                    self.assertEqual((root / 'shelves.json.bak').read_bytes(), raw)
                    self.assertEqual(json.loads(profile.read_bytes())['shelves'], pages)

    def test_invalid_slots_still_fail(self):
        retired = '#' + RETIRED[0]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'shelves.json'
            for version, item in ((1, retired + '.other'), (2, retired),
                                  (2, dict(shelf.appearance(retired, label='Info'), script='invalid'))):
                with self.subTest(item=item):
                    path.write_text(json.dumps(dict(schema_version=version, shelves={'A': [item]})))
                    with self.assertRaises(ValueError):
                        shelf.load(path, {}, {'move'})


if __name__ == '__main__':
    unittest.main()
