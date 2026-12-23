# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Playback fallback and effective key ownership outside the modeling and Pose operators."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld import keymap as km
from axismeld.profiles import resolve_profiles


def mapping(name, space='EMPTY', **kwargs):
    return name, dict(space_type=space, region_type='WINDOW', **kwargs), {'items': []}


def entry(operator, **changes):
    result = NS(idname=operator, active=True, value='PRESS', key_modifier='NONE', type='V', any=False,
                id=5, ctrl=False, shift=False, oskey=False, alt=True, hyper=False, is_user_defined=False,
                is_user_modified=False, properties=NS(command=km.PLAYBACK))
    vars(result).update(changes)
    return result


def effective(name, *items):
    return NS(name=name, keymap_items=items, is_modal=False)


class PlaybackTest(unittest.TestCase):
    def test_one_shared_fallback_with_profile_and_timeline(self):
        base = [mapping('3D View', 'VIEW_3D'), mapping('Dopesheet', 'DOPESHEET_EDITOR'),
                mapping('3D View', 'VIEW_3D', modal=True), mapping('Font'), mapping('Pose'),
                *(mapping(name) for name in km.PLAYBACK_MAPS.values())]
        for value in ({'type': 'V', 'alt': True}, {'type': 'F19'}, None):
            with self.subTest(value=value):
                result = resolve_profiles([('user', {'schema_version': 1, 'bindings': {km.PLAYBACK: value}})])
                self.assertFalse(result.diagnostics)
                maps = km.generate_keymaps(base, result.bindings)
                second = km.generate_keymaps(maps, result.bindings)
                self.assertEqual(maps[0], second[0])
                rows = [(index, event) for index, (_, _, data) in enumerate(maps)
                        for op, event, _ in data['items'] if op == km.PLAYBACK_FALLBACK]
                expected = result.bindings[km.PLAYBACK]
                self.assertEqual(rows, [(0, expected)] if value else [])
                timeline = [event for op, event, data in maps[1][2]['items']
                            if op == 'action.axismeld_time_navigation' and
                            ('command', 'PLAY') in data['properties']]
                compact = {key: val for key, val in (expected or {}).items() if val is not False}
                self.assertEqual(timeline, [compact] if value else [])
                self.assertEqual(1 if value else 0, sum(
                    op == 'action.axismeld_time_navigation' and ('command', 'PLAY') in data['properties']
                    for op, _, data in second[1][2]['items']))

    def setUp(self):
        self.primary = entry('wm.axismeld_command')
        self.event = NS(type='V', ctrl=False, alt=True, shift=False, oskey=False, hyper=False)
        self.maps = [effective('3D View', self.primary, entry(km.PLAYBACK_FALLBACK))]
        self.configs = NS(active=NS(name=km.PRESET_NAME), user=NS(keymaps=self.maps))
        self.ctx = NS(window_manager=NS(keyconfigs=self.configs), mode='SCULPT')

    def allowed(self):
        return km.playback_key_free(self.ctx, self.event)

    def test_only_missing_modes(self):
        for mode in km.PLAYBACK_MAPS:
            self.ctx.mode = mode
            self.assertTrue(self.allowed(), mode)
        for mode in ['EDIT_TEXT', 'OBJECT', 'EDIT_MESH', 'EDIT_SURFACE', 'POSE', 'UNKNOWN']:
            self.ctx.mode = mode
            self.assertFalse(self.allowed(), mode)

    def test_effective_disabled_or_changed_primary_releases_default(self):
        self.primary.active = False
        self.assertFalse(self.allowed())
        self.primary.active = True
        self.primary.type = 'F19'
        self.assertFalse(self.allowed())
        self.event.type = 'F19'
        self.assertTrue(self.allowed())
        self.configs.active.name = 'Blender'
        self.assertFalse(self.allowed())

    def test_native_user_and_addon_priority_in_active_scope(self):
        for name, properties in [('Sculpt', {}), ('Window', {'is_user_modified': True}),
                                 ('3D View', {'is_user_defined': True}), ('Frames', {'id': -3})]:
            with self.subTest(name=name):
                owner = entry('wm.other', **properties)
                self.maps.append(effective(name, owner))
                self.assertFalse(self.allowed())
                owner.active = False
                self.assertTrue(self.allowed())
                self.maps.pop()
        self.maps.extend([effective('Armature', entry('wm.other', is_user_defined=True)),
                          effective('Text', entry('wm.other', id=-3))])
        self.assertTrue(self.allowed())


if __name__ == '__main__':
    unittest.main()
