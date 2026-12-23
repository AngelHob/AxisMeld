# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the Channel Box menu and operator without importing Blender."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Layout:
    def __init__(self):
        self.ops = []

    def row(self):
        return self

    def operator(self, identifier, **kwargs):
        op = NS()
        if identifier == 'ui.axismeld_channel_action':
            self.ops.append(op)
        return op

    def context_string_set(self, key, value):
        setattr(self, key, value)

    def menu(self, identifier, **kwargs):
        pass

    def separator(self):
        pass


class Target:
    def __init__(self, uid, name, mesh):
        self.session_uid, self.name, self.data = uid, name, mesh
        self.is_editable = True
        self.animation_data = self.library = self.override_library = None
        self.rotation_mode = 'XYZ'
        self.lock_location = [False] * 3
        self.location = [uid, 2, 3]

    def as_pointer(self):
        return id(self)

    def select_get(self, **kw):
        return True

    def is_property_readonly(self, path):
        return False


class MenuTargets(unittest.TestCase):
    def setUp(self):
        channels = load('channel_actions', SOURCE / 'scripts/modules/axismeld/channel_actions.py')
        helpers = NS(_GROUPS=(), is_maya_panel=lambda c: True, _t=lambda c, en, zh: en)
        bpy = NS(app=NS(handlers=NS(persistent=lambda f: f)))
        ui = ModuleType('bl_ui')
        ui.__path__ = [str(DOCK / 'scripts/startup/bl_ui')]
        package = ModuleType('axismeld')
        package.__path__ = [str(SOURCE / 'scripts/modules/axismeld')]
        package.channel_actions = channels
        package.normal_toolkit = NS(classes=(), GROUPS=())
        package.normal_transfer = NS(classes=())
        package.transform_options = NS(channel_source=lambda ctx: '')
        modules = {'bpy': bpy, 'bpy.props': NS(BoolProperty=lambda **kw: kw.get('default', False),
                                              IntProperty=lambda **kw: kw.get('default', 0),
                                              StringProperty=lambda **kw: kw.get('default', ''),
                                              EnumProperty=dict, FloatProperty=dict, FloatVectorProperty=dict),
                   'bpy.types': NS(Menu=object, Operator=object, Panel=object, Gizmo=object, GizmoGroup=object),
                   'bl_ui': ui, 'axismeld': package,
                   'bl_ui.space_axismeld_layout': helpers,
                   'mathutils': NS(Matrix=object, Vector=object),
                   'rna_prop_ui': NS(draw=None, rna_idprop_quote_path=None),
                   '_bpy_internal.filesystem.locking': NS(mutex_lock_and_open=None),
                   'axismeld.runtime': NS(profile_directory=None),
                   'bpy_extras.anim_utils': NS(action_ensure_channelbag_for_slot=None,
                                               action_get_channelbag_for_slot=None,
                                               AutoKeying=NS(autokeying_options=lambda c: None))}
        bpy.types, bpy.props = modules['bpy.types'], modules['bpy.props']
        mocks = patch.dict(sys.modules, modules)
        mocks.start()
        self.addCleanup(mocks.stop)
        self.dock = load('bl_ui.space_axismeld_dock', DOCK / 'scripts/startup/bl_ui/space_axismeld_dock.py')
        self.enterContext(patch.object(package.connection_editor, 'draw_break',
                                       lambda layout, context, token, view, mask: None))
        self.enterContext(patch.object(self.dock.channel_keys, 'draw', lambda layout, ctx, mask: None))
        mesh = NS(session_uid=99, library=None, override_library=None)
        self.a, self.b, self.c = (Target(i, name, mesh) for i, name in enumerate(('A', 'B', 'C'), 1))
        self.ctx = NS(workspace=NS(session_uid=10), window=NS(as_pointer=lambda: 21),
                      area=NS(type='VIEW_3D', axismeld_channel_detached=True, as_pointer=lambda: 42),
                      screen=NS(session_uid=12, is_animation_playing=False),
                      scene=NS(session_uid=4, is_nla_tweakmode=False, is_editable=True,
                               frame_current=1, frame_subframe=0),
                      mode='OBJECT', view_layer=NS(name='Layer'), active_object=self.a,
                      selected_objects=[self.a, self.b], selected_editable_objects=[self.a, self.b])

    def menu(self, clicked=0):
        ui = Layout()
        self.dock._channel_menu(ui, self.ctx, clicked)
        return {op.operation: op for op in ui.ops}

    def execute(self, item):
        op = self.dock.UI_OT_axismeld_channel_action()
        op.report = lambda levels, text: self.assertEqual(levels, {'WARNING'})
        for field, default in type(op).__annotations__.items():
            setattr(op, field, getattr(item, field, default))
        return op.execute(self.ctx)

    def test_common_implicit_root_and_matching_child_name(self):
        class Collection:
            name = 'Scene Collection'

            def __init__(self, obj):
                self.objects = {obj.name: obj}
                self.children = []

        root = self.ctx.scene.collection = Collection(self.a)
        self.ctx.region = NS(width=250)
        self.ctx.preferences = NS(system=NS(ui_scale=1), ui_styles=[NS(widget=NS(points=11))])
        self.enterContext(patch.dict(sys.modules, blf=NS(size=lambda *args: None)))
        self.enterContext(patch.object(self.dock.modifier_fields, 'deformers', lambda obj: ()))
        # A root-only membership must not allocate any layout, including an empty column.
        self.dock._channel_membership(NS(), self.ctx, self.a)
        child = Collection(self.a)
        root.children.append(child)
        self.assertEqual(list(self.dock._direct_collections(root, self.a)), [root, child])
        labels = []
        column = NS(label=lambda **row: labels.append(row))
        self.dock._channel_membership(NS(column=lambda **kw: column), self.ctx, self.a)
        self.assertEqual(labels, [dict(text=child.name, icon='OUTLINER_COLLECTION', translate=False)])
        self.assertEqual(list(root.objects.values()), [self.a])

    def test_same_active_shared_mesh_replacement(self):
        op = self.menu()['LOCK']
        self.ctx.selected_editable_objects = [self.a, self.c]
        result = self.execute(op)
        self.assertEqual((result, self.a.lock_location[0], self.c.lock_location[0]),
                         ({'CANCELLED'}, False, False))
        self.assertEqual(self.execute(self.menu()['LOCK']), {'FINISHED'})
        self.assertEqual([o.lock_location[0] for o in (self.a, self.b, self.c)], [True, False, True])

    def test_same_members_reordered_and_old_operator_api(self):
        op = self.menu()['LOCK']
        self.ctx.selected_editable_objects.reverse()
        self.assertEqual(self.execute(op), {'FINISHED'})
        old = NS(operation='UNLOCK', token=self.dock._channel_token(self.ctx), mask=1)
        self.assertEqual(self.execute(old), {'FINISHED'})
        self.assertFalse(any(self.b.lock_location))

    def test_header_all_writers_cancel_before_apply(self):
        token = self.dock._channel_token(self.ctx)
        self.dock._channel_selection[token] = (1, 0)
        self.dock._channel_clipboard['location', 0] = 5
        ops = self.menu(None)
        self.ctx.selected_editable_objects = [self.a]
        self.assertEqual(set(ops), {'LOCK', 'UNLOCK', 'KEY', 'PASTE', 'RESET', 'LOCK_HIDE',
                                     'KEY_ALL', 'BREAKDOWN', 'BREAKDOWN_ALL',
                                     'MUTE', 'MUTE_ALL', 'UNMUTE', 'UNMUTE_ALL'})
        with patch.object(self.dock.channel_actions, 'apply_selected',
                          return_value=self.dock.channel_actions.Result()) as apply:
            for op in ops.values():
                self.assertEqual(self.execute(op), {'CANCELLED'})
            apply.assert_not_called()
        self.assertEqual(self.dock._channel_selection[token], (1, 0))

    def test_pose_only_active_rig_selection(self):
        rig = self.ctx.active_object = Target(42, 'Rig', self.a.data)
        for bone in (self.a, self.b, self.c):
            bone.id_data, bone.bone = rig, NS(use_connect=False)
        self.ctx.mode = 'POSE'
        self.ctx.active_pose_bone = self.a
        self.ctx.selected_pose_bones_from_active_object = [self.a, self.b]
        op = self.menu()['LOCK']
        self.ctx.selected_pose_bones_from_active_object = [self.a, self.c]
        self.assertEqual(self.execute(op), {'CANCELLED'})
        op = self.menu()['LOCK']
        self.ctx.selected_editable_objects = []
        self.assertEqual(self.execute(op), {'FINISHED'})
        self.assertEqual([b.lock_location[0] for b in (self.a, self.b, self.c)], [True, False, True])


SOURCE = DOCK = ROOT
if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--source', type=Path, default=ROOT)
    parser.add_argument('--dock', type=Path, default=ROOT)
    args, rest = parser.parse_known_args()
    SOURCE, DOCK = args.source.resolve(), args.dock.resolve()
    unittest.main(argv=[sys.argv[0], *rest])
