# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Space launchers stay separate from user data and static Maya commands."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import hotbox_runtime as runtime, viewport_actions as actions
from axismeld.commands import COMMANDS, PRESET_NAME


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class HotboxLists(unittest.TestCase):
    def test_only_fixed_rows_added(self):
        catalog = runtime.default_catalog()
        actions.insert_lists(None, catalog)
        snapshot = runtime.make_snapshot(generation=1, menus=catalog)
        runtime.serialize_snapshot(snapshot)
        nodes = {n['id']: n for n in walk(catalog)}
        show = nodes['pane.show']['children']
        self.assertEqual(show[show.index(nodes['maya.pane.show.viewport_presets']) + 1]['command'],
                         'display.preset_list')
        self.assertEqual(nodes['maya.pane.view.bookmarks']['children'][-1]['command'], 'view.bookmark_list')
        group = nodes['maya.pane.show.isolate_select.bookmarks']
        self.assertEqual(group['children'][-1]['command'], 'display.isolation_list')
        for node in nodes.values():
            node['children'][:] = [c for c in node['children'] if c['command'] not in actions.LISTS]
        self.assertEqual(catalog, runtime.default_catalog())
        self.assertEqual(len(actions.LISTS), 3)
        self.assertFalse(set(actions.LISTS).intersection(COMMANDS))
        source = (ROOT / 'source/blender/editors/space_view3d/view3d_axismeld_hotbox_model.cc').read_text('utf8')
        for key in actions.LISTS:
            self.assertEqual(source.count('"' + key + '"'), 1)
            self.assertIn(key, runtime.SUPPORTED_COMMANDS)
            self.assertNotIn(key + '.custom', runtime.SUPPORTED_COMMANDS)
            self.assertEqual(runtime.command_policy(key), (True, False))

    def test_recheck_region_and_keyconfig(self):
        view = NS(type='VIEW_3D')
        active = NS(name=PRESET_NAME)
        context = NS(area=view, space_data=view, region=NS(type='WINDOW'),
                     window_manager=NS(keyconfigs=NS(active=active)))
        called = []

        def open_named_list(context, command):
            called.append(command)
            return {'FINISHED'}

        with patch.dict(sys.modules, {'bl_ui.space_axismeld_view': NS(open_named_list=open_named_list),
                                      'axismeld.adapter': NS()}):
            for command in actions.LISTS:
                active.name = PRESET_NAME
                context.region.type = 'WINDOW'
                self.assertTrue(actions.available(context, command)[0])
                self.assertEqual(runtime.dispatch(context, command), {'FINISHED'})
                self.assertNotIn(command, runtime.recent.items())
                self.assertEqual(runtime.dispatch(context, command + '.user'), {'CANCELLED'})
                active.name = 'Blender'
                self.assertEqual(runtime.dispatch(context, command), {'CANCELLED'})
                active.name = PRESET_NAME
                context.region.type = 'HEADER'
                self.assertFalse(actions.available(context, command)[0])
                self.assertEqual(runtime.dispatch(context, command), {'CANCELLED'})
        self.assertEqual(called, list(actions.LISTS))

    def test_chinese_launchers(self):
        catalog = runtime.default_catalog()
        actions.insert_lists(NS(preferences=NS(view=NS(language='zh_HANS', use_translate_interface=True))), catalog)
        self.assertEqual({n['label'] for n in walk(catalog) if n['command'] in actions.LISTS},
                         {'载入独立显示书签…', '应用视口预设…', '恢复视图书签…'})


if __name__ == '__main__':
    unittest.main()
