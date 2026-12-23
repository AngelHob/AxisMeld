# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Current-frame distribution targets and matching mesh blends on independent copies."""

from array import array
from hashlib import blake2b
from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty
from mathutils import Vector

from . import context_view, distribution_cache, instance_distribution as grid
from . import layer_cleanup, menubar_runtime, set_management
from .commands import PRESET_NAME
from .context_history import _identity, _text
from .transfer_attributes import _topology
from .translations import iface


POINTS = 'mash.deform_points'
BLEND = 'mash.blend_mesh'
COMMANDS = (POINTS, BLEND)
_PAIR = 'Select two visible local meshes with the static base mesh active'
_GRID = 'Select a matching instance or points-only distribution and make the static base mesh active'
_SAME = 'Use two static meshes with identical indexed topology and no hidden components'
_STALE = 'The sources, frame or geometry changed. Reopen the command.'
_ERRORS = grid._ERRORS + (ArithmeticError,)


def _matrix(obj):
    mat = obj.matrix_world
    values = tuple(v for row in mat for v in row)
    if (not all(map(isfinite, values)) or not mat.to_3x3().is_orthogonal_axis_vectors or
            not abs(mat.to_3x3().determinant()) > 1e-10):
        raise ValueError(_PAIR)
    return values


def _static(obj):
    mesh = obj.data
    if (obj.animation_data or obj.modifiers or mesh.shape_keys or not mesh.vertices or
            len(mesh.vertices) + len(mesh.edges) + len(mesh.loops) > grid._BUDGET or
            any(slot.link != 'DATA' for slot in obj.material_slots)):
        raise ValueError(_PAIR)


def _distribution(context, obj, count):
    if obj.data.vertices or len(obj.modifiers) != 1 or not obj.modifiers[0].show_viewport:
        raise ValueError(_GRID)
    mod, _ = grid.inputs(obj)
    tree = mod.node_group
    if (not set_management.writable(tree) or tree.animation_data or
            any(n.bl_idname not in distribution_cache._NODES or n.mute for n in tree.nodes)):
        raise ValueError(_GRID)
    graph = context.view_layer.depsgraph
    if (not graph or graph.mode != 'VIEWPORT' or
            graph.scene_eval.frame_current_final != context.scene.frame_current_final):
        raise ValueError(_STALE)
    root = obj.evaluated_get(graph)
    if not root.is_evaluated or root.original != obj:
        raise ValueError(_STALE)
    evaluated, ids = grid.inputs(root)
    opts = {k: getattr(evaluated.properties.inputs, uid).value for k, uid in ids.items()}
    proto = opts.pop('source')
    proto = proto.original if proto else None
    mode = 'POINTS' if opts['points_only'] else 'INSTANCES'
    if (not proto or proto == obj or proto.type != 'MESH' or proto.instance_type != 'NONE' or
            not all(set_management.writable(i) for i in (proto, proto.data)) or
            context.scene.objects.get(proto.name) != proto or
            not (1 <= opts['rows'] <= grid._MAX and 1 <= opts['columns'] <= grid._MAX) or
            count != opts['columns'] * opts['rows'] or
            (mode == 'INSTANCES' and (opts['realize'] or root.data.vertices)) or
            (mode == 'POINTS' and (len(root.data.vertices) != count or root.data.edges or root.data.polygons))):
        raise ValueError(_GRID)
    return (tree.session_uid, mod.as_pointer(), _identity(proto), _matrix(root), tuple(opts.items()), mode), root


def _state(context, key):
    from bl_ui.space_axismeld_layout import is_maya_panel

    base, view = context.active_object, context.space_data
    pair = tuple(context.selected_objects)
    prefs = context.preferences.edit
    if (key not in COMMANDS or context.mode != 'OBJECT' or context.area.type != 'VIEW_3D' or
            context.region.type != 'WINDOW' or context.area.spaces.active != view or
            context.window_manager.keyconfigs.active.name != PRESET_NAME or not is_maya_panel(context) or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or not prefs.use_global_undo or not prefs.undo_steps or
            not set_management.writable(context.scene) or len(pair) != 2 or base not in pair or
            base != context.view_layer.objects.active or set(context.selected_editable_objects) != set(pair)):
        raise ValueError(_PAIR)
    other = next(o for o in pair if o != base)
    for obj in pair:
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.instance_type != 'NONE' or
                obj.parent or obj.constraints or obj.rigid_body or obj.rigid_body_constraint or
                obj.particle_systems or obj.hide_select or obj.display_type == 'BOUNDS' or
                obj.data.is_editmode or obj.data.users != 1 or obj.data.animation_data or
                not all(set_management.writable(i) for i in (obj, obj.data)) or
                not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                context_view.camera_hidden(context, obj)):
            raise ValueError(_PAIR)
    _static(base)
    count = len(base.data.vertices)
    if key == POINTS:
        extra, root = _distribution(context, other, count)
    else:
        _static(other)
        if count != len(other.data.vertices):
            raise ValueError(_SAME)
        extra, root = (), None
    state = (key, context.workspace.session_uid, context.view_layer.as_pointer(), view.as_pointer(),
             context.scene.session_uid, context.scene.frame_current_final, base.name, other.name, count,
             _identity(base), _identity(other), _matrix(base), _matrix(other), extra)
    return state, base, other, root


def target(context, key):
    try:
        return _state(context, key)[0]
    except _ERRORS:
        return None


def available(context, key):
    try:
        _state(context, key)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _PAIR


def _coordinates(mesh):
    values = array('f', [0.0]) * (3 * len(mesh.vertices))
    mesh.vertices.foreach_get('co', values)
    if not all(map(isfinite, values)):
        raise ValueError(_PAIR)
    return values


def _capture(context, key):
    context.evaluated_depsgraph_get()
    state, base, other, root = _state(context, key)
    pair = {base, other}
    if not pair.issubset(context_view.selectable(context)) or layer_cleanup._shared(context, pair):
        raise ValueError(_PAIR)
    topo = _topology(base.data)
    if topo is None or (key == BLEND and _topology(other.data) != topo):
        raise ValueError(_SAME)
    original = _coordinates(base.data)
    if key == BLEND:
        coords = _coordinates(other.data)
    else:
        coords = array('f', [0.0]) * len(original)
        distribution_cache._sample(root, state[-1][-1], coords)
        transform = base.matrix_world.inverted() @ root.matrix_world
        for i in range(0, len(coords), 3):
            p = transform @ Vector(coords[i:i+3])
            coords[i], coords[i+1], coords[i+2] = p
        if not all(map(isfinite, coords)):
            raise ValueError(_GRID)
    if original == coords:
        raise ValueError('The target already matches the base vertex positions')
    stamp = state + (topo, blake2b(original).digest(), blake2b(coords).digest())
    return stamp, base, coords


def _publish(op, context, base, coords):
    mesh = obj = None
    try:
        mesh = base.data.copy()
        mesh.use_fake_user = False
        label = 'Distribution Points' if op.command == POINTS else 'Mesh Blend'
        obj = bpy.data.objects.new(base.name + ' ' + label, mesh)
        obj.hide_render = True
        obj.matrix_world = base.matrix_world.copy()
        obj.shape_key_add(name='Basis', from_mix=False)
        key = obj.shape_key_add(name=label, from_mix=False)
        key.points.foreach_set('co', coords)
        key.value = op.influence
        obj.active_shape_key_index = 1
        context.scene.collection.objects.link(obj)
    except _ERRORS:
        try:
            if obj is not None:
                bpy.data.objects.remove(obj, do_unlink=True)
            if mesh is not None:
                if mesh.users:
                    raise RuntimeError
                bpy.data.meshes.remove(mesh)
        except _ERRORS:
            op.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.',
                                       '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        op.report({'WARNING'}, _text(context, 'Could not create a shape key copy', '无法创建形态键副本'))
        return {'CANCELLED'}
    op.report({'INFO'}, _text(context, 'Created shape key copy', '已创建形态键副本') + ' · ' + obj.name)
    return {'FINISHED'}


class OBJECT_OT_axismeld_distribution_deform(bpy.types.Operator):
    bl_idname = 'object.axismeld_distribution_deform'
    bl_label = 'Create Shape Key Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    command: EnumProperty(items=((POINTS, 'Distribution Points', ''), (BLEND, 'Mesh Blend', '')),
                          options={'HIDDEN', 'SKIP_SAVE'})
    influence: FloatProperty(default=0.5, min=0.0, max=1.0, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp = _capture(context, self.command)[0]
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _PAIR))
            return {'CANCELLED'}
        title = (_text(context, 'Distribution Point Snapshot', '分布点形态键快照') if self.command == POINTS
                 else _text(context, 'Mesh Blend Snapshot', '网格混合形态键快照'))
        return context.window_manager.invoke_props_dialog(
            self, title=title, width=530, confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        frame, base, other, count = self._stamp[5:9]
        layout.label(text=_text(context, 'Base', '基底') + ' · ' + base, translate=False)
        layout.label(text=_text(context, 'Target', '目标') + ' · ' + other, translate=False)
        layout.label(text=_text(context, f'Frame {frame:g} · {count:,} vertices',
                                f'第 {frame:g} 帧 · {count:,} 个顶点'), translate=False)
        if self.command == POINTS:
            layout.label(text=_text(context, 'World positions by index. Faces may fold or flatten.',
                                    '按索引匹配世界位置，面可能折叠或压平。'), icon='ERROR', translate=False)
        else:
            layout.label(text=_text(context, 'Local positions by index. Object placement is ignored.',
                                    '按索引匹配局部坐标，忽略物体摆放位置。'), icon='INFO', translate=False)
        layout.prop(self, 'influence', text=_text(context, 'Initial Shape Key Value', '形态键初值'),
                    slider=True, translate=False)
        layout.label(text=_text(context, 'Independent copy at the base. Rendering off. No live link.',
                                '副本位于基底原位，关闭渲染，不跟随源更新。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if source and isfinite(self.influence):
            try:
                with menubar_runtime._override(source):
                    ctx = bpy.context
                    stamp, base, coords = _capture(ctx, self.command)
                    if stamp == self._stamp:
                        return _publish(self, ctx, base, coords)
            except _ERRORS:
                pass
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_distribution_deform('INVOKE_DEFAULT', True, command=key)


classes = (OBJECT_OT_axismeld_distribution_deform,)
