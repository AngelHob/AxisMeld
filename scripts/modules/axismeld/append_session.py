# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One ordered outline per gesture. Only numbers survive between input events."""

from typing import NamedTuple
from weakref import WeakValueDictionary

import bmesh
import bpy
from mathutils import Vector

from . import append_geometry, append_pick, append_preview, context_view, quad_guard
from .modeling_tool_entries import append_tool, ENTRIES
from .translations import iface


TOOL = ENTRIES['tool.mesh_append'].tool
ERRORS = quad_guard.ERRORS
_SOURCE = 'Append source changed. Start again on an open edge.'
_START = 'Click an open boundary edge to begin'
_PLANE = 'Choose a visible drawing plane or turn off Keep New Faces Planar'
_OLD = 'This corner is already in the outline'
_LIMIT = 'Undo the last corner before adding another'
_CAGE = 'Use Poly Build for this mesh or view'
_borders = None
# Status text belongs to a workspace, even when its windows have separate strokes.
_status_owners = WeakValueDictionary()
_SNAP_KEYS = {'X': 'GRID', 'C': 'CURVE', 'V': 'VERTEX'}


class Settings(NamedTuple):
    divisions: int
    planar: bool
    angle: float
    limit: int
    uv: str


def current(context):
    if (context.mode == 'EDIT_MESH' and context.area and context.area.type == 'VIEW_3D'
            and context.region and context.region.type == 'WINDOW' and context.region_data
            and context.workspace and context.window and context.screen == context.window.screen
            and context.workspace == context.window.workspace and context.scene == context.window.scene
            and context.view_layer == context.window.view_layer and context.area.spaces.active == context.space_data):
        tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        if tool and tool.idname == TOOL and append_tool(context) == TOOL:
            return tool
    return None


def option_values(props):
    return Settings(props.divisions, props.planar, props.rotation if props.planar else 0.0,
                    props.corners if props.limit_points else 0, props.uv_mode)


def settings(tool):
    return option_values(tool.operator_properties('mesh.axismeld_append_polygon'))


def mouse(context, event):
    region = context.region
    pos = Vector((event.mouse_x - region.x, event.mouse_y - region.y))
    if 0 <= pos.x < region.width and 0 <= pos.y < region.height:
        return pos
    return None


@bpy.app.handlers.persistent
def invalidate(*_args):
    global _borders
    _borders = None


class Frame:
    """Re-acquire the cage each event. Never put this object on an operator instance."""

    def __init__(self, context):
        tool = current(context)
        if not tool:
            raise ValueError(_CAGE)
        view, region, rv = context.space_data, context.region, context.region_data
        obj = context.edit_object
        if (not obj or obj != context.view_layer.objects.active or not obj.data.is_editmode
                or context.window_manager.is_interface_locked or context.screen.is_animation_playing
                or context_view.camera_hidden(context, obj) or not view.show_object_viewport_mesh
                or not obj.visible_get(view_layer=context.view_layer, viewport=view)
                or bpy.app.is_job_running('RENDER') or not context.preferences.edit.undo_steps):
            raise ValueError(_SOURCE)
        if not view.overlay.show_overlays:
            raise ValueError('Enable overlays to see open edges')
        self.obj = obj
        self.bm = bm = bmesh.from_edit_mesh(obj.data)
        for elements in (bm.verts, bm.edges, bm.faces):
            elements.index_update()
            elements.ensure_lookup_table()
        self.options = settings(tool)
        self.identity = (
            context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
            context.scene.session_uid, context.scene.frame_current_final, context.view_layer.as_pointer(),
            context.area.as_pointer(), region.as_pointer(), rv.as_pointer(), view.as_pointer(),
            tool.as_pointer(), obj.session_uid, obj.data.session_uid, obj.active_material_index,
            tuple(map(tuple, obj.matrix_world)), hash(bm), len(bm.verts), len(bm.edges), len(bm.faces),
            self.options)
        self.picker = append_pick.Picker(context, obj, bm)

    def borders(self, context):
        # The cache contains value-only projected border segments. Picking on click
        # still tests current depths and never depends on the cached rendering.
        global _borders
        region, rv, shade = context.region, context.region_data, context.space_data.shading
        key = (self.identity, tuple(map(tuple, rv.perspective_matrix)), region.width, region.height,
               shade.type, shade.show_xray, shade.show_xray_wireframe, shade.xray_alpha,
               shade.xray_alpha_wireframe, self.obj.show_in_front, context.preferences.system.ui_scale)
        if _borders is None or _borders[0] != key:
            _borders = key, tuple(self.picker.borders)
        return _borders[1]

    def positions(self, corners):
        return tuple(tuple(self.bm.verts[v].co) if type(v) is int else v for v in corners)

    def plan(self, corners):
        if len(corners) < 3:
            return None
        return append_geometry.prepare(self.bm, corners, divisions=self.options.divisions,
                                       planar=self.options.planar)


def hover(context, event):
    pos = mouse(context, event)
    if pos is None or event.alt or event.oskey or event.hyper:
        append_preview.clear(context)
        return
    frame = Frame(context)
    edge = frame.picker.edge(pos)
    append_preview.show(context, borders=frame.borders(context),
                        hover=frame.positions(edge) if edge else ())


class Session:
    def __init__(self, context, pos):
        frame = Frame(context)
        seed = frame.picker.edge(pos) if pos is not None else None
        if not seed:
            raise ValueError(_START)
        self.source = frame.identity
        self.workspace_id = context.workspace.session_uid
        self.signature = quad_guard.fingerprint(frame.bm)
        self.corners = list(seed)
        # One click can attach two existing corners. Undo it as a single step.
        self.steps = [2]
        self._redo = []
        self._fallback = getattr(context.space_data, 'axismeld_snap_target', 'OFF')
        self._held = []
        self.active = None
        self.drag = None
        self.editing = False
        self.changed = False
        self.status = ''
        self._draw(context, frame)

    def frame(self, context, *, final=False):
        frame = Frame(context)
        if frame.identity != self.source or (final and quad_guard.fingerprint(frame.bm) != self.signature):
            raise ValueError(_SOURCE)
        return frame

    def menu_options(self, context, options):
        # Only the marking menu writes the same choice to both the running operator
        # and the workspace. Keep the original cage and every other source check.
        if options == self.source[-1]:
            return
        frame = Frame(context)
        if (self.drag is not None or frame.identity[:-1] != self.source[:-1] or
                frame.options != options or (options.limit and options.limit < len(self.corners))):
            raise ValueError(_SOURCE)
        self.source = frame.identity
        self._draw(context, frame)

    def clear(self, context):
        append_preview.clear_stroke(context, self.source[0], id(self))
        if _status_owners.get(self.workspace_id) is self:
            del _status_owners[self.workspace_id]
            ws = next((w for w in bpy.data.workspaces if w.session_uid == self.workspace_id), None)
            if ws is not None:
                ws.status_text_set(None)
        self.status = ''

    def _message(self, context, message=''):
        if message:
            text = iface(message)
        elif self.editing:
            text = iface('Drag a new corner · Delete removes it · Home resumes drawing')
        elif not self.corners:
            text = iface(_START)
        else:
            text = iface('Click to add · Home edits corners · Delete steps back · Enter creates the face')
        line = iface('Append to Polygon') + '  ' + str(len(self.corners)) + '   ' + text
        if self.status != line or _status_owners.get(self.workspace_id) is not self:
            context.workspace.status_text_set(line)
            _status_owners[self.workspace_id] = self
            self.status = line

    def _target(self):
        return self._held[-1] if self._held else self._fallback

    def snap_event(self, context, event):
        target = _SNAP_KEYS.get(event.type)
        if target is None:
            return False
        previous = self._target()
        if event.value == 'RELEASE' and target in self._held:
            # Release even if the user started navigating after the press.
            self._held.remove(target)
        elif (event.value == 'PRESS' and not event.is_repeat and not event.ctrl and not event.alt
              and not event.oskey and not event.hyper and not (event.shift and event.type == 'C')
              and target not in self._held):
            self._held.append(target)
        else:
            return False
        if event.alt:
            return False
        if previous != self._target():
            self.move(context, mouse(context, event))
        return True

    def _candidate(self, frame, pos):
        pick, corners = frame.picker, self.corners
        if not corners:
            return pick.edge(pos) or (), False
        v = pick.vertex(pos)
        if v is not None:
            if v == corners[0] and len(corners) >= 3:
                return (), True
            if v in corners:
                raise ValueError(_OLD)
            added = (v,)
        else:
            edge = pick.edge(pos)
            if edge is not None:
                a, b = edge
                if a == corners[-1] and b == corners[0] and len(corners) >= 3:
                    return (), True
                added = tuple(v for v, skip in ((a, corners[-1]), (b, corners[0])) if v != skip)
                if not added or any(v in corners for v in added):
                    raise ValueError(_OLD)
            else:
                point = pick.project(pos, corners[:2], planar=frame.options.planar,
                                     angle=frame.options.angle, target=self._target())
                if point is None:
                    raise ValueError(_PLANE)
                added = (point,)
        if len(corners) + len(added) > (frame.options.limit or 256):
            raise ValueError(_LIMIT)
        return added, False

    def _draw(self, context, frame, added=(), message=''):
        pending = tuple(self.corners) + tuple(added)
        triangles = ()
        if len(pending) >= 3:
            try:
                triangles = frame.plan(pending).triangles
            except ValueError as exc:
                message = message or str(exc)
        active = self.corners[self.active] if self.active is not None else None
        outline = frame.positions(self.corners)
        self.can_planar = frame.options.planar or append_geometry.can_constrain(outline)
        append_preview.show(context, borders=frame.borders(context), path=outline,
                            triangles=triangles, hover=frame.positions(added), active=active,
                            valid=not message, editing=self.editing or self.drag is not None, owner=id(self))
        self._message(context, message)

    def _temporary(self):
        return [i for i, p in enumerate(self.corners) if type(p) is not int]

    def _nearest(self, context, frame, pos):
        limit = 13 * context.preferences.system.ui_scale
        return min(((d, i) for i in self._temporary()
                    if (xy := frame.picker.screen(self.corners[i])) is not None and (d := (xy - pos).length) <= limit),
                   default=(None, None))[1]

    def edit(self, context):
        frame = self.frame(context)
        if self.drag is not None:
            return
        temp = self._temporary()
        if not self.editing and not temp:
            self._draw(context, frame, message='Place a new corner before editing')
            return
        self.editing = not self.editing
        self.active = temp[-1] if self.editing else None
        self._draw(context, frame)

    def _outline(self):
        return tuple(self.corners), tuple(self.steps)

    def redo(self, context):
        if not self._redo or self.changed or self.drag is not None:
            return
        expected, previous, active, editing = self._redo[-1]
        if self._outline() != expected:
            self._redo.clear()
            return
        # Revalidate existing vertex indices before reusing any of them.
        frame = self.frame(context, final=True)
        if frame.options.limit and len(previous[0]) > frame.options.limit:
            self._draw(context, frame, message=_LIMIT)
            return
        if frame.options.planar and not append_geometry.can_constrain(frame.positions(previous[0])):
            self._draw(context, frame, message=_PLANE)
            return
        self._redo.pop()
        self.corners[:], self.steps[:] = previous
        self.editing = editing
        self.active = active if editing else None
        # Restoring a dragged position never captures the mouse or commits a face.
        self._draw(context, frame)

    def back(self, context):
        frame = self.frame(context)
        previous = self._outline()
        active, editing = self.active, self.editing
        if self.drag is not None:
            if self.corners[self.active] != self.drag[1]:
                self._redo.clear()
            self.corners[self.active] = self.drag[1]
            self.drag = None
            if not self.editing:
                self.active = None
        elif self.editing and self.active is not None:
            # Temporary corners always belong to single-corner placement steps.
            i = self.active
            self.corners.pop(i)
            end = 0
            for n, size in enumerate(self.steps):
                end += size
                if end > i:
                    self.steps.pop(n)
                    break
            temp = self._temporary()
            self.active = temp[-1] if temp else None
            self.editing = bool(temp)
        elif self.steps:
            del self.corners[-self.steps.pop():]
        expected = self._outline()
        if expected != previous:
            self._redo.append((expected, previous, active, editing))
        self._draw(context, frame)

    def press(self, context, pos, button):
        frame = self.frame(context)
        if self.drag is not None:
            return False
        if self.editing or button == 'MIDDLEMOUSE':
            index = self._nearest(context, frame, pos)
            if index is None and button == 'MIDDLEMOUSE':
                temporary = self._temporary()
                index = temporary[-1] if temporary else None
            if index is not None:
                self.active = index
                self.drag = (button, self.corners[index])
                self._draw(context, frame)
            else:
                self._draw(context, frame, message='Pick a new corner to edit')
            return False
        try:
            added, close = self._candidate(frame, pos)
        except ValueError as exc:
            self._draw(context, frame, message=str(exc))
            return False
        if close:
            return True
        if not added:
            self._draw(context, frame, message=_START)
            return False
        self._redo.clear()
        self.corners.extend(added)
        self.steps.append(len(added))
        self._draw(context, frame)
        return len(self.corners) == frame.options.limit

    def move(self, context, pos):
        if pos is None:
            append_preview.clear(context)
            return
        frame = self.frame(context)
        if self.drag is not None:
            point = frame.picker.project(pos, self.corners[:2], planar=frame.options.planar,
                                         angle=frame.options.angle, depth=self.drag[1], target=self._target())
            if point is None:
                self._draw(context, frame, message=_PLANE)
            else:
                self.corners[self.active] = point
                self._draw(context, frame)
        elif self.editing:
            self._draw(context, frame)
        else:
            try:
                added, _ = self._candidate(frame, pos)
            except ValueError as exc:
                self._draw(context, frame, message=str(exc))
                return
            self._draw(context, frame, added)

    def release(self, context, pos, button):
        if self.drag is None or button != self.drag[0]:
            return
        if pos is None:
            self.corners[self.active] = self.drag[1]
        else:
            self.move(context, pos)
            if self.corners[self.active] != self.drag[1]:
                self._redo.clear()
        self.drag = None
        if not self.editing:
            self.active = None
        self._draw(context, self.frame(context))

    def commit(self, context, *, retry=False):
        if len(self.corners) < 3:
            if retry:
                self._draw(context, self.frame(context), message='Add at least one more corner')
            return False
        frame = self.frame(context, final=True)
        try:
            plan = frame.plan(self.corners)
        except ValueError as exc:
            if retry:
                self._draw(context, frame, message=str(exc))
                return False
            raise
        try:
            append_geometry.commit(frame.bm, plan, frame.obj.active_material_index, frame.options.uv)
            self.changed = True
        finally:
            self.changed |= (len(frame.bm.verts), len(frame.bm.edges), len(frame.bm.faces)) != self.source[-4:-1]
            quad_guard.refresh(frame.obj, frame.bm)
        return True
