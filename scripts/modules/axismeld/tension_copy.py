# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot rest-edge correction on a separate Simple Deform result."""

from hashlib import sha256
from math import isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty

from . import menubar_runtime, rigid_translation, shape_bake
from .cleanup_selection import _text


def _target(context):
    obj, view = context.active_object, context.space_data
    edit = context.preferences.edit
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or view.use_local_collections or context.screen.is_animation_playing or
            not edit.use_global_undo or not edit.undo_steps or not context.scene.is_editable or
            context.scene.library or context.scene.override_library or
            not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.is_evaluated or
            tuple(context.selected_objects) != (obj,) or obj != context.view_layer.objects.active or
            obj.hide_select or not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            obj.parent or obj.constraints or obj.rigid_body or obj.instance_type != 'NONE' or
            len(obj.modifiers) != 1):
        return None
    mesh, mod = obj.data, obj.modifiers[0]
    if (mod.type != 'SIMPLE_DEFORM' or not mod.show_viewport or mod.origin or mod.vertex_group or
            mesh.is_editmode or mesh.shape_keys or mesh.has_custom_normals or not mesh.polygons or
            not 3 <= len(mesh.vertices) <= 50000 or not 3 <= len(mesh.edges) <= 150000 or
            len(mesh.loops) > 300000 or
            any(item.users != 1 or not item.is_editable or item.library or item.override_library or
                item.animation_data for item in (obj, mesh))):
        return None
    return obj


def _read(context):
    import numpy as np
    obj = _target(context)
    if (obj is None or obj.users_scene != (context.scene,) or
            any(slot.link != 'DATA' for slot in obj.material_slots) or
            any(a.name.startswith(('.axm_', '.hide_')) for a in obj.data.attributes) or
            any(key.startswith(('_axismeld_', '.axm_')) for key in obj.data.keys())):
        raise ValueError
    mesh, mod = obj.data, obj.modifiers[0]
    world = np.asarray(obj.matrix_world, dtype=np.float64)
    if not np.isfinite(world).all() or np.linalg.cond(world[:3, :3]) > 1e5:
        raise ValueError
    evaluated = obj.evaluated_get(context.evaluated_depsgraph_get()).data
    topology = shape_bake._topology(mesh)
    if topology != shape_bake._topology(evaluated):
        raise ValueError
    read = shape_bake._array
    rest = read(mesh.vertices, 'co', 3, 'float32')
    moved = read(evaluated.vertices, 'co', 3, 'float32')
    if not np.isfinite(rest).all() or not np.isfinite(moved).all():
        raise ValueError
    pairs = read(mesh.edges, 'vertices', 2, 'int32')
    evaluated.calc_loop_triangles()
    triangles = read(evaluated.loop_triangles, 'vertices', 3, 'int32')
    if not len(triangles):
        raise ValueError
    stamp = (obj.session_uid, mesh.session_uid, obj.name, world.tobytes(), context.scene.session_uid,
             context.view_layer.as_pointer(), mod.as_pointer(), mod.persistent_uid, mod.name,
             tuple(getattr(mod, key) for key in rigid_translation._FIELDS), tuple(mod.limits),
             topology, sha256(rest).digest(), sha256(moved).digest(), sha256(triangles).digest())
    return obj, stamp, (rest, moved, pairs, triangles, world[:3, :3])


def _solve(rest, moved, pairs, triangles, linear, strength, steps):
    import numpy as np

    left, right = pairs.T
    pose = moved @ linear.T

    def lengths(p):
        return np.linalg.norm(p[left] - p[right], axis=1)

    base = lengths(rest @ linear.T)
    initial = lengths(pose)
    floor = max(float(base.max()), float(initial.max())) * 1e-8
    if floor <= 0 or base.min() <= floor or initial.min() <= floor:
        raise ValueError

    def error(length):
        return float(np.sqrt(np.mean(np.square(length / base - 1))))

    def gather(values):
        return np.bincount(left, weights=values, minlength=len(pose))

    def other(values):
        return np.bincount(right, weights=values, minlength=len(pose))

    start = best = error(initial)
    if start < 1e-6:
        raise ValueError
    weight = np.square(base.min() / base)
    denominator = gather(weight) + other(weight)
    isolated = denominator == 0
    denominator[isolated] = 1
    limit = np.full(len(pose), np.inf)
    np.minimum.at(limit, left, initial * 0.2)
    np.minimum.at(limit, right, initial * 0.2)
    current = pose
    for _ in range(steps):
        diff = current[left] - current[right]
        distance = np.linalg.norm(diff, axis=1)
        correction = diff * (0.5 * weight * (base / distance - 1))[:, None]
        delta = np.column_stack([gather(c) - other(c) for c in correction.T])
        delta /= denominator[:, None]
        delta += 0.12 * (pose - current)
        for fraction in (1.0, 0.5, 0.25, 0.125):
            offset = (current - pose) + (fraction * strength) * delta
            size = np.linalg.norm(offset, axis=1)
            large = size > limit
            offset[large] *= (limit[large] / size[large])[:, None]
            trial = pose + offset
            length = lengths(trial)
            score = error(length)
            if length.min() > floor and score < best * (1 - 1e-8):
                current, best = trial, score
                break
        else:
            break

    # Round the actual stored coordinates before accepting an improvement.
    result = np.ascontiguousarray(moved + (current - pose) @ np.linalg.inv(linear).T, dtype=np.float32)
    result[isolated] = moved[isolated]
    final = result @ linear.T
    length = lengths(final)
    score = error(length)
    if (not np.isfinite(final).all() or not score < start * (1 - 1e-5) or
            length.min() <= floor or np.any(np.linalg.norm(final - pose, axis=1) > limit * 1.0001)):
        raise ValueError
    a, b, c = triangles.T
    normal = np.cross(pose[b] - pose[a], pose[c] - pose[a])
    after = np.cross(final[b] - final[a], final[c] - final[a])
    area2 = np.sum(normal * normal, axis=1)
    if np.any(area2 <= floor ** 4) or np.any(np.sum(normal * after, axis=1) <= area2 * 0.05):
        raise ValueError
    return result, start, score


def _create(context, obj, coords, offset, moved=None):
    import numpy as np
    mesh = copy = None
    try:
        mesh = obj.data.copy()
        mesh.name = _text(context, 'Static Edge Correction', '静态边长校正')
        base = coords if moved is None else moved
        mesh.vertices.foreach_set('co', base.ravel())
        mesh.update()
        copy = bpy.data.objects.new(mesh.name, mesh)
        matrix = obj.matrix_world.copy()
        matrix[0][3] += offset
        copy.matrix_world = matrix
        copy.hide_render = True
        context.scene.collection.objects.link(copy)
        if moved is not None:
            from . import paint_tension
            paint_tension.bind(copy, coords)
        context.view_layer.update()
        if (not copy.hide_render or not copy.visible_get(view_layer=context.view_layer,
                                                        viewport=context.space_data) or
                not np.allclose(copy.matrix_world, matrix, rtol=1e-6, atol=1e-6) or
                not np.array_equal(shape_bake._array(mesh.vertices, 'co', 3, 'float32'), base)):
            raise ValueError
        if moved is not None:
            paint_tension.ensure_result(context, copy, coords)
    except Exception:
        if copy is not None:
            bpy.data.objects.remove(copy, do_unlink=True)
        if mesh is not None and not mesh.users:
            bpy.data.meshes.remove(mesh)
        raise


class OBJECT_OT_axismeld_tension_copy(bpy.types.Operator):
    bl_idname = 'object.axismeld_tension_copy'
    bl_label = 'One-Time Edge Length Correction Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    strength: FloatProperty(subtype='FACTOR', default=0.75, min=0.01, max=1, options={'SKIP_SAVE'})
    steps: IntProperty(default=4, min=1, max=8, options={'SKIP_SAVE'})
    offset: FloatProperty(subtype='DISTANCE', unit='LENGTH', options={'SKIP_SAVE'})
    paintable: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _target(context) is not None

    def invoke(self, context, _event):
        try:
            self._token = menubar_runtime.source_token(context)
            obj, self._stamp, _ = _read(context)
            self.offset = max(0.001, obj.dimensions.x * 1.25)
        except Exception:
            self.report({'WARNING'}, _text(context, 'Use one static Simple Deform mesh without masks or hidden data.',
                                           '请使用仅有简单形变、无蒙版或隐藏数据的静态网格。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=450, title=_text(context, self.bl_label, '一次性边长校正副本'),
            confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._stamp[2], translate=False, icon='MESH_DATA')
        layout.label(text=_text(context, 'Reduce relative edge length error. No live deformation.',
                                '降低整体相对边长误差，不随原件实时变化。'), translate=False)
        layout.label(text=_text(context, 'Independent copy at scene root. Hidden from rendering.',
                                '独立副本位于场景根集合，不参与渲染。'), translate=False)
        for field, en, zh in (('strength', 'Step Strength', '单步强度'), ('steps', 'Iterations', '迭代次数'),
                              ('offset', 'World X Offset', '世界 X 偏移')):
            layout.prop(self, field, text=_text(context, en, zh), translate=False)
        layout.prop(self, 'paintable', text=_text(
            context, 'Add Paintable Correction Blend', '添加可绘制的校正混合权重'), translate=False)
        if self.paintable:
            layout.label(text=_text(context, 'New shape key and group on the copy. Initial weight 1.',
                                    '在副本上新建形态键和顶点组，初始权重为 1。'), translate=False)
            layout.label(text=_text(context, '0 = Simple Deform, 1 = full correction',
                                    '0 为简单形变，1 为完整校正'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not isfinite(self.offset) or not isfinite(self.strength):
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            try:
                obj, current, data = _read(ctx)
                if current != self._stamp:
                    raise ValueError
            except Exception:
                self.report({'WARNING'}, _text(ctx, 'Source changed. Reopen the command.',
                                               '来源已变化，请重新打开命令。'))
                return {'CANCELLED'}
            try:
                coords, start, end = _solve(*data, self.strength, self.steps)
                _create(ctx, obj, coords, self.offset, data[1] if self.paintable else None)
            except Exception:
                self.report({'WARNING'}, _text(ctx, 'Cannot safely improve relative edge lengths.',
                                               '无法安全降低相对边长误差。'))
                return {'CANCELLED'}
            self.report({'INFO'}, _text(ctx, 'Relative edge RMS', '相对边长均方根误差') +
                        f'  {start:.4%} → {end:.4%}')
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_tension_copy,)
