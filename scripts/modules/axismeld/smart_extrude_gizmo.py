# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Screen-space handles in the original Smart Extrude face frame."""

from math import atan2, cos, isfinite, pi, sin

from mathutils import Vector


AXES = ('offset_x', 'offset_y', 'distance')
ANGLES = ('rotation', 'tilt_x', 'tilt_y')
PLANE = 'plane'
_LABEL = dict(zip((*AXES, 'scale', *ANGLES), 'XYDSTUV'))
_X, _Y, _Z = (1., .32, .29, 1.), (.43, .93, .35, 1.), (.32, .68, 1., 1.)
_COLORS = dict(zip((*AXES, 'scale', *ANGLES, PLANE),
                   (_X, _Y, _Z, (.91, .86, 1., 1.), _Z, _X, _Y, (.63, .93, .97, 1.))))
_RING = 86
_INSET = _RING + 14  # Active label outline and a two-pixel outer margin.
_MIN_SCALE = .75
_ARC = pi * .29


def _unit(angle):
    return Vector((cos(angle), sin(angle)))


def _gap(vectors):
    """Bisect the largest available sector, keeping labels off the other axes."""
    angles = sorted(atan2(p.y, p.x) for p in vectors)
    if not angles:
        return _unit(pi / 2)
    _, angle = max((b - a, (a + b) / 2) for a, b in zip(angles, angles[1:] + [angles[0] + 2 * pi]))
    return _unit(angle)


class Frame:
    """One projection for both drawing and picking. Freeze it on button-down."""

    def __init__(self, matrix, width, height, ui_scale, params):
        d, x, y, _, rotation, _, _ = params
        clip = matrix @ Vector((x, y, d, 1))
        if clip.w <= 1e-7 or not all(map(isfinite, clip)):
            raise ValueError('Cap behind camera')
        uv = clip.xy / clip.w
        self.anchor = Vector(((1 + uv.x) * width / 2, (1 + uv.y) * height / 2))
        if not all(map(isfinite, self.anchor)) or min(width, height, ui_scale) <= 0:
            raise ValueError('Invalid viewport or projection')
        # Shift only the controls. The drag Jacobian still belongs to the cap,
        # even when its projected center is close to a viewport corner.
        fit = min(width, height) / (2 * _INSET)
        self.scale = ui_scale = max(ui_scale * _MIN_SCALE, min(ui_scale, fit))
        self.center = self.anchor.copy()
        for axis, span in enumerate((width, height)):
            margin = min(span * .5, _INSET * ui_scale)
            if not -margin <= self.anchor[axis] <= span + margin:
                raise ValueError('Cap controls outside viewport')
            self.center[axis] = min(span - margin, max(margin, self.anchor[axis]))
        # Exact derivative of the perspective division in pixels per world unit.
        basis = [Vector(((col.x - uv.x * col.w) * width, (col.y - uv.y * col.w) * height))
                 / (2 * clip.w) for col in list(matrix.col)[:3]]
        self.basis = dict(zip(AXES, basis))
        self.slope = {k: matrix[3][i] / clip.w for i, k in enumerate(AXES)}
        self.ppu = max(v.length for v in basis)
        if not isfinite(self.ppu) or self.ppu <= 1e-8:
            raise ValueError('Degenerate view')
        self.directions = {k: v.normalized() for k, v in self.basis.items() if v.length > self.ppu * .12}
        self.fallback = set(AXES) - self.directions.keys()
        for k in AXES:
            if k in self.fallback:
                self.directions[k] = _gap(self.directions.values())
        self.directions['scale'] = _gap(self.directions.values())
        self.knobs = {PLANE: self.center}
        for k, direction in self.directions.items():
            # Coincident projected axes keep their real direction and distinct tips.
            radius = 55
            tip = self.center + direction * (radius * ui_scale)
            if any((tip - point).length < 23 * ui_scale for point in self.knobs.values()):
                tip = self.center + direction * (30 * ui_scale)
            self.knobs[k] = tip

        a, b, n = basis
        u = a * cos(rotation) + b * sin(rotation)
        v = b * cos(rotation) - a * sin(rotation)
        self.angle_sign = {}
        for i, (k, area) in enumerate(zip(ANGLES, (a.cross(b), v.cross(n), n.cross(u)))):
            self.angle_sign[k] = -1 if area < -1e-5 * self.ppu ** 2 else 1
            self.knobs[k] = self.center + _unit(pi / 2 + i * 2 * pi / 3) * (_RING * ui_scale)

    def pick(self, point):
        delta = point - self.center
        radius = delta.length / self.scale
        if radius <= 11:
            return PLANE
        if abs(radius - _RING) <= 10:
            for k in ANGLES:
                if delta.normalized().dot((self.knobs[k] - self.center).normalized()) >= cos(_ARC + .04):
                    return k
            return None
        best = min((*AXES, 'scale'), key=lambda k: (self.knobs[k] - point).length)
        if (self.knobs[best] - point).length <= 11 * self.scale:
            return best
        if radius > 15:
            for k in AXES:
                ray = self.directions[k]
                if (0 < ray.dot(delta) < (self.knobs[k] - self.center).length and
                        abs(ray.cross(delta)) < 5 * self.scale):
                    return k
        return None


class Drag:
    """Relative input with a fixed baseline. Shift only changes future movement."""

    def __init__(self, frame, key, point, values):
        self.frame, self.key, self.last = frame, key, point
        self.base = dict(values)
        self.delta = Vector((0., 0.))
        self.angle = 0.

    def update(self, point, fine):
        f, k = self.frame, self.key
        factor = .1 if fine else 1.
        self.delta += (point - self.last) * factor
        a, b = self.last - f.center, point - f.center
        self.last = point
        if k in ANGLES:
            if min(a.length, b.length) > 5 * f.scale:
                self.angle += atan2(a.cross(b), a.dot(b)) * factor
            return {k: self.base[k] + self.angle * f.angle_sign[k]}
        if k == 'scale':
            ratio = 1 + self.delta.dot(f.directions[k]) / (55 * f.scale)
            return {k: max(.0001, self.base[k] * ratio)}
        if k == PLANE:
            x, y = (f.basis[key] for key in AXES[:2])
            det = x.cross(y)
            if abs(det) > f.ppu ** 2 * .12:
                changes = {AXES[0]: self.delta.cross(y) / det, AXES[1]: x.cross(self.delta) / det}
            else:
                k = max(AXES[:2], key=lambda key: f.basis[key].length)
        if k in AXES:
            pixels = self.delta.dot(f.directions[k])
            if k in f.fallback:
                return {k: self.base[k] + pixels / f.ppu}
            changes = {k: pixels / f.basis[k].length}
        # Invert the projective displacement, not the changing preview frame.
        divisor = max(.05, 1. - sum(f.slope[key] * value for key, value in changes.items()))
        return {key: self.base[key] + value / divisor for key, value in changes.items()}


def project(context, session):
    rv = context.region_data
    if not rv:
        return None
    matrix = rv.perspective_matrix @ (session.world @ session.inverse)
    params = session.last or (0., 0., 0., 1., 0., 0., 0.)
    try:
        return Frame(matrix, context.region.width, context.region.height,
                     context.preferences.system.ui_scale or 1., params)
    except (ArithmeticError, ValueError):
        return None


def draw(op):
    import blf
    import bpy
    import gpu
    from .parameter_draw import _fill, _line, _text

    ctx = bpy.context
    if not ctx.region or ctx.region.as_pointer() != op._region:
        return
    f = project(ctx, op._session)
    if not f:
        return
    center, scale = f.center, f.scale
    active = op._grab.key if op._grab else op._hover
    ink = (.025, .034, .049, .96)

    def color(k):
        if k == active:
            return (1., .68, .08, 1.) if op._grab else (1., 1., 1., 1.)
        return _COLORS[k]

    def stroke(points, k):
        vertices = [p.to_3d() for p in points]
        width = 3.8 if k == active else 2.5
        _line(vertices, ink, (width + 2) * scale)
        _line(vertices, color(k), width * scale)

    def arrow(tip, direction, k):
        foot = tip - direction * (8 * scale)
        side = Vector((-direction.y, direction.x)) * (4 * scale)
        stroke((foot + side, tip, foot - side), k)

    depth, mask, blend = gpu.state.depth_test_get(), gpu.state.depth_mask_get(), gpu.state.blend_get()
    try:
        gpu.state.depth_test_set('NONE')
        gpu.state.depth_mask_set(False)
        gpu.state.blend_set('ALPHA')
        if (f.anchor - center).length > 11 * scale:
            leader = [p.to_3d() for p in (f.anchor, center)]
            _line(leader, ink, 3 * scale)
            _line(leader, (.79, .87, .9, .85), scale)
        for k in AXES:
            direction = f.directions[k]
            tip = f.knobs[k] + direction * (11 * scale)
            stroke((center + direction * (11 * scale), tip), k)
            arrow(tip, direction, k)
        corners = [center + _unit(i * pi / 2) * (9 * scale) for i in range(4)]
        stroke((*corners, corners[0]), PLANE)
        for k in ANGLES:
            normal = f.knobs[k] - center
            mid = atan2(normal.y, normal.x)
            path = [center + _unit(mid + _ARC * (i / 16 - 1) * f.angle_sign[k]) * (_RING * scale)
                    for i in range(33)]
            stroke(path, k)
            arrow(path[-1], (path[-1] - path[-2]).normalized(), k)
        blf.size(0, round(12 * scale))
        for k, letter in _LABEL.items():
            p = f.knobs[k]
            radius = (10 if k == active else 8) * scale
            if k in {active, op._param, 'scale'}:
                outer = radius + 2 * scale
                _fill(p.x - outer, p.y - outer, 2 * outer, 2 * outer, color(k))
            _fill(p.x - radius, p.y - radius, 2 * radius, 2 * radius, ink)
            w, h = blf.dimensions(0, letter)
            _text(p.x - w / 2, p.y - h / 2, letter, color(k))
        # Face-on depth motion has no screen displacement. Keep its value
        # visible even in workspaces with a hidden status bar.
        if op._grab or op._drag is not None or op._typed or op._error:
            caption = op._error or op._caption
            w, h = blf.dimensions(0, caption)
            pad = 6 * scale
            x = max(pad, min(center.x - w / 2, ctx.region.width - w - pad))
            gap = (_RING + 18) * scale
            y = center.y - gap - h
            if y < pad and center.y + gap + h + pad <= ctx.region.height:
                y = center.y + gap
            y = max(pad, min(y, ctx.region.height - h - pad))
            _fill(x - pad, y - pad, w + 2 * pad, h + 2 * pad, ink)
            _text(x, y, caption, _X if op._error else (1., .91, .69, 1.))
    finally:
        gpu.state.blend_set(blend)
        gpu.state.depth_mask_set(mask)
        gpu.state.depth_test_set(depth)
