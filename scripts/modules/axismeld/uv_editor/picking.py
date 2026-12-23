# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Constrain UV clicks and box picks after Blender has done hit testing."""
import bpy
from bpy.types import Operator, SpaceImageEditor

from . import buttons, selection, shortcuts
from .drawing import draw
from .geometry import edit_source, maps

_boxes = {}


def _selected(m):
    if m.mode == 'FACE':
        return {f for f in m.faces if m.face(f)}
    if m.mode == 'EDGE':
        return {l for l in m.loops if m.edge(l)}
    return set(m.selected)


def _components(m, loops):
    points = {m.key(l) for l in loops}
    if m.mode == 'FACE':
        return {f for f in m.faces if all(m.key(l) in points for l in f.loops)}
    if m.mode == 'EDGE':
        return {l for l in m.loops if m.segment(l) <= points}
    return {l for l in m.loops if m.key(l) in points}


def _constrain(context, m, fields):
    """Keep the current component mode, including UV corners split at a cut."""
    picked = _selected(m)
    if not picked:
        return picked
    if fields.symmetry != 'OFF':
        mirror = selection._symmetric(context, m, include_source=False)
        picked.update(_components(m, mirror))
    limit = fields.limit
    if limit == 'OFF':
        return picked
    if limit in {'TO_LOOP', 'TO_RING'}:
        return set(selection._grow(m, limit.lower(), seeds=picked)) if m.mode == 'EDGE' else picked
    if limit == 'SHELL':
        def intersects(shell):
            return any((l.face if m.mode == 'FACE' else l) in picked for l in shell)
        return {l.face if m.mode == 'FACE' else l for shell in m.shells if intersects(shell) for l in shell}
    if limit in {'FRONT', 'BACK'}:
        sign = 1 if limit == 'FRONT' else -1
        faces = {f for f in m.faces if sign * selection._face_area(m, f) > 0.}
        if m.mode == 'FACE':
            return picked & faces
        return {l for l in picked if l.face in faces}
    boundary = set(m.borders if limit == 'BORDER' else (l for l in m.loops if l.edge.is_boundary))
    if m.mode == 'FACE':
        return picked & {l.face for l in boundary}
    if m.mode == 'EDGE':
        return picked & boundary
    vertices = {m.key(p) for l in boundary for p in (l, l.link_loop_next)}
    return {l for l in picked if m.key(l) in vertices}


def _apply(context, mode, position, start=None):
    fields = context.window_manager.axismeld_uv_fields
    # Store local ordinals, never BMesh elements, across the native operator.
    def elements(m):
        return m.faces if m.mode == 'FACE' else m.loops

    before = {}
    if mode != 'SET':
        for m in maps(context):
            old = _selected(m)
            before[m.obj.data.session_uid] = [i for i, el in enumerate(elements(m)) if el in old]
    if start is None:
        point = context.region.view2d.region_to_view(*position)
        bpy.ops.uv.select('EXEC_REGION_WIN', False, location=point, deselect_all=True)
    else:
        x1, x2 = sorted((start[0], position[0]))
        y1, y2 = sorted((start[1], position[1]))
        bpy.ops.uv.select_box('EXEC_REGION_WIN', False, xmin=x1, ymin=y1, xmax=x2, ymax=y2,
                              wait_for_input=False, mode='SET')
    for m in maps(context):
        result = _constrain(context, m, fields)
        if mode != 'SET':
            domain = elements(m)
            old = {domain[i] for i in before[m.obj.data.session_uid]}
            if mode == 'SUB' or mode == 'TOGGLE' and result <= old:
                result = old - result
            else:
                result |= old
        target = {'FACE': 'faces', 'EDGE': 'edges', 'VERTEX': 'vertices'}[m.mode]
        m.select(**{target: result})
    return {'FINISHED'}


def clear(*_):
    for handle in _boxes.values():
        SpaceImageEditor.draw_handler_remove(handle, 'WINDOW')
    _boxes.clear()
    if clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(clear)


class UV_OT_axismeld_uv_pick(Operator):
    bl_idname = 'uv.axismeld_uv_pick'
    bl_label = 'Constrained UV Selection'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        f = getattr(context.window_manager, 'axismeld_uv_fields', None)
        return bool(f and (f.limit != 'OFF' or f.symmetry != 'OFF') and shortcuts.enabled(context)
                    and context.tool_settings.use_uv_select_sync)

    def invoke(self, context, event):
        if shortcuts.reserved(context, event):
            return {'PASS_THROUGH'}
        mouse = event.mouse_region_x, event.mouse_region_y
        if event.value == 'CLICK':
            return _apply(context, 'TOGGLE' if event.shift else 'SET', mouse)
        if event.value != 'CLICK_DRAG' or buttons.active_tool(context) != 'pick' or _boxes:
            return {'PASS_THROUGH'}
        self.source = edit_source(context)
        self.token = context.region.as_pointer()
        self.mode = 'SUB' if event.ctrl else 'ADD' if event.shift else 'SET'
        self.start = event.mouse_prev_press_x - context.region.x, event.mouse_prev_press_y - context.region.y
        self.end = mouse
        _boxes[self.token] = SpaceImageEditor.draw_handler_add(self._draw, (), 'WINDOW', 'POST_PIXEL')
        bpy.app.handlers.load_pre.append(clear)
        context.window_manager.modal_handler_add(self)
        context.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def _draw(self):
        if self.token not in _boxes or bpy.context.region.as_pointer() != self.token:
            return
        a, c = self.start, self.end
        b, d = (a[0], c[1]), (c[0], a[1])
        draw('TRIS', (a, b, c, c, d, a), (.2, .56, .88, .14))
        draw('LINES', (a, b, b, c, c, d, d, a), (.68, .91, 1., .95))

    def cancel(self, context):
        if self.token in _boxes:
            clear()
        if context.area:
            context.area.tag_redraw()

    def modal(self, context, event):
        if (event.type in {'ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'} or self.token not in _boxes or
                not self.poll(context) or edit_source(context) != self.source):
            self.cancel(context)
            return {'CANCELLED'}
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self.cancel(context)
            return _apply(context, self.mode, (event.mouse_region_x, event.mouse_region_y), self.start)
        if event.type == 'MOUSEMOVE':
            self.end = event.mouse_region_x, event.mouse_region_y
            context.area.tag_redraw()
        return {'RUNNING_MODAL'}
