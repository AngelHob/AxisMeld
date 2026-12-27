# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya UV selection on the second press. No persistent pick or mesh state."""
import bmesh
from bpy.types import Operator

from . import buttons, picking, shortcuts
from .geometry import maps
from .selection_paths import Rows


def _available(context, event):
    # Respect edits to the original Industry Compatible loop bindings, even
    # if their replacement is now on another key or they have been disabled.
    if not event.ctrl:
        km = context.window_manager.keyconfigs.user.keymaps.get('UV Editor')
        if not km or not any(i.idname == 'uv.select_loop' and i.active and
                             i.type == 'LEFTMOUSE' and i.value == 'DOUBLE_CLICK' and
                             i.key_modifier == 'NONE' and i.shift == event.shift and
                             not (i.any or i.ctrl or i.alt or i.oskey or i.hyper or i.is_user_modified)
                             for i in km.keymap_items):
            return False
    return not shortcuts.reserved(context, event)


def _distance(mode, coords):
    # Squared distance to the mouse in screen space, including image aspect.
    if mode == 'VERTEX':
        x, y = coords[0]
        return x * x + y * y
    if mode == 'EDGE':
        (x, y), (u, v) = coords
        dx, dy = u - x, v - y
        size = dx * dx + dy * dy
        k = min(1., max(0., -(x * dx + y * dy) / size)) if size else 0.
        return (x + k * dx) ** 2 + (y + k * dy) ** 2
    inside = False
    x, y = coords[-1]
    for u, v in coords:
        if (y > 0) != (v > 0) and x + y * (u - x) / (y - v) > 0:
            inside = not inside
        x, y = u, v
    return 0. if inside else float('inf')


def _plain_set(context, event):
    if event.type != 'LEFTMOUSE' or event.value != 'DOUBLE_CLICK':
        return False
    km = context.window_manager.keyconfigs.user.keymaps.get('UV Editor')
    return bool(km and any(i.idname == 'uv.select' and i.active and i.type == 'LEFTMOUSE'
                           and i.value == 'CLICK' and i.key_modifier == 'NONE' and i.properties.deselect_all
                           and not (i.any or i.ctrl or i.shift or i.alt or i.oskey or i.hyper or
                                    i.is_user_modified or i.is_user_defined) for i in km.keymap_items))


def _visible(m, face):
    return not face.hide and (m.sync or face.select)


def _active_hit(m, distance):
    """Native UV click stores an active mesh element, including in non-sync mode."""
    if m.mode == 'FACE':
        face = m.bm.faces.active
        if face and _visible(m, face) and m.face(face):
            loop = next(iter(face.loops))
            if distance(m, loop) == 0:
                return loop
        return None
    element = m.bm.select_history.active
    expected = bmesh.types.BMEdge if m.mode == 'EDGE' else bmesh.types.BMVert
    if not isinstance(element, expected):
        return None
    selected = m.edge if m.mode == 'EDGE' else m.vertex
    options = [l for l in element.link_loops if _visible(m, l.face) and selected(l)]
    return min(options, key=lambda l: distance(m, l), default=None)


def _hit(context, event, meshes):
    region = context.region
    view = region.view2d.region_to_view
    a, b = view(0, 0)
    c, d = view(region.width, region.height)
    if c <= a or d <= b:
        return None
    sx, sy = region.width / (c - a), region.height / (d - b)
    u, v = view(event.mouse_region_x, event.mouse_region_y)
    best = (12 * context.preferences.system.ui_scale) ** 2

    def distance(m, loop):
        if m.mode == 'FACE':
            corners = loop.face.loops
        elif m.mode == 'EDGE':
            corners = (loop, loop.link_loop_next)
        else:
            corners = (loop,)
        return _distance(m.mode, [((x-u)*sx, (y-v)*sy) for x, y in (l[m.layer].uv for l in corners)])

    if not event.ctrl and not event.shift and len(meshes) == 1:
        m, = meshes
        loop = _active_hit(m, distance)
        if loop is not None and distance(m, loop) <= best:
            return m, loop, True

    hit = None
    # A toggle can remove the active element. Ctrl need not set it at all.
    for m in meshes:
        for face in m.faces:
            for loop in face.loops:
                d2 = distance(m, loop)
                if d2 <= best:
                    selected = (m.face(face) if m.mode == 'FACE' else
                                m.edge(loop) if m.mode == 'EDGE' else m.vertex(loop))
                    if d2 < best or hit is None or (selected and not hit[2]):
                        best = d2
                        hit = m, loop, selected
                if m.mode == 'FACE':
                    break
    return (hit[0], hit[1], False) if hit else None


def _sides(m, loop):
    edge = m.segment(loop)
    return [other for other in loop.edge.link_loops if _visible(m, other.face)
            and (other == loop or m.segment(other) == edge)]


def _shell(m, start):
    seen = {start}
    faces = [start]
    border = set()
    for face in faces:
        for loop in face.loops:
            sides = _sides(m, loop)
            if len(sides) == 1:
                border.add(loop)
            for other in sides:
                if other.face not in seen:
                    seen.add(other.face)
                    faces.append(other.face)
    return seen, border


def _inner(m, loop, sides):
    """Visit only the two local fans along an ordinary inner loop."""
    result = set(sides)
    seed = m.segment(loop)
    for point in seed:
        edge = seed
        while True:
            corners = [l for l in point[0].link_loops if _visible(m, l.face) and m.key(l) == point]
            if len(corners) != 4:
                break
            rows = Rows((l.face, tuple(m.segment(c) for c in l.face.loops)) for l in corners)
            edge = rows._next(edge, point)
            if edge is None:
                break
            pair = {l for c in corners for l in (c, c.link_loop_prev) if m.segment(l) == edge}
            if len(pair) != 2 or pair & result:
                break
            result.update(pair)
            point, = edge - {point}
    return result


def _target(m, loop, old, extend):
    if m.mode == 'EDGE' and not extend:
        sides = _sides(m, loop)
        if len(sides) == 2:
            return _inner(m, loop, sides)
        if len(sides) > 2:
            return set(sides)
    faces, border = _shell(m, loop.face)
    if not extend:
        if m.mode == 'EDGE':
            return border
        if m.mode == 'FACE':
            return faces
        return {l for f in faces for l in f.loops}
    shell = [l for f in faces for l in f.loops]
    if m.mode == 'FACE':
        key = lambda corner: corner.face
        anchors = faces & old
    else:
        key = m.segment if m.mode == 'EDGE' else m.key
        anchors = {key(corner) for corner in shell if corner in old}
    seed = key(loop)
    anchors.discard(seed)
    anchor = next(iter(anchors)) if extend and len(anchors) == 1 else None
    include = None
    if m.mode == 'EDGE' or anchor is not None:
        rows = Rows((face, tuple(m.segment(l) for l in face.loops)) for face in faces)
        include = rows.expand(m.mode, seed, anchor)
    if m.mode == 'FACE':
        return faces if include is None else include
    return {l for l in shell if include is None or key(l) in include}


class UV_OT_axismeld_uv_double_select(Operator):
    bl_idname = 'uv.axismeld_uv_double_select'
    bl_label = 'Select UV Shell, Border or Loop'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        f = getattr(context.window_manager, 'axismeld_uv_fields', None)
        ts = context.tool_settings
        if not (f and f.limit == 'OFF' and f.symmetry == 'OFF' and shortcuts.enabled(context)
                and not ts.use_uv_select_island):
            return False
        if ts.use_uv_select_sync:
            if sum(ts.mesh_select_mode) != 1 or not (ts.uv_sticky_select_mode == 'SHARED_LOCATION'
                    or (ts.mesh_select_mode[0] and ts.uv_sticky_select_mode == 'SHARED_VERTEX')):
                return False
        elif ts.uv_select_mode not in {'VERTEX', 'EDGE', 'FACE'}:
            return False
        tool = context.workspace.tools.from_space_image_mode('UV', create=False)
        return bool(tool and tool.idname == buttons.TOOLS['pick'])

    def invoke(self, context, event):
        if not _available(context, event):
            return {'PASS_THROUGH'}
        meshes = maps(context)
        hit = _hit(context, event, meshes)
        if hit is None:
            return {'CANCELLED'}
        m, loop, active = hit
        old = picking._selected(m) if event.shift or event.ctrl else set()
        selected = _target(m, loop, old, event.shift)
        if event.ctrl:
            if m.sticky == 'SHARED_VERTEX' and m.mode != 'FACE':
                component = 'vert' if m.mode == 'VERTEX' else 'edge'
                elements = {getattr(l, component) for l in selected}
                selected = {l for l in old if getattr(l, component) in elements}
            selected = old - selected
        elif event.shift:
            selected |= old
        elif active and _plain_set(context, event):
            # This fresh UVMap has no cached loops or edges. Native SET already
            # cleared previous selection. Scope UVMap.select to affected faces.
            if m.mode == 'FACE':
                m.faces = tuple(selected)
            elif m.mode == 'VERTEX':
                m.faces = tuple({other.face for l in selected for other in l.vert.link_loops
                                 if _visible(m, other.face)})
            elif m.sticky == 'SHARED_VERTEX':
                m.faces = tuple({other.face for l in selected for other in l.edge.link_loops
                                 if _visible(m, other.face)})
            else:
                m.faces = tuple({l.face for l in selected})
        else:
            for other in meshes:
                if other != m and picking._selected(other):
                    other.select()
        domain = {'VERTEX': 'vertices', 'EDGE': 'edges', 'FACE': 'faces'}[m.mode]
        m.select(**{domain: selected})
        return {'FINISHED'}
