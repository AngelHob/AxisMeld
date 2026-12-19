# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Blend selected visible edit vertices from Basis or one chosen sibling."""

from hashlib import sha256
from math import isfinite
from struct import Struct

import bmesh
import bpy
from bpy.props import EnumProperty, FloatProperty, StringProperty

from . import popup_choices, sculpt_targets
from .custom_axis import text
from .translations import iface


def _sources(context, clone):
    view, obj = context.space_data, context.edit_object
    edit = context.preferences.edit
    if (context.mode != 'EDIT_MESH' or not obj or obj != context.active_object or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or not context.region_data or
            tuple(context.objects_in_mode) != (obj,) or obj.modifiers or
            tuple(context.tool_settings.mesh_select_mode) != (True, False, False) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            context.screen.is_animation_playing or not edit.use_global_undo or not edit.undo_steps):
        return ()
    mesh, active = obj.data, obj.active_shape_key
    keys = mesh.shape_keys
    if (mesh.users != 1 or mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z or
            not 0 < mesh.total_vert_sel <= 65536 or not active or not keys or not keys.use_relative or
            not 2 <= len(keys.key_blocks) <= 256 or
            any(x.library or x.override_library or not x.is_editable or x.animation_data
                for x in (obj, mesh, keys))):
        return ()
    basis = keys.reference_key
    if (not basis or basis != keys.key_blocks[0] or active == basis or active.relative_key != basis or
            active.lock_shape or active.mute or active.vertex_group or
            any(k.relative_key == active for k in keys.key_blocks if k != active)):
        return ()
    if not clone:
        return (basis,)
    return tuple(k for k in keys.key_blocks if k != active and k != basis and
                 k.relative_key == basis and not k.lock_shape and not k.mute and not k.vertex_group)


def _plan(context, command):
    from .menubar_runtime import source_token

    body = command.removesuffix('.options')
    if body not in sculpt_targets.VERTEX_ROWS or not (token := source_token(context)):
        return None
    sources = _sources(context, body == 'sculpt.clone_target')
    if not sources:
        return None
    obj = context.edit_object
    mesh = obj.data
    keys = mesh.shape_keys
    bm = bmesh.from_edit_mesh(mesh)
    layers = bm.verts.layers.shape
    blocks = tuple((k.as_pointer(), k.name) for k in keys.key_blocks)
    # Native shape enum indexes the BMesh layers, then looks up a KeyBlock at the same index.
    if (tuple(layers.keys()) != tuple(name for _, name in blocks) or
            not 0 < len(bm.verts) <= 1_000_000 or
            mesh.total_vert_sel * len(sources) > 262144):
        return None
    selected = [(i, v) for i, v in enumerate(bm.verts) if v.select]
    if len(selected) != mesh.total_vert_sel or any(v.hide for _, v in selected):
        return None
    digest = sha256()
    index_co = Struct('<I3f')
    xyz = Struct('<3f')
    for index, vert in selected:
        if not all(map(isfinite, vert.co)):
            return None
        digest.update(index_co.pack(index, *vert.co))
    choices = []
    for key in sources:
        layer = layers[key.name]
        differs = False
        for _, vert in selected:
            co = tuple(vert[layer])
            if not all(map(isfinite, co)):
                return None
            digest.update(xyz.pack(*co))
            differs |= co != tuple(vert.co)
        if differs:
            choices.append(key.name)
    if not choices:
        return None
    return (token, command, obj.session_uid, obj.name, mesh.session_uid, keys.session_uid, blocks,
            obj.active_shape_key_index, obj.active_shape_key.name,
            len(bm.verts), len(bm.edges), len(bm.faces), digest.digest(), len(selected), tuple(choices))


class AXISMELD_OT_target_vertices(bpy.types.Operator):
    bl_idname = 'axismeld.target_vertices'
    bl_label = 'Blend Selected Shape Key Vertices'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: EnumProperty(items=popup_choices.items('source'), options={'SKIP_SAVE'})
    factor: FloatProperty(default=1.0, min=0.001, max=1.0, subtype='FACTOR', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(_sources(context, False))

    def invoke(self, context, event):
        self._plan = _plan(context, self.command)
        if not self._plan:
            self.report({'WARNING'}, text(context, 'Select visible vertices with different compatible source positions.',
                                          '请选择与兼容来源位置不同的可见顶点。'))
            return {'CANCELLED'}
        names = self._plan[-1]
        body = self.command.removesuffix('.options')
        self._options = body != self.command
        self._clone = body == 'sculpt.clone_target'
        choices = [(str(i), name, '') for i, name in enumerate(names)]
        if len(names) > 1:
            choices.insert(0, ('NONE', text(context, 'Choose a source', '请选择来源'), ''))
        popup_choices.bind(self, source=choices)
        self.source = choices[0][0]
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=iface(sculpt_targets.VERTEX_ROWS[body][2] + '…'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._plan[3] + ' / ' + self._plan[8], translate=False)
        layout.label(text=text(context, 'Selected vertices: ', '已选顶点数：') + str(self._plan[-2]),
                     translate=False)
        if self._clone:
            layout.prop(self, 'source', text=text(context, 'Copy from', '复制来源'), translate=False)
        else:
            layout.label(text=text(context, 'Restore toward Basis: ', '还原至基形：') + self._plan[-1][0],
                         translate=False)
        if self._options:
            layout.prop(self, 'factor', text=text(context, 'Blend', '混合比例'), translate=False)
        else:
            layout.label(text=text(context, 'Replace selected positions (100%)', '替换选中顶点位置（100%）'),
                         translate=False)

    def execute(self, context):
        plan = getattr(self, '_plan', None)
        self._plan = None
        if not plan or plan != _plan(context, self.command):
            self.report({'WARNING'}, text(context, 'Shape or selection changed. Reopen the menu.',
                                          '形态或选择已改变，请重新打开菜单。'))
            return {'CANCELLED'}
        if self.source not in {str(i) for i in range(len(plan[-1]))}:
            self.report({'WARNING'}, text(context, 'Choose a source', '请选择来源'))
            return {'CANCELLED'}
        factor = self.factor if self._options else 1.0
        if not isfinite(factor) or not 0 < factor <= 1:
            return {'CANCELLED'}
        return bpy.ops.mesh.blend_from_shape('EXEC_DEFAULT', False, shape=plan[-1][int(self.source)],
                                             blend=factor, add=False)


COMMAND_POLLS = {key + suffix: (lambda ctx, clone=key == 'sculpt.clone_target': bool(_sources(ctx, clone)))
                 for key in sculpt_targets.VERTEX_ROWS for suffix in ('', '.options')}
classes = (AXISMELD_OT_target_vertices,)
