# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Lower live viewport subdivision, or un-subdivide a private mesh."""
from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Operator

from . import menubar_runtime, object_retopology, set_management, smooth_display
from .cleanup_selection import _text
from .object_modeling_hotbox import object_modeling_targets, snapshot_targets


def allowed(context, obj):
    if not obj or obj.type != 'MESH' or not obj.data or obj.data.users != 1:
        return False
    if not obj.modifiers:
        mesh = obj.data
        return (object_retopology.allowed(context, obj) and len(mesh.polygons) >= 4 and
                len(mesh.polygons) % 4 == 0 and len(mesh.loops) == 4 * len(mesh.polygons))
    view = context.space_data
    if (len(obj.modifiers) != 1 or bpy.app.background or context.mode != 'OBJECT' or
            context.window_manager.is_interface_locked or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or obj.is_evaluated or obj.mode != 'OBJECT' or
            obj.data.is_editmode or obj.hide_select or obj.animation_data or not obj.data.polygons or
            not all(set_management.writable(x) for x in (context.scene, obj, obj.data)) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            obj.session_uid in smooth_display._owned):
        return False
    mod = obj.modifiers[0]
    render = context.scene.render
    return (mod.type == 'SUBSURF' and mod.show_viewport and mod.levels > 0 and
            not mod.use_adaptive_subdivision and not mod.is_property_readonly('levels') and
            (not render.use_simplify or render.simplify_subdivision >= mod.levels))


def can_start(context, *, cache=None):
    targets = snapshot_targets(context, cache)
    return len(targets) == 1 and allowed(context, targets[0])


def _capture(context, uid):
    targets = object_modeling_targets(context, uid)
    if len(targets) != 1 or not allowed(context, targets[0]):
        raise ValueError(_text(context, 'Use one suitable local mesh or one visible Subdivision Surface',
                               '请使用单个合适的本地网格，或仅有一个可见细分曲面修改器的物体'))
    obj = targets[0]
    if not obj.modifiers:
        return object_retopology._capture(context, uid)
    if tuple(obj.users_scene) != (context.scene,):
        raise ValueError(_text(context, 'The object is shared across scenes', '物体被多个场景共用'))
    active = context.view_layer.objects.active
    mod = obj.modifiers[0]
    return obj, (uid, obj.session_uid, obj.name, active.session_uid if active else 0,
                 mod.as_pointer(), smooth_display._signature(obj, mod))


def _lower(obj, steps):
    mod = obj.modifiers[0]
    old = mod.levels
    if steps > old:
        raise ValueError('Cannot lower subdivision below zero')
    try:
        mod.levels = old - steps
        if mod.levels != old - steps:
            raise ValueError('Cannot set the viewport level')
    except Exception:
        if mod.levels != old:
            mod.levels = old
        raise
    return mod.levels


def _measure(bm):
    """Reject broken or disconnected patches before and after each level."""
    if (not bm.faces or any(v.hide or not v.is_manifold or not all(map(isfinite, v.co)) for v in bm.verts) or
            any(e.hide or not (e.is_boundary or e.is_contiguous) or not e.calc_length() > 0 for e in bm.edges) or
            any(f.hide or len(f.verts) != 4 or not f.calc_area() > 0 for f in bm.faces)):
        raise ValueError('Use a visible manifold quad mesh with consistent winding')
    first = next(iter(bm.verts))
    seen = {first}
    pending = [first]
    while pending:
        vert = pending.pop()
        for edge in vert.link_edges:
            other = edge.other_vert(vert)
            if other not in seen:
                seen.add(other)
                pending.append(other)
    if len(seen) != len(bm.verts):
        raise ValueError('Use one connected quad surface')
    return len(bm.faces), sum(e.is_boundary for e in bm.edges), len(bm.verts) - len(bm.edges) + len(bm.faces)


def _reduce(mesh, levels):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        if ((len(bm.verts), len(bm.edges), len(bm.faces)) !=
                (len(mesh.vertices), len(mesh.edges), len(mesh.polygons))):
            raise ValueError('Mesh conversion changed the topology')
        count, boundary, euler = _measure(bm)
        for _ in range(levels):
            if count < 4 or count % 4 or boundary % 2:
                raise ValueError('Too many levels for this quad layout')
            bmesh.ops.unsubdivide(bm, verts=list(bm.verts), iterations=2)
            bm.normal_update()
            result = _measure(bm)
            if result != (count // 4, boundary // 2, euler):
                raise ValueError('Un-Subdivide did not recover a complete quad level')
            count, boundary, euler = result
        bm.verts.index_update()
        return [tuple(v.co) for v in bm.verts], [tuple(v.index for v in f.verts) for f in bm.faces]
    finally:
        bm.free()


def _wire(context, obj, levels, uid, stamp):
    coords, faces = _reduce(obj.data, levels)
    matrix = obj.matrix_world.copy()
    mesh = bpy.data.meshes.new('Un-Subdivide - ' + obj.name)
    work = None
    published = False
    try:
        mesh.from_pydata(coords, [], faces)
        mesh.update()
        if mesh.validate() or len(mesh.polygons) != len(faces):
            raise ValueError('Invalid un-subdivision result')
        if _capture(context, uid)[1] != stamp:
            raise ValueError('The source or collection changed')
        work = bpy.data.objects.new(mesh.name, mesh)
        work.matrix_world = matrix
        work.hide_render = True
        work.display_type = 'WIRE'
        work.show_all_edges = True
        context.collection.objects.link(work)
        context.view_layer.update()
        if (tuple(work.users_scene) != (context.scene,) or
                not work.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                work.select_get(view_layer=context.view_layer) or mesh.users != 1 or
                any(abs(a - b) > max(1.0, abs(b)) * 1e-5
                    for new, old in zip(work.matrix_world, matrix) for a, b in zip(new, old)) or
                _capture(context, uid)[1] != stamp):
            raise ValueError('Cannot place the independent wire copy')
        published = True
        return len(faces)
    finally:
        if not published:
            if work is not None:
                bpy.data.objects.remove(work, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh, do_unlink=False)


class OBJECT_OT_axismeld_object_unsmooth(Operator):
    bl_idname = 'object.axismeld_object_unsmooth'
    bl_label = 'Unsmooth'
    bl_description = 'Reduce viewport subdivision or un-subdivide a separate wire copy'
    bl_options = {'INTERNAL', 'UNDO'}

    target_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    levels: IntProperty(name='Levels to Remove', default=1, min=1, max=4, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (not bpy.app.background and context.mode == 'OBJECT' and
                getattr(context.space_data, 'type', '') == 'VIEW_3D')

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            obj, self._stamp = _capture(context, self.target_uid)
            self._name = obj.name
            self._modifier = obj.modifiers[0].name if obj.modifiers else ''
            self._current = obj.modifiers[0].levels if obj.modifiers else 0
        except (ValueError, ReferenceError, AttributeError, TypeError, RuntimeError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc) or 'Cannot inspect the mesh')
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=_text(context, 'Unsmooth', '反细分'),
            confirm_text=_text(context, 'Lower Viewport Level', '降低视窗级别') if self._current else
            _text(context, 'Create Wire Copy', '创建线框副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._name, icon='MESH_DATA', translate=False)
        if self.show_options:
            layout.prop(self, 'levels', text=_text(context, 'Levels to Remove', '减少级数'), translate=False)
        steps = self.levels if self.show_options else 1
        if self._current:
            layout.label(text=self._modifier, icon='MOD_SUBSURF', translate=False)
            if steps > self._current:
                layout.label(text=_text(context, 'Not enough viewport levels', '超过当前视窗级别'),
                             icon='ERROR', translate=False)
            else:
                layout.label(text=_text(context, 'Viewport', '视窗') +
                             f'   {self._current} → {self._current - steps}', translate=False)
            layout.label(text=_text(context, 'Keep modifier and render level.', '保留修改器及渲染级别。'),
                         translate=False)
        else:
            layout.label(text=_text(context, 'Approximate un-subdivision on a wire copy',
                                    '在独立线框副本上近似反细分') + f' × {steps}', translate=False)
            layout.label(text=_text(context, 'Original control point positions cannot be recovered.',
                                    '无法还原平滑前的控制点坐标。'), translate=False)
            layout.label(text=_text(context, 'Overlaps the original. No rendering, materials or attributes.',
                                    '与原件同位，不渲染，不复制材质或属性。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source or not getattr(self, '_stamp', None):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                obj, stamp = _capture(ctx, self.target_uid)
                if stamp != self._stamp:
                    raise ValueError(_text(ctx, 'The target changed. Reopen Unsmooth.', '目标已变化，请重新打开反细分。'))
                steps = self.levels if self.show_options else 1
                if self._current:
                    if steps > self._current:
                        raise ValueError(_text(ctx, 'Not enough viewport levels', '超过当前视窗级别'))
                    result = _lower(obj, steps)
                    label = _text(ctx, 'Viewport level', '视窗级别')
                else:
                    result = _wire(ctx, obj, steps, self.target_uid, stamp)
                    label = _text(ctx, 'Wire copy quads', '线框副本四边面数')
        except (ValueError, ReferenceError, AttributeError, TypeError, RuntimeError, IndexError,
                ArithmeticError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc) or 'Cannot un-subdivide this mesh')
            return {'CANCELLED'}
        self.report({'INFO'}, f'{label} · {result}')
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_object_unsmooth,)
