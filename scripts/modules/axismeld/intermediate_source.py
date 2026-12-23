# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-view wire guides for original mesh inputs. No scene visibility changes."""

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty

from . import polygon_display as guides
from .cleanup_selection import _text

_DEFORM = frozenset({
    'ARMATURE', 'CAST', 'CORRECTIVE_SMOOTH', 'CURVE', 'DISPLACE', 'HOOK', 'LAPLACIANDEFORM',
    'LAPLACIANSMOOTH', 'LATTICE', 'MESH_DEFORM', 'SHRINKWRAP', 'SIMPLE_DEFORM', 'SMOOTH',
    'SURFACE_DEFORM', 'WARP', 'WAVE',
})
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, ArithmeticError, MemoryError)
_views = {}
_cache = {}
_handle = None


def _visible(context):
    return (guides.can_draw(context) and context.region_data and not context.region_data.use_clip_planes and
            context.space_data.shading.type != 'RENDERED' and not bpy.app.is_job_running('RENDER'))


def _eligible(context, obj):
    if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.library or obj.data.library or
            obj.display_type == 'BOUNDS' or obj.data.is_editmode or not obj.data.edges or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return False
    mesh = obj.data
    if any(mesh.attributes.get(n) is not None for n in ('.hide_vert', '.hide_edge', '.hide_poly')):
        return False
    keys = mesh.shape_keys
    if keys and (not keys.reference_key or len(keys.reference_key.points) != len(mesh.vertices)):
        return False
    return ((keys and len(keys.key_blocks) > 1) or
            any(m.show_viewport and m.type in _DEFORM for m in obj.modifiers))


def _resolve(records):
    for uid, (mesh_uid, name) in records.items():
        obj = bpy.data.objects.get(name)
        if (obj and obj.session_uid == uid and obj.type == 'MESH' and obj.data.session_uid == mesh_uid):
            yield obj


def _fits(objects):
    return (len(objects) <= 16 and sum(len(o.data.vertices) for o in objects) <= 200_000 and
            sum(len(o.data.edges) for o in objects) <= 300_000)


def _plan(context, show):
    if context.mode != 'OBJECT' or not guides.in_maya(context):
        return None
    selection = tuple(context.selected_objects)
    if not selection:
        return None
    old = _views.get(guides._key(context), {})
    if not show:
        remove = {o.session_uid for o in selection}
        return {uid: value for uid, value in old.items() if uid not in remove} if remove.intersection(old) else None
    if len(selection) > 16 or not _visible(context) or not all(_eligible(context, o) for o in selection):
        return None
    targets = {o.session_uid: o for o in _resolve(old)}
    targets.update((o.session_uid, o) for o in selection)
    if not _fits(targets.values()):
        return None
    new = {uid: (o.data.session_uid, o.name) for uid, o in targets.items()}
    return new if new != old else None


def available(context, show):
    try:
        return _plan(context, show) is not None
    except _ERRORS:
        return False


def _batch(mesh):
    import gpu
    import numpy as np
    from gpu_extras.batch import batch_for_shader
    keys = mesh.shape_keys
    key = (mesh.session_uid, keys.session_uid if keys else 0, len(mesh.vertices), len(mesh.edges))
    if key not in _cache:
        coords = np.empty((len(mesh.vertices), 3), dtype=np.float32)
        indices = np.empty((len(mesh.edges), 2), dtype=np.int32)
        points = keys.reference_key.points if keys else mesh.vertices
        points.foreach_get('co', coords.ravel())
        mesh.edges.foreach_get('vertices', indices.ravel())
        if not np.isfinite(coords).all() or indices.min() < 0 or indices.max() >= len(coords):
            raise ValueError
        shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        batch = batch_for_shader(shader, 'LINES', {'pos': coords[indices.ravel()]})
        if len(_cache) >= 32 or sum(k[3] for k in _cache) + len(indices) > 600_000:
            _cache.clear()
        _cache[key] = shader, batch
    return _cache[key]


def _draw():
    import gpu
    context = bpy.context
    if context.mode != 'OBJECT' or not guides.in_maya(context):
        return
    records = _views.get(guides._key(context))
    graph = context.view_layer.depsgraph
    if not records or not graph or not _visible(context):
        return
    try:
        objects = [o for o in _resolve(records) if _eligible(context, o)]
        if not objects or not _fits(objects):
            return
        batches = [(o.evaluated_get(graph).matrix_world.copy(), *_batch(o.data)) for o in objects]
    except _ERRORS:
        return
    shading = context.space_data.shading
    xray = (shading.show_xray_wireframe if shading.type == 'WIREFRAME' else
            shading.type == 'SOLID' and shading.show_xray)
    depth, mask = gpu.state.depth_test_get(), gpu.state.depth_mask_get()
    try:
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('NONE' if xray else 'LESS_EQUAL')
        with gpu.matrix.push_pop_projection():
            projection = gpu.matrix.get_projection_matrix()
            for i in range(4):
                projection[2][i] -= 0.00001 * projection[3][i]
            gpu.matrix.load_projection_matrix(projection)
            for matrix, shader, batch in batches:
                with gpu.matrix.push_pop():
                    gpu.matrix.multiply_matrix(matrix)
                    shader.bind()
                    shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
                    shader.uniform_float('lineWidth', context.preferences.system.ui_scale * 1.5)
                    shader.uniform_float('color', (0.96, 0.36, 0.92, 1.0))
                    batch.draw(shader)
    finally:
        gpu.state.depth_mask_set(mask)
        gpu.state.depth_test_set(depth)


@persistent
def _invalidate(_scene, graph=None):
    if graph is None:
        _cache.clear()
        return
    if not _views:
        return
    changed = set()
    for update in graph.updates:
        data = update.id.original
        if isinstance(data, bpy.types.Object):
            if update.is_updated_geometry and data.type == 'MESH':
                changed.add(data.data.session_uid)
            for records in _views.values():
                entry = records.get(data.session_uid)
                if entry and entry[1] != data.name:
                    records[data.session_uid] = entry[0], data.name
        elif isinstance(data, (bpy.types.Mesh, bpy.types.Key)):
            changed.add(data.session_uid)
    if changed:
        for key in tuple(_cache):
            if key[0] in changed or key[1] in changed:
                del _cache[key]


def _listen():
    global _handle
    if _views and _handle is None:
        _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_VIEW')
    elif not _views and _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None


@persistent
def _clear(_unused):
    _views.clear()
    _cache.clear()
    _listen()


def _hooks():
    h = bpy.app.handlers
    return ((h.load_pre, _clear), (h.depsgraph_update_post, _invalidate),
            (h.undo_pre, _invalidate), (h.redo_pre, _invalidate))


class OBJECT_OT_axismeld_input_wire(bpy.types.Operator):
    bl_idname = 'object.axismeld_input_wire'
    bl_label = 'Pre-Deform Mesh Wire'
    bl_options = {'INTERNAL'}
    show: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def register(cls):
        for handlers, fn in _hooks():
            if fn not in handlers:
                handlers.append(fn)

    @classmethod
    def unregister(cls):
        _clear(None)
        for handlers, fn in _hooks():
            if fn in handlers:
                handlers.remove(fn)

    def execute(self, context):
        records = _plan(context, self.show)
        if records is None:
            return {'CANCELLED'}
        key = guides._key(context)
        if records:
            _views[key] = records
        else:
            _views.pop(key, None)
        _cache.clear()
        _listen()
        context.area.tag_redraw()
        if self.show:
            self.report({'INFO'}, _text(context, 'Magenta wire shows original mesh or shape key Basis',
                                       '紫红线框显示变形前网格或形态键基准'))
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_input_wire,)
