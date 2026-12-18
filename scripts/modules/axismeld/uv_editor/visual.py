# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only shell visualization and statistics for empty or live UV canvases."""
from colorsys import hsv_to_rgb
from contextlib import ExitStack, contextmanager
from math import log2

import bmesh

from .geometry import UVMap, maps

from .metrics import coincident, coverage
from .selection import _face_area


class _ObjectView(UVMap):
    """Read a temporary copy. Do not expose stale edit-mode selections."""

    def __init__(self, obj, allocated):
        self.obj = obj
        self.bm = bmesh.new(use_operators=False)
        allocated.callback(self.bm.free)
        self.bm.from_mesh(obj.data)
        self.layer = self.bm.loops.layers.uv.active
        self.faces = tuple(f for f in self.bm.faces if not f.hide)

    def vertex(self, loop):
        return False

    def edge(self, loop):
        return False


def objects(context):
    if context.mode != 'OBJECT':
        return context.objects_in_mode_unique_data
    # Linked objects draw the same UVs. Avoid counting shared mesh data twice.
    return tuple({o.data: o for o in context.selected_objects if o.type == 'MESH'
                  and not o.data.is_editmode and o.data.uv_layers.active}.values())


@contextmanager
def preview_maps(context, sources):
    if context.mode != 'OBJECT':
        yield maps(context)
        return
    with ExitStack() as allocated:
        yield [view for obj in sources if (view := _ObjectView(obj, allocated)).layer is not None]


def statistics(meshes, fields):
    shells = selected_shells = faces = 0
    positions = {}
    selected, reversed_uvs = set(), set()
    for m in meshes:
        shells += len(m.shells)
        selected_shells += sum(1 for _ in m.selected_shells())
        faces += len(m.faces)
        for l in m.loops:
            key = (m, m.key(l))
            positions[key] = key[1][1]
            if m.vertex(l):
                selected.add(key)
        if fields.hud_reversed:
            for f in m.faces:
                if _face_area(m, f) < 0:
                    reversed_uvs.update((m, m.key(l)) for l in f.loops)
    overlap = coincident(positions.items()) if fields.hud_overlap else set()
    used = None
    if fields.hud_used:
        def triangles():
            for m in meshes:
                visible = set(m.faces)
                for tri in m.bm.calc_loop_triangles():
                    if tri[0].face in visible:
                        yield tuple(tuple(m.co(l)) for l in tri)
        used = coverage(triangles(), fields.hud_u, fields.hud_v)
    return (shells, faces, len(positions)), {
        'selected': len(selected),
        'shells': (selected_shells, shells),
        'overlap': (len(overlap & selected), len(overlap)),
        'reversed': (len(reversed_uvs & selected), len(reversed_uvs)),
        'used': used,
    }


def face_colors(m, fields, *, distortion=False, offset=0):
    """Compute once per shell or object. Positive UV winding is front facing in Blender."""
    if not distortion:
        if fields.shade_mode == 'FACING':
            front = *fields.front_color, fields.front_alpha
            back = *fields.back_color, fields.back_alpha
            return {f: front if _face_area(m, f) >= 0 else back for f in m.faces}
        result = {}
        if fields.shade_mode == 'MULTI':
            for i, shell in enumerate(m.shells):
                hue = ((i + offset + 1) * .61803399 + fields.shade_seed * .365837) % 1
                color = (*hsv_to_rgb(hue, .74, .96), fields.shade_alpha)
                result.update((l.face, color) for l in shell)
        return result
    result = {}
    groups = ({l.face for l in shell} for shell in m.shells) if fields.distortion_mode == 'SHELL' else (m.faces,)
    for group in groups:
        sizes = {f: (abs(_face_area(m, f)), f.calc_area()) for f in group}
        total_uv = sum(a for a, b in sizes.values())
        total_mesh = sum(b for a, b in sizes.values())
        for face, (a, b) in sizes.items():
            # A fourfold area change (twice the length scale) saturates.
            ratio = a * total_mesh / max(1.e-24, b * total_uv)
            signed = max(-1., min(1., .5 * log2(max(1.e-12, ratio))))
            neutral = .82 * (1 - abs(signed))
            result[face] = (neutral + max(0., signed), neutral, neutral + max(0., -signed),
                            fields.distortion_alpha)
    return result


def triangles(m, colors, *, world=False):
    if not colors:
        return None
    points, rgba = [], []
    for tri in m.bm.calc_loop_triangles():
        color = colors.get(tri[0].face)
        if color is not None:
            points.extend(tuple(l.vert.co if world else m.co(l)) for l in tri)
            rgba.extend((color,) * 3)
    if not points:
        return None
    import gpu
    from gpu_extras.batch import batch_for_shader
    shader = gpu.shader.from_builtin('SMOOTH_COLOR')
    batch = batch_for_shader(shader, 'TRIS', {'pos': points, 'color': rgba})
    return shader, batch


def draw_surface(surface):
    if not surface:
        return
    import gpu
    shader, batch = surface
    blend = gpu.state.blend_get()
    try:
        gpu.state.blend_set('ALPHA')
        shader.bind()
        batch.draw(shader)
    finally:
        gpu.state.blend_set(blend)
