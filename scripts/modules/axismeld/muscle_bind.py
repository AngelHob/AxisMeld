# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent surface drivers and skin copies, using one native Surface Deform bind."""

from array import array
from hashlib import blake2b
from math import isfinite
from uuid import uuid4

import bpy
from bpy.props import FloatProperty, StringProperty

from . import (context_view, curve_warp, layer_cleanup, menubar_runtime, muscle_capsule,
               muscle_keepout, muscle_spline, wire_rest)
from .cleanup_selection import _text
from .translations import iface


PROXY = 'deform.surface_muscle_proxy'
SKIN = 'deform.muscle_skin_copy'
CONNECT = 'deform.connect_muscle_proxy'
DISCONNECT = 'deform.disconnect_muscle_proxy'
_LABELS = {
    PROXY: ('Create Editable Wire Surface Driver Copy', '创建可编辑的线框驱动面副本'),
    SKIN: ('Create Unbound Skin Mesh Copy', '创建待绑定蒙皮网格副本'),
    CONNECT: ('Bind Skin Copy to One Surface Driver', '绑定蒙皮副本到一个驱动面'),
    DISCONNECT: ('Remove Surface Bind from Skin Copy', '解除蒙皮副本的表面绑定'),
}
COMMANDS = frozenset(_LABELS)
_TAG = '_axismeld_surface_pair_v1'
_MOD = 'Skin Surface '
_MESH = 'Select one local static mesh with faces, no modifiers and no shape keys'
_PAIR = 'Make an unbound skin copy active and select one independent surface driver'
_BOUND = 'Select the bound skin copy and optionally its own driver'
_UNSAFE = 'Use an independent local driver with stable topology and no driven controls'
_STALE = 'The surface or skin changed. Reopen the command.'
_FAILED = 'Surface binding failed. Use a driver without degenerate, overlapping or concave faces.'
_ERRORS = (ValueError, RuntimeError, KeyError, AttributeError, ReferenceError, TypeError,
           IndexError, MemoryError, OverflowError)


def _tag(obj, role):
    if not obj or obj.type != 'MESH':
        return ''
    tag = obj.get(_TAG)
    if (isinstance(tag, str) and tag.startswith(role + '.') and len(tag) == 34 and
            obj.data.get(_TAG) == tag and all(ch in '0123456789abcdef' for ch in tag[2:])):
        return tag[2:]
    return ''


def is_skin(obj):
    """Identity only. The caller must still check view membership and editability."""
    return bool(_tag(obj, 'S'))


def _binding(obj):
    token = _tag(obj, 'S')
    if token and len(obj.modifiers) == 1:
        mod = obj.modifiers[0]
        if mod.type == 'SURFACE_DEFORM' and mod.name == _MOD + token:
            return mod
    return None


def driver(obj):
    """Read the actual target, including a target later edited outside this workflow."""
    mod = _binding(obj)
    return mod.target if mod and mod.is_bound else None


def _spline(obj):
    tag = obj.get(muscle_spline._TAG)
    if not isinstance(tag, str) or len(tag) != 32 or len(obj.modifiers) != 1:
        return None
    mod = obj.modifiers[0]
    if mod.type != 'LATTICE':
        return None
    cage = mod.object
    if (not cage or cage.type != 'LATTICE' or cage.get(muscle_spline._TAG) != tag or
            not 3 <= len(cage.modifiers) <= 12 or cage.data.points_w != len(cage.modifiers) or
            cage.data.points_u != 2 or cage.data.points_v != 2):
        return None
    points = []
    for index, hook in enumerate(cage.modifiers):
        if (hook.type != 'HOOK' or not hook.object or hook.object.type != 'EMPTY' or
                hook.object.get(muscle_spline._TAG) != f'{tag}.{index}' or
                tuple(hook.vertex_indices) != tuple(range(index * 4, index * 4 + 4))):
            return None
        points.append(hook.object)
    return cage, tuple(points)


def is_proxy(obj):
    """Recognize the managed driver families without evaluating the scene."""
    from . import muscle_stretch
    return bool(obj and obj.type == 'MESH' and
                (_tag(obj, 'D') or muscle_capsule.is_capsule(obj) or _spline(obj) or
                 muscle_stretch.is_proxy(obj)))


def controls(obj):
    from . import muscle_stretch
    """Read end or section controls, in driver order, without changing selection."""
    if is_skin(obj):
        obj = driver(obj)
    if not obj or obj.type != 'MESH':
        return ()
    if muscle_stretch.is_proxy(obj):
        return muscle_stretch.controls(obj)
    spline = _spline(obj)
    if spline:
        return spline[1]
    if muscle_capsule.is_capsule(obj):
        mod, ids = muscle_capsule.inputs(obj)
        end = getattr(mod.properties.inputs, ids['endpoint']).value
        if end and end.type == 'EMPTY':
            return (end,)
    return ()


def _identity(obj):
    if not obj:
        return ()
    matrix = obj.matrix_world
    values = tuple(v for row in matrix for v in row)
    if not all(map(isfinite, values)) or abs(matrix.to_3x3().determinant()) < 1e-12:
        raise ValueError(_UNSAFE)
    return obj.session_uid, obj.name, obj.data.session_uid if obj.data else 0, values


def _mesh_stamp(mesh, full):
    size = (len(mesh.vertices), len(mesh.edges), len(mesh.loops), len(mesh.polygons))
    if not size[0] or not size[3]:
        raise ValueError(_MESH)
    if not full:
        return size
    digest = blake2b(digest_size=20)
    for items, key, width, kind in ((mesh.vertices, 'co', 3, 'f'), (mesh.edges, 'vertices', 2, 'i'),
                                    (mesh.loops, 'vertex_index', 1, 'i'),
                                    (mesh.polygons, 'loop_start', 1, 'i')):
        values = array(kind, [0]) * (len(items) * width)
        items.foreach_get(key, values)
        if kind == 'f' and not all(map(isfinite, values)):
            raise ValueError(_MESH)
        digest.update(values)
    return size, digest.digest()


def _source(ctx, obj, skin, full):
    from . import muscle_stretch
    if not wire_rest._static(obj) or obj.rigid_body_constraint:
        raise ValueError(_UNSAFE)
    if muscle_capsule.is_capsule(obj):
        signature = muscle_keepout._proxy(ctx, obj, skin, full)
    elif muscle_stretch.is_proxy(obj):
        signature = muscle_stretch.source_signature(ctx, obj, full=full)
    else:
        spline = _spline(obj)
        if spline:
            cage, points = spline
            mod = obj.modifiers[0]
            if (not mod.show_viewport or mod.vertex_group or mod.strength != 1.0 or
                    not wire_rest._static(cage) or cage.data.users != 1 or
                    any(not hook.show_viewport or hook.strength != 1.0 or hook.vertex_group
                        for hook in cage.modifiers) or
                    any(not muscle_keepout._independent(p) for p in points) or
                    any(ctx.scene.objects.get(p.name) != p for p in (cage, *points))):
                raise ValueError(_UNSAFE)
            signature = (_identity(cage), tuple(map(_identity, points)))
        elif _tag(obj, 'D') and not obj.modifiers and obj.data.users == 1:
            signature = (_tag(obj, 'D'),)
        else:
            raise ValueError(_PAIR)
    evaluated = obj.evaluated_get(ctx.view_layer.depsgraph)
    if not evaluated.is_evaluated or evaluated.original != obj:
        raise ValueError(_STALE)
    return _identity(obj), signature, _mesh_stamp(evaluated.data, full)


def _scope(ctx, command, *, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    view = ctx.space_data
    obj = ctx.active_object
    selected = tuple(ctx.selected_objects)
    reason = {PROXY: _MESH, SKIN: _MESH, CONNECT: _PAIR, DISCONNECT: _BOUND}[command]
    if (not view.show_object_viewport_mesh or not view.show_object_select_mesh or
            not 1 <= len(selected) <= 2 or obj not in selected or ctx.view_layer.objects.active != obj or
            obj.type != 'MESH' or not wire_rest._static(obj) or obj.rigid_body_constraint):
        raise ValueError(reason)
    visible = context_view.selectable(ctx)
    if any(o not in visible or o.mode != 'OBJECT' or
           not o.visible_get(view_layer=ctx.view_layer, viewport=view) for o in selected):
        raise ValueError(reason)
    other = next((o for o in selected if o != obj), None)
    stamp = (command, ctx.workspace.session_uid, ctx.scene.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final, _identity(obj),
             other.session_uid if other else 0)
    if command in {PROXY, SKIN}:
        if (other or obj.modifiers or obj.data.asset_data or _TAG in obj or
                not curve_warp._mesh_data_allowed(obj)):
            raise ValueError(_MESH)
        return stamp + (_mesh_stamp(obj.data, full),), (obj, None)
    token = _tag(obj, 'S')
    if not token or obj.data.users != 1 or (full and layer_cleanup._shared(ctx, {obj})):
        raise ValueError(reason)
    stamp += (token,)
    if command == DISCONNECT:
        mod = _binding(obj)
        if (not mod or (other and mod.target != other) or mod.vertex_group or mod.use_sparse_bind or
                mod.invert_vertex_group or mod.strength != 1.0 or not mod.show_viewport):
            raise ValueError(_BOUND)
        goal = mod.target
        return stamp + (mod.as_pointer(), mod.is_bound, mod.falloff, mod.show_render,
                        (goal.session_uid, goal.name) if goal else ()), (obj, goal)
    if (obj.modifiers or not other or other.type != 'MESH' or other.data == obj.data or
            not is_proxy(other)):
        raise ValueError(_PAIR)
    return stamp + (_mesh_stamp(obj.data, full), _source(ctx, other, obj, full)), (obj, other)


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _STALE


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


class _Incomplete(RuntimeError):
    pass


def _copy(ctx, source, proxy):
    name = 'Surface Driver' if proxy else 'Skin Copy'
    token = ('D.' if proxy else 'S.') + uuid4().hex
    obj = None
    mesh = source.data.copy()
    try:
        mesh.use_fake_user = False
        mesh.name = name
        obj = bpy.data.objects.new(name, mesh)
        obj[_TAG] = mesh[_TAG] = token
        obj.matrix_world = source.matrix_world.copy()
        obj.hide_render = True
        if proxy:
            obj.display_type = 'WIRE'
            obj.show_in_front = True
        ctx.scene.collection.objects.link(obj)
        ctx.view_layer.update()
        if obj not in context_view.selectable(ctx):
            raise ValueError(_MESH)
    except Exception:
        try:
            if obj is not None:
                bpy.data.objects.remove(obj, do_unlink=True)
            if mesh.users:
                raise RuntimeError
            bpy.data.meshes.remove(mesh)
        except _ERRORS:
            raise _Incomplete
        raise


def _connect(ctx, skin, proxy, falloff):
    mod = skin.modifiers.new(_MOD + _tag(skin, 'S'), 'SURFACE_DEFORM')
    try:
        mod.target = proxy
        mod.falloff = falloff
        ctx.view_layer.update()
        if (_binding(skin) != mod or mod.target != proxy or mod.is_bound or
                ctx.active_object != skin or not bpy.ops.object.surfacedeform_bind.poll() or
                bpy.ops.object.surfacedeform_bind('EXEC_DEFAULT', False, modifier=mod.name) != {'FINISHED'}):
            raise ValueError(_FAILED)
        ctx.view_layer.update()
        if not mod.is_bound or driver(skin) != proxy:
            raise ValueError(_FAILED)
    except Exception:
        try:
            skin.modifiers.remove(mod)
        except _ERRORS:
            raise _Incomplete
        raise ValueError(_FAILED)



class OBJECT_OT_axismeld_muscle_bind(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_bind'
    bl_label = 'Surface Driver and Skin Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    falloff: FloatProperty(name='Interpolation Falloff', min=2.0, max=16.0, default=4.0,
                           options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, items = _scope(context, self.command, full=True)
            self._names = tuple(o.name if o else '' for o in items)
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=_text(context, *_LABELS[self.command]), translate=False)

    def draw(self, context):
        layout = self.layout
        name, goal = self._names
        layout.label(text=name, icon='MESH_DATA', translate=False)
        if self.command in {PROXY, SKIN}:
            layout.label(text=_text(context, 'Independent copy at the original position · Render disabled',
                                    '在原位创建独立副本 · 禁用副本渲染'))
            if self.command == PROXY:
                layout.label(text=_text(context, 'Edit driver vertex positions after binding.',
                                        '绑定后在编辑模式调整驱动面顶点位置。'))
            else:
                layout.label(text=_text(context, 'Select a driver, then this copy last, to bind.',
                                        '选择驱动面，再选此副本作为活动项进行绑定。'))
            return
        if goal:
            layout.label(text=_text(context, 'Driver', '驱动面') + ' · ' + goal, translate=False)
        if self.command == DISCONNECT:
            layout.label(text=_text(context, 'Remove the dedicated modifier and its bind data.',
                                    '移除专属表面变形修改器和绑定数据。'), icon='ERROR')
            layout.label(text=_text(context, 'The skin returns to its underlying mesh. Keep both objects.',
                                    '蒙皮副本恢复基础网格形状，保留两个物体。'))
            return
        layout.prop(self, 'falloff', text=_text(context, 'Interpolation Falloff', '插值衰减'))
        layout.label(text=_text(context, 'Bind the entire copy to the current surface pose.',
                                '将整个副本绑定到当前驱动面姿态。'))
        layout.label(text=_text(context, 'Change local vertex positions or controls, not object placement.',
                                '改变局部点位或控制器，整体移动驱动物体不会带动蒙皮。'))
        layout.label(text=_text(context, 'Keep topology and vertex order unchanged after binding.',
                                '绑定后请保持拓扑与点序不变。'), icon='INFO')

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, (obj, proxy) = _scope(ctx, self.command, full=True)
                if stamp != self._stamp or not isfinite(self.falloff):
                    raise ValueError(_STALE)
                if self.command in {PROXY, SKIN}:
                    _copy(ctx, obj, self.command == PROXY)
                elif self.command == CONNECT:
                    _connect(ctx, obj, proxy, self.falloff)
                else:
                    # Removing the one owned modifier also frees native bind data. Do this last.
                    obj.modifiers.remove(_binding(obj))
        except _Incomplete:
            self.report({'WARNING'}, _text(context, 'Cleanup incomplete. Undo this operation.',
                                           '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_bind('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_bind,)
