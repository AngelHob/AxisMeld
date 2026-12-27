# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Optional overlays for the UV area, with no scene images or material nodes."""
from colorsys import hsv_to_rgb

import bpy
from bpy.types import SpaceImageEditor

from . import can_edit, image_view, in_editor, translate as t
from .drawing import draw
from .geometry import mesh_busy
from .navigation import History

_states = {}
_handlers = []
_history_handle = None
_OVERLAYS = {'checker', 'dim', 'border', 'shell_border', 'stats', 'hud_isolate', 'uv_position',
             'shade', 'wire', 'distortion', 'grid_overlay', 'range_mask'}


def _id(window, area):
    return window.as_pointer(), area.as_pointer(), area.spaces.active.as_pointer()


def state(context):
    return _states.get(_id(context.window, context.area), {})


def observe(context):
    global _history_handle
    settings = _states.setdefault(_id(context.window, context.area), {})
    if 'history' not in settings:
        settings['history'] = History()
        if _history_handle is None:
            _history_handle = SpaceImageEditor.draw_handler_add(_record, (), 'WINDOW', 'POST_PIXEL')
        _sync(context)


def _record():
    context = bpy.context
    history = state(context).get('history')
    if history and in_editor(context):
        history.record(context)


def _stop_observing():
    global _history_handle
    if _history_handle is not None:
        SpaceImageEditor.draw_handler_remove(_history_handle, 'WINDOW')
        _history_handle = None


def invalidate_geometry():
    for settings in _states.values():
        settings.pop('cache', None)


def _dirty(scene, depsgraph):
    if depsgraph.id_type_updated('MESH') or depsgraph.id_type_updated('OBJECT'):
        invalidate_geometry()


def pressed(context, key):
    from . import isolate
    space = context.space_data
    editor = space.uv_editor
    if key in {'unfiltered', 'image_ratio'}:
        return bool(space.image) and image_view.enabled(space, key)
    native = {
        'isolate': isolate.active(context),
        'wire': not editor.show_faces and not editor.show_stretch,
        'shade': editor.show_faces and not editor.show_stretch,
        'distortion': editor.show_stretch,
        'grid': editor.show_grid_over_image if space.image else space.overlay.show_grid_background,
        'pixel_snap': editor.pixel_round_mode != 'DISABLED',
        'show_image': bool(space.image),
        'view_bar': space.show_region_tool_header,
        'toggle_tools': space.show_region_ui,
        'repeat': space.show_repeat,
    }
    return bool(native.get(key, state(context).get(key)))


def _style(context, settings):
    from .overlay import redraw
    f = context.window_manager.axismeld_uv_fields
    uv = context.space_data.uv_editor
    settings['shade'] = uv.show_faces and f.shade_mode != 'NATIVE'
    settings['wire'] = not uv.show_faces and f.wire_tint
    settings['distortion'] = uv.show_stretch and f.distortion_mode != 'ANGLE'
    settings['scene'] = context.scene.session_uid
    if uv.show_stretch:
        uv.display_stretch_type = 'ANGLE' if f.distortion_mode == 'ANGLE' else 'AREA'
        settings.setdefault('previous_opacity', uv.stretch_opacity)
        uv.stretch_opacity = 0. if settings['distortion'] else f.distortion_alpha
    elif 'previous_opacity' in settings:
        uv.stretch_opacity = settings.pop('previous_opacity')
    redraw(f, context)


def shaded_3d(ctx):
    from . import visible_editors
    if ctx.window_manager.axismeld_uv_fields.shade_3d:
        for window, area in visible_editors(ctx):
            item = _states.get(_id(window, area), {})
            if item.get('scene') == ctx.scene.session_uid and item.get('shade') and not item.get('distortion'):
                return True
    return False


def _grid(context, settings):
    f = context.window_manager.axismeld_uv_fields
    editor = context.space_data.uv_editor
    if f.is_property_set('grid_mode'):
        editor.grid_shape_source = f.grid_mode
        editor.tile_grid_shape = f.grid_u, f.grid_v
        if f.grid_mode == 'FIXED':
            steps = f.grid_divisions * f.grid_subdivisions
            editor.custom_grid_subdivisions = steps, steps
    settings['grid_overlay'] = pressed(context, 'grid') and (f.grid_lines or f.grid_numbers)


def apply_settings(context, key):
    # Options that only change a presentation should take effect immediately
    # when the corresponding overlay is visible. Never toggle it off on Apply.
    if key == 'image_range':
        toggle(context, key, 0)
        context.area.tag_redraw()
        return True
    if key not in {'wire', 'shade', 'distortion', 'border', 'stats', 'dim', 'pixel_snap', 'grid',
                   'checker', 'assign_checker'}:
        return False
    settings = _states.setdefault(_id(context.window, context.area), {})
    settings.pop('cache', None)
    if key in {'shade', 'wire', 'distortion'}:
        _style(context, settings)
    elif key == 'grid':
        _grid(context, settings)
    elif key in {'checker', 'assign_checker'}:
        from . import checker
        checker.size_changed(None, context)
        settings['tiles'] = context.window_manager.axismeld_uv_fields.checker_size
    elif key == 'pixel_snap' and pressed(context, key):
        mode = 'CENTER' if context.window_manager.axismeld_uv_fields.pixel_center else 'CORNER'
        context.space_data.uv_editor.pixel_round_mode = mode
    _sync(context)
    context.area.tag_redraw()
    return pressed(context, key)


def _previewable(context):
    return (context.mode == 'OBJECT' and not mesh_busy(context)) or can_edit(context)


def _border_probe(m):
    # Retain only face/corner ordinals and bits, never edit-mode wrappers.
    borders = set(m.borders)
    faces = {l.face for l in borders}
    rows = tuple((i, len(face.loops), tuple((j, bool(m.edge(l)))
                  for j, l in enumerate(face.loops) if l in borders))
                 for i, face in enumerate(m.bm.faces) if face in faces)
    return len(m.bm.faces), m.mesh_selection, rows


def _borders_current(sources, probes, tools):
    import bmesh
    for obj in sources:
        probe = probes.get(obj.data.session_uid)
        if probe is None:
            continue
        count, mesh_selection, rows = probe
        bm = bmesh.from_edit_mesh(obj.data)
        # Match UVMap.edge(), including valid independent UV sides under sync.
        use_mesh = tools.use_uv_select_sync and (
            not bm.uv_select_sync_valid or tools.uv_sticky_select_mode == 'SHARED_VERTEX')
        if len(bm.faces) != count or use_mesh != mesh_selection:
            return False
        bm.faces.ensure_lookup_table()
        for i, size, corners in rows:
            face = bm.faces[i]
            if face.hide or (not tools.use_uv_select_sync and not face.select) or len(face.loops) != size:
                return False
            # Materialize each relevant face once, including large n-gons.
            loops = tuple(face.loops)
            for j, previous in corners:
                loop = loops[j]
                selected = loop.edge.select if use_mesh else loop.uv_select_edge
                if selected != previous:
                    return False
    return True


def _geometry(context, settings, *, checked=None):
    from . import visual
    f = context.window_manager.axismeld_uv_fields
    uv = context.space_data.uv_editor
    tools = context.tool_settings
    sync = tools.use_uv_select_sync
    mode = tuple(tools.mesh_select_mode) if sync else tools.uv_select_mode
    edge_mode = (context.mode == 'EDIT_MESH' and
                 (mode == (False, True, False) if sync else mode == 'EDGE'))
    sources = tuple(visual.objects(context))
    signature = (context.mode, uv.show_faces, uv.show_stretch, sync, mode,
                 tools.uv_sticky_select_mode, tuple(
        (obj.data.session_uid, obj.data.uv_layers.active_index, obj.data.total_face_sel,
         obj.data.total_vert_sel, obj.data.total_edge_sel) for obj in sources))
    cache = settings.get('cache')
    if cache and cache[0] == signature and (
            cache is checked or not cache[1] or _borders_current(sources, cache[1], tools)):
        return cache[2]
    probes = {}
    with visual.preview_maps(context, sources) as meshes:
        result = _overlay_geometry(meshes, uv, f, settings, edge_mode, probes)
    settings['cache'] = (signature, probes, result)
    return result


def _overlay_geometry(meshes, uv, f, settings, edge_mode=False, probes=None):
    from . import visual
    edges, selected_edges, colors = [], [], [[] for _ in range(8)]
    wire, surfaces = [], []
    counts, metrics = visual.statistics(meshes, f) if settings.get('stats') else ((0, 0, 0), {})
    offset = 0
    for m in meshes:
        if settings.get('border') or settings.get('shell_border'):
            if edge_mode and probes is not None:
                probes[m.obj.data.session_uid] = _border_probe(m)
            # Keep the existing shell palette outside edge mode. In edge mode
            # opposite sides of a split mesh edge may have different selection.
            shell_edges = ({l.edge for l in m.loops if m.edge(l)}
                           if settings.get('shell_border') and not edge_mode else set())
            for l in m.borders:
                side = [tuple(m.co(l)), tuple(m.co(l.link_loop_next))]
                selected = edge_mode and m.edge(l)
                (selected_edges if selected else edges).extend(side)
                if settings.get('shell_border') and (selected or l.edge in shell_edges):
                    colors[l.edge.index % len(colors)].extend(side)
        if uv.show_stretch:
            if settings.get('distortion'):
                surfaces.append(visual.triangles(m, visual.face_colors(m, f, distortion=True)))
        elif uv.show_faces and settings.get('shade'):
            surfaces.append(visual.triangles(m, visual.face_colors(m, f, offset=offset)))
            if f.shade_mode == 'MULTI':
                offset += len(m.shells)
        elif settings.get('wire') and not uv.show_faces:
            for sides in m.edges.values():
                if not any(m.edge(l) for l in sides):
                    l = sides[0]
                    wire.extend((tuple(m.co(l)), tuple(m.co(l.link_loop_next))))
    return (edges, selected_edges), colors, counts, metrics, wire, surfaces


def _rect(x, y, w, h):
    return ((x, y), (x + w, y), (x + w, y + h), (x + w, y + h), (x, y + h), (x, y))


def _lines(points, color, width):
    if not points:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader

    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    batch = batch_for_shader(shader, 'LINES', {'pos': points})
    blend = gpu.state.blend_get()
    try:
        gpu.state.blend_set('ALPHA')
        shader.bind()
        shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
        shader.uniform_float('lineWidth', width)
        shader.uniform_float('color', color)
        batch.draw(shader)
    finally:
        gpu.state.blend_set(blend)


def _bounds(context, settings):
    if settings.get('range_mask'):
        return settings['range_mask']
    if context.space_data.show_repeat:
        view = context.region.view2d
        return (*view.region_to_view(0, 0), *view.region_to_view(context.region.width, context.region.height))
    return 0., 0., 1., 1.


def _range_mask(context, bounds):
    # Dim the repeated texture outside the requested window. A trace of the
    # original overlay remains visible so UVs outside it can still be picked.
    view = context.region.view2d
    x, y = view.region_to_view(0, 0)
    u, v = view.region_to_view(context.region.width, context.region.height)
    a, b, c, d = bounds
    a, b, c, d = max(x, a), max(y, b), min(u, c), min(v, d)
    if a >= c or b >= d:
        regions = ((x, y, u - x, v - y),)
    else:
        regions = ((x, y, a - x, v - y), (c, y, u - c, v - y),
                   (a, y, c - a, b - y), (a, d, c - a, v - d))
    draw('TRIS', [p for r in regions for p in _rect(*r)], (.1, .1, .1, .9))


def _overlay(pending):
    pending.clear()
    context = bpy.context
    settings = state(context)
    if not settings or not in_editor(context):
        return
    f = context.window_manager.axismeld_uv_fields
    bounds = _bounds(context, settings)
    if settings.get('range_mask') and context.space_data.image:
        _range_mask(context, bounds)
    if settings.get('checker'):
        from .checker import draw_2d
        draw_2d(settings, f, bounds)
    if settings.get('dim'):
        a, b, c, d = bounds
        draw('TRIS', _rect(a, b, c - a, d - b), (0., 0., 0., .8 * f.image_dim))
    scale = context.preferences.system.ui_scale
    if settings.get('grid_overlay') and f.grid_lines and pressed(context, 'grid'):
        _lines(_major_grid(context, f), (*f.grid_color, f.grid_alpha), 1.6 * scale)
    styles = ('border', 'shell_border', 'shade', 'wire', 'distortion')
    if any(settings.get(k) for k in styles) and _previewable(context):
        from .visual import draw_surface
        (edges, selected_edges), colors, _, _, wire, surfaces = _geometry(context, settings)
        cache = settings['cache']
        for surface in surfaces:
            draw_surface(surface)
        if wire:
            tint = ((*f.object_wire_color, f.object_wire_alpha) if context.mode == 'OBJECT'
                    else (*f.wire_color, f.wire_alpha))
            _lines(wire, tint, 1.3 * scale)
        if settings.get('border'):
            _lines(edges, (*f.border_color, 1.), f.border_width * scale)
        if settings.get('shell_border'):
            for i, segments in enumerate(colors):
                _lines(segments, (*hsv_to_rgb(i / len(colors), .86, 1.), 1.), 3 * scale)
        if settings.get('border') and selected_edges:
            from .overlay import edge_color
            _lines(selected_edges, edge_color(context), f.border_width * scale)
        if cache[1] and settings.get('stats'):
            pending.append((context.region.as_pointer(), cache))


def _intervals(context, f):
    uv = context.region.view2d
    a = uv.region_to_view(0, 0)
    b = uv.region_to_view(context.region.width, context.region.height)
    step = f.grid_divisions if f.grid_mode == 'FIXED' else 1
    for axis in range(2):
        low, high = sorted((a[axis], b[axis]))
        first = max(0, int(low * step))
        end = min((f.grid_v if axis else f.grid_u) * step, int(high * step) + 1)
        if first <= end:
            # Bound the number of grid labels when viewing hundreds of tiles.
            stride = max(1, (end - first) // 25 + 1)
            for i in range(first, end + 1, stride):
                yield axis, i / step


def _major_grid(context, f):
    lines = []
    for axis, value in _intervals(context, f):
        lines.extend(((0, value), (f.grid_u, value)) if axis else ((value, 0), (value, f.grid_v)))
    return lines


def _hud(pending):
    region, checked = pending.pop() if pending else (None, None)
    context = bpy.context
    settings = state(context)
    if not settings or not in_editor(context):
        return
    import blf
    from .isolate import active
    from .navigation import visible_bounds

    scale = context.preferences.system.ui_scale
    f = context.window_manager.axismeld_uv_fields
    left, bottom, right, top = visible_bounds(context)
    rows = []
    if settings.get('hud_isolate'):
        rows.append(t(context, 'Isolate Select On', '隔离选择已开启') if active(context)
                    else t(context, 'Isolate Select Off', '隔离选择已关闭'))
    if settings.get('uv_position'):
        location = settings.get('pointer')
        if location and context.space_data.show_gizmo:
            u, v = context.region.view2d.region_to_view(*location)
            rows.append(f'U {u:.4f}    V {v:.4f}')
        else:
            _, (u, v) = context.space_data.axismeld_uv_pivot_info()
            rows.append(t(context, 'Cursor ', '游标 ') + f'U {u:.4f}    V {v:.4f}')
    if settings.get('stats') and _previewable(context):
        _, _, (_, faces, points), stats, _, _ = _geometry(
            context, settings, checked=checked if region == context.region.as_pointer() else None)
        chosen = stats['selected']
        rows.append(t(context, f'UVs {chosen}/{points}    Faces {faces}', f'UV {chosen}/{points}    面 {faces}'))
        for name, en, zh in (('shells', 'Shells', 'UV 壳'), ('overlap', 'Overlapping', '重叠 UV'),
                             ('reversed', 'Reversed', '翻转 UV')):
            if getattr(f, 'hud_' + name):
                selected, total = stats[name]
                rows.append(f'{t(context, en, zh)}   {selected}/{total}')
        if stats['used'] is not None:
            rows.append(t(context, 'Used Space', '占用率') + f"   ≈ {stats['used']:.2f}%")
    labels = settings.get('checker') and f.checker_labels
    if not rows and not settings.get('grid_overlay') and not labels:
        return
    blf.size(0, round(12 * scale))
    blf.color(0, .96, .96, .96, 1)
    blf.enable(0, blf.SHADOW)
    blf.shadow(0, 3, 0, 0, 0, 1)
    try:
        for i, label in enumerate(rows):
            blf.position(0, left + 12 * scale, top - (22 + i * 17) * scale, 0)
            blf.draw(0, label)
        if settings.get('grid_overlay') and f.grid_numbers and pressed(context, 'grid'):
            blf.size(0, round(10 * scale))
            for axis, value in _intervals(context, f):
                x, y = context.region.view2d.view_to_region(*((0, value) if axis else (value, 0)), clip=False)
                if left <= x <= right and bottom <= y <= top and (value or not axis):
                    blf.position(0, x + 4 * scale, y + 3 * scale, 0)
                    blf.draw(0, f'{value:.3g}')
        if labels:
            _tile_labels(context, settings, f, scale, (left, bottom, right, top))
    finally:
        blf.disable(0, blf.SHADOW)


def _tile_labels(context, settings, f, scale, visible):
    import blf
    from math import ceil, floor

    left, bottom, right, top = visible
    view = context.region.view2d
    a, b, c, d = _bounds(context, settings)
    count = settings.get('tiles', f.checker_size)
    u, v = view.region_to_view(left, bottom)
    x, y = view.region_to_view(right, top)
    if (x - u) * count * 31 * scale > right - left or (y - v) * count * 17 * scale > top - bottom:
        return
    blf.size(0, round(11 * scale))
    blf.color(0, *f.checker_ink, 1.)
    for i in range(floor(max(u, a) * count), ceil(min(x, c) * count)):
        for j in range(floor(max(v, b) * count), ceil(min(y, d) * count)):
            px, py = view.view_to_region((i + .5) / count, (j + .5) / count, clip=False)
            label = f'{i % count + 1},{j % count + 1}'
            width, height = blf.dimensions(0, label)
            blf.position(0, px - width / 2, py - height / 2, 0)
            blf.draw(0, label)


class AXISMELD_GT_uv_pointer(bpy.types.Gizmo):
    bl_idname = 'AXISMELD_GT_uv_pointer'
    bl_label = 'UV Position'

    def draw(self, context):
        pass

    def test_select(self, context, location):
        # Observe coordinates without capturing a button, timer or modal event.
        settings = state(context)
        point = tuple(location)
        if settings.get('uv_position') and point != settings.get('pointer'):
            settings['pointer'] = point
            context.region.tag_redraw()
        return -1


class AXISMELD_GGT_uv_pointer(bpy.types.GizmoGroup):
    bl_idname = 'AXISMELD_GGT_uv_pointer'
    bl_label = 'UV Position'
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'WINDOW'
    bl_options = {'PERSISTENT'}

    @classmethod
    def poll(cls, context):
        return bool(state(context).get('uv_position') and in_editor(context))

    def setup(self, context):
        self.gizmos.new('AXISMELD_GT_uv_pointer')


def _prune():
    # The last editor can close without another draw or command. Do not leave
    # the global draw and depsgraph callbacks running for a closed window.
    _sync(bpy.context, from_timer=True)
    return 1. if _states else None


def _restore_style(space, settings):
    if 'previous_opacity' in settings:
        space.uv_editor.stretch_opacity = settings.pop('previous_opacity')


def _styles():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'IMAGE_EDITOR':
                settings = _states.get(_id(window, area), {})
                if 'previous_opacity' in settings:
                    yield area.spaces.active.uv_editor, settings


def _before_save(*_):
    # The custom area heatmap hides the native overlay for this session only.
    for editor, settings in _styles():
        settings.setdefault('session_opacity', editor.stretch_opacity)
        editor.stretch_opacity = settings['previous_opacity']


def _after_save(*_):
    for editor, settings in _styles():
        if 'session_opacity' in settings:
            editor.stretch_opacity = settings.pop('session_opacity')


def _save_hooks(enable):
    for group, fn in ((bpy.app.handlers.save_pre, _before_save), (bpy.app.handlers.save_post, _after_save),
                      (bpy.app.handlers.save_post_fail, _after_save)):
        if enable and fn not in group:
            group.append(fn)
        elif not enable and fn in group:
            group.remove(fn)


def _unlink(settings):
    if 'assign_checker' in settings:
        from . import checker
        checker.detach(settings.pop('assign_checker'))
        settings['checker'] = settings.pop('previous_checker', False)


def _sync(context, *, from_timer=False):
    live = {_id(w, a): a for w in context.window_manager.windows
            for a in w.screen.areas if a.type == 'IMAGE_EDITOR'}
    for key in tuple(_states):
        if key in live and (live[key].ui_type != 'UV' or context.preferences.view.use_axismeld_blender_ui):
            _restore_style(live[key].spaces.active, _states[key])
            _unlink(_states.pop(key))
            continue
        keep = _OVERLAYS | {'image', 'tiles', 'history', 'shelf', 'shelf_items'}
        if key not in live or ('previous_opacity' not in _states[key] and not any(_states[key].get(k) for k in keep)):
            _unlink(_states.pop(key))
    _save_hooks(any('previous_opacity' in settings for settings in _states.values()))
    image_view.prune({token[2] for token in _states})
    if not any('history' in s for s in _states.values()):
        _stop_observing()
    if not _states:
        clear(from_timer=from_timer)
        return
    if not bpy.app.timers.is_registered(_prune):
        bpy.app.timers.register(_prune, first_interval=1.)
    enabled = any(any(s.get(k) for k in _OVERLAYS) for s in _states.values())
    if enabled and not _handlers:
        # POST_VIEW runs inside this region's draw, followed synchronously by
        # POST_PIXEL. The two handles own the slot. Never reuse it on a new draw.
        pending = []
        for callback, phase in ((_overlay, 'POST_VIEW'), (_hud, 'POST_PIXEL')):
            _handlers.append(SpaceImageEditor.draw_handler_add(callback, (pending,), 'WINDOW', phase))
        bpy.app.handlers.depsgraph_update_post.append(_dirty)
    elif not enabled:
        _remove_handlers()
    if clear not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(clear)


def _remove_handlers():
    while _handlers:
        SpaceImageEditor.draw_handler_remove(_handlers.pop(), 'WINDOW')
    if _dirty in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_dirty)


def clear(*_args, from_timer=False):
    if not from_timer and bpy.app.timers.is_registered(_prune):
        bpy.app.timers.unregister(_prune)
    _remove_handlers()
    _stop_observing()
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'IMAGE_EDITOR':
                _restore_style(area.spaces.active, _states.get(_id(window, area), {}))
    _save_hooks(False)
    for settings in _states.values():
        _unlink(settings)
    image_view.clear()
    _states.clear()
    if clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(clear)


def dim_changed(fields, context):
    if in_editor(context):
        settings = _states.setdefault(_id(context.window, context.area), {})
        settings['dim'] = fields.image_dim > 0
        _sync(context)
        context.area.tag_redraw()


def toggle(context, key, value):
    space = context.space_data
    token = _id(context.window, context.area)
    settings = _states.setdefault(token, {})
    if key in {'wire', 'shade', 'distortion', 'grid'}:
        editor = space.uv_editor
        if key == 'grid':
            if space.image:
                editor.show_grid_over_image = not editor.show_grid_over_image
            else:
                space.overlay.show_grid_background = not space.overlay.show_grid_background
            _grid(context, settings)
        else:
            editor.show_uv = True
            if key == 'distortion':
                editor.show_stretch = not editor.show_stretch
            else:
                editor.show_faces = key == 'shade'
                editor.show_stretch = False
            _style(context, settings)
        settings.pop('cache', None)
    elif key == 'assign_checker':
        if settings.get(key):
            _unlink(settings)
        else:
            from . import checker
            try:
                checker.attach(context, token)
            except ValueError:
                _sync(context)
                raise
            settings['previous_checker'] = settings.get('checker', False)
            settings['checker'], settings[key] = True, token
            settings.setdefault('tiles', context.window_manager.axismeld_uv_fields.checker_size)
    elif key in _OVERLAYS:
        if key == 'checker' and settings.get('assign_checker'):
            _unlink(settings)
            settings['checker'] = True
        settings[key] = not settings.get(key, False)
        if key == 'checker' and settings[key]:
            settings.setdefault('tiles', context.window_manager.axismeld_uv_fields.checker_size)
        settings.pop('cache', None)
    elif key in {'checker_more', 'checker_less'}:
        if not settings.get('checker'):
            return {'CANCELLED'}
        count = settings.get('tiles', 16)
        settings['tiles'] = min(256, count * 2) if key == 'checker_more' else max(2, count // 2)
        context.window_manager.axismeld_uv_fields.checker_size = settings['tiles']
    elif key in {'image_ratio', 'unfiltered'}:
        image_view.toggle(context, key)
        observe(context)
    elif key == 'show_texture':
        from . import sets
        image = next((i for obj in sets.objects(context) for _, _, i, _ in sets.texture_links(obj)
                      if i.session_uid == value), None)
        if image is None:
            raise ValueError(t(context, 'Texture is no longer available', '纹理已不可用'))
        image_view.assign(space, image)
        settings.pop('image', None)
    elif key == 'image_range':
        fields = context.window_manager.axismeld_uv_fields
        if fields.image_range == 'UNIT':
            settings.pop('range_mask', None)
            space.show_repeat = False
        else:
            if fields.image_range == 'GRID':
                settings['range_mask'] = (0., 0., *space.uv_editor.tile_grid_shape)
            else:
                settings['range_mask'] = fields.image_u[0], fields.image_v[0], fields.image_u[1], fields.image_v[1]
            space.show_repeat = True
    elif key == 'show_image':
        if space.image:
            image_view.release(space)
            settings['image'] = space.image.session_uid
            space.image = None
        else:
            image = next((i for i in bpy.data.images if i.session_uid == settings.get('image')), None)
            if image is None:
                raise ValueError(t(context, 'Choose a texture in Textures first', '请先从纹理菜单中选择图像'))
            space.image = image
            settings.pop('image', None)
    elif key == 'shelf':
        settings['shelf'] = not settings.get('shelf')
    elif key == 'repeat':
        settings.pop('range_mask', None)
        space.show_repeat = not space.show_repeat
    elif key in {'rgb', 'rgba', 'alpha', 'image_channel'}:
        channels = {'rgb': 'COLOR', 'rgba': 'COLOR_ALPHA', 'alpha': 'ALPHA'}
        channel = channels.get(key)
        if channel is None:
            cycle = tuple(channels.values())
            current = space.display_channels
            channel = cycle[(cycle.index(current) + 1) % 3] if current in cycle else cycle[0]
        try:
            space.display_channels = channel
        except TypeError:
            raise ValueError(t(context, 'This image lacks the requested channel', '图像不包含该通道')) from None
    elif key == 'reset_ui':
        _unlink(settings)
        image_view.release(space)
        if settings.get('range_mask'):
            space.show_repeat = False
        fields = context.window_manager.axismeld_uv_fields
        fields.value_presets.clear()
        for prop in fields.bl_rna.properties.keys():
            if prop != 'rna_type' and fields.is_property_set(prop):
                fields.property_unset(prop)
        if not space.image and 'image' in settings:
            space.image = next((i for i in bpy.data.images if i.session_uid == settings['image']), None)
        space.show_region_tool_header = True
        space.uv_editor.show_stretch = False
        space.uv_editor.show_faces = False
        _style(context, settings)
        _states.pop(token, None)
    _sync(context)
    return {'FINISHED'}


VIEWS = dict.fromkeys((_OVERLAYS - {'grid_overlay', 'range_mask'}) | {
    'grid', 'shelf', 'assign_checker', 'checker_more', 'checker_less', 'reset_ui', 'repeat', 'show_image',
    'image_channel', 'rgb', 'rgba', 'alpha', 'show_texture', 'image_ratio', 'image_range', 'unfiltered',
}, toggle)
