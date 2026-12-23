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
from . import can_edit, seams, stroke_model, translate as t
from .drawing import draw, square
from .geometry import apply, bounds, edit_source, maps

TOOLS = {'path_tool', 'pin_tool', 'smear', 'lattice', 'edit_pivot', 'cut_brush', 'sew_tool',
         'smooth', 'smudge', 'symmetrize', 'symmetry_brush', 'move_shell', 'unfold_tool'}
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
        self.radius = context.window_manager.axismeld_uv_fields.edge_radius * context.preferences.system.ui_scale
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


class UV_OT_axismeld_uv_stroke(Operator):
    bl_idname = 'uv.axismeld_uv_stroke'
    bl_label = 'UV Toolkit'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'UNDO', 'BLOCKING'}

    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return can_edit(context) and context.region.type == 'WINDOW'

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'path_tool':
            return t(context, 'Pick UVs on one shell. Backspace removes a point. Enter confirms. Esc cancels',
                     '依次单击同壳 UV。退格删除末点，回车确认，Esc 取消')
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
        self.fields = fields = context.window_manager.axismeld_uv_fields
        self.mover = self.symmetry = self.smooth = None
        self.adjust = self.press = None
        if self.action in {'cut_brush', 'sew_tool'}:
            self.stroke = _EdgeStroke(context, self.meshes, self.action == 'cut_brush')
            if not self.stroke.cells:
                self.report({'WARNING'}, t(context, 'No matching visible edges', '没有可操作的可见边'))
                return {'CANCELLED'}
        elif self.action == 'path_tool':
            from .edge_path import EdgePath
            self.path = EdgePath(context, self.meshes)
            if not self.path.hits:
                return {'CANCELLED'}
        elif self.action != 'edit_pivot':
            self.points = list(stroke_model.editable(self.meshes, self.action, fields))
            if not self.points:
                self.report({'WARNING'}, t(context, 'No editable UVs', '没有可编辑的 UV'))
                return {'CANCELLED'}
        self.radius = fields.pin_size if self.action == 'pin_tool' else fields.brush_size
        self.mouse = self._mouse(event)
        self.previous = None
        self.changes = {}
        if self.stroke:
            self.radius = self.stroke.radius
        elif self.action == 'lattice':
            self.box = bounds(co for _, _, co in self.points)
            self.handles = stroke_model.lattice_handles(self.box, fields)
            self.initial = self.handles[:]
        elif self.action == 'move_shell':
            from .move_shell import MoveShell
            self.mover = MoveShell(self.meshes)
        elif self.action not in {'edit_pivot', 'path_tool'}:
            if self.action in {'smooth', 'unfold_tool'}:
                self.smooth = stroke_model.Smooth(self.meshes, self.points)
            if self.action in {'symmetrize', 'symmetry_brush'}:
                from .symmetry import Symmetry
                self.symmetry = Symmetry(self.meshes, fields)
                if not self.symmetry.seeds:
                    self.report({'WARNING'}, t(context, 'Choose a mesh with an interior edge', '请使用有内部边的网格'))
                    return {'CANCELLED'}
                if self.action == 'symmetrize' and self.symmetry.pairs:
                    self._mirror()
                    return self._finish(context)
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

        if self.action == 'path_tool':
            self.path.preview(pixel, self.mouse)
            return
        if self.action == 'lattice':
            lines = []
            columns = self.fields.lattice_u
            for i, p in enumerate(self.handles):
                if i % columns != columns - 1:
                    lines.extend((pixel(p), pixel(self.handles[i + 1])))
                if i + columns < len(self.handles):
                    lines.extend((pixel(p), pixel(self.handles[i + columns])))
            draw('LINES', lines, _MINT)
            draw('TRIS', [v for p in self.handles for v in square(pixel(p), 4)], _MINT)
        elif self.mover and self.changes:
            future = {self.points[i][1]: pixel(co) for i, co in self.changes.items()}
            draw('LINES', [p for l in future for p in (future[l], future[l.link_loop_next])], _MINT)
        elif self.action not in {'edit_pivot', 'move_shell'}:
            if self.symmetry and self.symmetry.pairs:
                axis = self.symmetry.axis
                p = pixel((self.symmetry.position, self.symmetry.position))
                line = ((0., p[1]), (context.region.width, p[1])) if axis else (
                    (p[0], 0.), (p[0], context.region.height))
                draw('LINES', line, (1., .66, .16, 1.))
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

    def _mirror(self, hits=None, flood=False):
        model = self.symmetry
        if hits is None:
            hits = [(i, 1.) for i in range(len(self.points))]
        elif flood:
            shells = {model.shells[l] for i, _ in hits if (l := self.points[i][1]) in model.shells}
            hits = [(i, 1.) for i, (_, l, _) in enumerate(self.points) if model.shells.get(l) in shells]
        brush = self.action == 'symmetry_brush' and not flood
        for i, strength in hits:
            _, loop, co = self.points[i]
            target = model.target(loop, co, both=brush)
            if target is not None:
                old = self.changes.get(i, co)
                self.changes[i] = old.lerp(target, strength * self.fields.brush_strength) if brush else target

    def _finish(self, context):
        if not self.changes:
            return {'CANCELLED'}
        try:
            return apply(context, ((*self.points[i][:2], co) for i, co in self.changes.items()))
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}

    def _dab(self, context, event):
        if self.stroke:
            self.stroke.dab(self.mouse if self.previous is None else self.previous, self.mouse)
            self.previous = self.mouse
            return
        view = context.region.view2d.region_to_view
        cur = Vector(view(*self.mouse))
        fields = self.fields
        radius = max(1e-10, abs(view(self.mouse.x + self.radius, self.mouse.y)[0] - cur.x))
        if self.press is None:
            self.press = cur
        if self.mover:
            if self.mover.origin is None and not self.mover.pick(cur, self.points, radius * .2):
                return
            delta = self.mover.offset(cur, fields)
            self.changes = {i: self.points[i][2] + delta for i in self.mover.indices}
        elif self.action == 'lattice':
            if self.previous is None:
                self.handle = min(range(len(self.handles)), key=lambda i: (self.handles[i] - cur).length_squared)
            index = self.handle
            delta = cur - self.press
            self.handles[index] = self.initial[index] + delta
            size = self.box[1] - self.box[0]
            for i, (_, _, co) in enumerate(self.points):
                rel = co - self.box[0]
                weight = 1.
                for d, offset in enumerate((index % fields.lattice_u, index // fields.lattice_u)):
                    steps = (fields.lattice_u, fields.lattice_v)[d] - 1
                    p = steps * (rel[d] / size[d] if size[d] else .5)
                    part = max(0., 1 - abs(p - offset))
                    weight *= part * part * (3 - 2 * part) if fields.lattice_smooth else part
                if weight:
                    self.changes[i] = co + delta * weight
        elif self.symmetry and not self.symmetry.pairs:
            if not self.symmetry.nearest(cur, radius * .25):
                return
            if self.action == 'symmetrize':
                self._mirror()
            else:
                # Use this click to pick the seam. The next drag paints.
                self.press = None
                return
        elif self.action == 'smooth':
            delta = cur.x - self.press.x
            strength = min(1., abs(delta) / radius)
            self.changes.clear()
            hits = list(enumerate([1.] * len(self.points)))
            for _ in range(1 + int(6 * strength)):
                self.smooth.dab(self.points, self.changes, hits, strength * fields.brush_strength,
                                delta < 0 or event.shift)
        elif self.action != 'symmetrize':
            start = self.previous if self.previous is not None else cur
            delta = cur - start
            count = min(64, 1 + int(2 * delta.length / radius))
            for step in range(count):
                point = start + delta * ((step + 1) / count)
                hits = [(i, max(0., 1 - dist / radius) ** fields.brush_falloff)
                        for _, i, dist in self.tree.find_range(point.to_3d(), radius)]
                if self.symmetry:
                    self._mirror(hits, fields.symmetry_flood or event.ctrl)
                elif self.smooth:
                    self.smooth.dab(self.points, self.changes, hits, fields.brush_strength, not event.shift)
                elif self.action == 'pin_tool':
                    self.changes.update((i, not event.shift) for i, _ in hits)
                else:
                    directions = {}
                    for i, weight in hits:
                        m, l, co = self.points[i]
                        direction = delta
                        if self.action == 'smear':
                            key = (m, m.key(l))
                            if key not in directions:
                                directions[key] = stroke_model.smear(m, l, delta)
                            direction = directions[key]
                        move = direction * (fields.brush_strength * weight / count)
                        self.changes[i] = self.changes.get(i, co) + move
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
        if self.action == 'path_tool':
            if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
                if not self.path.pick(context, self.mouse):
                    self.report({'INFO'}, t(context, 'Pick a UV in the same shell', '请选择同一个壳中的 UV'))
            elif event.type == 'BACK_SPACE' and event.value == 'PRESS':
                self.path.back()
            elif ((event.type in {'RET', 'NUMPAD_ENTER'} and event.value == 'PRESS') or
                  (event.type == 'LEFTMOUSE' and event.value == 'DOUBLE_CLICK')):
                self.cancel(context)
                return self.path.finish(context)
            return {'RUNNING_MODAL'}
        if event.type == 'MIDDLEMOUSE' and event.value == 'PRESS' and not self.stroke:
            axis = self.symmetry and event.ctrl
            self.adjust = ('axis' if axis else 'radius', self.mouse.copy(), self.radius)
        if self.adjust is not None:
            mode, origin, radius = self.adjust
            if mode == 'axis':
                uv = context.region.view2d.region_to_view(*self.mouse)[self.symmetry.axis]
                step = self.fields.symmetry_step
                self.symmetry.position = round(uv / step) * step if step else uv
            else:
                self.radius = min(256, max(4, int(radius + self.mouse.x - origin.x)))
            if event.type == 'MIDDLEMOUSE' and event.value == 'RELEASE':
                self.adjust = None
            return {'RUNNING_MODAL'}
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
            return self._finish(context)
        return {'RUNNING_MODAL'}
