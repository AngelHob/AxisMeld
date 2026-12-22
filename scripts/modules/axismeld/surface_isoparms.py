# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Trim-aware secondary lines on the bundled CAD kernel's own displayed surfaces."""
import logging
from math import isfinite
from time import monotonic

from . import cad_hotbox

# Bound both total GPU storage and work per redraw. Never traverse a scene from draw().
_MAX_BODIES = 128
_MAX_FACES = 32
_MAX_VERTS = 8192
_bodies = {}
_settle_until = {}
_warned = set()


def _segments(pkg, obj):
    if not cad_hotbox.valid_body(obj):
        return []
    body = pkg.store.get_brep(obj)
    count = body.face_count()
    if not 0 < count <= _MAX_FACES:
        return []
    lines = []
    slices = (0.25, 0.5, 0.75) if count <= 4 else (0.5,)
    for face in body.faces():
        surf = face.surface()
        (u0, v0), (u1, v1) = face.uv_domain()
        if not all(map(isfinite, (u0, v0, u1, v1))) or u1 <= u0 or v1 <= v0:
            continue
        for t in slices:
            for fixed, low, high, along_u in ((u0 + t * (u1 - u0), v0, v1, False),
                                               (v0 + t * (v1 - v0), u0, u1, True)):
                for run in pkg.draw._iso_runs(face, surf, fixed, low, high, along_u, 48):
                    if len(lines) + 2 * (len(run) - 1) > _MAX_VERTS:
                        return lines
                    for a, b in zip(run, run[1:]):
                        if all(map(isfinite, a)) and all(map(isfinite, b)):
                            lines.extend((a, b))
    return lines


def _drop(uid):
    _bodies.pop(uid, None)
    _settle_until.pop(uid, None)


def _track(obj, geometry=False):
    uid = obj.session_uid
    if obj.type != 'MESH' or 'nproto_brep' not in obj or not obj.data:
        _drop(uid)
        return
    old = _bodies.get(uid)
    if old is None and len(_bodies) >= _MAX_BODIES:
        return
    stamp = (obj.get('nproto_rev'), obj.data.session_uid)
    if geometry or old is None or old[1] != stamp:
        _bodies[uid] = obj, stamp, None
        # During CV drags the kernel publishes revisions faster than the user
        # needs guide refreshes. Draw the latest settled state only.
        _settle_until[uid] = monotonic() + .08


def _reset(*_):
    import bpy
    _bodies.clear()
    _settle_until.clear()
    for obj in bpy.data.objects:
        _track(obj)
        if len(_bodies) == _MAX_BODIES:
            break


def _updates(scene, depsgraph):
    import bpy
    if depsgraph.mode != 'VIEWPORT' or not (depsgraph.id_type_updated('OBJECT') or
                                            depsgraph.id_type_updated('MESH')):
        return
    meshes = set()
    for update in depsgraph.updates:
        if isinstance(update.id, bpy.types.Object):
            _track(update.id.original, update.is_updated_geometry)
        elif update.is_updated_geometry and isinstance(update.id, bpy.types.Mesh):
            meshes.add(update.id.original.session_uid)
    if meshes:
        for uid, (obj, stamp, _) in tuple(_bodies.items()):
            if stamp[1] in meshes:
                try:
                    _track(obj, geometry=True)
                except ReferenceError:
                    _drop(uid)


def _draw(context, pkg, shader):
    import gpu
    from gpu_extras.batch import batch_for_shader

    space, layer = context.space_data, context.view_layer
    shader.bind()
    shader.uniform_float('viewportSize', (context.region.width, context.region.height))
    shader.uniform_float('lineWidth', 1.25)
    built = 0
    for uid, (obj, stamp, batch) in tuple(_bodies.items()):
        stage = 'visibility'
        try:
            if obj.type != 'MESH' or 'nproto_brep' not in obj or not obj.users:
                _drop(uid)
                continue
            if (obj.mode != 'OBJECT' or obj.display_type == 'BOUNDS' or
                    not obj.visible_get(view_layer=layer, viewport=space) or
                    any(mod.show_viewport for mod in obj.modifiers) or pkg.store.waits(obj)):
                continue
            if stamp != (obj.get('nproto_rev'), obj.data.session_uid):
                _track(obj)
                context.area.tag_redraw()
                continue
            if batch is None:
                if built >= 2 or monotonic() < _settle_until.get(uid, 0.0):
                    context.area.tag_redraw()
                    continue
                built += 1
                stage = 'sampling'
                coords = _segments(pkg, obj)
                stage = 'batch'
                batch = batch_for_shader(shader, 'LINES', {'pos': coords}) if coords else False
                _bodies[uid] = obj, stamp, batch
            if batch:
                stage = 'draw'
                selected = obj.select_get(view_layer=layer)
                color = (0.04, 0.88, 0.67, 1.0) if selected else (0.008, 0.115, 0.14, 1.0)
                shader.uniform_float('color', color)
                with gpu.matrix.push_pop():
                    gpu.matrix.multiply_matrix(obj.matrix_world)
                    batch.draw(shader)
        except ReferenceError:
            _drop(uid)
        except (AttributeError, TypeError, RuntimeError, ValueError, ArithmeticError, LookupError) as exc:
            _bodies[uid] = obj, stamp, False
            # One failing shader or kernel may affect many objects and revisions at once.
            key = stage, type(exc)
            if key not in _warned:
                _warned.add(key)
                logging.getLogger(__name__).warning(
                    "CAD isoparms %s failed on object UID %s (%s): %s",
                    stage, uid, type(exc).__name__, ' '.join(str(exc).split())[:160])


def draw(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    if not _bodies or not is_maya_panel(context):
        return
    import bpy
    import gpu
    space = context.space_data
    if (not space.overlay.show_overlays or
            not getattr(space.overlay, 'show_surface_isoparms', False) or
            not space.show_object_viewport_mesh or not context.region_data or context.region_data.use_clip_planes or
            space.axismeld_isolate_session or bpy.app.is_job_running('RENDER')):
        return
    pkg = cad_hotbox.kernel()
    if not pkg:
        return
    blend, depth, mask = gpu.state.blend_get(), gpu.state.depth_test_get(), gpu.state.depth_mask_get()
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('LESS_EQUAL')
        gpu.state.depth_mask_set(False)
        with gpu.matrix.push_pop_projection():
            projection = gpu.matrix.get_projection_matrix()
            for i in range(4):
                projection[2][i] -= 0.000002 * projection[3][i]
            gpu.matrix.load_projection_matrix(projection)
            _draw(context, pkg, gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR'))
    finally:
        gpu.state.depth_mask_set(mask)
        gpu.state.depth_test_set(depth)
        gpu.state.blend_set(blend)


def register(stack):
    import bpy
    from bpy.app.handlers import persistent
    handlers = bpy.app.handlers
    stack.callback(_warned.clear)
    stack.callback(_bodies.clear)
    stack.callback(_settle_until.clear)
    for group, fn in ((handlers.load_post, _reset), (handlers.undo_post, _reset),
                      (handlers.redo_post, _reset), (handlers.depsgraph_update_post, _updates)):
        group.append(persistent(fn))
        stack.callback(group.remove, fn)
    _reset()
