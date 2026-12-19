# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A passive wire preview of a pending Channel Box edit. Never modify scene data."""

from math import isfinite

from bpy.types import Gizmo
from mathutils import Matrix


_previews = {}
_MAX_OBJECTS = 32
_MAX_EDGES = 2048
_EDGE_BUDGET = 4096
_BOX = (0, 1, 1, 2, 2, 3, 3, 0, 4, 5, 5, 6, 6, 7, 7, 4, 0, 4, 1, 5, 2, 6, 3, 7)


def _enabled(context):
    view = context.space_data
    return (view and view.type == 'VIEW_3D' and context.region_data and
            view.show_gizmo and view.show_gizmo_context and view.overlay.show_overlays)


def _geometry(obj, remaining):
    mesh = obj.data
    if not mesh.vertices:
        return ()
    if 0 < len(mesh.edges) <= min(remaining, _MAX_EDGES):
        verts = mesh.vertices
        points = tuple(tuple(verts[i].co) for edge in mesh.edges for i in edge.vertices)
    else:
        box = tuple(tuple(point) for point in obj.bound_box)
        points = tuple(box[i] for i in _BOX)
    return points if all(isfinite(v) for p in points for v in p) else ()


class _Lines:
    shape = None

    def __init__(self, points):
        self.points = points


class _Preview:
    matrix = None

    def __init__(self, obj, fields, space, lines):
        self.fields = fields
        self.space = space
        self.lines = lines
        self.base = {k: getattr(obj, k).copy() for k in ('location', 'rotation_euler', 'scale')}

    def update(self, offsets):
        self.matrix = None
        if not any(offsets.get(field) for field in self.fields):
            return
        values = {k: v.copy() for k, v in self.base.items()}
        for key, index in self.fields:
            values[key][index] += offsets.get((key, index), 0.0)
        m = self.space @ Matrix.LocRotScale(values['location'], values['rotation_euler'], values['scale'])
        if all(isfinite(v) for row in m for v in row):
            self.matrix = m


def _space(context, obj, targets):
    # Only use geometry whose world transform is accounted for. In particular a
    # parent being edited during this drag is not a constant coordinate space.
    if (obj.type != 'MESH' or obj.constraints or obj.rigid_body or obj.modifiers or
            obj.data.shape_keys or obj.is_instancer or (obj.animation_data and obj.animation_data.drivers) or
            obj.rotation_mode in {'AXIS_ANGLE', 'QUATERNION'} or
            any(obj.delta_location) or any(obj.delta_rotation_euler) or
            tuple(obj.delta_scale) != (1.0, 1.0, 1.0) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None
    space = Matrix.Identity(4)
    if obj.parent:
        if obj.parent_type != 'OBJECT':
            return None
        parent = obj.parent
        while parent:
            if (parent.session_uid in targets or parent.constraints or parent.rigid_body or
                    (parent.animation_data and parent.animation_data.drivers)):
                return None
            parent = parent.parent
        space = obj.parent.matrix_world @ obj.matrix_parent_inverse
    base = space @ Matrix.LocRotScale(obj.location, obj.rotation_euler, obj.scale)
    if any(not abs(a - b) < 1.0e-5 for r, s in zip(base, obj.matrix_world) for a, b in zip(r, s)):
        return None
    return space


class _Drag:
    def __init__(self, context, snapshot):
        self.region = context.region.as_pointer()
        self.shader = None
        self.wires = {}
        fields = {}
        for uid, path, i in snapshot:
            fields.setdefault(uid, []).append((path, i))
        self.total = len(fields)
        active = context.active_object
        objects = [active]
        if 1 < self.total <= _MAX_OBJECTS:
            objects.extend(o for o in context.selected_editable_objects if o != active)
        remaining = _EDGE_BUDGET
        meshes = {}
        for obj in objects:
            uid = obj.session_uid
            if uid not in fields:
                continue
            space = _space(context, obj, fields)
            if space is None:
                continue
            key = obj.data.session_uid
            if key not in meshes:
                points = _geometry(obj, remaining)
                meshes[key] = _Lines(points) if points else None
                remaining = max(0, remaining - len(points) // 2)
            if meshes[key]:
                self.wires[uid] = _Preview(obj, fields[uid], space, meshes[key])

    def update(self, offsets):
        for wire in self.wires.values():
            wire.update(offsets)


def start(context, token, snapshot):
    remove(token)
    if _enabled(context) and context.active_object:
        _previews[token] = _Drag(context, snapshot)


def counts(token):
    drag = _previews.get(token)
    if not drag or drag.total <= 1:
        return None
    return sum(w.matrix is not None for w in drag.wires.values()), drag.total


def update(token, offsets):
    state = _previews.get(token)
    if state:
        state.update(offsets)


def remove(token):
    _previews.pop(token, None)


def reset():
    _previews.clear()


def current(context):
    if _previews and _enabled(context):
        from .space_axismeld_dock import _scrub_source
        state = _previews.get(_scrub_source(context))
        if state and state.region == context.region.as_pointer():
            return state if any(w.matrix is not None for w in state.wires.values()) else None
    return None


class AXISMELD_GT_channel_preview(Gizmo):
    bl_idname = 'AXISMELD_GT_channel_preview'
    bl_label = 'Channel Box Preview'

    def draw(self, context):
        state = current(context)
        if not state:
            return
        import gpu
        # The default UNIFORM_COLOR path for smooth lines is deprecated.
        if state.shader is None:
            state.shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        shader = state.shader
        shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
        shader.uniform_float('lineWidth', 1.35 * context.preferences.system.ui_scale)
        for wire in state.wires.values():
            if wire.matrix is None:
                continue
            lines = wire.lines
            if lines.shape is None:
                batch, _ = self.new_custom_shape('LINES', lines.points)
                lines.shape = (batch, shader)
            self.draw_custom_shape(lines.shape, matrix=wire.matrix)

    def draw_select(self, context, select_id):
        pass
