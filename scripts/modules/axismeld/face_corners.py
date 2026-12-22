# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Temporary face-vertex domain. Store only corner keys and copied geometry across events."""
import logging
from math import cos, floor, hypot, isfinite, sin, tau

import bmesh
import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import corner_colors, mask_menu
from .modal_timer import timer_advanced

PICK = 'selection.vertex_face_pick'
CONVERT = 'selection.vertex_face_convert'
_DOMAINS = ('VERT', 'EDGE', 'FACE')
_LIMIT = 16384
FACE_SCALE = .87
_session = None


def _t(context, en, zh):
    from bl_ui.space_axismeld_layout import _t
    return _t(context, en, zh)


def _source(context, *, allow_object=False):
    ob = context.active_object
    view = context.space_data
    if not ob or ob.type != 'MESH':
        return None
    if context.mode == 'OBJECT' and allow_object:
        if (not ob.select_get() or any(item != ob and item.type == 'MESH' for item in context.selected_objects)
                or not 0 < len(ob.data.loops) <= _LIMIT):
            return None
    elif context.mode != 'EDIT_MESH' or context.edit_object != ob or len(context.objects_in_mode) != 1:
        return None
    if (getattr(view, 'type', None) != 'VIEW_3D' or not context.region_data or
            context.region.type != 'WINDOW' or context.region_data.use_clip_planes or
            view.local_view is not None or not view.overlay.show_overlays or
            not ob.visible_get(view_layer=context.view_layer, viewport=view) or
            not ob.is_editable or ob.library or ob.override_library or ob.data.library or
            not ob.data.is_editable or ob.data.override_library or ob.data.users != 1 or
            ob.data.shape_keys or any(mod.show_viewport and mod.show_in_editmode for mod in ob.modifiers)):
        return None
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.region.as_pointer(), view.as_pointer(), context.region_data.as_pointer(),
            context.workspace.session_uid, context.scene.session_uid, context.view_layer.as_pointer(),
            ob.session_uid, ob.data.session_uid)


def _domain(context):
    return max(i for i, active in enumerate(context.tool_settings.mesh_select_mode) if active)


def _can_convert(context):
    if _session or not _source(context):
        return False
    mesh = context.edit_object.data
    return (mesh.total_vert_sel, mesh.total_edge_sel, mesh.total_face_sel)[_domain(context)] > 0


def _read(context):
    ob = context.edit_object
    bm = bmesh.from_edit_mesh(ob.data)
    if (not len(bm.faces) or len(bm.faces) > _LIMIT // 3 or len(bm.verts) > _LIMIT or
            len(bm.edges) > 2 * _LIMIT or sum(len(f.verts) for f in bm.faces) > _LIMIT):
        raise ValueError(_t(context, 'Use a mesh with 1 to 16,384 face corners',
                             '请使用有面且不超过 16,384 个面角的网格'))
    if any(item.hide for seq in (bm.verts, bm.edges, bm.faces) for item in seq):
        raise ValueError(_t(context, 'Reveal hidden mesh elements first', '请先显示隐藏的网格组件'))
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.index_update()
        seq.ensure_lookup_table()
    color = ob.data.color_attributes.active_color
    layer = ((color.name, color.data_type, color.as_pointer())
             if color and corner_colors.available(bm, ob.data) else None)
    token = (tuple(context.tool_settings.mesh_select_mode), tuple(map(tuple, ob.matrix_world)),
             tuple((tuple(v.co), v.select) for v in bm.verts),
             tuple((e.verts[0].index, e.verts[1].index, e.select) for e in bm.edges),
             tuple((tuple(v.index for v in f.verts), f.select) for f in bm.faces), layer)
    return bm, token


def _seed(bm, domain):
    keys = set()
    for face in bm.faces:
        for loop in face.loops:
            if (loop.vert.select, loop.edge.select or loop.link_loop_prev.edge.select, face.select)[domain]:
                keys.add((face.index, loop.vert.index))
    return keys


def _geometry(context, bm):
    # The viewport uses a per-loop position buffer. Keep its face-center transform
    # here too, before projection, so a shared vertex has one hit target per face.
    world = context.edit_object.matrix_world
    positions, corners, diagonals = [], {}, {}
    for face in bm.faces:
        center = face.calc_center_median()
        for loop in face.loops:
            corners[loop] = len(positions)
            positions.append(world @ center.lerp(loop.vert.co, FACE_SCALE))
        if len(face.verts) == 4 and all(loop.is_convex for loop in face.loops):
            a, b, c, d = positions[-4:]
            normal = (b - a).cross(c - a)
            if abs(normal.dot(d - a)) <= 1e-6 * normal.length * (d - a).length:
                for loop in face.loops:
                    diagonals[loop] = positions[corners[loop.link_loop_next.link_loop_next]]
    if not all(isfinite(a) for v in positions for a in v):
        raise ValueError(_t(context, 'Invalid mesh coordinates', '网格坐标无效'))

    # A real adjacent triangle keeps the glyph on a concave polygon. A planar
    # quad uses its opposite corner so the diagonal never biases one marker.
    ranks, markers, triangles = {}, {}, []
    for tri in bm.calc_loop_triangles():
        indexes = tuple(corners[loop] for loop in tri)
        p, q, r = (positions[i] for i in indexes)
        cross = (q - p).cross(r - p)
        area = cross.length_squared
        if area <= 0.0 or not isfinite(area):
            continue
        triangles.append(tuple(loop.vert.index for loop in tri))
        center = (p + q + r) / 3.0
        for loop in tri:
            key = (loop.face.index, loop.vert.index)
            if area > ranks.get(key, 0.0):
                ranks[key] = area
                origin = positions[corners[loop]]
                guide = origin.lerp(diagonals[loop], .16) if loop in diagonals else origin.lerp(center, .33)
                markers[key] = (guide, cross, origin)
    if len(markers) != len(positions):
        raise ValueError(_t(context, 'Degenerate corners cannot be picked', '退化面角无法可靠拾取'))
    lo = Vector(tuple(min(p[i] for p in positions) for i in range(3)))
    hi = Vector(tuple(max(p[i] for p in positions) for i in range(3)))
    # The gaps separate faces visually. They must not turn a solid click into
    # an X-ray pick on the opposite side of an otherwise closed object.
    surface = [world @ vertex.co for vertex in bm.verts]
    return markers, BVHTree.FromPolygons(surface, triangles, all_triangles=True), max((hi - lo).length * 1e-6, 1e-9)


def _view_key(context):
    rv, region, view = context.region_data, context.region, context.space_data
    shading = view.shading
    xray = (shading.show_xray_wireframe if shading.type == 'WIREFRAME'
            else shading.type == 'SOLID' and shading.show_xray)
    return (tuple(map(tuple, rv.perspective_matrix)), region.width, region.height, xray,
            shading.show_backface_culling and not xray, context.preferences.system.ui_scale)


def _project(context, session):
    view = _view_key(context)
    if view == session.view:
        return
    proj = context.region_data.perspective_matrix.copy()
    inv = proj.inverted()
    _, w, h, xray, cull, scale = view
    visible, tails, grid = {}, {}, {}
    radius = max(6.0, 9.0 * scale)
    scene = context.scene
    other = not xray and any(ob != context.edit_object and ob.type in {
        'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'} for ob in context.visible_objects)
    depsgraph = context.evaluated_depsgraph_get() if other else None
    for key, (guide, normal, origin) in session.markers.items():
        base, co = proj @ origin.to_4d(), proj @ guide.to_4d()
        if co.w <= 0.0 or base.w <= 0.0:
            continue
        dx = (base.x / base.w - co.x / co.w) * w * .5
        dy = (base.y / base.w - co.y / co.w) * h * .5
        distance_px = hypot(dx, dy)
        if distance_px < .5:
            continue
        ratio = min(1.0, 18.0 * scale / distance_px)
        # Interpolate in homogeneous coordinates so the ray hits the painted pixel.
        weight = ratio * base.w / ((1.0 - ratio) * co.w + ratio * base.w)
        point = origin.lerp(guide, weight)
        co = proj @ point.to_4d()
        if co.w <= 0.0 or max(abs(co.x), abs(co.y), abs(co.z)) > co.w:
            continue
        x, y = co.x / co.w, co.y / co.w
        if not xray:
            near = inv @ Vector((x, y, -1.0, 1.0))
            if abs(near.w) < 1e-12:
                continue
            ray = near.xyz / near.w - point
            distance = ray.length
            if distance <= session.eps or (cull and normal.dot(ray) <= 0.0):
                continue
            ray.normalize()
            start = point + ray * session.eps
            length = distance - session.eps
            if session.bvh.ray_cast(start, ray, length)[0] is not None:
                continue
            if other:
                hit, _co, _no, _index, obj, _matrix = scene.ray_cast(depsgraph, start, ray, distance=length)
                if hit and obj and obj != context.edit_object:
                    continue
        px, py = (x + 1) * 0.5 * w, (y + 1) * 0.5 * h
        visible[key] = (px, py, co.z / co.w)
        tail = min(.8 * ratio, 11 * scale / distance_px)
        tails[key] = (dx * tail, dy * tail)
        grid.setdefault((floor(px / radius), floor(py / radius)), []).append(key)
    session.view, session.visible = view, visible
    session.radius, session.tails, session.grid = radius, tails, grid
    session.hover = None
    session.batches = None
    context.area.tag_redraw()


def _point(session, pos):
    x, y = pos
    radius = session.radius
    col, row = floor(x / radius), floor(y / radius)
    best = None
    for i in range(col - 1, col + 2):
        for j in range(row - 1, row + 2):
            for key in session.grid.get((i, j), ()):
                px, py, z = session.visible[key]
                d = (px - x) ** 2 + (py - y) ** 2
                if d <= radius * radius and (best is None or (d, z, key) < best):
                    best = d, z, key
    return best[2] if best else None


def _pick(session, pos):
    a, b = session.anchor
    u, v = pos
    if (u - a) ** 2 + (v - b) ** 2 < (session.radius * 0.45) ** 2:
        hit = _point(session, pos)
        return {hit} if hit else set()
    x1, x2 = sorted((a, u))
    y1, y2 = sorted((b, v))
    return {key for key, (x, y, _) in session.visible.items() if x1 <= x <= x2 and y1 <= y <= y2}


def _combine(session, picks):
    shift, ctrl = session.mods
    if shift and ctrl:
        session.selected.update(picks)
    elif shift:
        session.selected.symmetric_difference_update(picks)
    elif ctrl:
        session.selected.difference_update(picks)
    else:
        session.selected = picks
    session.batches = None


_RING = tuple((cos(i * tau / 12), sin(i * tau / 12)) for i in range(12))


def _glyphs(session, keys, radius, outline):
    """Short pointer towards the owning vertex, with a circular pick center."""
    points, faces = [], []
    scale = session.view[-1]
    size = radius * scale
    for key in keys:
        x, y, _ = session.visible[key]
        dx, dy = session.tails[key]
        length = hypot(dx, dy)
        if length > 6 * scale:
            # Keep the pointer strictly between marker and vertex, even on small faces.
            width = (2.9 if outline else 1.7) * scale / length
            extent = 1.0 if outline else .78
            i = len(points)
            points.extend(((x + dx * extent, y + dy * extent, 0.0),
                           (x - dy * width, y + dx * width, 0.0),
                           (x + dy * width, y - dx * width, 0.0)))
            faces.append((i, i + 1, i + 2))
        i = len(points)
        points.extend((x + cx * size, y + cy * size, 0.0) for cx, cy in _RING)
        faces.extend((i, i + j, i + j + 1) for j in range(1, len(_RING) - 1))
    return points, faces


def _batches(session, hover=None):
    import gpu
    from gpu_extras.batch import batch_for_shader
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    normal, selected = [], []
    for key in (hover,) if hover else session.visible:
        (selected if key in session.selected else normal).append(key)
    draws = []
    for keys, color, size in ((normal, (1.0, .18, .72, 1.0), 3.0),
                              (selected, (1.0, .92, .08, 1.0), 4.3)):
        if not keys:
            continue
        layers = [(size + 1.25, (.07, .035, .08, 1.0)), (size, color)]
        if hover:
            layers.insert(0, (size + 2.8, (1.0, 1.0, 1.0, 1.0)))
        for radius, tint in layers:
            points, faces = _glyphs(session, keys, radius, radius > size)
            draws.append((shader, batch_for_shader(shader, 'TRIS', {'pos': points}, indices=faces), tint))
    return draws


def _draw(session):
    import gpu
    from gpu_extras.batch import batch_for_shader
    context = bpy.context
    if (session is not _session or not context.region or
            context.region.as_pointer() != session.source[3] or
            getattr(context, 'region_data', None) is None or
            context.region_data.as_pointer() != session.source[5] or
            _view_key(context) != session.view or session.failed):
        return
    depth = gpu.state.depth_test_get()
    try:
        gpu.state.depth_test_set('NONE')
        if session.batches is None:
            session.batches = _batches(session)
        draws = list(session.batches)
        if session.hover in session.visible and session.anchor is None:
            draws.extend(_batches(session, session.hover))
        for shader, batch, color in draws:
            shader.bind()
            shader.uniform_float('color', color)
            batch.draw(shader)
        if session.anchor is not None:
            x, y = session.anchor
            u, v = session.pos
            points = [(x, y, 0.0), (u, y, 0.0), (u, v, 0.0), (x, v, 0.0)]
            shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
            batch = batch_for_shader(shader, 'LINES', {'pos': points}, indices=[(0, 1), (1, 2), (2, 3), (3, 0)])
            shader.bind()
            shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
            shader.uniform_float('lineWidth', max(1.0, session.view[-1]))
            shader.uniform_float('color', (0.85, 0.94, 1.0, 1.0))
            batch.draw(shader)
    except (ReferenceError, AttributeError, RuntimeError, TypeError, ValueError):
        logging.getLogger(__name__).exception("Cannot draw Vertex Face markers")
        # Let the modal handler remove GPU resources in a valid UI context.
        session.failed = True
    finally:
        gpu.state.depth_test_set(depth)


class _Session:
    def __init__(self, context, bm, token, convert):
        self.source, self.token = _source(context), token
        self.markers, self.bvh, self.eps = _geometry(context, bm)
        self.selected = _seed(bm, _domain(context)) if convert else set()
        if convert and not self.selected:
            raise ValueError(_t(context, 'No selected elements on faces', '选中的组件不属于任何面'))
        self.view = self.batches = self.hover = self.sample = self.anchor = None
        self.timer = self.handle = None
        self.timer_elapsed = 0.0
        self.workspace = context.workspace
        self.manager = context.window_manager
        self.failed = False
        self.pos = (0, 0)
        self.mods = (False, False)
        _project(context, self)

    def prompt(self, context):
        line = _t(context, 'Vertex Face', '顶点面') + '  ' + str(len(self.selected))
        line += _t(context, '   Click / drag   1/2/3 V/E/F   Enter apply   Esc cancel',
                           '   点选 / 框选   1/2/3 点/边/面   Enter 确认   Esc 取消')
        if self.token[-1]:
            line += _t(context, '   I sample', '   I 取色')
            if self.sample is not None:
                line += _t(context, '   M same color   P apply color', '   M 选同色   P 赋色')
        self.workspace.status_text_set(line)
        context.area.tag_redraw()

    def mesh(self, context):
        bm, token = _read(context)
        if token != self.token:
            raise ValueError(_t(context, 'Mesh, selection or color layer changed', '网格、选区或颜色层已变化'))
        return bm


def refresh_normal_layers(obj):
    """A native normal attribute write may relocate the active color layer."""
    session = _session
    if (session is None or obj.mode != 'EDIT' or session.token[-1] is None or
            (obj.session_uid, obj.data.session_uid) != session.source[-2:]):
        return
    color = obj.data.color_attributes.active_color
    if (color and (color.name, color.data_type) == session.token[-1][:2] and
            corner_colors.available(bmesh.from_edit_mesh(obj.data), obj.data)):
        session.token = (*session.token[:-1], (color.name, color.data_type, color.as_pointer()))


def _loop_region(context):
    area = context.area
    if not area or area.type != 'VIEW_3D' or context.mode != 'EDIT_MESH':
        return None
    if _session is not None:
        return next((r for r in area.regions if r.type == 'WINDOW' and r.as_pointer() == _session.source[3]), None)
    from . import menubar_runtime
    source = menubar_runtime.resolve_source(context)
    return source.region if source and source.area == area else None


def selected_loops(context):
    """None means standard mesh selection. An empty corner selection remains explicit."""
    session = _session
    if session is None:
        return None
    region = _loop_region(context)
    if not region:
        raise ValueError('Use the 3D viewport with the active Vertex Face selection')
    with context.temp_override(region=region):
        if _source(context) != session.source:
            raise ValueError('The Vertex Face source has changed')
        bm = session.mesh(context)
        return frozenset((face.index, offset) for face in bm.faces for offset, loop in enumerate(face.loops)
                         if (face.index, loop.vert.index) in session.selected)


def set_loops(context, pairs):
    """Validate the entire face-local selection before starting or replacing a pick."""
    region = _loop_region(context)
    if not region:
        return False
    with context.temp_override(region=region):
        session = _session
        source = _source(context)
        if not source or (session and session.source != source):
            return False
        bm = session.mesh(context) if session else _read(context)[0]
        keys = set()
        for fi, offset in pairs:
            if (type(fi) is not int or type(offset) is not int or not 0 <= fi < len(bm.faces)
                    or not 0 <= offset < len(bm.faces[fi].loops)):
                return False
            keys.add((fi, bm.faces[fi].loops[offset].vert.index))
        if session is None:
            if 'RUNNING_MODAL' not in bpy.ops.axismeld.face_corners('INVOKE_DEFAULT'):
                return False
            session = _session
        session.selected = keys
        session.batches = session.anchor = session.hover = None
        session.prompt(context)
        return True


def _over_controls(context, event):
    # The sidebar can overlap the window region. Let it finish its own clicks
    # while retaining the picker, including repeated normal-direction edits.
    x, y = event.mouse_x, event.mouse_y
    def inside(region):
        return (region.width > 1 and region.height > 1 and region.x <= x < region.x + region.width
                and region.y <= y < region.y + region.height)
    if not inside(context.region):
        return True
    return any(r.type in {'UI', 'TOOLS', 'HEADER', 'TOOL_HEADER'} and inside(r)
               for r in context.area.regions)


def clear_session(*_args):
    global _session
    session, _session = _session, None
    if session is None:
        return
    for name, resource, callback in (
            ('draw handler', session.handle, lambda: bpy.types.SpaceView3D.draw_handler_remove(session.handle, 'WINDOW')),
            ('timer', session.timer, lambda: session.manager.event_timer_remove(session.timer)),
            ('status line', session.workspace, lambda: session.workspace.status_text_set(None))):
        if resource is None:
            continue
        try:
            callback()
        except (ReferenceError, TypeError, ValueError, RuntimeError) as exc:
            logging.getLogger(__name__).warning("Cannot release Vertex Face %s: %s", name, exc)
    session.batches = session.handle = session.timer = None


def _apply_selection(context, bm, keys, domain):
    # These are real BMesh element references only for the lifetime of this commit.
    target = set()
    for fi, vi in keys:
        loop = next(l for l in bm.faces[fi].loops if l.vert.index == vi)
        if domain == 2:
            target.add(loop.face)
        elif domain == 1:
            target.update((loop.edge, loop.link_loop_prev.edge))
        else:
            target.add(loop.vert)
    old_mode = tuple(context.tool_settings.mesh_select_mode)
    new_mode = tuple(i == domain for i in range(3))
    if old_mode != new_mode:
        context.tool_settings.mesh_select_mode = new_mode
    bm.select_history.clear()
    bm.faces.active = None
    for seq in (bm.faces, bm.edges, bm.verts):
        for item in seq:
            item.select = False
    for item in target:
        item.select_set(True)
    bm.select_flush_mode()
    if target:
        active = min(target, key=lambda item: item.index)
        bm.select_history.add(active)
        if domain == 2:
            bm.faces.active = active
    bmesh.update_edit_mesh(context.edit_object.data, loop_triangles=False, destructive=False)

def _handoff(context, event):
    # Follow the effective mesh preset, including user key changes.
    keymap = context.window_manager.keyconfigs.user.keymaps.get('Mesh')
    if not keymap:
        return False
    for item in keymap.keymap_items:
        if (item.active and item.idname == 'axismeld.command' and item.type == event.type and
                item.value in {'PRESS', 'ANY'} and item.key_modifier == 'NONE' and
                getattr(item.properties, 'command', '') in {
                    *mask_menu.TOOLS, 'tool.select', 'transform.move', 'transform.rotate', 'transform.scale'} and
                (item.any or all(getattr(item, mod) in {-1, getattr(event, mod)}
                                 for mod in ('shift', 'ctrl', 'alt', 'oskey')))):
            return True
    return False


class AXISMELD_OT_face_corners(bpy.types.Operator):
    bl_idname = 'axismeld.face_corners'
    bl_label = 'Vertex Face'
    bl_description = 'Pick corners per face. Shift toggles, Ctrl removes'
    bl_options = {'UNDO', 'BLOCKING'}

    convert: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    # Read by the native draw pass only while this precise modal handler is alive.
    display_uid: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    display_scale: FloatProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _session is None and _source(context, allow_object=True) is not None

    def invoke(self, context, _event):
        global _session
        if _session is not None or not _source(context, allow_object=not self.convert):
            return {'CANCELLED'}
        self._entered = None
        try:
            if context.mode == 'OBJECT':
                subject = context.active_object
                if 'FINISHED' not in bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT'):
                    return {'CANCELLED'}
                self._entered = (subject.session_uid, subject.data.session_uid)
                if not _source(context):
                    raise ValueError(_t(context, 'Use one editable mesh', '请使用单个可编辑的网格'))
            self.display_uid = context.edit_object.session_uid
            self.display_scale = FACE_SCALE
            bm, token = _read(context)
            self._live = _session = s = _Session(context, bm, token, self.convert)
            s.handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (s,), 'WINDOW', 'POST_PIXEL')
            s.timer = context.window_manager.event_timer_add(0.15, window=context.window)
            s.prompt(context)
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except (AttributeError, IndexError, ReferenceError, TypeError, ValueError, RuntimeError, ArithmeticError) as exc:
            clear_session()
            self._restore_mode(context)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}

    def _restore_mode(self, context):
        entered, self._entered = getattr(self, '_entered', None), None
        obj = context.edit_object
        if (entered and obj and obj.type == 'MESH' and len(context.objects_in_mode) == 1
                and (obj.session_uid, obj.data.session_uid) == entered and bpy.ops.object.mode_set.poll()):
            bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')

    def cancel(self, context):
        if getattr(self, '_live', None) is _session:
            clear_session()
            self._restore_mode(context)
        if context.area:
            context.area.tag_redraw()

    def _finish(self, context, done=False, handoff=False):
        if done:
            self._entered = None
        self.cancel(context)
        state = {'FINISHED'} if done else {'CANCELLED'}
        if handoff:
            state.add('PASS_THROUGH')
        return state

    def modal(self, context, event):
        try:
            return self._event(context, event)
        except (AttributeError, KeyError, IndexError, ReferenceError, TypeError, ValueError,
                RuntimeError, ArithmeticError, StopIteration) as exc:
            self.report({'WARNING'}, str(exc))
            return self._finish(context)

    def _event(self, context, event):
        s = self._live
        if s is not _session or s.failed or _source(context) != s.source:
            return self._finish(context)
        key = event.type
        if (s.anchor is None and key in {'LEFTMOUSE', 'RIGHTMOUSE', 'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}
                and _over_controls(context, event)):
            if s.hover is not None:
                s.hover = None
                context.area.tag_redraw()
            return {'PASS_THROUGH'}
        if key == 'WINDOW_DEACTIVATE' or (key in {'ESC', 'RIGHTMOUSE'} and
                                          event.value == 'PRESS' and not event.alt):
            return self._finish(context)
        if key == 'TIMER':
            if not timer_advanced(s):
                return {'PASS_THROUGH'}
            _project(context, s)
            return {'PASS_THROUGH'}
        if s.anchor is None and (key in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE',
                                         'TRACKPADPAN', 'TRACKPADZOOM', 'NDOF_MOTION'} or
                                 (event.alt and key in {'LEFTMOUSE', 'RIGHTMOUSE', 'MOUSEMOVE'})):
            return {'PASS_THROUGH'}

        _project(context, s)
        pos = s.pos = (event.mouse_region_x, event.mouse_region_y)
        if key == 'LEFTMOUSE':
            if event.value == 'PRESS':
                s.anchor = pos
                s.mods = event.shift, event.ctrl
            elif event.value == 'RELEASE' and s.anchor is not None:
                _combine(s, _pick(s, pos))
                s.anchor = None
                s.prompt(context)
            return {'RUNNING_MODAL'}
        if key == 'MOUSEMOVE':
            hover = _point(s, pos) if s.anchor is None else None
            if hover != s.hover or s.anchor is not None:
                s.hover = hover
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if s.anchor is not None or event.value != 'PRESS' or event.is_repeat:
            return {'RUNNING_MODAL'}
        handoff = _handoff(context, event)
        if not handoff and (event.ctrl or event.oskey):
            if key in {'Z', 'Y'}:
                return self._finish(context, handoff=True)
            return {'RUNNING_MODAL'}
        if not handoff and key == 'D' and event.alt:
            s.selected.clear()
            s.batches = None
            s.prompt(context)
            return {'RUNNING_MODAL'}
        if not handoff and (event.alt or event.shift):
            return {'RUNNING_MODAL'}

        targets = {'ONE': 0, 'TWO': 1, 'THREE': 2}
        if key in targets or key in {'RET', 'NUMPAD_ENTER'} or handoff:
            if not s.selected and handoff:
                return self._finish(context, handoff=True)
            bm = s.mesh(context)
            domain = _domain(context) if handoff else targets.get(key, _domain(context))
            _apply_selection(context, bm, s.selected, domain)
            return self._finish(context, True, handoff)
        if key == 'A':
            s.selected = set(s.visible)
            s.batches = None
        elif key == 'I' and s.token[-1]:
            hit = _point(s, pos)
            if hit is not None:
                s.sample = corner_colors.sample(s.mesh(context), context.edit_object.data, *hit)
        elif key == 'M' and s.sample is not None:
            same = corner_colors.matching(s.mesh(context), context.edit_object.data, s.sample, 1e-5)
            s.selected = same.intersection(s.visible)
            s.batches = None
        elif key == 'P' and s.sample is not None and s.selected:
            bm, mesh = s.mesh(context), context.edit_object.data
            count = corner_colors.assign(bm, mesh, s.selected, s.sample)
            if count:
                bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
                return self._finish(context, True)
            self.report({'INFO'}, _t(context, 'Selected corners already have this color', '所选面角已是此颜色'))
        else:
            return {'RUNNING_MODAL'}
        s.prompt(context)
        return {'RUNNING_MODAL'}


COMMAND_POLLS = {CONVERT: _can_convert}
classes = (AXISMELD_OT_face_corners,)
