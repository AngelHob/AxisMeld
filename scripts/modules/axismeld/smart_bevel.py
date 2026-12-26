# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""World-space edge bevel. Preview on a copy, apply the same kernel once in Edit Mode."""
from math import isfinite, pi, radians
from time import monotonic

import bmesh
import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty
from mathutils.bvhtree import BVHTree


def _text(en, zh):
    return zh if bpy.app.translations.locale.startswith('zh') else en


def _target(context):
    obj = context.edit_object
    if (context.mode != 'EDIT_MESH' or not obj or tuple(context.objects_in_mode) != (obj,)
            or not obj.visible_get() or not context.scene.is_editable):
        return None
    mesh = obj.data
    if (mesh.users != 1 or mesh.shape_keys or any(m.type == 'MULTIRES' for m in obj.modifiers)
            or any(d.library or d.override_library or not d.is_editable for d in (obj, mesh))):
        return None
    return obj


def _signature(obj, bm):
    ids = {v: i for i, v in enumerate(bm.verts)}
    return (obj.session_uid, obj.data.session_uid, tuple(map(tuple, obj.matrix_world)),
            tuple((tuple(v.co), v.hide, v.select) for v in bm.verts),
            tuple((tuple(map(ids.get, e.verts)), e.hide, e.select, e.smooth) for e in bm.edges),
            tuple((tuple(map(ids.get, f.verts)), f.hide, f.select) for f in bm.faces))


class _NoEdges(ValueError):
    pass


def _eligible(edge, op):
    if ((op.source == 'SELECTED' and not edge.select) or (op.source == 'SHARP' and edge.smooth)
            or edge.hide or not edge.is_manifold or not edge.is_contiguous):
        return False
    if op.source == 'ANGLE' and edge.calc_face_angle(0.0) + 1e-7 < op.angle:
        return False
    # Even the end cap can rebuild faces outside the two incident polygons.
    return all(v.is_manifold and not v.hide and not any(e.hide for e in v.link_edges)
               and not any(f.hide for f in v.link_faces) for v in edge.verts)


def _limit(edges):
    # A perpendicular offset d consumes d / sin(theta) of the adjacent edge.
    # Leave a margin at both ends, also for opposed miters in acute corners.
    limit = float('inf')
    for edge in edges:
        a, b = edge.verts
        axis = (b.co - a.co).normalized()
        limit = min(limit, edge.calc_length())
        for v in (a, b):
            for side in v.link_edges:
                if side != edge:
                    delta = side.other_vert(v).co - v.co
                    limit = min(limit, delta.length)
                    if any(f in edge.link_faces for f in side.link_faces):
                        limit = min(limit, delta.cross(axis).length)
    return limit * 0.45


def _bevel(bm, edges, width, op):
    return bmesh.ops.bevel(bm, geom=edges, offset_type='OFFSET', offset=width, segments=op.segments,
                           affect='EDGES', profile=op.profile, material=-1, loop_slide=False,
                           clamp_overlap=False)['faces']


def _valid(bm, faces, width):
    if not faces:
        return False
    changed = {f for face in faces for v in face.verts for f in v.link_faces}
    eps = width * 1e-6
    if any(not f.calc_area() > eps * eps or any(not e.calc_length() > eps for e in f.edges)
           for f in changed):
        return False
    bm.faces.index_update()
    indices = {f.index for f in changed}
    tree = BVHTree.FromBMesh(bm)
    return not any(a != b and (a in indices or b in indices) for a, b in tree.overlap(tree))


def _preview(obj, bm, op, *, draw=False):
    linear = obj.matrix_world.to_3x3()
    if not all(isfinite(x) for row in linear for x in row) or not linear.determinant():
        raise ValueError(_text('Invalid object scale', '对象缩放无效'))
    linear.inverted()
    if not op.width > 0:
        raise ValueError(_text('Width must be positive', '宽度必须大于零'))
    for attempt in range(7):
        work = bm.copy()
        try:
            work.transform(linear.to_4x4())
            work.normal_update()
            if not attempt:
                if any(not isfinite(x) for v in work.verts for x in v.co):
                    raise ValueError(_text('Invalid vertex coordinates', '顶点坐标无效'))
                # BMesh.copy assigns matching source and destination indices in iteration order.
                slots = [i for i, e in enumerate(work.edges) if _eligible(e, op)]
                if not slots:
                    raise _NoEdges(_text('No matching visible two-sided edges', '没有符合条件的可见双面边'))
            work.edges.ensure_lookup_table()
            edges = [work.edges[i] for i in slots]
            if not attempt:
                limit = _limit(edges)
                width = min(op.width, limit)
            if not width > 0:
                break
            faces = _bevel(work, edges, width, op)
            if _valid(work, faces, width):
                lines = ()
                if draw:
                    origin = obj.matrix_world.translation
                    lines = tuple(tuple(v.co + origin) for e in {e for f in faces for e in f.edges}
                                  for v in e.verts)
                return slots, width, limit, lines
            width *= 0.5
        finally:
            work.free()
    raise ValueError(_text('Cannot bevel without intersections or degeneracy', '无法避免倒角相交或退化'))


def _restore(mesh, bm, saved, uv_valid):
    # Keep all original layer definitions, including attributes without Python layer accessors.
    # clear() drops the schema. A Mesh round-trip also loses transient selection state.
    bm.select_history.clear()
    bmesh.ops.delete(bm, geom=list(bm.verts), context='VERTS')
    domains = {}
    for source, target, kind in ((saved.verts, bm.verts, bmesh.types.BMVert),
                                 (saved.edges, bm.edges, bmesh.types.BMEdge),
                                 (saved.faces, bm.faces, bmesh.types.BMFace)):
        for index, old in enumerate(source):
            if kind == bmesh.types.BMVert:
                new = target.new(old.co)
            else:
                new = target.new(tuple(bm.verts[v.index] for v in old.verts))
            new.index = index
            if kind == bmesh.types.BMFace:
                new.uv_select = old.uv_select
                for loop, original in zip(new.loops, old.loops, strict=True):
                    loop.uv_select_vert = original.uv_select_vert
                    loop.uv_select_edge = original.uv_select_edge
                    loop.copy_from(original)
            # Copy last: replacing CustomData may invalidate the destination Python wrapper.
            new.copy_from(old)
        # Freed BMesh pool slots can be reused in reverse or noncontiguous order.
        target.sort()
        target.ensure_lookup_table()
        domains[kind] = target
    # New edges/faces can flush the selection on their children. Restore after all topology.
    for source, target in ((saved.faces, bm.faces), (saved.edges, bm.edges), (saved.verts, bm.verts)):
        for old, new in zip(source, target, strict=True):
            new.select = old.select
    bm.faces.active = bm.faces[saved.faces.active.index] if saved.faces.active else None
    for item in saved.select_history:
        bm.select_history.add(domains[type(item)][item.index])
    bm.uv_select_sync_valid = uv_valid
    bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=True)


def _apply(obj, bm, slots, width, op):
    saved = bm.copy()
    uv_valid = bm.uv_select_sync_valid
    try:
        _write(obj, bm, slots, width, op)
    except Exception as exc:
        _restore(obj.data, bm, saved, uv_valid)
        op.report({'WARNING'}, _text('Bevel cancelled, original mesh restored', '已取消倒角并恢复原网格')
                  + f' ({exc})')
        return False
    finally:
        saved.free()
    return True


def _write(obj, bm, slots, width, op):
    linear = obj.matrix_world.to_3x3()
    inverse = linear.inverted().to_4x4()
    bm.edges.ensure_lookup_table()
    edges = [bm.edges[i] for i in slots]
    original = [(v, v.co.copy()) for v in bm.verts]
    try:
        bm.transform(linear.to_4x4())
        bm.normal_update()
        faces = _bevel(bm, edges, width, op)
    finally:
        bm.transform(inverse)
        # Preserve the exact coordinates of all surviving input vertices, including hidden islands.
        for v, co in original:
            if v.is_valid:
                v.co = co
        bm.normal_update()
    bm.select_history.clear()
    for domain in (bm.faces, bm.edges, bm.verts):
        for elem in domain:
            if elem.select and not elem.hide:
                elem.select = False
    for face in faces:
        face.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=True)


def _draw(op):
    context = bpy.context
    if context.area != op._area or not op._lines:
        return
    from .parameter_draw import _line
    _line(op._lines, (1.0, 0.55, 0.05, 1.0), context.preferences.system.ui_scale * 2, 'LINES')


class MESH_OT_axismeld_smart_bevel(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_smart_bevel'
    bl_label = 'Smart Bevel'
    bl_description = 'Bevel visible two-sided edges with a world-space offset limited by nearby geometry'
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    source: EnumProperty(name='Edges', items=(
        ('SELECTED', 'Selected', 'Visible selected edges'),
        ('SHARP', 'Sharp', 'All visible edges marked sharp'),
        ('ANGLE', 'Angle', 'All visible edges at or above the angle threshold'),
    ), default='SELECTED', options={'SKIP_SAVE'})
    angle: FloatProperty(name='Minimum Angle', default=radians(30), min=0, max=pi, subtype='ANGLE',
                         options={'SKIP_SAVE'})
    width: FloatProperty(name='Width', default=0.02, min=0, precision=6, subtype='DISTANCE', unit='LENGTH',
                         options={'SKIP_SAVE'})
    segments: IntProperty(name='Segments', default=2, min=1, max=64, options={'SKIP_SAVE'})
    profile: FloatProperty(name='Profile', default=0.5, min=0, max=1, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if not _target(context):
            cls.poll_message_set(_text('Edit a single local, single-user mesh without shape keys or multiresolution',
                                       '请编辑单个独享的本地网格，不能包含形态键或多级精度修改器'))
            return False
        return True

    def draw(self, context):
        self.layout.prop(self, 'source')
        if self.source == 'ANGLE':
            self.layout.prop(self, 'angle')
        for key in ('width', 'segments', 'profile'):
            self.layout.prop(self, key)

    def execute(self, context):
        obj = _target(context)
        if not obj:
            return {'CANCELLED'}
        bm = bmesh.from_edit_mesh(obj.data)
        try:
            slots, width, _, _ = _preview(obj, bm, self)
        except (ValueError, RuntimeError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        if not _apply(obj, bm, slots, width, self):
            return {'CANCELLED'}
        self.width = width
        return {'FINISHED'}

    def _refresh(self, obj, bm):
        mode = {'SELECTED': _text('Selected', '选边'), 'SHARP': _text('Sharp', '硬边'),
                'ANGLE': _text('Angle', '夹角') + f' {self.angle * 180 / pi:.1f}°'}[self.source]
        label = _text('Tab: Filter   MMB: Width   Wheel: Segments   Ctrl Wheel: Angle   Enter/Esc',
                      'Tab 切换范围   中键调宽   滚轮调段数   Ctrl 滚轮调角度   Enter 确认 / Esc 取消')
        try:
            self._slots, width, self._limit, self._lines = _preview(obj, bm, self, draw=True)
            self.width = width
            info = f'{self.width:.6g} × {self.segments}   ({len(self._slots)})'
        except _NoEdges as exc:
            self._slots = self._lines = ()
            self._limit = 0.0
            info = str(exc)
        self._workspace.status_text_set(f'{mode}    {info}    {label}')
        self._next_preview = monotonic() + 1 / 30
        self._area.tag_redraw()

    def invoke(self, context, event):
        if not context.area or context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        obj = _target(context)
        bm = bmesh.from_edit_mesh(obj.data)
        self._start = _signature(obj, bm)
        self._area = context.area
        self._workspace = context.workspace
        self._handle = self._drag = self._pending = None
        try:
            self._refresh(obj, bm)
            self._handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (self,), 'WINDOW', 'POST_VIEW')
            context.window_manager.modal_handler_add(self)
        except (ValueError, RuntimeError) as exc:
            self.cancel(context)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        if self._handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
            self._handle = None
        self._lines = self._start = ()
        if self._pending is not None:
            context.window_manager.event_timer_remove(self._pending)
            self._pending = None
        if self._workspace in bpy.data.workspaces.values():
            self._workspace.status_text_set(None)
        if context.area and context.area == self._area:
            context.area.tag_redraw()

    def modal(self, context, event):
        try:
            return self._event(context, event)
        except (ArithmeticError, AttributeError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError) as exc:
            self.cancel(context)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}

    def _event(self, context, event):
        obj = _target(context)
        if (not obj or context.workspace != self._workspace or context.area != self._area
                or context.area.type != 'VIEW_3D' or event.type == 'WINDOW_DEACTIVATE'
                or (event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS')):
            self.cancel(context)
            return {'CANCELLED'}
        if event.type == 'MIDDLEMOUSE':
            self._drag = event.mouse_x if event.value == 'PRESS' else None
            return {'RUNNING_MODAL'}
        from .face_corners import _handoff
        handoff = event.value == 'PRESS' and _handoff(context, event)
        confirm = handoff or (event.value == 'PRESS' and event.type in {'RET', 'NUMPAD_ENTER', 'LEFTMOUSE'})
        if confirm:
            if not self._slots:
                self.cancel(context)
                return {'CANCELLED', 'PASS_THROUGH'} if handoff else {'CANCELLED'}
        elif event.type == 'TAB' and event.value == 'PRESS' and not event.is_repeat:
            modes = ('SELECTED', 'SHARP', 'ANGLE')
            self.source = modes[(modes.index(self.source) + 1) % 3]
        elif event.type == 'MOUSEMOVE' and self._drag is not None and self._slots:
            step = self._limit / (2000 if event.shift else 200)
            width = self.width + (event.mouse_x - self._drag) * step
            self.width = min(self._limit, max(self._limit * 1e-5, width))
            self._drag = event.mouse_x
            # Coalesce motion events. Confirm and filter changes always consume the latest value.
            remaining = self._next_preview - monotonic()
            if remaining > 0:
                if self._pending is None:
                    self._pending = context.window_manager.event_timer_add(max(.005, remaining), window=context.window)
                return {'RUNNING_MODAL'}
        elif event.type == 'TIMER':
            if self._pending is None or monotonic() < self._next_preview:
                return {'RUNNING_MODAL'}
        elif event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            direction = 1 if event.type == 'WHEELUPMOUSE' else -1
            if event.ctrl:
                self.source = 'ANGLE'
                self.angle += direction * radians(1 if event.shift else 5)
            else:
                self.segments += direction
        else:
            return {'RUNNING_MODAL'}
        bm = bmesh.from_edit_mesh(obj.data)
        if self._start != _signature(obj, bm):
            self.cancel(context)
            self.report({'WARNING'}, _text('Bevel input changed', '倒角输入已变更'))
            return {'CANCELLED'}
        if self._pending is not None:
            context.window_manager.event_timer_remove(self._pending)
            self._pending = None
            self._refresh(obj, bm)
        elif not confirm:
            self._refresh(obj, bm)
        if not confirm:
            return {'RUNNING_MODAL'}
        self.cancel(context)
        if not self._slots or not _apply(obj, bm, self._slots, self.width, self):
            return {'CANCELLED'}
        return {'FINISHED', 'PASS_THROUGH'} if handoff else {'FINISHED'}


classes = (MESH_OT_axismeld_smart_bevel,)
