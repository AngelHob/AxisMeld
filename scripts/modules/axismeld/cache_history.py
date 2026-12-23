# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fold a static deformation prefix on an independent PC2-bound copy."""

from hashlib import sha256
from math import isfinite

import bpy
from bpy.props import BoolProperty

from . import context_view, menubar_runtime, mesh_cache_create as pc2, shape_bake
from .cleanup_selection import _text
from .translations import iface

KEY = 'cache.fold_history'
_STACK = 'Use static Smooth, Cast or Simple Deform before one final Overwrite PC2 Mesh Cache'
_LOCAL = 'Select one local single-user static mesh without shape keys or external targets'
_FILE = 'Use an existing local PC2 matching the vertex count'
_CHANGED = 'Mesh, modifiers or cache changed. Reopen the command.'
_FAILED = 'Could not preserve the cached deformation on a separate copy'
_ERRORS = (AttributeError, ArithmeticError, IndexError, KeyError, MemoryError, OSError,
           ReferenceError, RuntimeError, TypeError, ValueError)


def _prefix(mod):
    if not mod.show_viewport or not mod.show_render:
        raise ValueError(_STACK)
    if mod.type == 'SMOOTH' and 1 <= mod.iterations <= 100:
        values = (mod.use_x, mod.use_y, mod.use_z, mod.iterations)
    elif mod.type == 'CAST' and not mod.object:
        values = (mod.use_x, mod.use_y, mod.use_z, mod.cast_type, mod.radius, mod.size,
                  mod.use_radius_as_size, mod.use_transform)
    elif mod.type == 'SIMPLE_DEFORM' and not mod.origin:
        values = (mod.deform_axis, mod.deform_method, tuple(mod.limits), mod.lock_x, mod.lock_y,
                  mod.lock_z, mod.angle)
    else:
        raise ValueError(_STACK)
    return values, mod.factor, mod.vertex_group, mod.invert_vertex_group


def _settings(mod):
    return (pc2._binding(mod), mod.eval_frame, mod.eval_time, mod.eval_factor, mod.show_render,
            mod.show_viewport, mod.vertex_group, mod.invert_vertex_group)


def _subject(ctx, key):
    if key != KEY or pc2._ACTIVE is not None:
        raise ValueError(_STACK)
    obj, cache = pc2._subject(ctx, pc2.REPLACE)
    mesh = obj.data
    if (obj.parent or obj.constraints or obj.rigid_body or obj.rigid_body_constraint or
            obj.instance_collection or obj.animation_data or obj.use_fake_user or
            mesh.users != 1 or mesh.animation_data or mesh.asset_data or mesh.shape_keys or
            mesh.has_custom_normals or len(mesh.vertices) > 500000 or
            len(mesh.edges) + len(mesh.loops) > 4000000 or
            any(k.startswith(('_axm', '_axismeld_', '.axm_')) for owner in (obj, mesh) for k in owner.keys()) or
            any(a.name.startswith(('.axm_', '.hide_')) for a in mesh.attributes) or
            not all(isfinite(v) for row in obj.matrix_world for v in row)):
        raise ValueError(_LOCAL)
    mods = tuple(obj.modifiers)
    if (not 2 <= len(mods) <= 9 or mods[-1] != cache or not cache.show_viewport or
            cache.deform_mode != 'OVERWRITE' or not 0 < cache.factor <= 1 or
            any(m.vertex_group and not obj.vertex_groups.get(m.vertex_group) for m in mods) or
            (cache.filepath.startswith('//') and not bpy.data.is_saved)):
        raise ValueError(_STACK)
    history = tuple(_prefix(m) for m in mods[:-1])
    stamp = (pc2._source(ctx, key, obj, cache), pc2._time(ctx.scene), ctx.view_layer.as_pointer(),
             tuple(map(tuple, obj.matrix_world)), obj.lock_location[0], history, _settings(cache),
             tuple(g.name for g in obj.vertex_groups))
    return obj, cache, stamp


def available(context, key=KEY):
    try:
        _subject(context, key)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _LOCAL


def target(context, key=KEY):
    try:
        return _subject(context, key)[2]
    except _ERRORS:
        return None


def _file(mod, count):
    try:
        path = pc2._path(bpy.path.abspath(mod.filepath), False)
        return str(path), pc2._header(path, count)
    except _ERRORS as exc:
        raise ValueError(_FILE) from exc


def _coordinates(mesh):
    import numpy as np

    values = shape_bake._array(mesh.vertices, 'co', 3, 'float32')
    if not np.isfinite(values).all():
        raise ValueError(_FAILED)
    return values


def _capture(ctx):
    obj, mod, stamp = _subject(ctx, KEY)
    pc2._capture(ctx, pc2.REPLACE)
    mesh = obj.data
    topology = shape_bake._topology(mesh)
    return obj, mod, (stamp, topology, sha256(_coordinates(mesh)).digest(), _file(mod, topology[0]))


def _evaluated(ctx, obj, topology):
    evaluated = obj.evaluated_get(ctx.evaluated_depsgraph_get())
    if (not evaluated.is_evaluated or evaluated.original != obj or
            shape_bake._topology(evaluated.data) != topology):
        raise ValueError(_FAILED)
    return _coordinates(evaluated.data)


class _Incomplete(RuntimeError):
    pass


def _create(ctx, obj, stamp, separate):
    import numpy as np

    result = mesh = None
    _, topology, _, file_info = stamp
    try:
        result = obj.copy()
        mesh = obj.data.copy()
        result.data = mesh
        result.name = obj.name + ' PC2'
        result.hide_render = True
        # Never evaluate a linked copy with the cache enabled until its rest mesh is ready.
        result.modifiers[-1].show_viewport = False
        ctx.scene.collection.objects.link(result)
        ctx.view_layer.update()
        if result.select_get(view_layer=ctx.view_layer):
            result.select_set(False, view_layer=ctx.view_layer)
        if result.modifiers[-1].show_viewport or result.data == obj.data:
            raise ValueError(_FAILED)
        rest = _evaluated(ctx, result, topology)
        while len(result.modifiers) > 1:
            result.modifiers.remove(result.modifiers[0])
        mesh.vertices.foreach_set('co', rest.ravel())
        mesh.update()
        mod = result.modifiers[0]
        mod.show_viewport = True
        if mod.type != 'MESH_CACHE' or _settings(mod) != _settings(obj.modifiers[-1]):
            raise ValueError(_FAILED)
        if separate:
            width = max(obj.dimensions)
            if obj.lock_location[0] or not isfinite(width) or width <= 0:
                raise ValueError(_FAILED)
            result.location.x += 1.2 * width
        result.update_tag()
        ctx.view_layer.update()
        # The original's downstream coordinates are read only for comparison.
        if (not result.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or
                context_view.camera_hidden(ctx, result) or _file(mod, topology[0]) != file_info or
                not np.array_equal(_evaluated(ctx, obj, topology), _evaluated(ctx, result, topology))):
            raise ValueError(_FAILED)
    except Exception:
        try:
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if mesh is not None:
                if mesh.users:
                    raise _Incomplete
                bpy.data.meshes.remove(mesh)
        except _ERRORS as exc:
            raise _Incomplete from exc
        raise


class OBJECT_OT_axismeld_cache_history(bpy.types.Operator):
    bl_idname = 'object.axismeld_cache_history'
    bl_label = 'Fold Pre-Cache History on a Copy (PC2)'
    bl_options = {'INTERNAL', 'UNDO'}

    separate: BoolProperty(default=True, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            obj, mod, self._stamp = _capture(context)
            self._names = obj.name, mod.name, tuple(m.name for m in obj.modifiers if m != mod)
            self._movable = not obj.lock_location[0] and max(obj.dimensions) > 0
            self.separate = self._movable
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILED))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=_text(context, self.bl_label, '缓存前历史折叠副本（PC2）'),
            confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        name, cache, history = self._names
        layout.label(text=name, icon='MESH_DATA', translate=False)
        layout.label(text=_text(context, 'Fold into the new base mesh', '折叠到副本基础网格'), translate=False)
        for item in history:
            layout.label(text=item, icon='MODIFIER', translate=False)
        layout.label(text=_text(context, 'Keep cache and playback', '保留缓存及播放设置') + ' · ' + cache,
                     icon='FILE', translate=False)
        if self._movable:
            layout.prop(self, 'separate', text=_text(context, 'Place copy beside source along world X',
                                                   '沿世界 X 轴排开副本'), translate=False)
        if not self.separate:
            layout.label(text=_text(context, 'Copy overlaps the source', '副本与原件重叠'), icon='INFO',
                         translate=False)
        layout.label(text=_text(context, 'Keep original and selection. Shared PC2 file. Copy does not render.',
                                '保留原件与选择，共用原 PC2 文件，副本不参与渲染。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                obj, _, current = _capture(ctx)
                if current != self._stamp:
                    raise ValueError(_CHANGED)
                _create(ctx, obj, current, self.separate)
        except _Incomplete:
            self.report({'ERROR'}, _text(context, 'Incomplete cleanup. Undo this operation.',
                                         '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILED))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_cache_history('INVOKE_DEFAULT', True)


classes = (OBJECT_OT_axismeld_cache_history,)
