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
from . import can_edit, pivot, seams, stroke_model, translate as t
from ._stroke_path import StrokePath
from .drawing import draw, square
from .geometry import apply, bounds, edit_source, maps, uv_layout, view_signature

TOOLS = {'path_tool', 'pin_tool', 'smear', 'lattice', 'edit_pivot', 'cut_brush', 'sew_tool',
         'smooth', 'smudge', 'symmetrize', 'symmetry_brush', 'move_shell', 'unfold_tool'}
_MINT = (.3, 1., .65, 1.)
_active = {}
_LOCAL = {'smudge', 'smear', 'unfold_tool'}
_PAINT = _LOCAL | {'pin_tool', 'symmetry_brush', 'cut_brush', 'sew_tool'}


def clear(*_args):
    for session in tuple(_active.values()):
        session.cancel(bpy.context)


def _settings(context):
    ts = context.tool_settings
    return (ts.use_uv_select_sync, ts.uv_sticky_select_mode, ts.uv_select_mode,
            tuple(ts.mesh_select_mode), ts.uv_sculpt_all_islands)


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

    def dab(self, pos):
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
        return bool(context.region and context.region.type == 'WINDOW' and can_edit(context))

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'edit_pivot':
            return pivot.description(context)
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
        self.view = view_signature(context.region)
        self.settings = _settings(context)
        self.paint_path = self.timer = self.scope = None
        self.placement = pivot.Placement(context) if self.action == 'edit_pivot' else None
        self.meshes = [] if self.placement else maps(context)
        self.layouts = [uv_layout(m) for m in self.meshes]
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
            # The cursor and the sampling interval are measured in screen pixels,
            # even on non-square images. Use a local origin to avoid tile-dependent drift.
            width, height, lo, hi = self.view
            if not width or not height or hi[0] == lo[0] or hi[1] == lo[1]:
                return {'CANCELLED'}
            self.scale = Vector((width / (hi[0] - lo[0]), height / (hi[1] - lo[1])))
            origin = Vector(lo)
            self.tree = KDTree(len(self.points))
            for i, (_, _, co) in enumerate(self.points):
                self.tree.insert(((co - origin) * self.scale).to_3d(), i)
            self.tree.balance()
        self.baseline = [stroke_model.snapshot(m) for m in self.meshes]
        if self.placement:
            self.placement.update(context, self.mouse, self._pivot_meshes)
        self.handle_draw = SpaceImageEditor.draw_handler_add(self._preview, (), 'WINDOW', 'POST_PIXEL')
        _active[self.region_id] = self
        try:
            if clear not in bpy.app.handlers.load_pre:
                bpy.app.handlers.load_pre.append(clear)
            context.window.cursor_modal_set('CROSSHAIR')
            if not context.window_manager.modal_handler_add(self):
                self.cancel(context)
                return {'CANCELLED'}
            context.area.tag_redraw()
        except Exception:
            self.cancel(context)
            raise
        return {'RUNNING_MODAL'}

    @staticmethod
    def _mouse(event):
        return Vector((event.mouse_region_x, event.mouse_region_y))

    def _preview(self):
        context = bpy.context
        if not context.region or context.region.as_pointer() != self.region_id:
            return
        try:
            if self._current(context):
                self._draw(context)
        except ReferenceError:
            # A redraw may precede the modal cancellation after replacing the mesh.
            return

    def _draw(self, context):
        def pixel(co):
            return context.region.view2d.view_to_region(*co, clip=False)

        if self.placement:
            self.placement.draw(context, pixel)
            return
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
        elif self.action != 'move_shell':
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
        self.previous = cur

    def _sample(self, point, last, state):
        if self.stroke:
            self.stroke.dab(Vector(point))
            return
        radius, shift, ctrl = state
        fields = self.fields
        hits = [(i, max(0., 1 - dist / radius) ** fields.brush_falloff)
                for _, i, dist in self.tree.find_range((*point, 0.), radius)
                if self.scope is None or i in self.scope]
        if self.symmetry:
            self._mirror(hits, fields.symmetry_flood or ctrl)
        elif self.smooth:
            self.smooth.dab(self.points, self.changes, hits, fields.brush_strength, not shift)
        elif self.action == 'pin_tool':
            self.changes.update((i, not shift) for i, _ in hits)
        elif point != last:
            delta = Vector(((point[0] - last[0]) / self.scale.x, (point[1] - last[1]) / self.scale.y))
            directions = {}
            for i, weight in hits:
                m, loop, co = self.points[i]
                direction = delta
                if self.action == 'smear':
                    key = (m, m.key(loop))
                    if key not in directions:
                        directions[key] = stroke_model.smear(m, loop, delta)
                    direction = directions[key]
                self.changes[i] = self.changes.get(i, co) + direction * (fields.brush_strength * weight)

    def _paint(self, context, event):
        state = self.radius, event.shift, event.ctrl
        if self.paint_path is None:
            if self.symmetry and not self.symmetry.pairs:
                self._dab(context, event)
                return
            if self.action in _LOCAL and not self.settings[-1]:
                center = Vector(context.region.view2d.region_to_view(*self.mouse))
                self.scope = stroke_model.shell_scope(self.meshes, self.points, center, self.scale)
            self.paint_path = StrokePath(self.mouse, max(1., self.radius * .5))
            point = tuple(self.mouse)
            self._sample(point, point, state)
        else:
            end = event.type == 'LEFTMOUSE' and event.value == 'RELEASE'
            self.paint_path.append(self.mouse, state, end=end)

    def _drain(self, context):
        for sample in self.paint_path.take():
            self._sample(*sample)
        if self.paint_path.pending:
            if self.timer is None:
                self.timer = context.window_manager.event_timer_add(.01, window=context.window)
        elif self.paint_path.closed:
            return self._commit(context)
        elif self.timer is not None:
            context.window_manager.event_timer_remove(self.timer)
            self.timer = None
        return {'RUNNING_MODAL'}

    def _pivot_meshes(self, context):
        # Free and grid placement need no writable BMesh lookup or Python corner snapshot.
        self.meshes = maps(context)
        self.layouts = [uv_layout(m) for m in self.meshes]
        self.baseline = [stroke_model.snapshot(m) for m in self.meshes]
        return self.meshes

    def _current(self, context):
        return (_active.get(self.region_id) is self and context.region and
                (not self.placement or self.placement.current(context)) and
                self.region_id == context.region.as_pointer() and can_edit(context, owner=self) and
                self.source == edit_source(context) and self.settings == _settings(context) and
                self.view == view_signature(context.region) and all(
                    m.bm.is_valid and uv_layout(m) == layout and
                    (not m.loops or m.loops[0].is_valid) for m, layout in zip(self.meshes, self.layouts)))

    def _unchanged(self):
        return all(stroke_model.unchanged(m, baseline) for m, baseline in zip(self.meshes, self.baseline))

    def cancel(self, context):
        if _active.get(self.region_id) is not self:
            return
        del _active[self.region_id]
        if not _active and clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(clear)
        SpaceImageEditor.draw_handler_remove(self.handle_draw, 'WINDOW')
        # Closing a window also releases its timers. Never pass a departed owner's timer to WM.
        for window in context.window_manager.windows:
            if window.as_pointer() == self.source[0]:
                if self.timer is not None:
                    context.window_manager.event_timer_remove(self.timer)
                window.cursor_modal_restore()
                break
        self.timer = None
        if context.area:
            context.area.tag_redraw()

    def modal(self, context, event):
        try:
            result = self._event(context, event)
        except ReferenceError:
            result = {'CANCELLED'}
        except Exception:
            self.cancel(context)
            raise
        if result != {'RUNNING_MODAL'}:
            self.cancel(context)
        return result

    def _event(self, context, event):
        if ((event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS') or
                event.type == 'WINDOW_DEACTIVATE' or not self._current(context)):
            return {'CANCELLED'}
        if event.type == 'TIMER' and self.timer is not None:
            context.area.tag_redraw()
            return self._drain(context)
        if self.paint_path and self.paint_path.closed:
            return {'RUNNING_MODAL'}
        self.mouse = self._mouse(event)
        context.area.tag_redraw()
        if self.placement:
            try:
                return self.placement.event(context, event, self.mouse, self._pivot_meshes, self._unchanged)
            except ValueError as error:
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
        if self.action == 'path_tool':
            if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
                if not self.path.pick(context, self.mouse):
                    self.report({'INFO'}, t(context, 'Pick a UV in the same shell', '请选择同一个壳中的 UV'))
            elif event.type == 'BACK_SPACE' and event.value == 'PRESS':
                self.path.back()
            elif ((event.type in {'RET', 'NUMPAD_ENTER'} and event.value == 'PRESS') or
                  (event.type == 'LEFTMOUSE' and event.value == 'DOUBLE_CLICK')):
                return self.path.finish(context) if self._unchanged() else {'CANCELLED'}
            return {'RUNNING_MODAL'}
        if event.type == 'MIDDLEMOUSE' and event.value == 'PRESS' and not self.stroke:
            axis = self.symmetry and event.ctrl
            self.adjust = ('axis' if axis else 'radius', self.mouse.copy(), self.radius)
        if self.adjust is not None:
            if (event.type == 'LEFTMOUSE' and event.value == 'RELEASE' and
                    (self.paint_path or self.previous is not None)):
                return {'CANCELLED'}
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
        if self.action in _PAINT:
            press = event.type == 'LEFTMOUSE' and event.value == 'PRESS'
            release = event.type == 'LEFTMOUSE' and event.value == 'RELEASE'
            moving = event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}
            if (press and not self.paint_path) or (self.paint_path and (moving or release)):
                self._paint(context, event)
                if self.paint_path:
                    return self._drain(context)
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            self._dab(context, event)
        elif event.type == 'MOUSEMOVE' and self.previous is not None:
            self._dab(context, event)
        elif event.type == 'LEFTMOUSE' and event.value == 'RELEASE' and self.previous is not None:
            self._dab(context, event)
            return self._commit(context)
        return {'RUNNING_MODAL'}

    def _commit(self, context):
        if not self._unchanged():
            return {'CANCELLED'}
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
                m, loop, _ = self.points[i]
                loop[m.layer].pin_uv = pin
            for m in self.meshes:
                m.update()
            return {'FINISHED'}
        return self._finish(context)
