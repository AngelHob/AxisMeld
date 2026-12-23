# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Focused presentation and stale-dispatch checks. Actual window placement needs the GUI."""
from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menubar_ui_test import Layout, ROOT, load_ui


class PaletteParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch.object(sys, 'path', [str(ROOT / 'scripts/modules'), *sys.path]))
        cls.bar, modules = load_ui()
        cls.ui = cls.bar.palette
        cls.ctx = NS(mode='OBJECT', window=NS(modal_operators=[]), area=NS(tag_redraw=Mock()),
                     window_manager=NS(keyconfigs=NS(active=NS(name=cls.bar.PRESET_NAME))))
        cls.palette = NS(root='common.windows', source='captured', revision=3)
        entries = (('FILE_BROWSER', 'File Browser', '', 'FILEBROWSER'), ('PROJECT', 'Project', '', 'FILE_BLEND'))
        layout = NS(is_maya=lambda ctx: True, is_maya_panel=lambda ctx: True, _t=lambda ctx, en, zh: en,
                    _GROUPS=[None] * 4 + [('Files and Projects', '', entries)],
                    _TARGETS={key: (en, zh, icon) for key, en, zh, icon in entries},
                    window_editor_keys=lambda key: ('PROJECT',) if key.endswith('_editors') else (),
                    window_file_keys=lambda: tuple(row[0] for row in entries))
        dock = NS(return_menu_rows=lambda ctx: [('area', 'Return to 3D View')],
                  _panel_enabled=lambda ctx: True, _panel_token=lambda ctx, area: 'live-area')
        modules.update({'bl_ui.space_axismeld_layout': layout, 'bl_ui.space_axismeld_dock': dock})
        cls.enterClassContext(patch.dict(sys.modules, modules))
        cls.ui.bpy.context = cls.ctx

    def draw(self, node):
        layout = Layout()
        self.ui._row(layout, self.bar, self.ctx, self.palette, self.palette.root, 8, node)
        return layout.log

    def test_status_icon_body_and_gear_match_menu(self):
        node = dict(kind='command', id='a', label='Move', command='test', icon='MESH_CUBE',
                    indicator='checkbox', options={'kind': 'disabled', 'reason': 'Options unavailable'})
        with patch.object(self.ui.runtime, 'state', return_value=('checkbox', True)):
            direct = Layout()
            self.bar._draw_item(direct, self.ctx, node)
            palette = self.draw(node)
        self.assertEqual(palette[0], ('label', {'text': '', 'icon': 'CHECKBOX_HLT'}, True))
        self.assertEqual([item[2]['icon'] for item in palette[1:]], ['MESH_CUBE', 'PREFERENCES'])
        self.assertEqual([item[3].side for item in palette[1:]], ['BODY', 'OPTIONS'])
        self.assertEqual([item[4] for item in palette[1:]], [True, False])
        self.assertEqual([(row[2], row[4]) for row in direct.log[1:]], [(row[2], row[4]) for row in palette[1:]])
        self.assertTrue(all(row[1] == 'wm.axismeld_palette_action' for row in palette[1:]))

    def test_sections_and_unlabeled_separators_match_menu(self):
        for title in ('Scene Management', ''):
            node = dict(kind='separator', label=title)
            menu = Layout()
            self.bar._draw_item(menu, self.ctx, node)
            if title:
                self.assertEqual(self.draw(node), menu.log)
            else:
                self.assertEqual(self.draw(node), [('separator', dict(factor=.3, type='LINE'))])

    def test_native_menu_options_and_hidden_rows(self):
        from axismeld import menubar_native
        node = dict(kind='native', native_key='file.import', label='Import', icon='IMPORT',
                    options={'kind': 'command', 'command': 'file.import.options'})
        with patch.object(self.ui.host, 'native', menubar_native):
            shown = self.draw(node)
            self.assertEqual([row[3].side for row in shown if row[0] == 'operator'], ['HOST', 'OPTIONS'])
            self.assertEqual(shown[1][1]['icon'], 'TRIA_RIGHT')
            self.assertEqual(shown[-1][2]['icon'], 'PREFERENCES')
            self.assertTrue(shown[-1][4])
            with patch.object(self.ctx, 'scene', NS(render=NS(use_multiview=False)), create=True):
                self.assertEqual(self.draw(dict(node, native_key='windows.stereo')), [])

    def test_stale_source_only_offers_relink_on_persistent_panel(self):
        with patch.object(self.ui, '_source', return_value=None):
            for popup in (False, True):
                layout = Layout()
                self.ui._draw(layout, self.ctx, self.palette.root, self.palette, popup=popup)
                self.assertEqual(layout.log[0][1]['icon'], 'INFO')
                self.assertEqual([row[1] for row in layout.log if row[0] == 'operator'],
                                 [] if popup else ['wm.axismeld_relink_menu'])

    def test_window_providers_and_separator(self):
        first = dict(kind='separator', label='')
        with patch.object(self.bar, '_menu_nodes', return_value=[first]):
            nodes, prefix = self.ui._contents(self.bar, self.ctx, 'common.windows')
            self.assertEqual(nodes, [first])
            self.assertEqual([n['kind'] for n in prefix], ['return_view', 'separator', 'window_files'])
            self.assertEqual(self.draw(prefix[2])[0][1], 'AXISMELD_MT_palette_files')
            self.assertEqual(self.draw(prefix[0])[0][3].side, 'WINDOW')
        with patch.object(self.bar, '_menu_nodes', return_value=[dict(kind='command')]):
            _, prefix = self.ui._contents(self.bar, self.ctx, 'maya.common.windows.general_editors')
            self.assertEqual([n['kind'] for n in prefix], ['window_editor', 'separator'])
        _, entries = self.ui._contents(self.bar, self.ctx, self.ui._FILES)
        self.assertEqual([n['editor'] for n in entries], ['FILE_BROWSER', 'PROJECT'])
        self.assertFalse(self.ui._menu_in_tree(self.bar, 'common.file', self.ui._FILES))

    def test_window_actions_recheck_owner_revision_and_entry(self):
        op = self.ui.WM_OT_axismeld_palette_action()
        op.identifier, op.revision, op.side, op.index = self.ui._FILES, 3, 'WINDOW', 1
        op.add_to_shelf = False
        op.stamp = self.ui._stamp(self.ui._window_entries(self.ctx, op.identifier)[1], self.ctx.mode)
        execute = Mock(return_value={'FINISHED'})
        with (patch.object(self.ui, '_token', return_value='child'),
              patch.dict(self.ui._windows, child=self.palette),
              patch.object(self.ui, '_source', return_value=True) as source,
              patch.object(self.ui.runtime, '_override', return_value=nullcontext(), create=True),
              patch.object(self.ui.bpy, 'ops', NS(screen=NS(axismeld_open_editor=execute)), create=True)):
            self.assertEqual(op.execute(self.ctx), {'FINISHED'})
            execute.assert_called_once_with('EXEC_DEFAULT', False, editor='PROJECT')
            op.index = 0
            self.assertEqual(op.execute(self.ctx), {'CANCELLED'})
            op.index, op.revision = 1, 2
            self.assertEqual(op.execute(self.ctx), {'CANCELLED'})
            op.revision = 3
            source.return_value = None
            self.assertEqual(op.execute(self.ctx), {'CANCELLED'})
            self.assertEqual(execute.call_count, 1)


if __name__ == '__main__':
    unittest.main()
