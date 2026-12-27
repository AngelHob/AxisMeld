# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep previews separate from committed edit-mode changes, one gesture at a time."""

from mathutils import Vector

from . import quad_actions, quad_dots, quad_extend, quad_guard, quad_preview, quad_relax, quad_settings, quad_tweak


def click_kind(event, middle=False):
    if event.ctrl and event.shift:
        return 'LOOP_TWEAK' if middle else 'ERASE'
    if event.ctrl:
        return 'MIDPOINT' if middle else 'LOOP'
    if event.shift:
        return 'RELAX_SELECTED' if middle else 'FILL'
    return 'TWEAK' if middle else 'DOT'


def position(context, event):
    region = context.region
    xy = Vector((event.mouse_x - region.x, event.mouse_y - region.y))
    if not (0 <= xy.x < region.width and 0 <= xy.y < region.height):
        raise ValueError('Outside the drawing region')
    return xy


def _show(context, picker, visual):
    dots = [picker.mw @ v.co for v in picker.co2d if not v.link_edges and picker.visible(v)]
    if dots:
        visual = dict(visual, dots=(*dots, *visual.get('dots', ())))
    if visual:
        return quad_preview.show(context, **visual)
    else:
        quad_preview.clear(context)


def hover(context, event):
    if event.alt or event.oskey or event.hyper:
        quad_preview.clear(context)
        return
    obj = quad_guard.edit_object(context)
    pos = position(context, event)
    picker = quad_guard.picker_for(context, obj, validate=False)
    settings = quad_settings.read(context, quad_guard.tool(context))
    kind = click_kind(event)
    action = quad_actions.plan(picker, pos, kind, settings.pick, settings.fill)
    visual = action[2] if action else {}
    if kind == 'FILL' and not action:
        visual = dict(brush=(*pos, settings.radius))
    _show(context, picker, visual)


def _sample(points, end, spacing):
    """Resample in actual region pixels, including low-frequency tablet events."""
    start = Vector(points[-1])
    delta = end - start
    steps = int(delta.length / spacing)
    if len(points) + steps > 1024:
        raise ValueError('Release to finish this strip before extending it further')
    if steps:
        delta.normalize()
        for i in range(1, steps + 1):
            points.append(tuple(start + delta * (spacing * i)))


class Stroke:
    """No borrowed BMesh or RNA object is kept after the event that produced it."""

    def __init__(self, context, event, extend=False):
        obj = quad_guard.edit_object(context)
        picker = quad_guard.picker_for(context, obj)
        self.settings = quad_settings.read(context, quad_guard.tool(context))
        self.source = quad_guard.identity(context, obj, picker)
        self.topology = quad_guard.fingerprint(picker.bm)
        self.button = event.type
        self.middle = self.button == 'MIDDLEMOUSE'
        self.kind = 'EXTEND' if extend else click_kind(event, self.middle)
        self.dragging = False
        self.start = tuple(position(context, event))
        self.end = self.start
        if extend and self.middle:
            start = Vector(self.start)
            edge, _ = picker.nearest_edge(start, self.settings.pick)
            if edge is None:
                if picker.nearest_vert(start, self.settings.pick) or picker.face_under(start):
                    raise ValueError('Resize quad strips away from the mesh')
                self.kind = 'WIDTH'
                self.scale = context.preferences.system.ui_scale
        self.soft = None
        if self.kind in {'DOT', 'TWEAK', 'LOOP_TWEAK'}:
            self.soft = quad_tweak.freeze(context, picker, Vector(self.start), self.settings.pick,
                                          loop=self.kind == 'LOOP_TWEAK')
        self.samples = [self.start]
        self.positions = {}
        self.lock = None
        inputs = context.preferences.inputs
        threshold = inputs.drag_threshold_tablet if event.is_tablet else inputs.drag_threshold_mouse
        self.threshold = max(1, threshold * context.preferences.system.ui_scale)
        self.mutated = False
        self.press_ring = self._display(context, picker)

    def _current(self, context, final):
        obj = quad_guard.edit_object(context)
        picker = quad_guard.picker_for(context, obj, validate=final)
        if (quad_guard.identity(context, obj, picker) != self.source or
                quad_settings.read(context, quad_guard.tool(context)) != self.settings or
                (final and quad_guard.fingerprint(picker.bm) != self.topology)):
            raise ValueError('Quad Draw source changed. Start a new gesture.')
        return obj, picker

    def _move(self, picker, pos):
        before = self.dragging
        self.end = tuple(pos)
        self.dragging |= (pos - Vector(self.start)).length >= self.threshold
        if not self.dragging:
            return
        settings = self.settings
        if self.kind == 'EXTEND':
            _sample(self.samples, pos, settings.width)
        elif self.kind in {'FILL', 'RELAX_SELECTED'}:
            first_new = len(self.samples) if before else 0
            _sample(self.samples, pos, max(2.0, settings.radius * 0.14))
            for point in self.samples[first_new:]:
                self.positions, self.lock = quad_relax.step(
                    picker, Vector(point), settings.radius, settings.strength, settings.relax,
                    self.middle, self.positions, self.lock)
            # Once applied, old samples no longer contribute to the next dab.
            self.samples[:] = [self.samples[-1]]

    def _strip_width(self):
        delta = self.end[0] - self.start[0] if self.dragging else 0
        return min(600, max(2, round((self.settings.width + delta) / self.scale)))

    def _action(self, picker):
        settings = self.settings
        start, end = Vector(self.start), Vector(self.end)
        kind = self.kind
        if kind == 'WIDTH':
            width = self._strip_width()
            return kind, width, dict(square=(*start, width * self.scale))
        if kind == 'EXTEND':
            path = [Vector(v) for v in self.samples]
            path.append(end)
            plan = quad_extend.plan(picker, start, path, 'LOOP' if self.middle else settings.extend,
                                    settings.width, settings.weld) if self.dragging else None
            return 'EXTEND', plan, quad_extend.preview(picker, plan)
        if self.dragging and kind in {'FILL', 'RELAX_SELECTED'}:
            visual = quad_relax.preview(picker, self.positions)
            return 'RELAX', self.positions, dict(visual, brush=(*end, settings.radius))
        if self.dragging and kind in {'DOT', 'TWEAK', 'LOOP_TWEAK'}:
            plan = quad_tweak.plan(picker, start, end, settings.pick, settings.weld,
                                   loop=kind == 'LOOP_TWEAK', soft=self.soft)
            return 'TWEAK', plan, quad_tweak.preview(picker, plan) if plan else {}
        if self.dragging and kind == 'ERASE':
            return None
        return quad_actions.plan(picker, end if self.dragging else start, kind, settings.pick, settings.fill)

    def _display(self, context, picker):
        act = self._action(picker)
        shown = _show(context, picker, act[2] if act else {})
        if shown and act and act[0] == 'FILL':
            return tuple(v.index for v in act[1])

    def move(self, context, event):
        pos = position(context, event)
        if tuple(pos) == self.end:
            return
        _, picker = self._current(context, False)
        self._move(picker, pos)
        ring = self._display(context, picker)
        if ring != self.press_ring:
            self.press_ring = None

    def confirm(self, context, event):
        obj, picker = self._current(context, True)
        if event.type == self.button:
            self._move(picker, position(context, event))
        action = self._action(picker)
        if not action or action[0] == 'HOVER':
            return False
        kind, value, _ = action
        if value is None:
            return False
        if kind == 'FILL' and self.press_ring != tuple(v.index for v in value):
            return False
        if kind == 'WIDTH':
            # A tool setting is not a mesh edit. Do not push an empty mesh undo.
            if self.dragging:
                props = quad_guard.tool(context).operator_properties('mesh.axismeld_quad_draw')
                props.strip_width = value
                context.area.tag_redraw()
            return False
        bm = picker.bm
        known = quad_dots.tracked(obj, bm)
        added = None
        topology = True
        # Report an undoable operation even on an unexpected failure after the
        # first topology write. Blender owns the pre-stroke edit undo snapshot.
        self.mutated = True
        try:
            if kind == 'EXTEND':
                changed = quad_extend.commit(picker, value, obj.active_material_index)
            elif kind == 'TWEAK':
                topology = value.weld_index is not None
                changed = quad_tweak.commit(picker, value)
            elif kind == 'RELAX':
                topology = False
                changed = quad_guard.relaxing_ok(bm, value)
                if changed:
                    for index, xyz in value.items():
                        bm.verts[index].co = xyz
            else:
                changed, added = quad_actions.commit(picker, action, obj.active_material_index)
            self.mutated = changed
            if changed:
                quad_dots.remember(obj, bm, known, added)
        finally:
            if self.mutated:
                quad_guard.refresh(obj, bm, topology)
        return self.mutated
