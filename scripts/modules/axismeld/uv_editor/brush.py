# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-stroke UV tools. Preview in this region, write only on confirmation."""
from collections import defaultdict
from math import cos, sin, tau

import bpy
from bpy.props import StringProperty
from bpy.types import Operator, SpaceImageEditor
from mathutils import Vector
from mathutils.kdtree import KDTree

from axismeld.workflows import uv
from . import can_edit, seams, translate as t
from .drawing import draw, square
from .geometry import anchor, apply, bounds, edit_source, maps

TOOLS = {'pin_tool', 'smear', 'lattice', 'edit_pivot', 'cut_brush', 'sew_tool'}
_MINT = (.3, 1., .65, 1.)
_active = {}


def clear():
    for handle in _active.values():
        SpaceImageEditor.draw_handler_remove(handle, 'WINDOW')
    _active.clear()


class _EdgeStroke:
    """Index visible edge segments in screen cells for the duration of one drag."""

    def __init__(self, context, meshes, cut):
        self.cut = cut
        self.chosen = defaultdict(set)
        self.preview = []
        self.cells = defaultdict(list)
        region = context.region
        self.radius = 8 * context.preferences.system.ui_scale
        self.pitch = 4 * self.radius
        for m in meshes:
            sides = defaultdict(list)
            for l in m.loops:
                sides[l.edge].append(l)
            for edge, pair in sides.items():
                if len(pair) != 2 or (m.segment(pair[0]) == m.segment(pair[1])) != cut:
                    continue
                for l in pair[:1] if cut else pair:
                    a, b = (Vector(region.view2d.view_to_region(*m.co(p), clip=False))
                            for p in (l, l.link_loop_next))
                    delta = b - a
                    if not delta.length_squared:
                        continue
                    # Clip the search to this viewport even on meshes spanning many tiles.
                    x1, y1 = self._cell(Vector((region.width, region.height)))
                    x0, y0 = self._cell(a)
                    x2, y2 = self._cell(b)
                    segment = m, edge, a, delta
                    for x in range(max(-1, min(x0, x2)), min(x1 + 1, max(x0, x2)) + 1):
                        for y in range(max(-1, min(y0, y2)), min(y1 + 1, max(y0, y2)) + 1):
                            self.cells[x, y].append(segment)

    def _cell(self, p):
        return int(p.x // self.pitch), int(p.y // self.pitch)

    def dab(self, start, end):
        delta = end - start
        samples = max(1, min(256, int(delta.length / self.radius) + 1))
        for i in range(1, samples + 1):
            pos = start.lerp(end, i / samples)
            u, v = self._cell(pos)
            distance = self.radius ** 2
            closest = None
            for x in range(u - 1, u + 2):
                for y in range(v - 1, v + 2):
                    for m, edge, a, direction in self.cells.get((x, y), ()):
                        amount = min(1., max(0., (pos - a).dot(direction) / direction.length_squared))
                        d = (pos - a - amount * direction).length_squared
                        if d < distance:
                            distance, closest = d, (m, edge, a, a + direction)
            if closest:
                m, edge, a, b = closest
                if edge not in self.chosen[m]:
                    self.chosen[m].add(edge)
                    self.preview.extend((a, b))

    def finish(self, context):
        if not self.chosen:
            return {'CANCELLED'}
        if self.cut:
            return seams.cut(context, 'split', 0, brushed=self.chosen)
        return seams.sew(context, 'sew', 0, brushed=self.chosen)


class AXISMELD_OT_uv_stroke(Operator):
    bl_idname = 'axismeld.uv_stroke'
    bl_label = 'UV Toolkit'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'UNDO', 'BLOCKING'}

    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return can_edit(context) and context.region.type == 'WINDOW'

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'pin_tool':
            return t(context, 'Drag to pin, Shift to unpin. Wheel for radius, Esc to cancel',
                     '拖动固定，按住 Shift 取消固定，滚轮调半径，Esc 取消')
        entry = uv.TOOLKIT_ACTIONS.get(properties.action)
        return t(context, *entry[:2]) if entry else ''

    def invoke(self, context, event):
        self.region_id = context.region.as_pointer()
        if self.action not in TOOLS or self.region_id in _active:
            return {'CANCELLED'}
        self.source = edit_source(context)
        self.meshes = maps(context)
        self.points = []
        self.stroke = None
        if self.action in {'cut_brush', 'sew_tool'}:
            self.stroke = _EdgeStroke(context, self.meshes, self.action == 'cut_brush')
            if not self.stroke.cells:
                self.report({'WARNING'}, t(context, 'No matching visible edges', '没有可操作的可见边'))
                return {'CANCELLED'}
        elif self.action != 'edit_pivot':
            for m in self.meshes:
                loops = m.loops if self.action == 'pin_tool' else m.selected
                self.points.extend((m, l, m.co(l)) for l in loops
                                   if self.action == 'pin_tool' or not l[m.layer].pin_uv)
            if not self.points:
                self.report({'WARNING'}, t(context, 'No editable UVs', '没有可编辑的 UV'))
                return {'CANCELLED'}
        self.radius = 22 if self.action == 'pin_tool' else 64
        self.mouse = self._mouse(event)
        self.previous = None
        self.changes = {}
        if self.stroke:
            self.radius = self.stroke.radius
        elif self.action == 'lattice':
            self.box = bounds(co for _, _, co in self.points)
            self.handles = [anchor(self.box, i) for i in range(9)]
        else:
            self.tree = KDTree(len(self.points))
            for i, (_, _, co) in enumerate(self.points):
                self.tree.insert(co.to_3d(), i)
            self.tree.balance()
        _active[self.region_id] = SpaceImageEditor.draw_handler_add(self._preview, (), 'WINDOW', 'POST_PIXEL')
        context.window.cursor_modal_set('CROSSHAIR')
        context.window_manager.modal_handler_add(self)
        context.area.tag_redraw()
        return {'RUNNING_MODAL'}

    @staticmethod
    def _mouse(event):
        return Vector((event.mouse_region_x, event.mouse_region_y))

    def _preview(self):
        context = bpy.context
        if context.region.as_pointer() != self.region_id:
            return

        def pixel(co):
            return context.region.view2d.view_to_region(*co, clip=False)

        if self.action == 'lattice':
            lines = []
            for i, p in enumerate(self.handles):
                if i % 3 != 2:
                    lines.extend((pixel(p), pixel(self.handles[i + 1])))
                if i < 6:
                    lines.extend((pixel(p), pixel(self.handles[i + 3])))
            draw('LINES', lines, _MINT)
            draw('TRIS', [v for p in self.handles for v in square(pixel(p), 4)], _MINT)
        elif self.action != 'edit_pivot':
            circle = [self.mouse + Vector((cos(i * tau / 48), sin(i * tau / 48))) * self.radius for i in range(49)]
            draw('LINE_STRIP', circle, _MINT)
        if self.stroke:
            draw('LINES', self.stroke.preview, (1., .35, .1, 1.) if self.stroke.cut else _MINT)
        elif self.action == 'pin_tool':
            for pin, color in ((True, (1., .25, .15, 1.)), (False, _MINT)):
                draw('TRIS', [v for i, state in self.changes.items() if state == pin
                              for v in square(pixel(self.points[i][2]), 3)], color)
        else:
            draw('TRIS', [v for co in self.changes.values() for v in square(pixel(co), 2)], _MINT)

    def _dab(self, context, event):
        if self.stroke:
            self.stroke.dab(self.mouse if self.previous is None else self.previous, self.mouse)
            self.previous = self.mouse
            return
        view = context.region.view2d.region_to_view
        cur = Vector(view(*self.mouse))
        if self.action == 'lattice':
            if self.previous is None:
                self.handle = min(range(9), key=lambda i: (self.handles[i] - cur).length_squared)
                self.origin = cur
            index = self.handle
            delta = cur - self.origin
            self.handles[index] = anchor(self.box, index) + delta
            size = self.box[1] - self.box[0]
            for i, (_, _, co) in enumerate(self.points):
                rel = co - self.box[0]
                weight = 1.
                for d, offset in enumerate((index % 3, index // 3)):
                    p = 2 * rel[d] / size[d] if size[d] else 1
                    weight *= max(0., 1 - abs(p - offset))
                if weight:
                    self.changes[i] = co + delta * weight
        else:
            start = self.previous if self.previous is not None else cur
            delta = cur - start
            radius = abs(view(self.mouse.x + self.radius, self.mouse.y)[0] - cur.x)
            count = min(64, 1 + int(2 * delta.length / max(radius, 1e-10)))
            for step in range(count):
                point = start + delta * ((step + 1) / count)
                for _, i, dist in self.tree.find_range(point.to_3d(), radius):
                    if self.action == 'pin_tool':
                        self.changes[i] = not event.shift
                    else:
                        co = self.changes.get(i, self.points[i][2])
                        self.changes[i] = co + delta * ((1 - dist / max(radius, 1e-10)) ** 2 / count)
        self.previous = cur

    def cancel(self, context):
        handle = _active.pop(self.region_id, None)
        if handle is not None:
            SpaceImageEditor.draw_handler_remove(handle, 'WINDOW')
        context.window.cursor_modal_restore()
        if context.area:
            context.area.tag_redraw()

    def modal(self, context, event):
        if ((event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS') or
                event.type == 'WINDOW_DEACTIVATE' or self.region_id not in _active or
                not context.region or self.region_id != context.region.as_pointer() or not can_edit(context) or
                self.source != edit_source(context) or any(not m.bm.is_valid for m in self.meshes)):
            self.cancel(context)
            return {'CANCELLED'}
        self.mouse = self._mouse(event)
        context.area.tag_redraw()
        if not self.stroke and event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            self.radius = min(256, max(4, self.radius + (4 if event.type == 'WHEELUPMOUSE' else -4)))
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            if self.action == 'edit_pivot':
                context.space_data.cursor_location = context.region.view2d.region_to_view(*self.mouse)
                context.space_data.pivot_point = 'CURSOR'
                context.window_manager.axismeld_uv_fields.custom_pivot = True
                self.cancel(context)
                return {'FINISHED'}
            self._dab(context, event)
        elif event.type == 'MOUSEMOVE' and self.previous is not None:
            self._dab(context, event)
        elif event.type == 'LEFTMOUSE' and event.value == 'RELEASE' and self.previous is not None:
            self._dab(context, event)
            self.cancel(context)
            if self.stroke:
                try:
                    return self.stroke.finish(context)
                except ValueError as error:
                    self.report({'WARNING'}, str(error))
                    return {'CANCELLED'}
            if not self.changes:
                return {'CANCELLED'}
            if self.action == 'pin_tool':
                for i, pin in self.changes.items():
                    m, l, _ = self.points[i]
                    l[m.layer].pin_uv = pin
                for m in self.meshes:
                    m.update()
                return {'FINISHED'}
            return apply(context, ((*self.points[i][:2], co) for i, co in self.changes.items()))
        return {'RUNNING_MODAL'}
