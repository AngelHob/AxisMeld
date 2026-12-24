# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Public Chinese input hints and key search, independent of Blender's native catalogs."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import translations
from axismeld.commands import COMMANDS
from axismeld.maya_menu_catalog import HELD_MENU_ROWS
from axismeld.modeling_registry import SPECS


class InputLocalization(unittest.TestCase):
    def translated(self, source):
        target = translations.ZH_HANS[source]
        self.assertRegex(target, r'[\u3400-\u9fff]')
        for context in ('*', 'Operator', 'AxisMeld'):
            self.assertEqual(translations.TRANSLATIONS['zh_HANS'][context, source], target)
        return target

    def test_hierarchy_and_tooltips(self):
        for suffix in ('parent', 'child', 'extend_parent', 'extend_child'):
            spec = SPECS['selection.' + suffix]
            self.assertIn('父级' if suffix.endswith('parent') else '子级', self.translated(spec.label))
            self.assertIn('可选', self.translated(spec.difference))
        hint = self.translated(COMMANDS['hotbox.open'].difference)
        for term in ('按住', '轻按切换视图', 'Alt+V', '播放'):
            self.assertIn(term, hint)
        for reason in HELD_MENU_ROWS.values():
            self.translated(reason)

    def test_pick_walk_chinese_and_maya_lookup(self):
        # Exercise the real search helper. Only stub the two RNA class declarations and
        # native English label fallback, so Chinese matches must come from AxisMeld.
        host = SimpleNamespace(types=SimpleNamespace(Operator=object), app=SimpleNamespace(
            translations=SimpleNamespace(pgettext_iface=lambda source, *args: source)))
        path = Path(translations.__file__).with_name('hotkey_keyboard.py')
        spec = spec_from_file_location('axismeld._input_search', path)
        search = module_from_spec(spec)
        with patch.dict(sys.modules, {'bpy': host, 'bpy.props': SimpleNamespace(StringProperty=str)}):
            spec.loader.exec_module(search)
            for direction, term in (('up', '父级'), ('down', '子级'), ('left', '上一个'), ('right', '下一个')):
                command = COMMANDS['selection.walk_' + direction]
                label = self.translated(command.label)
                self.assertIn(term, label)
                self.assertIn('同级', self.translated(command.difference))
                self.assertTrue(search.command_matches(command, label))
                self.assertTrue(search.command_matches(command, 'PickWalk' + direction.title()))


if __name__ == '__main__':
    unittest.main()
