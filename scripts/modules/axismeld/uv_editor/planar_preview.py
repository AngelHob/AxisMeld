# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only candidate UVs for one projection options dialog."""
from hashlib import blake2b
from math import hypot
from struct import Struct
import weakref

import bpy
from bpy.types import SpaceImageEditor

from . import can_edit, in_editor, projection, translate as t
from .drawing import draw
from .geometry import bounds, edit_source, maps, uv_layout

_MAX_CORNERS = 65536
_FACE = Struct('<ii3f')
_CORNER = Struct('<ii5f')
_open = weakref.WeakSet()


def suspend():
    # An options dialog in a second window may outlive a full interface round trip.
    for preview in tuple(_open):
        preview.close(bpy.context)


def _origin(context):
    return (edit_source(context), context.workspace.session_uid, context.scene.session_uid,
            context.view_layer.name, context.edit_object.session_uid)


def _matrix(obj):
    return tuple(map(tuple, obj.matrix_world))


def _camera_input(scene):
    camera = scene.camera
    if camera is None or camera.type != 'CAMERA':
        return None
    # These are the inputs consumed by world_to_camera_view. The frame also
    # covers camera shift, sensor fit, render aspect and orthographic scale.
    return (camera.session_uid, camera.data.session_uid, _matrix(camera), camera.data.type,
            tuple(map(tuple, camera.data.view_frame(scene=scene))))


def _capture(context, action, *, snapshot):
    """Only selected corners can be overwritten. Check them even above the drawing limit."""
    stamps, pending = [], []
    if action == 'camera':
        stamps.append(_camera_input(context.scene))
    count = 0
    for mesh in maps(context):
        faces = []
        stamp = blake2b(digest_size=20)
        initial = count
        for index, face in enumerate(mesh.faces):
            if not mesh.face(face):
                continue
            count += len(face.loops)
            if snapshot and count <= _MAX_CORNERS:
                faces.append(face)
            stamp.update(_FACE.pack(index, len(face.loops), *face.normal))
            for loop in face.loops:
                stamp.update(_CORNER.pack(loop.vert.index, loop.edge.index, *loop.vert.co, *loop[mesh.layer].uv))
        matrix = _matrix(mesh.obj) if action in {'camera', 'contour'} and count > initial else None
        stamps.append((uv_layout(mesh), matrix, stamp.digest()))
        if faces and count <= _MAX_CORNERS:
            pending.append((mesh, faces))
    # A later object may put the entire selection over budget.
    if count > _MAX_CORNERS:
        return stamps, None, ''
    batches = []
    try:
        for mesh, faces in pending:
            loops = [loop for face in faces for loop in face.loops]
            batches.append(projection.Projection(context, action, mesh, faces, loops))
    except ValueError as exc:
        return stamps, [], str(exc)
    return stamps, batches, ''


def _arrow(lines):
    # A square rotated by a quarter turn has the same outline. Indicate
    # the winding of the first non-collapsed edge so the change is visible.
    for i in range(0, len(lines), 2):
        (u, v), (x, y) = lines[i], lines[i + 1]
        dx, dy = x - u, y - v
        length = hypot(dx, dy)
        if length > 1e-8:
            x, y = u + .65 * dx, v + .65 * dy
            scale = min(.16, .05 / length)
            dx, dy = dx * scale, dy * scale
            return ((x, y), (x - dx - dy * .5, y - dy + dx * .5),
                    (x - dx + dy * .5, y - dy - dx * .5))
    return ()


def _draw(reference):
    preview = reference()
    context = bpy.context
    if (preview and preview.lines and context.edit_object and in_editor(context)
            and _origin(context) == preview.origin):
        draw('LINES', preview.lines, (.12, .95, 1., 1.))
        if preview.arrow:
            draw('TRIS', preview.arrow, (1., .49, .06, 1.))


class Overlay:
    """A UV dialog owns its draw handle, including while its source window closes."""

    def __init__(self, context):
        self.origin = _origin(context)
        self.cleanup = None
        self.lines, self.arrow = [], ()

    def show(self, enabled=True):
        if enabled:
            handle = SpaceImageEditor.draw_handler_add(_draw, (weakref.ref(self),), 'WINDOW', 'POST_VIEW')
            self.cleanup = weakref.finalize(self, SpaceImageEditor.draw_handler_remove, handle, 'WINDOW')
            self.cleanup.atexit = False
        _open.add(self)

    def active(self, context, owner):
        return self in _open and can_edit(context, owner=owner) and _origin(context) == self.origin

    def close(self, context):
        _open.discard(self)
        if self.cleanup:
            self.cleanup()
            self.cleanup = None
        self.lines, self.arrow = [], ()
        if context.area:
            context.area.tag_redraw()


class Preview(Overlay):
    def __init__(self, context, owner):
        super().__init__(context)
        self.action = owner.action
        # The normal tool consumes the shared clip flag but has no control for it.
        self.clip = context.window_manager.axismeld_uv_fields.project_clip if self.action == 'normal' else None
        self.stamps, self.batches, self.input_error = _capture(context, self.action, snapshot=True)
        self.params = None
        self.update(context, owner)
        self.show(bool(self.batches))

    def update(self, context, owner):
        from .options import SPECS
        clip = self.clip if self.clip is not None else owner.project_clip
        params = tuple(getattr(owner, key) for key in SPECS[self.action])
        if self.params == params:
            return False
        self.params, self.lines, self.arrow, self.error = params, [], (), self.input_error
        if self.error:
            self.message = self.error
        elif self.batches is None:
            self.message = t(context, 'Over 65,536 corners · preview off', '超过 65,536 个面角，暂停预览')
        elif not self.batches:
            self.message = t(context, 'Select complete UV faces', '请选择完整的 UV 面')
        else:
            try:
                for batch in self.batches:
                    coords = batch.coordinates(context, owner, turn=owner.project_turn, clip=clip)
                    start = 0
                    for size in batch.sizes:
                        end = start + size
                        for i in range(start, end):
                            self.lines.extend((coords[i], coords[i + 1 if i + 1 < end else start]))
                        start = end
                lo, hi = bounds(self.lines)
                if self.action != 'planar':
                    self.arrow = _arrow(self.lines)
                count = sum(len(batch.sizes) for batch in self.batches)
                self.message = t(context, f'Preview · {count} faces', f'预览 · {count} 个面')
                self.message += f'   U {lo.x:.3g}–{hi.x:.3g}   V {lo.y:.3g}–{hi.y:.3g}'
            except ValueError as exc:
                self.lines.clear()
                self.message = self.error = str(exc)
        if context.area:
            context.area.tag_redraw()
        return True

    def validate(self, context, owner):
        if (owner.action != self.action or not self.active(context, owner)
                or (self.clip is not None and self.clip != context.window_manager.axismeld_uv_fields.project_clip)
                or _capture(context, self.action, snapshot=False)[0] != self.stamps):
            raise ValueError(t(context, 'Projection input changed. Reopen options.', '投影输入已变化，请重新打开选项'))
        if owner.run_after:
            self.update(context, owner)
            if self.error or self.batches == []:
                raise ValueError(self.message)

    def close(self, context):
        self.batches = []
        super().close(context)
