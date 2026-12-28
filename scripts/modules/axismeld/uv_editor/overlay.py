# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Show cuts from the active UV set in Maya mesh views without editing the mesh."""
import bmesh
import bpy
from bpy.app.handlers import persistent
from bpy.types import SpaceView3D

from . import in_editor, seam_field
from .boundaries import split_edge
from .geometry import mesh_busy, viewport_scope

_handle = None
_shader = None
_cache = {}
_hidden = set()
_live_uv = set()
_live_path = set()
_view_fields = {}


def redraw(fields, context):
    _cache.clear()
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def _key(space):
    return space.id_data.session_uid, space.as_pointer()


def _restore(keep, scenes=()):
    paths = _live_path.difference(scenes)
    if paths:
        for scene in getattr(bpy.data, 'scenes', ()):
            if scene.session_uid in paths:
                scene.tool_settings.use_edge_path_live_unwrap = True
        _live_path.difference_update(paths)
    retired = _hidden - keep
    native_uv = _live_uv - keep
    if not retired and not native_uv:
        return
    # Find spaces by their current owners, including inactive workspaces and
    # editors whose area type changed. Never retain stale screen RNA wrappers.
    # Blender restricts access to data during application shutdown.
    for screen in getattr(bpy.data, 'screens', ()):
        for area in screen.areas:
            for space in area.spaces:
                if space.type == 'VIEW_3D' and _key(space) in retired:
                    space.overlay.show_edge_seams = True
                if space.type == 'IMAGE_EDITOR' and _key(space) in native_uv:
                    space.uv_editor.use_live_unwrap = True
    _hidden.difference_update(retired)
    _live_uv.difference_update(native_uv)


def _sync():
    from .viewport import _active

    ctx = bpy.context
    live, scenes, views = set(), set(), {}
    for window in ctx.window_manager.windows:
        if not window.view_layer.objects.active or window.view_layer.objects.active.mode != 'EDIT':
            continue
        for area in window.screen.areas:
            if area.type != 'VIEW_3D' and area.ui_type != 'UV':
                continue
            with ctx.temp_override(window=window, area=area):
                view = area.type == 'VIEW_3D'
                if ctx.mode != 'EDIT_MESH' or not (_active(ctx) if view else in_editor(ctx)):
                    continue
                space = ctx.space_data
                key = _key(space)
                live.add(key)
                # Both native live solvers read the global mesh seam flags,
                # including during modal transforms. Keep them out of the UV
                # workflow without changing the user's native preferences.
                scenes.add(ctx.scene.session_uid)
                if ctx.tool_settings.use_edge_path_live_unwrap:
                    _live_path.add(ctx.scene.session_uid)
                    ctx.tool_settings.use_edge_path_live_unwrap = False
                if not view:
                    if space.uv_editor.use_live_unwrap:
                        _live_uv.add(key)
                        space.uv_editor.use_live_unwrap = False
                    continue
                # A borderless floating editor can close without invalidating
                # its parent viewport. Reuse the live-unwrap timer to repaint it.
                field = views[key] = seam_field(ctx)
                if _view_fields.get(key, field) != field:
                    _cache.clear()
                    area.tag_redraw()
                if space.overlay.show_edge_seams:
                    _hidden.add(key)
                    space.overlay.show_edge_seams = False
    _view_fields.clear()
    _view_fields.update(views)
    _restore(live, scenes)
    if not live:
        _cache.clear()
    return .25 if views or _hidden or _live_uv or _live_path else None


def edge_color(context):
    themes = context.preferences.themes
    theme = themes[0] if themes else None
    color = getattr(getattr(theme, 'view_3d', None), 'edge_mode_select', (1., .55, 0.))
    return (*color[:3], 1.)


def _cuts(bm, scope):
    layer = bm.loops.layers.uv.active
    if layer is None:
        return
    faces = {f for i, f in enumerate(bm.faces) if i in scope} if scope is not None else None
    for i, e in enumerate(bm.edges):
        if not e.hide and not e.is_boundary and not e.is_wire and all(
                not f.hide and (faces is None or f in faces) for f in e.link_faces) and split_edge(e, layer):
            yield i, tuple(tuple(v.co) for v in e.verts)


def _points(data, scope):
    return [point for _, segment in _cuts(bmesh.from_edit_mesh(data), scope) for point in segment]


def _object_batch(obj):
    from gpu_extras.batch import batch_for_shader

    data = obj.data
    key = 'object_cuts', data.session_uid, data.uv_layers.active_index
    if key not in _cache:
        bm = bmesh.new()
        try:
            bm.from_mesh(data)
            points = [point for _, segment in _cuts(bm, None) for point in segment]
        finally:
            bm.free()
        _cache[key] = (batch_for_shader(_shader, 'LINES', {'pos': points}),) if points else None
    return _cache[key]


def _batch(obj, scope, edge_mode):
    from gpu_extras.batch import batch_for_shader

    data = obj.data
    key = 'cuts', data.session_uid, data.uv_layers.active_index, scope
    bm = bmesh.from_edit_mesh(data)
    size = len(bm.verts), len(bm.edges), len(bm.faces)
    entry = _cache.get(key)
    if entry is None or entry[0] != size:
        # Ordinals follow BMesh iteration order, not potentially dirty .index values.
        cuts = tuple(_cuts(bm, scope))
        entry = _cache[key] = (size, cuts, None, None)
    _, cuts, previous, batches = entry
    if not cuts:
        return None
    if edge_mode:
        bm.edges.ensure_lookup_table()
        mask = bytes(bm.edges[i].select for i, _ in cuts)
    else:
        mask = b''
    if mask != previous:
        groups = ([], [])
        for n, (_, segment) in enumerate(cuts):
            groups[mask[n] if mask else 0].extend(segment)
        batches = tuple(batch_for_shader(_shader, 'LINES', {'pos': points}) if points else None
                        for points in groups)
        _cache[key] = (size, cuts, mask, batches)
    return batches


@persistent
def _dirty(scene, depsgraph):
    if _cache and (depsgraph.id_type_updated('MESH') or depsgraph.id_type_updated('OBJECT')):
        _cache.clear()


def _shade(obj, scope, ctx):
    from .geometry import UVMap
    from .visual import face_colors, triangles

    key = 'shade', obj.data.session_uid, obj.data.uv_layers.active_index, scope
    if key not in _cache:
        m = UVMap(obj, ctx.tool_settings, from_mesh=True, scope=scope)
        colors = face_colors(m, ctx.window_manager.axismeld_uv_fields)
        _cache[key] = triangles(m, colors, world=True)
    return _cache[key]


def _draw():
    global _shader
    import gpu
    from .viewport import _active

    ctx = bpy.context
    if ctx.mode not in {'OBJECT', 'EDIT_MESH'} or not _active(ctx):
        return
    objects = ctx.mode == 'OBJECT'
    fields = ctx.window_manager.axismeld_uv_fields
    if objects and fields.object_uv_borders == 'NONE':
        return
    space = ctx.space_data
    # Blender forbids RNA edits from a draw callback.
    if not objects and not bpy.app.timers.is_registered(_sync):
        resume()
    from .display import shaded_3d
    from .visual import draw_surface
    if objects:
        seams, shade = True, False
    else:
        field = seam_field(ctx)
        _view_fields[_key(space)] = field
        seams = getattr(fields, field)
        shade = shaded_3d(ctx)
    if not space.overlay.show_overlays or not (seams or shade) or mesh_busy(ctx):
        return
    if _shader is None:
        _shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    scope = viewport_scope(ctx)
    edge_mode = tuple(ctx.tool_settings.mesh_select_mode) == (False, True, False)
    colors = ((*fields.border_color, .92), edge_color(ctx))
    if objects:
        from ..context_view import camera_hidden
        targets = ctx.selected_objects if fields.object_uv_borders == 'SELECTED' else ctx.visible_objects
        batches = [(obj, _object_batch(obj), None) for obj in targets
                   if obj.type == 'MESH' and obj.mode == 'OBJECT' and not obj.data.is_editmode and
                   obj.data.uv_layers.active and obj.visible_get(viewport=space) and not camera_hidden(ctx, obj)]
    else:
        batches = [(obj, _batch(obj, scope, edge_mode) if seams else None,
                    _shade(obj, scope, ctx) if shade else None)
                   for obj in ctx.objects_in_mode if obj.type == 'MESH' and obj.data.uv_layers.active
                   and obj.visible_get(viewport=space)]
    if not any(batch or surface for _, batch, surface in batches):
        return
    depth, write, blend = gpu.state.depth_test_get(), gpu.state.depth_mask_get(), gpu.state.blend_get()
    try:
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('LESS_EQUAL')
        gpu.state.blend_set('ALPHA')
        with gpu.matrix.push_pop_projection():
            projection = gpu.matrix.get_projection_matrix()
            projection[2] -= 1.e-5 * projection[3]
            gpu.matrix.load_projection_matrix(projection)
            if shade and fields.active_on_top:
                batches.sort(key=lambda item: item[0] == ctx.edit_object)
            for obj, batch, surface in batches:
                with gpu.matrix.push_pop():
                    gpu.matrix.multiply_matrix(obj.matrix_world)
                    if surface:
                        if fields.active_on_top and obj == ctx.edit_object and len(batches) > 1:
                            gpu.state.depth_test_set('NONE')
                        draw_surface(surface)
                        gpu.state.depth_test_set('LESS_EQUAL')
                    if batch:
                        _shader.bind()
                        _shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
                        _shader.uniform_float('lineWidth', fields.border_width * ctx.preferences.system.ui_scale)
                        for lines, color in zip(batch, colors):
                            if lines:
                                _shader.uniform_float('color', color)
                                lines.draw(_shader)
    finally:
        gpu.state.blend_set(blend)
        gpu.state.depth_mask_set(write)
        gpu.state.depth_test_set(depth)


@persistent
def release(*_):
    # Keep the user's own overlay preference on disk and in native workspaces.
    if bpy.app.timers.is_registered(_sync):
        bpy.app.timers.unregister(_sync)
    _restore(set())
    _view_fields.clear()
    _cache.clear()


@persistent
def resume(*_):
    if bpy.context.preferences.view.use_axismeld_blender_ui:
        return
    if not bpy.app.timers.is_registered(_sync):
        bpy.app.timers.register(_sync)


@persistent
def _history_changed(*_):
    from .display import invalidate_geometry
    _cache.clear()
    invalidate_geometry()


def _handlers():
    h = bpy.app.handlers
    return ((h.depsgraph_update_post, _dirty), (h.load_pre, release),
            (h.undo_post, _history_changed), (h.redo_post, _history_changed),
            (h.save_pre, release), (h.save_post, resume), (h.save_post_fail, resume))


def register():
    global _handle
    if bpy.app.background or _handle is not None:
        return
    _handle = SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_VIEW')
    for handlers, fn in _handlers():
        handlers.append(fn)


def unregister():
    global _handle, _shader
    release()
    if _handle is not None:
        SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    _shader = None
    for handlers, fn in _handlers():
        if fn in handlers:
            handlers.remove(fn)
