# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A viewport-local UV check, never an edit to the user's materials or image slots."""
import bmesh
import bpy
from bpy.types import SpaceView3D

from . import translate as t
from .geometry import mesh_busy, viewport_scope

_views = {}
_handle = None
_shader = None


def _key(window, region):
    return window.as_pointer(), region.as_pointer()


def active(source, obj):
    return bool(source and obj and _views.get(_key(source.window, source.region), {}).get('object') == obj.session_uid)


def _create_shader():
    import gpu

    surface = gpu.types.GPUStageInterfaceInfo('uv_check_surface')
    surface.smooth('VEC2', 'uv')
    info = gpu.types.GPUShaderCreateInfo()
    info.push_constant('MAT4', 'matrix')
    info.push_constant('FLOAT', 'tiles')
    info.vertex_in(0, 'VEC3', 'position')
    info.vertex_in(1, 'VEC2', 'corner')
    info.vertex_out(surface)
    info.fragment_out(0, 'VEC4', 'color')
    info.vertex_source("""
        void main() {
            uv = corner;
            gl_Position = matrix * vec4(position, 1.0);
            gl_Position.z -= 0.00001 * gl_Position.w;
        }
    """)
    info.fragment_source("""
        void main() {
            vec2 cell = floor(uv * tiles);
            float v = mod(cell.x + cell.y, 2.0);
            float fade = smoothstep(0.35, 1.0, length(fwidth(uv) * tiles));
            color = vec4(vec3(mix(0.14 + 0.7 * v, 0.49, fade)), 0.84);
        }
    """)
    return gpu.shader.create_from_info(info)


def _batch(mesh, scope):
    from gpu_extras.batch import batch_for_shader

    if mesh.is_editmode:
        bm = bmesh.from_edit_mesh(mesh)
        layer = bm.loops.layers.uv.active
        visible = {f for i, f in enumerate(bm.faces) if not f.hide and (scope is None or i in scope)}
        loops = [l for tri in bm.calc_loop_triangles() if tri[0].face in visible for l in tri]
        points = [l.vert.co for l in loops]
        coords = [l[layer].uv for l in loops]
    else:
        layer = mesh.uv_layers.active.uv
        loops = [index for tri in mesh.loop_triangles for index in tri.loops]
        points = [mesh.vertices[mesh.loops[i].vertex_index].co for i in loops]
        coords = [layer[i].vector for i in loops]
    if points:
        return batch_for_shader(_shader, 'TRIS', {'position': points, 'corner': coords})
    return None


def _dirty(scene, depsgraph):
    for update in depsgraph.updates:
        if isinstance(update.id, bpy.types.Mesh):
            for data in _views.values():
                if data['mesh'] == update.id.original.session_uid:
                    data.pop('batch', None)


def _draw():
    import gpu
    from .viewport import _active

    context = bpy.context
    item = _views.get(_key(context.window, context.region))
    if not item or not _active(context):
        return
    obj = context.active_object
    if (not obj or obj.session_uid != item['object'] or obj.type != 'MESH' or
            obj.data.session_uid != item['mesh'] or not obj.data.uv_layers.active or
            not obj.visible_get(viewport=context.space_data) or context.mode not in {'OBJECT', 'EDIT_MESH'}):
        return
    if obj.data.is_editmode and mesh_busy(context):
        return
    scope = viewport_scope(context) if obj.data.is_editmode else None
    state = obj.mode, obj.data.uv_layers.active_index, scope
    if 'batch' not in item or item.get('state') != state:
        item['batch'], item['state'] = _batch(obj.data, scope), state
    if not item['batch']:
        return
    blend, depth = gpu.state.blend_get(), gpu.state.depth_test_get()
    mask = gpu.state.depth_mask_get()
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('LESS_EQUAL')
        gpu.state.depth_mask_set(False)
        _shader.bind()
        _shader.uniform_float('matrix', context.region_data.perspective_matrix @ obj.matrix_world)
        _shader.uniform_float('tiles', float(context.window_manager.axismeld_uv_fields.checker_size))
        item['batch'].draw(_shader)
    finally:
        gpu.state.depth_mask_set(mask)
        gpu.state.depth_test_set(depth)
        gpu.state.blend_set(blend)


def size_changed(fields, context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D' and any(_key(window, r) in _views for r in area.regions):
                area.tag_redraw()


def _prune():
    wm = bpy.context.window_manager
    live = {_key(w, r): (w.view_layer.objects.active, a) for w in wm.windows
            for a in w.screen.areas if a.type == 'VIEW_3D' for r in a.regions if r.type == 'WINDOW'}
    for key, item in list(_views.items()):
        obj, area = live.get(key, (None, None))
        if (not obj or obj.session_uid != item['object'] or obj.type != 'MESH' or
                obj.data.session_uid != item['mesh'] or not obj.data.uv_layers.active or
                bpy.context.preferences.view.use_axismeld_blender_ui):
            _views.pop(key)
            if area:
                area.tag_redraw()
    if _views:
        return 1.
    clear(from_timer=True)


def clear(*_args, from_timer=False):
    global _shader, _handle
    if _handle is not None:
        SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    if not from_timer and bpy.app.timers.is_registered(_prune):
        bpy.app.timers.unregister(_prune)
    for handlers, fn in ((bpy.app.handlers.load_pre, clear), (bpy.app.handlers.depsgraph_update_post, _dirty)):
        if fn in handlers:
            handlers.remove(fn)
    _views.clear()
    _shader = None


def toggle(context):
    global _handle, _shader
    key = _key(context.window, context.region)
    obj = context.active_object
    old = _views.pop(key, None)
    if old and old['object'] == obj.session_uid:
        if not _views:
            clear()
    else:
        if bpy.app.background:
            raise ValueError(t(context, 'Use a visible 3D viewport', '需要可见的 3D 视口'))
        if _handle is None:
            _shader = _create_shader()
            _handle = SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_VIEW')
            bpy.app.handlers.load_pre.append(clear)
            bpy.app.handlers.depsgraph_update_post.append(_dirty)
            bpy.app.timers.register(_prune, first_interval=1.)
        _views[key] = {'object': obj.session_uid, 'mesh': obj.data.session_uid}
    context.area.tag_redraw()
    return {'FINISHED'}
