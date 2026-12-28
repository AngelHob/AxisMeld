# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only planar ghost for one UV options dialog."""
from hashlib import blake2b
from math import isfinite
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


def _capture(context, *, snapshot):
    """Only selected corners can be overwritten. Check them even above the drawing limit."""
    stamps, batches = [], []
    count = 0
    for mesh in maps(context):
        faces = []
        stamp = blake2b(digest_size=20)
        for index, face in enumerate(mesh.faces):
            if not mesh.face(face):
                continue
            count += len(face.loops)
            if snapshot and count <= _MAX_CORNERS:
                faces.append(face)
            stamp.update(_FACE.pack(index, len(face.loops), *face.normal))
            for loop in face.loops:
                stamp.update(_CORNER.pack(loop.vert.index, loop.edge.index, *loop.vert.co, *loop[mesh.layer].uv))
        stamps.append((uv_layout(mesh), stamp.digest()))
        if faces and count <= _MAX_CORNERS:
            points = tuple(loop.vert.co.copy() for face in faces for loop in face.loops)
            sizes = tuple(len(face.loops) for face in faces)
            batches.append((sizes, points, faces[0].normal.copy(), projection.area_normal(faces)))
    return stamps, batches if count <= _MAX_CORNERS else None


def _draw(reference):
    preview = reference()
    context = bpy.context
    if (preview and preview.lines and context.edit_object and in_editor(context)
            and _origin(context) == preview.origin):
        draw('LINES', preview.lines, (.12, .95, 1., 1.))


class Preview:
    def __init__(self, context, owner):
        self.origin = _origin(context)
        self.stamps, self.batches = _capture(context, snapshot=True)
        self.params = self.cleanup = None
        self.update(context, owner)
        if self.batches:
            # The draw callback must not keep the dialog alive when its window closes.
            handle = SpaceImageEditor.draw_handler_add(_draw, (weakref.ref(self),), 'WINDOW', 'POST_VIEW')
            self.cleanup = weakref.finalize(self, SpaceImageEditor.draw_handler_remove, handle, 'WINDOW')
            self.cleanup.atexit = False
        _open.add(self)

    def update(self, context, owner):
        params = (owner.mapping_axis, owner.planar_keep_ratio, owner.project_turn, owner.project_clip)
        if self.params == params:
            return False
        self.params, self.lines, self.error = params, [], ''
        if self.batches is None:
            self.message = t(context, 'Over 65,536 corners · preview off', '超过 65,536 个面角，暂停预览')
        elif not self.batches:
            self.message = t(context, 'Select complete UV faces', '请选择完整的 UV 面')
        else:
            try:
                for sizes, points, first, automatic in self.batches:
                    coords = projection.planar_coords(context, points, first, automatic, owner)
                    coords = projection.orient(coords, owner.project_turn, owner.project_clip)
                    if any(not isfinite(x) for point in coords for x in point):
                        raise ValueError(t(context, 'Invalid UV coordinate', 'UV 坐标无效'))
                    start = 0
                    for size in sizes:
                        end = start + size
                        for i in range(start, end):
                            self.lines.extend((coords[i], coords[i + 1 if i + 1 < end else start]))
                        start = end
                lo, hi = bounds(self.lines)
                count = sum(len(batch[0]) for batch in self.batches)
                self.message = t(context, f'Preview · {count} faces', f'预览 · {count} 个面')
                self.message += f'   U {lo.x:.3g}–{hi.x:.3g}   V {lo.y:.3g}–{hi.y:.3g}'
            except ValueError as exc:
                self.lines.clear()
                self.message = self.error = str(exc)
        if context.area:
            context.area.tag_redraw()
        return True

    def validate(self, context, owner):
        if (self not in _open or not can_edit(context, owner=owner) or _origin(context) != self.origin
                or _capture(context, snapshot=False)[0] != self.stamps):
            raise ValueError(t(context, 'Projection input changed. Reopen options.', '投影输入已变化，请重新打开选项'))
        if owner.run_after:
            self.update(context, owner)
            if self.error or self.batches == []:
                raise ValueError(self.message)

    def close(self, context):
        _open.discard(self)
        if self.cleanup:
            self.cleanup()
            self.cleanup = None
        self.batches, self.lines = [], []
        if context.area:
            context.area.tag_redraw()
