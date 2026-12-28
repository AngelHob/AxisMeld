# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only, source-region previews for component commands."""

from contextlib import ExitStack
import logging
from typing import NamedTuple
import weakref

import bmesh
import bpy

from . import menubar_runtime
from .custom_axis import text
from .normal_options import selection_signature


LIMIT = 100000
_ERRORS = (ArithmeticError, AttributeError, IndexError, KeyError, ReferenceError,
           RuntimeError, TypeError, ValueError)


class Preview(NamedTuple):
    message: str
    lines: tuple = ()
    points: tuple = ()
    targets: tuple = ()
    labels: tuple = ()
    revision: int = 0


def _view(context):
    """Only inexpensive view and object checks in the draw callback."""
    if context.mode != 'EDIT_MESH' or not context.edit_object or not context.region or context.region.type != 'WINDOW':
        return None
    return (context.window.as_pointer(), context.area.as_pointer(), context.region.as_pointer(),
            context.space_data.as_pointer(), context.workspace.session_uid, context.scene.session_uid,
            context.view_layer.as_pointer(), context.preferences.view.use_axismeld_blender_ui,
            context.edit_object.session_uid, tuple(context.tool_settings.mesh_select_mode),
            tuple(sorted((obj.session_uid, obj.data.session_uid, tuple(map(tuple, obj.matrix_world)),
                          obj.data.total_vert_sel, obj.data.total_edge_sel, obj.data.total_face_sel)
                         for obj in context.objects_in_mode)))


def snapshot(context, command):
    if (not context.scene.is_editable or not context.preferences.edit.undo_steps or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing):
        return None
    view = _view(context)
    selection = selection_signature(context, command)
    if not view or not selection:
        return None
    owners = []
    for obj in context.objects_in_mode:
        keys = obj.data.shape_keys
        key_state = (keys.session_uid, obj.active_shape_key_index, keys.use_relative,
                     tuple((key.as_pointer(), key.lock_shape) for key in keys.key_blocks)) if keys else None
        owners.append((obj.session_uid, obj.data.users, key_state,
                       tuple((g.name, g.lock_weight) for g in obj.vertex_groups)))
    # Include unselected geometry: a weld also rewires incident edges and faces.
    meshes = []
    for obj in context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        geometry = hash(bm)
        for v in bm.verts:
            geometry = hash((geometry, hash(v), tuple(v.co)))
        for edge in bm.edges:
            geometry = hash((geometry, hash(edge), hash(edge.verts[0]), hash(edge.verts[1])))
        for face in bm.faces:
            geometry = hash((geometry, hash(face), tuple(map(hash, face.verts))))
        meshes.append((obj.session_uid, geometry, tuple(map(hash, bm.select_history))))
    return view, selection, tuple(sorted(owners)), tuple(sorted(meshes))


def unavailable(context):
    return Preview(text(context, 'Preview unavailable. Checked when applied.', '无法预览，执行时由原生命令检查。'))


def _stale(context):
    return text(context, 'Mesh, selection or settings changed. Reopen the options.',
                '网格、选区或设置已变化，请重新打开选项。')


class _Overlay:
    """The global draw callback must not keep a dismissed dialog or its mesh snapshot alive."""

    def __init__(self, dialog):
        self.view = dialog._stamp[0]
        self.settings = dialog._settings()
        self._edit_revision = dialog._edit_revision
        self._handlers = ExitStack()
        self.close = weakref.finalize(self, self._handlers.close)
        self.close.atexit = False  # The host releases its draw handlers during shutdown.
        self._numbered = False
        self.update(Preview(''))
        self._add(_draw, 'POST_VIEW')

    def _add(self, callback, stage):
        space = bpy.types.SpaceView3D
        handle = space.draw_handler_add(callback, (weakref.ref(self),), 'WINDOW', stage)
        self._handlers.callback(space.draw_handler_remove, handle, 'WINDOW')

    def update(self, result):
        self.result = result
        self.lines = self.points = self.targets = None
        if result.labels and not self._numbered:
            self._add(_draw_labels, 'POST_PIXEL')
            self._numbered = True

    def current(self, context):
        if not self.settings.current(self) or _view(context) != self.view:
            return False
        if self.result.revision:
            return context.space_data.axismeld_pick_revision(context.edit_object) == self.result.revision
        return True


def ranked_labels(points):
    # A long path is still actionable. Avoid a screen full of overlapping numbers.
    if len(points) > 128:
        return ((points[0], '1'), (points[-1], str(len(points))))
    return tuple((position, str(rank)) for rank, position in enumerate(points, 1))


def _draw_labels(reference):
    import blf
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from mathutils import Vector
    from .parameter_draw import _text
    from .viewport_hud import pick_numbers_visible

    overlay = reference()
    ctx = bpy.context
    if not overlay or not overlay.result.labels or not overlay.current(ctx):
        return
    if len(overlay.result.points) <= 128 and pick_numbers_visible(ctx.space_data):
        return  # The same numbers are already drawn by the viewport.
    region = ctx.region
    scale = ctx.preferences.system.ui_scale
    blf.size(0, round(12 * scale))
    for point, label in overlay.result.labels:
        pixel = location_3d_to_region_2d(region, ctx.region_data, Vector(point))
        if pixel is None:
            continue
        x, y = (round(v + 6 * scale) for v in pixel)
        if 0 <= x < region.width and 0 <= y < region.height:
            _text(x + 1, y - 1, label, (0., 0., 0., 1.))
            _text(x, y, label, (1., .91, .64, 1.))


def _draw(reference):
    from .parameter_draw import _line, _points

    overlay = reference()
    if overlay is None or not overlay.current(bpy.context):
        return
    result = overlay.result
    if not (result.lines or result.points or result.targets):
        return
    # Reuse unchanged vertex buffers across redraws of this single source region.
    overlay.lines = _line(result.lines, (.15, .84, 1., 1.), 2., 'LINES', batch=overlay.lines)
    overlay.points = _points(result.points, (1., .58, .08, 1.), 7., batch=overlay.points)
    overlay.targets = _points(result.targets, (.15, .84, 1., 1.), 5., batch=overlay.targets)


class Dialog:
    """One undo owner per command. No BMesh handles survive check()."""

    def open_preview(self, context, **kwargs):
        self._source = menubar_runtime.source_token(context)
        owner = menubar_runtime._from_token(context, self._source, True)
        if not owner:
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            self._stamp = self._snapshot(bpy.context)
        if not self._stamp:
            return {'CANCELLED'}
        self._settings().begin(self)
        self._overlay = _Overlay(self)
        try:
            self.check(context)
            result = context.window_manager.invoke_props_dialog(self, **kwargs)
        except Exception:
            self.cancel(context)
            raise
        if 'RUNNING_MODAL' not in result:
            self.cancel(context)
        return result

    def check(self, context):
        self._overlay.update(self._plan_for_dialog(context))
        return True

    def _plan_for_dialog(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner:
            return Preview(_stale(context))
        owner.area.tag_redraw()
        if self.operation != 'APPLY':
            return Preview('')
        try:
            with menubar_runtime._override(owner):
                ctx = bpy.context
                # Full topology and selection are checked on open and commit only.
                if not self._settings().current(self) or _view(ctx) != self._stamp[0] or not self.poll(ctx):
                    return Preview(_stale(ctx))
                return self._plan(ctx)
        except _ERRORS:
            logging.getLogger(__name__).exception('Could not preview %s', self.bl_idname)
            return unavailable(context)

    def draw_summary(self):
        if message := self._overlay.result.message:
            self.layout.label(text=message, translate=False, icon='INFO')

    def cancel(self, context):
        if getattr(self, '_overlay', None):
            self._overlay.close()
            self._overlay = None
        self._source = ''
        if context.area:
            context.area.tag_redraw()

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self.cancel(context)
        if not owner:
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            ctx = bpy.context
            settings = self._settings()
            if not settings.current(self) or self._stamp != self._snapshot(ctx):
                self.report({'WARNING'}, _stale(ctx))
                return {'CANCELLED'}
            if self.operation == 'RESET':
                settings.reset()
                return {'FINISHED'}
            return self._submit(ctx, settings)
