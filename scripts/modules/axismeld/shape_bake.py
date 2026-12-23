# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Propagate one fixed native subdivision history to a new set of relative keys."""

from hashlib import sha256
from math import isfinite

import bmesh
import bpy


_SETTINGS = ('subdivision_type', 'quality', 'boundary_smooth', 'use_limit_surface', 'levels')


class _Issue(ValueError):
    pass


def _allowed(context):
    obj = context.active_object
    view = context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            view.use_local_collections or not view.show_object_select_mesh or not context.collection or
            not context.collection.is_editable or not context.scene.is_editable or
            context.screen.is_animation_playing or not context.preferences.edit.use_global_undo or
            not context.preferences.edit.undo_steps or not obj or obj.type != 'MESH' or
            obj.mode != 'OBJECT' or obj.data.is_editmode or obj.data.users != 1 or obj.is_instancer or
            obj.parent or obj.constraints or obj.rigid_body or obj.show_only_shape_key or
            tuple(context.selected_objects) != (obj,) or context.view_layer.objects.active != obj or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or obj.hide_select or
            not obj.data.shape_keys or len(obj.modifiers) != 1):
        return False
    mesh, mod = obj.data, obj.modifiers[0]
    keys = mesh.shape_keys
    if (any(x.library or x.override_library or x.animation_data or not x.is_editable
            for x in (obj, mesh, keys)) or not keys.use_relative or not 2 <= len(keys.key_blocks) <= 32 or
            mod.type != 'SUBSURF' or not mod.show_viewport or not 1 <= mod.levels <= 3 or
            mod.use_adaptive_subdivision or
            (context.scene.render.use_simplify and context.scene.render.simplify_subdivision < mod.levels) or
            (mod.use_creases and any(mesh.attributes.get(n) is not None
                                     for n in ('crease_vert', 'crease_edge')))):
        return False
    count = len(mesh.vertices)
    faces = len(mesh.loops) * 4 ** (mod.levels - 1)
    return (3 <= count <= 125000 and len(mesh.edges) <= 125000 and 3 <= faces <= 125000 and
            max(count, faces) * len(keys.key_blocks) <= 2000000 and
            keys.reference_key == keys.key_blocks[0] and
            all(k.relative_key == keys.reference_key and not k.vertex_group and len(k.points) == count
                for k in keys.key_blocks))


def _array(items, name, width, kind):
    import numpy as np
    values = np.empty(len(items) * width, dtype=kind)
    items.foreach_get(name, values)
    return values.reshape((-1, width))


def _topology(mesh):
    digest = sha256()
    for items, attr, size in ((mesh.edges, 'vertices', 2), (mesh.polygons, 'loop_start', 1),
                              (mesh.loops, 'vertex_index', 1), (mesh.loops, 'edge_index', 1)):
        digest.update(_array(items, attr, size, 'int32'))
    return len(mesh.vertices), len(mesh.edges), len(mesh.polygons), len(mesh.loops), digest.digest()


def _source(context):
    import numpy as np
    if not _allowed(context):
        raise _Issue('Use a local static mesh with relative keys and one fixed Subdivision modifier',
                     '请选中带相对形态键和单个固定级别细分修改器的本地静态网格')
    obj = context.active_object
    mesh, mod = obj.data, obj.modifiers[0]
    keys = mesh.shape_keys
    world = np.asarray(obj.matrix_world, dtype=np.float64)
    if not np.isfinite(world).all() or not abs(obj.matrix_world.to_3x3().determinant()) > 1e-10:
        raise _Issue('Invalid object transform', '物体变换无效')
    stamp = [context.scene.session_uid, context.view_layer.as_pointer(), context.collection.session_uid,
             obj.session_uid, mesh.session_uid, keys.session_uid, obj.name, world.tobytes(),
             obj.active_shape_key_index, mod.persistent_uid, tuple(getattr(mod, n) for n in _SETTINGS),
             _topology(mesh)]
    coordinates = []
    for key in keys.key_blocks:
        co = _array(key.points, 'co', 3, 'float32')
        if not np.isfinite(co).all() or not all(map(isfinite, (key.value, key.slider_min, key.slider_max))):
            raise _Issue('Invalid shape key data', '形态键数据无效')
        coordinates.append(co)
        stamp.append((key.name, key.value, key.slider_min, key.slider_max, key.mute, key.lock_shape,
                      key.interpolation, sha256(co).digest()))
    return obj, tuple(stamp), coordinates


def _sample(context, obj, faces, key_count, expected=None):
    import numpy as np
    evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
    result = evaluated.to_mesh()
    if result is None:
        raise _Issue('Subdivision is unavailable', '无法求值细分网格')
    try:
        count = len(result.vertices)
        if (len(result.polygons) != faces or len(result.loops) != faces * 4 or
                not 3 <= count <= 250000 or count * key_count > 2000000):
            raise _Issue('Subdivision unavailable or result too large', '未得到预期细分或结果过大')
        topology = _topology(result)
        if expected is not None and topology != expected:
            raise _Issue('Subdivision connectivity differs between keys', '各形态键的细分拓扑不一致')
        points = _array(result.vertices, 'co', 3, 'float32')
        area = _array(result.polygons, 'area', 1, 'float32')
        if not np.isfinite(points).all() or not np.isfinite(area).all() or not (area > 0).all():
            raise _Issue('Degenerate subdivision result', '细分结果无效或面已塌缩')
        return topology, points
    finally:
        evaluated.to_mesh_clear()


def _bake(context, source, coordinates):
    import numpy as np
    mesh, mod = source.data, source.modifiers[0]
    faces = len(mesh.loops) * 4 ** (mod.levels - 1)
    expected, current = _sample(context, source, faces, len(coordinates))
    temporary = obj = None
    try:
        temporary = bpy.data.meshes.new('Subdivision Input')
        temporary.from_pydata(coordinates[0].tolist(), [tuple(e.vertices) for e in mesh.edges],
                              [tuple(f.vertices) for f in mesh.polygons])
        temporary.update(calc_edges=True)
        if _topology(temporary) != _topology(mesh):
            raise _Issue('Cannot preserve control mesh order', '无法保留控制网次序')
        bm = bmesh.new()
        try:
            bm.from_mesh(temporary)
            if (any(not v.is_manifold for v in bm.verts) or
                    any(not e.is_boundary and not (e.is_manifold and e.is_contiguous) for e in bm.edges)):
                raise _Issue('Require consistently wound manifold faces without loose geometry',
                             '需要绕序一致的流形面，不支持松散点边')
        finally:
            bm.free()
        obj = bpy.data.objects.new('Subdivision Input', temporary)
        obj.hide_render = True
        obj.hide_select = True
        sub = obj.modifiers.new('Subdivision', 'SUBSURF')
        for name in _SETTINGS:
            setattr(sub, name, getattr(mod, name))
        sub.use_creases = False
        context.collection.objects.link(obj)
        baked = []
        for co in coordinates:
            temporary.vertices.foreach_set('co', co.ravel())
            temporary.update()
            context.view_layer.update()
            _, points = _sample(context, obj, faces, len(coordinates), expected)
            baked.append(points)
    finally:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        if temporary is not None and not temporary.users:
            bpy.data.meshes.remove(temporary)

    row = np.asarray(source.matrix_world[0][:3], dtype=np.float64)
    bounds = [(x.min(), x.max()) for x in (points @ row for points in (*baked, current))]
    width = max(high for _, high in bounds) - min(low for low, _ in bounds)
    size = float(np.ptp(current, axis=0).max()) * max(abs(s) for s in source.scale)
    offset = float(width + max(size * 0.1, 0.001))
    if not isfinite(offset):
        raise _Issue('Unsupported object bounds', '物体尺寸无效')
    return baked, current, expected, offset


def _publish(context, source, baked, current, expected, offset):
    import numpy as np
    layer = context.view_layer
    data = obj = None
    try:
        # Reconstruct geometry only, without propagating private mesh attributes or source IDs.
        original = source.evaluated_get(context.evaluated_depsgraph_get())
        surface = original.to_mesh()
        if surface is None:
            raise _Issue('Lost evaluated mesh', '无法读取求值网格')
        try:
            if _topology(surface) != expected:
                raise _Issue('The evaluated topology changed', '求值拓扑已变化')
            data = bpy.data.meshes.new('Baked Shape Targets')
            data.from_pydata(baked[0].tolist(), [tuple(e.vertices) for e in surface.edges],
                             [tuple(f.vertices) for f in surface.polygons])
            data.update(calc_edges=True)
        finally:
            original.to_mesh_clear()
        if _topology(data) != expected:
            raise _Issue('Cannot preserve output order', '无法保留输出网格次序')
        obj = bpy.data.objects.new('Baked Shape Targets', data)
        obj.hide_render = True
        transform = source.matrix_world.copy()
        transform[0][3] += offset
        obj.matrix_world = transform
        context.collection.objects.link(obj)
        for key, coords in zip(source.data.shape_keys.key_blocks, baked):
            target = obj.shape_key_add(name=key.name, from_mix=False)
            target.points.foreach_set('co', coords.ravel())
            # Widen first so a wholly positive or negative interval is not clipped.
            target.slider_min = min(target.slider_min, key.slider_min)
            target.slider_max = max(target.slider_max, key.slider_max)
            target.slider_min = key.slider_min
            target.slider_max = key.slider_max
            target.interpolation = key.interpolation
            target.value = key.value
            target.mute = key.mute
            target.lock_shape = key.lock_shape
            if (target.name != key.name or target.value != key.value or
                    not np.array_equal(_array(target.points, 'co', 3, 'float32'), coords)):
                raise _Issue('Could not retain a shape target', '无法完整保留形态键目标')
        obj.active_shape_key_index = source.active_shape_key_index
        layer.update()
        _, mixed = _sample(context, obj, expected[2], len(baked), expected)
        scale = max(float(np.abs(current).max()), 1e-6)
        if (not np.allclose(mixed, current, atol=scale * 2e-5, rtol=1e-5) or
                not np.allclose(np.asarray(obj.matrix_world), np.asarray(transform), atol=1e-6) or
                obj.matrix_world[0][3] - source.matrix_world[0][3] < offset * 0.99 or
                obj not in context.selectable_objects or not obj.hide_render):
            raise _Issue('The baked mix, placement or visibility differs from the intended result',
                         '副本混合结果、位置或可见性不符合预期')
        obj.select_set(True, view_layer=layer)
        source.select_set(False, view_layer=layer)
        layer.objects.active = obj
        if layer.objects.active != obj or not obj.select_get(view_layer=layer):
            raise _Issue('Cannot activate the new object', '无法激活副本')
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and not data.users:
            bpy.data.meshes.remove(data)
        source.select_set(True, view_layer=layer)
        layer.objects.active = source
        raise


class ANIM_OT_axismeld_bake_topology_targets(bpy.types.Operator):
    bl_idname = 'anim.axismeld_bake_topology_targets'
    bl_label = 'Bake Subdivision to Shape Keys on a Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D'

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        self._token = runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            obj, self._stamp, coords = _source(context)
        except _Issue as error:
            self.report({'WARNING'}, _t(context, *error.args))
            return {'CANCELLED'}
        self._name = obj.name
        self._count = len(coords) - 1
        self._level = obj.modifiers[0].levels
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, self.bl_label, '将细分烘焙到形态键副本'), width=440, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text=self._name, icon='SHAPEKEY_DATA', translate=False)
        for en, zh in (
                (f'Basis + {self._count} targets at viewport level {self._level}',
                 f'基础形态和 {self._count} 个目标，视区细分 {self._level} 级'),
                ('Independent copy to the right (+X), render off.', '沿世界 +X 错开独立副本，不参与渲染。'),
                ('Geometry and keys only. Keep the original stack.', '仅复制几何和形态键，保留原件及修改器。')):
            layout.label(text=_t(context, en, zh), translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                obj, stamp, coordinates = _source(bpy.context)
                if stamp != getattr(self, '_stamp', None):
                    raise _Issue('Inputs changed. Reopen the command', '输入已改变，请重开命令')
                baked = _bake(bpy.context, obj, coordinates)
                if _source(bpy.context)[1] != stamp:
                    raise _Issue('Source changed while baking', '烘焙时原件已变化')
                _publish(bpy.context, obj, *baked)
                return {'FINISHED'}
            except _Issue as error:
                self.report({'WARNING'}, _t(bpy.context, *error.args))
            except (MemoryError, RuntimeError, ValueError, TypeError, ArithmeticError, ReferenceError) as error:
                self.report({'WARNING'}, str(error))
        return {'CANCELLED'}


COMMAND_POLLS = {'deform.bake_topology_targets': _allowed}
classes = (ANIM_OT_axismeld_bake_topology_targets,)
