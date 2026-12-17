# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the actual Outliner menu and operator without starting Blender."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


class Layout:
    def __init__(self, items=None):
        self.items = [] if items is None else items
        self.enabled = True

    def row(self):
        return Layout(self.items)

    def separator(self):
        pass

    def operator(self, name, **kwargs):
        props = NS(name=name, enabled=self.enabled, **kwargs)
        self.items.append(props)
        return props

    def prop(self, space, name, **kwargs):
        getattr(space, name)
        self.operator(name, **kwargs)


class OutlinerFlow(unittest.TestCase):
    def setUp(self):
        modules = {
            'bpy': NS(), 'bpy.types': NS(Header=object, Operator=object, Menu=object, Panel=object),
            'bpy.props': NS(EnumProperty=lambda **kwargs: kwargs),
            'bpy.app.translations': NS(contexts=NS()),
            'bl_ui.space_axismeld_layout': NS(is_maya_panel=lambda c: c.maya, _t=lambda c, en, zh: zh if c.zh else en),
        }
        self.enterContext(patch.dict(sys.modules, modules))
        path = Path(__file__).resolve().parents[2] / 'scripts/startup/bl_ui/space_outliner.py'
        spec = importlib.util.spec_from_file_location('bl_ui.space_outliner', path)
        self.ui = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ui)
        self.op = self.ui.OUTLINER_OT_axismeld_display()
        self.space = NS(type='OUTLINER', display_mode='VIEW_LAYER', use_filter_object=True,
                        use_filter_children=False, use_filter_collection=True, use_filter_object_content=True,
                        use_filter_object_data=False, use_filter_object_materials=True, use_filter_object_mesh=False,
                        filter_state='VISIBLE', filter_invert=True, filter_text='Rig', use_sync_select=False)
        self.context = NS(space_data=self.space, maya=True, zh=False)

    def draw(self):
        layout = Layout()
        self.ui.OUTLINER_MT_context_menu_view.draw(NS(layout=layout), self.context)
        return layout.items

    def apply(self, preset, **expected):
        before = vars(self.space).copy()
        self.op.preset = preset
        self.assertTrue(self.op.poll(self.context))
        self.assertEqual(self.op.execute(self.context), {'FINISHED'})
        self.assertEqual(vars(self.space), before | expected)
        self.assertFalse(next(i for i in self.draw() if getattr(i, 'preset', None) == preset).enabled)

    def test_hierarchy_and_contents(self):
        self.space.use_filter_object = False
        self.assertFalse(any(i.enabled for i in self.draw()[-3:]))
        self.apply('HIERARCHY', use_filter_object=True, use_filter_collection=False,
                   use_filter_children=True, use_filter_object_content=False)
        self.assertEqual([i.enabled for i in self.draw()[-3:]], [True, False, False])
        self.apply('COLLECTIONS', use_filter_collection=True, use_filter_object_content=True)
        self.assertTrue(all(i.enabled for i in self.draw()[-3:]))

    def test_selected_and_clear(self):
        self.space.use_filter_object = False
        self.apply('SELECTED', filter_invert=False, filter_state='SELECTED', use_filter_object=True)
        self.apply('ALL', filter_state='ALL')
        self.space.use_filter_object = False
        self.space.filter_invert = True
        self.apply('ALL', filter_invert=False)

    def test_native_fallback(self):
        for self.context.maya, self.space.type, self.space.display_mode in (
                (False, 'OUTLINER', 'VIEW_LAYER'), (True, 'OUTLINER', 'SCENES'),
                (True, 'OUTLINER', 'DATA_API'), (True, 'VIEW_3D', None)):
            self.assertFalse(self.op.poll(self.context))
            items = self.draw()
            self.assertEqual([i.name for i in items], ['outliner.show_active', 'outliner.expanded_toggle',
                             'outliner.show_hierarchy', 'outliner.show_one_level', 'outliner.show_one_level'])
            self.assertFalse(items[-1].open)

    def test_labels_and_dispatch(self):
        self.assertEqual(self.draw()[5].text, 'Object Hierarchy Only')
        self.context.zh = True
        rows = self.draw()[5:]
        self.assertEqual([i.text for i in rows], ['仅对象层级', '集合和对象', '仅选中对象', '清除对象状态筛选',
                                                  '对象内容', '对象数据', '已分配材质'])
        self.assertEqual([i.preset for i in rows[:4]], ['HIERARCHY', 'COLLECTIONS', 'SELECTED', 'ALL'])
        for row in rows[:4]:
            self.assertEqual(self.op.description(self.context, row), row.text)


if __name__ == '__main__':
    unittest.main()
