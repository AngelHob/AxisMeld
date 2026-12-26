# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Personal templates, legacy exchange and hostile input, no Blender needed."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import hotbox_profiles, marking_exchange, marking_templates as templates
from axismeld.marking_profile import CUSTOM, DIRECTIONS


class Templates(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / '模板.axmtemplate'
        self.base = deepcopy(hotbox_profiles.DEFAULT_SETTINGS)
        self.page = self.base['marking_menus'][CUSTOM[0]]
        self.page['labels'] = {'N': '北'}
        self.page['rows'] = [{'action': 'zone.action.edge', 'label': 'Edge'}, None,
                             {'action': 'zone.action.face', 'label': '面'}]

    def test_detached_named_copy(self):
        base = deepcopy(self.base)
        path = templates.write(self.path.with_suffix(''), self.base, CUSTOM[0], name='副本')
        self.assertEqual(path, self.path)
        page, revision = templates.read(path)
        self.assertEqual(page, {**self.page, 'label': '副本'})
        with self.assertRaises(FileExistsError):
            templates.write(path, self.base, CUSTOM[1])
        self.assertEqual((page, revision), templates.read(path))
        for slot in CUSTOM:
            candidate = templates.place(self.base, page, slot)
            expected = deepcopy(base)
            expected['marking_menus'][slot] = page
            self.assertEqual(expected, candidate)
            candidate['marking_menus'][slot]['rows'][0]['label'] = 'Other'
            self.assertEqual(page, templates.read(path)[0])
        self.assertEqual(self.base, base)

    def test_legacy(self):
        path = marking_exchange.write(self.path.with_suffix(''), self.base)
        data, _ = marking_exchange.read(path)
        result = marking_exchange.merge(hotbox_profiles.DEFAULT_SETTINGS, data)
        self.assertEqual(self.base, result)
        other = marking_exchange.write(path.parent / 'copy', result)
        self.assertEqual(path.read_bytes(), other.read_bytes())
        with self.assertRaises(ValueError):
            templates.read(path)
        old = deepcopy(self.base)
        del old['marking_menus'], old['zone_buttons']
        self.assertNotIn('zone_buttons', templates.place(old, self.page, CUSTOM[1]))
        self.assertNotIn('marking_menus', old)

    def test_invalid_input(self):
        good = {'schema_version': 1, 'menu': self.page}
        for patch in ({'script': 'ignored'}, {'zone_buttons': {}}, {'label': ' '},
                      {'actions': {**self.page['actions'], 'N': 'bpy.ops.wm.quit_blender'}},
                      {'actions': {**self.page['actions'], 'XX': None}},
                      {'rows': [None]}, {'rows': [{'action': CUSTOM[1]}]},
                      {'rows': [{'action': 'zone.action.face'}] * 9}):
            self.path.write_text(json.dumps({**good, 'menu': {**self.page, **patch}}), 'utf8')
            with self.assertRaises(ValueError, msg=patch):
                templates.read(self.path)
        for raw in (json.dumps(good).replace('"actions": {', '"actions": {"N":null,'),
                    json.dumps({**good, 'schema_version': True}), json.dumps({**good, 'payload': {}}),
                    '[' * 2000, ' ' * 65537, 'null'):
            self.path.write_text(raw, 'utf8')
            with self.assertRaises(ValueError):
                templates.read(self.path)

    def test_graph(self):
        def links(index):
            return dict.fromkeys(DIRECTIONS, CUSTOM[index])

        self.page['actions']['N'] = CUSTOM[1]
        self.base['marking_menus'][CUSTOM[1]]['actions'] = links(2)
        base = deepcopy(self.base)
        hotbox_profiles.validate_settings(self.base)
        for target, cause in ((0, 'Circular'), (2, 'Circular'), (3, 'budget')):
            with self.assertRaisesRegex(ValueError, cause):
                templates.place(self.base, {**self.page, 'actions': links(target)}, CUSTOM[2])
        self.assertEqual(base, self.base)

    def test_no_invalid_writes(self):
        for slot, name in ((CUSTOM[0], 'a' * 33), ('invalid', ''), (CUSTOM[0], ' ')):
            with self.assertRaises(ValueError):
                templates.write(self.path, self.base, slot, name=name)
            self.assertFalse(self.path.exists())


if __name__ == '__main__':
    unittest.main()
