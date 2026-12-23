# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise toolbox grouping and the TOPBAR adapter without registering a Blender GUI."""
import ast
from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld.toolbox_tools import project
from axismeld.workflows.shared import TOOLBOX
from axismeld.workflows import TOOLS


def tool(identifier, icon='test'):
    return NS(idname=identifier, label=identifier, icon=icon)


FIXED = frozenset('builtin.' + key for key in TOOLBOX.split() if key in TOOLS)


def names(rows):
    return [row[0].idname if row else None for row in rows]


class Grouping(unittest.TestCase):
    def test_filter_fixed_and_keep_uncaptured_group_members(self):
        select = tool('builtin.select')
        box, move, scale = map(tool, ('builtin.select_box', 'builtin.move', 'builtin.scale'))
        cage = tool('builtin.scale_cage')
        items, rows = project([None, (select, box), None, move, None, (scale, cage),
                               (box,), cage, None], FIXED, '', {})
        self.assertEqual(names(rows), ['builtin.select', None, 'builtin.scale_cage'])
        self.assertEqual([r[1] for r in rows if r], [(), ()])
        self.assertIs(items[box.idname], box)

    def test_native_member_indices_and_removal(self):
        a, b, c = map(tool, ('builtin.annotate', 'builtin.annotate_line', 'addon.another'))
        state = {}
        _, rows = project([(a, None, b, c)], FIXED, c.idname, state)
        self.assertEqual(state, {a.idname: 3})
        self.assertEqual(rows[0], (c, (a, None, b, c)))
        self.assertEqual(names(project([(a, None, b, c)], FIXED, '', state)[1]), [c.idname])
        self.assertEqual(names(project([(a, b)], FIXED, '', state)[1]), [a.idname])

    def test_plugin_order_and_no_phantom_groups(self):
        a, b, c = map(tool, ('addon.left', 'addon.right', 'builtin.measure'))
        _, rows = project(iter([(), None, None, (None, a, None, None, b, None),
                                None, (a, b), None, c, None]), FIXED, '', {})
        self.assertEqual(rows, [(a, (a, None, b)), None, (c, ())])

    def test_empty_and_unknown_mode(self):
        self.assertEqual(project([None, (), (None,), None], FIXED, '', {}), ({}, []))


class Feedback(unittest.TestCase):
    def test_no_slot_and_live_selection(self):
        from axismeld.toolbox_tools import fixed_buttons
        for key in ('select_box', 'select_lasso', 'select_circle', 'move'):
            keys = fixed_buttons(TOOLBOX, 'builtin.' + key)
            self.assertEqual(keys[0], 'select_box' if key == 'move' else key)
            self.assertEqual(keys[1:], 'move rotate scale | transform toggle | quad focus | fit'.split())

    def test_q_cycle_and_interruptions(self):
        from axismeld.toolbox_tools import select_step
        box, lasso, circle = ('builtin.select_box', 'builtin.select_lasso', 'builtin.select_circle')
        prev = None
        active = box
        for n, expected in enumerate((box, lasso, circle, box)):
            prev = select_step(prev, 1, active, n * .1, .4, True)
            self.assertEqual(prev[1], expected)
            active = expected
        for args in ((2, box, .4, .4, True), (1, circle, .4, .4, True),
                     (1, box, .4, .4, False), (1, box, 1.2, .4, True)):
            self.assertEqual(select_step(prev, *args)[1], box)

    def test_q_previous_event_trigger_failure_and_hotbox(self):
        from axismeld.toolbox_tools import end_select_sequence, select_press
        end_select_sequence()
        self.addCleanup(end_select_sequence)
        active = NS(idname='builtin.select_lasso')
        identity = NS(as_pointer=lambda: 42)
        context = NS(window=identity, area=identity, region=identity, mode='OBJECT', active_object=None,
                     workspace=NS(session_uid=1, tools=NS(from_space_view3d_mode=lambda *a, **k: active)),
                     preferences=NS(inputs=NS(mouse_double_click_time=500)))
        q = NS(type_prev='Q', value_prev='RELEASE')

        def activate(name):
            active.idname = name
            return {'FINISHED'}

        with patch('time.monotonic', return_value=11.0):
            select_press(context, q, activate)
            self.assertEqual(active.idname, 'builtin.select_box')
            select_press(context, q, activate)
            self.assertEqual(active.idname, 'builtin.select_lasso')
            select_press(context, NS(type_prev='LEFTMOUSE', value_prev='RELEASE'), activate)
            self.assertEqual(active.idname, 'builtin.select_box')
            select_press(context, q, lambda name: {'CANCELLED'})
            select_press(context, q, activate)
            self.assertEqual(active.idname, 'builtin.select_box')
            end_select_sequence()
            select_press(context, q, activate)
            self.assertEqual(active.idname, 'builtin.select_box')
            context.mode = 'EDIT_MESH'
            select_press(context, q, activate)
            self.assertEqual(active.idname, 'builtin.select_box')


class Adapter(unittest.TestCase):
    def setUp(self):
        # Load only the real toolbar functions; unrelated Blender operators need a host.
        path = ROOT / 'scripts/startup/bl_ui/space_axismeld_layout.py'
        tree = ast.parse(path.read_text(encoding='utf8'))
        wanted = {'toolbox_key_available', '_mode_tools', '_mode_button', '_mode_tool_valid', 'toolbox_region',
                  '_shelf_builtin_key', '_selection_menu', 'AXISMELD_MT_toolbox_group', 'TOPBAR_PT_axismeld_toolbox'}
        action = next(node for node in tree.body if getattr(node, 'name', '') == 'WM_OT_axismeld_shelf_action')
        execute = next(method for method in action.body if getattr(method, 'name', '') == 'execute')
        wanted.add('_double_click_hint')
        self.action_label = next(ast.literal_eval(field.value) for field in action.body
                                 if isinstance(field, ast.Assign) and field.targets[0].id == 'bl_label')
        describe = next(method for method in action.body if getattr(method, 'name', '') == 'description')
        describe.decorator_list = []
        tree.body = [node for node in tree.body if getattr(node, 'name', '') in wanted]
        tree.body.append(describe)
        tree.body.append(execute)
        self.tools = [(tool('builtin.bevel'), tool('addon.test', None)), tool('builtin.measure')]
        self.source = object()
        self.calls = []
        self.ctx = NS(area=NS(type='TOPBAR'), region=NS(type='TOOLS'), mode='EDIT_MESH',
                      active_object=NS(session_uid=11), space_data=NS(as_pointer=lambda: 77),
                      workspace=NS(session_uid=1, tools=NS(from_space_view3d_mode=lambda *a, **k:
                                                          NS(idname='addon.test'))))
        cls = NS(_tool_group_active={}, tools_from_context=lambda ctx: self.calls.append(ctx) or iter(self.tools))
        helper = NS(_tool_class_from_space_type=lambda space: cls if space == 'VIEW_3D' else None,
                    _icon_value_from_icon_handle=lambda name: 10)
        modules = {'bl_ui': NS(), 'bl_ui.space_toolsystem_common': NS(ToolSelectPanelHelper=helper)}
        self.enterContext(patch.dict(sys.modules, modules))
        self.ui = dict(Menu=object, Panel=object, _toolbox_fixed=FIXED, _TOOLS=TOOLS, TOOLBOX=TOOLBOX,
                       is_maya=lambda c: True, _source=lambda c: self.source, _view=lambda s: nullcontext(),
                       bpy=NS(context=self.ctx, app=NS(translations=NS(pgettext_iface=lambda text: text))),
                       menubar_runtime=NS(source_token=lambda c: 'view1'))
        exec(compile(tree, str(path), 'exec'), self.ui)

    def test_tooltips_name_the_actual_tool_and_shortcut(self):
        self.assertEqual(self.action_label, '')
        self.ui.update(__package__='bl_ui', _PRIMITIVES={}, _t=lambda c, en, zh: zh if c.chinese else en)
        keys = NS(mesh_menu_shortcut=lambda c, tool, **kw: 'Ctrl+Shift+RMB' if tool == 'builtin.extrude_region' else '')
        props = NS(key='', toolbox_id='builtin.extrude_region', recent='', axismeld_toolbox_button=True,
                   axismeld_double_command='', axismeld_shelf_index=-1)
        with patch.dict(sys.modules, {'bl_ui.space_axismeld_toolkit_keys': keys}):
            for chinese, label, hint in ((False, 'Extrude Region', 'Double-click for Tool Settings'),
                                         (True, '整体挤出', '双击显示工具设置')):
                self.ctx.chinese = chinese
                props.toolbox_label = label
                lines = self.ui['description'](None, self.ctx, props).splitlines()
                self.assertEqual(lines[:2], [label, hint])
                self.assertEqual(len(lines), 3)
                self.assertTrue(lines[-1].endswith('Ctrl+Shift+RMB'))

    def test_source_mode_and_unregistered_item_refuse_stale_button(self):
        _, rows, active, stamp = self.ui['_mode_tools'](self.source)
        self.assertEqual(names(rows), ['addon.test', 'builtin.measure'])
        self.assertEqual(self.calls, [self.ctx])
        props = NS(axismeld_toolbox_button=True, axismeld_shelf_index=-1, key='', recent='',
                   toolbox_source=stamp, toolbox_id=active)
        valid = self.ui['_mode_tool_valid']
        self.assertTrue(valid(self.source, props))
        self.ctx.mode = 'POSE'
        self.assertFalse(valid(self.source, props))
        self.ctx.mode = 'EDIT_MESH'
        self.ctx.active_object.session_uid += 1
        self.assertFalse(valid(self.source, props))
        self.ctx.active_object.session_uid -= 1
        self.tools.clear()
        self.assertFalse(valid(self.source, props))

    def test_hidden_tool_is_no_longer_a_toolbar_drag_source(self):
        self.ui['_recent_item'] = lambda *args, **kw: tool('builtin.measure')
        available = self.ui['toolbox_key_available']
        self.assertFalse(available(self.ctx, 'measure'))
        self.assertTrue(available(self.ctx, 'select_lasso'))
        self.assertFalse(self.calls)

    def test_single_column_has_only_general_buttons(self):
        calls = []
        def op(name, **kw):
            props = NS()
            calls.append((name, kw, props))
            return props
        layout = NS(column=lambda **kw: layout, context_string_set=lambda *a: None,
                    operator_menu_hold=op, operator=op, separator=lambda **kw: None)
        keys = []
        self.ui.update(_button=lambda *a, **kw: keys.append(a[3]), _recent_item=lambda *a, **kw: None)
        panel = self.ui['TOPBAR_PT_axismeld_toolbox']
        self.assertEqual((panel.bl_space_type, panel.bl_region_type), ('TOPBAR', 'TOOLS'))
        panel.draw(NS(layout=layout), self.ctx)
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(self.ui['_mode_tools'](self.source, groups=False)[1])
        self.assertEqual(calls, [])
        self.assertEqual(keys, 'select_box move rotate scale transform toggle quad focus fit'.split())

    def test_selection_menu_order_and_stale_source(self):
        self.tools = [tuple(map(tool, ('builtin.select_circle', 'builtin.select_box', 'builtin.select_lasso')))]
        _, rows, _, stamp = self.ui['_mode_tools'](self.source)
        self.assertFalse(rows)
        ops = []

        def op(name, **kw):
            item = NS(key='', recent='', axismeld_shelf_index=-1)
            ops.append(item)
            return item

        layout = NS(operator=op)
        self.ctx.button_operator = NS(key='select_box', toolbox_source=stamp, axismeld_toolbox_button=True)
        menu = self.ui['AXISMELD_MT_toolbox_group']
        menu.draw(NS(layout=layout), self.ctx)
        self.assertEqual([op.toolbox_id for op in ops],
                         ['builtin.select_box', 'builtin.select_lasso', 'builtin.select_circle'])
        for item in ops:
            self.assertTrue(self.ui['_mode_tool_valid'](self.source, item))
        self.ctx.mode = 'OBJECT'
        menu.draw(NS(layout=layout), self.ctx)
        self.assertEqual(len(ops), 3)
        self.assertFalse(self.ui['_mode_tool_valid'](self.source, ops[0]))

    def test_activate_and_double_click_in_current_mode_only(self):
        _, _, active, stamp = self.ui['_mode_tools'](self.source)
        events = []

        def settings(*args):
            events.append('settings')
            return {'FINISHED'}

        def activate(*args, **kwargs):
            events.append(kwargs)
            return {'FINISHED'}

        settings.poll = lambda: True
        self.ui['bpy'].ops = NS(wm=NS(tool_set_by_id=activate), view3d=NS(axismeld_show_tool_settings=settings))
        props = NS(axismeld_toolbox_button=True, axismeld_shelf_index=-1, key='', recent='',
                   toolbox_source=stamp, toolbox_id=active, axismeld_handoff_source='', axismeld_show_settings=False)
        execute = self.ui['execute']
        self.assertEqual(execute(props, self.ctx), {'FINISHED'})
        props.axismeld_show_settings = True
        self.assertEqual(execute(props, self.ctx), {'FINISHED'})
        props.toolbox_id = 'builtin.bevel'
        self.assertEqual(execute(props, self.ctx), {'CANCELLED'})
        self.ctx.mode = 'POSE'
        props.axismeld_show_settings = False
        self.assertEqual(execute(props, self.ctx), {'CANCELLED'})
        self.assertEqual(events, [dict(name='addon.test', space_type='VIEW_3D', cycle=False), 'settings'])

    def test_legacy_toggle_and_shelf_copy_search_instead_of_opening_another_column(self):
        calls = []
        self.ui['_toolbox_origin'] = lambda ctx: (self.source, 'stamp')
        self.ui['bpy'].ops = NS(wm=NS(axismeld_toolbox_search=lambda *a, **kw: calls.append(kw) or {'INTERFACE'}))
        for index in (-1, 3):
            props = NS(key='toggle', axismeld_shelf_index=index, axismeld_handoff_source='', toolbox_id='')
            self.assertEqual(self.ui['execute'](props, self.ctx), {'FINISHED'})
        self.assertEqual(calls, [dict(origin='stamp')] * 2)

    def test_toolbar_is_not_the_menu_or_shelf(self):
        self.assertTrue(self.ui['toolbox_region'](self.ctx))
        self.ctx.region.type = 'HEADER'
        self.assertFalse(self.ui['toolbox_region'](self.ctx))
        self.ctx.region.type = 'TOOLS'
        self.ctx.area.type = 'VIEW_3D'
        self.assertFalse(self.ui['toolbox_region'](self.ctx))


if __name__ == '__main__':
    unittest.main()
