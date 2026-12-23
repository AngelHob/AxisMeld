# SPDX-License-Identifier: GPL-2.0-or-later
"""History Operations content and event-entry boundary; no Maya code execution."""
import ast
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import hotbox_catalog, hotbox_runtime
from axismeld.commands import baseline_bindings
from axismeld.keymap import generate_keymaps


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.get('children', ()))


class HistoryHotboxTest(unittest.TestCase):
    def root(self):
        nodes = {n['id']: n for n in walk(hotbox_catalog.default_catalog())}
        self.assertTrue('context.history' in nodes, 'A + LMB History Operations is missing')
        return nodes['context.history']

    def test_all_eight_reference_slots_and_two_independent_options(self):
        root = self.root()
        self.assertEqual(root['presentation'], 'radial')
        self.assertEqual(len(root['children']), 8)
        rows = {n['direction']: n for n in root['children']}
        self.assertEqual({d: (n['label'], n['command']) for d, n in rows.items()}, {
            'W': ('Select Linked Inputs…', 'context.select_modifier_inputs'),
            'E': ('Select Modifier Users…', 'context.select_modifier_outputs'),
            'N': ('Enable Output Modifiers…', 'context.enable_modifier_outputs'),
            'S': ('Disable Output Modifiers…', 'context.disable_modifier_outputs'),
            'NW': ('Delete History', 'edit.bake_selected'),
            'NE': ('Delete Non-Deformer History', 'edit.bake_selected_non_deform'),
            'SE': ('Freeze Transformations', 'transform.apply_all'),
            'SW': ('Reset Transformations', 'transform.reset_all'),
        })
        for direction, node in rows.items():
            self.assertEqual((node['kind'], node['enabled']), ('command', True))
            self.assertTrue(node['reason'])
            self.assertIn(node['command'], hotbox_runtime.SUPPORTED_COMMANDS)
            if direction not in {'SE', 'SW'}:
                self.assertEqual(node['children'], [])
                continue
            option, = node['children']
            self.assertEqual((option['id'], option['kind'], option['command'], option['enabled']),
                             (node['id'] + '.options', 'command', node['command'] + '.options', True))
            self.assertIn(option['command'], hotbox_runtime.SUPPORTED_COMMANDS)
            self.assertEqual(option['children'], [])
        hotbox_runtime.serialize_snapshot(hotbox_runtime.make_snapshot(generation=1))

    def test_existing_frame_command_remains_single_binding_and_user_rebindable(self):
        self.root()
        for key in ('A','F20'):
            bindings=baseline_bindings()
            bindings['view.frame_all']={**bindings['view.frame_all'],'type':key}
            data=generate_keymaps([('3D View',{'space_type':'VIEW_3D','region_type':'WINDOW'},{'items':[]})],bindings)
            rows=[item for _name,_context,content in data for item in content['items']
                  if item[0]=='wm.axismeld_command' and item[2]['properties']==[('command','view.frame_all')]]
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0][1]['type'],key)

    def test_keyboard_only_arms_history_and_menu_frame_all_stays_immediate(self):
        # Run the actual adapter with only Blender-dependent services replaced.
        path = ROOT / 'scripts/modules/axismeld/adapter.py'
        spec = importlib.util.spec_from_file_location('axismeld._history_test_adapter', path)
        adapter = importlib.util.module_from_spec(spec)
        history = Mock(return_value={'RUNNING_MODAL'})
        frame = Mock(return_value={'FINISHED'})
        bpy = NS(ops=NS(view3d=NS(axismeld_hotbox=history, view_all=frame)))
        with patch.dict(sys.modules, {'bpy': bpy, 'axismeld.primitive_workflow': NS(),
                                      'axismeld.modeling_adapter': NS()}):
            spec.loader.exec_module(adapter)
        context = NS(mode='OBJECT')
        command = 'view.frame_all'
        with (patch.object(adapter, 'available', autospec=True, return_value=(True, '')) as available,
              patch.object(hotbox_runtime, 'snapshot', return_value='checked_snapshot') as snapshot):
            self.assertEqual(adapter.run(context, command, keyboard_tool_session=True), {'RUNNING_MODAL'})
            history.assert_called_once_with('INVOKE_DEFAULT', menu_json='checked_snapshot',
                                            tool_menu='context.history', use_trigger_event=True)
            frame.assert_not_called()
            self.assertEqual(adapter.run(context, command, invoke=False), {'FINISHED'})
            frame.assert_called_once_with('EXEC_DEFAULT', center=False)
            history.assert_called_once()
            snapshot.assert_called_once_with(context, include_workflows=False, direct_root='context.history')
            self.assertEqual(available.call_args_list, [call(context, command, invoke=True),
                                                        call(context, command, invoke=False)])

    def test_real_command_entry_rejects_repeat_and_preserves_rebound_trigger(self):
        path=ROOT/'scripts/startup/bl_operators/axismeld.py'
        tree=ast.parse(path.read_text(encoding='utf-8'))
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='WM_OT_axismeld_command')
        invoke=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='invoke')
        from axismeld import interaction_keys
        from axismeld.commands import VIEW_MODE_KEYS
        from axismeld.context_conversion_hotbox import CONVERSION_HOTBOX
        from axismeld.context_hotbox import COMPONENT_HOTBOX
        from axismeld.context_modeling_hotbox import MODEL_HOTBOX
        from axismeld.creation_hotbox import CREATE_HOTBOX
        from axismeld.history_hotbox import HISTORY_TRIGGER
        from axismeld.modeling_mesh import SMOOTH_KEYS
        from axismeld.tool_hotbox import CURRENT_TOOL_HOTBOX, TOOL_ROOTS
        namespace = dict(interaction_keys=interaction_keys, SMOOTH_KEYS=SMOOTH_KEYS, VIEW_MODE_KEYS=VIEW_MODE_KEYS,
                         CONVERSION_HOTBOX=CONVERSION_HOTBOX, CURRENT_TOOL_HOTBOX=CURRENT_TOOL_HOTBOX,
                         MODEL_HOTBOX=MODEL_HOTBOX, CREATE_HOTBOX=CREATE_HOTBOX,
                         COMPONENT_HOTBOX=COMPONENT_HOTBOX, TOOL_ROOTS=TOOL_ROOTS, HISTORY_TRIGGER=HISTORY_TRIGGER)
        exec(compile(ast.Module(body=[invoke],type_ignores=[]),str(path),'exec'),namespace)
        calls=[]
        owner=NS(command='view.frame_all',
                 _run=lambda *args,**kwargs:calls.append((args,kwargs)) or {'FINISHED'})
        for key in ('A','F20'):
            event=NS(type=key,value='PRESS',is_repeat=True)
            self.assertEqual(namespace['invoke'](owner,NS(),event),{'CANCELLED'})
            self.assertEqual(calls,[])
            event.is_repeat=False
            self.assertEqual(namespace['invoke'](owner,NS(),event),{'FINISHED'})
            self.assertTrue(calls[0][1]['keyboard_tool_session'])
            calls.clear()
        event = NS(type='LEFTMOUSE', value='PRESS', is_repeat=False)
        self.assertEqual(namespace['invoke'](owner, NS(), event), {'FINISHED'})
        self.assertFalse(calls[0][1]['keyboard_tool_session'])


if __name__=='__main__':unittest.main()
