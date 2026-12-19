# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A passive wire preview of a pending Channel Box edit. Never modify scene data."""

from math import isfinite

from bpy.types import Gizmo
from mathutils import Matrix


_previews = {}
_MAX_EDGES = 2048
_BOX = (0, 1, 1, 2, 2, 3, 3, 0, 4, 5, 5, 6, 6, 7, 7, 4, 0, 4, 1, 5, 2, 6, 3, 7)


def _enabled(context):
    view = context.space_data
    return (view and view.type == 'VIEW_3D' and context.region_data and
            view.show_gizmo and view.show_gizmo_context and view.overlay.show_overlays)


def _geometry(obj):
    mesh = obj.data
    if not mesh.vertices:
        return ()
    if 0 < len(mesh.edges) <= _MAX_EDGES:
        verts = mesh.vertices
        points = tuple(tuple(verts[i].co) for edge in mesh.edges for i in edge.vertices)
    else:
        box = tuple(tuple(point) for point in obj.bound_box)
        points = tuple(box[i] for i in _BOX)
    return points if all(isfinite(v) for p in points for v in p) else ()


class _Preview:
    shape = None
    matrix = None

    def __init__(self, context, obj, fields, points):
        self.region = context.region.as_pointer()
        self.fields = fields
        self.points = points
        self.base = {k: getattr(obj, k).copy() for k in ('location', 'rotation_euler', 'scale')}

    def update(self, offsets):
        self.matrix = None
        if not any(offsets.get(field) for field in self.fields):
            return
        values = {k: v.copy() for k, v in self.base.items()}
        for key, index in self.fields:
            values[key][index] += offsets.get((key, index), 0.0)
        m = Matrix.LocRotScale(values['location'], values['rotation_euler'], values['scale'])
        if all(isfinite(v) for row in m for v in row):
            self.matrix = m


def start(context, token, snapshot):
    remove(token)
    if not _enabled(context):
        return
    obj = context.active_object
    # A local transform of the original vertices is accurate only for plain meshes.
    # Skip ambiguous dependencies instead of evaluating the scene on every motion.
    if (not obj or obj.type != 'MESH' or obj.parent or obj.constraints or obj.rigid_body or
            obj.modifiers or obj.data.shape_keys or obj.is_instancer or
            obj.rotation_mode in {'AXIS_ANGLE', 'QUATERNION'} or
            any(obj.delta_location) or any(obj.delta_rotation_euler) or
            tuple(obj.delta_scale) != (1.0, 1.0, 1.0) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return
    fields = tuple((path, i) for uid, path, i in snapshot if uid == obj.session_uid)
    if not fields:
        return
    base = Matrix.LocRotScale(obj.location, obj.rotation_euler, obj.scale)
    if any(not abs(a - b) < 1.0e-5 for r, s in zip(base, obj.matrix_world) for a, b in zip(r, s)):
        return
    points = _geometry(obj)
    if points:
        _previews[token] = _Preview(context, obj, fields, points)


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
        if state and state.region == context.region.as_pointer() and state.matrix is not None:
            return state
    return None


class AXISMELD_GT_channel_preview(Gizmo):
    bl_idname = 'AXISMELD_GT_channel_preview'
    bl_label = 'Channel Box Preview'

    def draw(self, context):
        state = current(context)
        if state:
            import gpu
            # Follow the built-in VR preview. The default UNIFORM_COLOR path for
            # smooth lines is deprecated, and width depends on the current view.
            if state.shape is None:
                batch, _ = self.new_custom_shape('LINES', state.points)
                state.shape = (batch, gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR'))
            shader = state.shape[1]
            shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
            shader.uniform_float('lineWidth', 1.35 * context.preferences.system.ui_scale)
            self.draw_custom_shape(state.shape, matrix=state.matrix)

    def draw_select(self, context, select_id):
        pass
