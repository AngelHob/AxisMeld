# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Viewport-only base cage guides for managed subdivision previews."""

from array import array
from itertools import chain

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty

from . import polygon_display as guides
from . import context_view, smooth_display, subdiv_smoothness
from .modeling_mesh import SUBDIV_COMPONENTS

_flags = {}
_cache = {}
_handle = None


def _target(context):
    if not guides.in_maya(context):
        return None
    target = subdiv_smoothness._target(context)
    if not target:
        return None
    obj, mod = target
    key = (*guides._key(context), obj.session_uid, obj.data.session_uid, mod.name, mod.persistent_uid)
    return key, obj, mod


def _visible(context, obj, mod):
    space, render = context.space_data, context.scene.render
    return (guides.can_draw(context) and space.shading.type != 'RENDERED' and
            context.region_data and not context.region_data.use_clip_planes and
            obj.display_type != 'BOUNDS' and not obj.data.shape_keys and
            not context_view.camera_hidden(context, obj) and
            not (render.use_simplify and render.simplify_subdivision == 0) and mod.show_viewport and
            (mod.show_on_cage if context.mode == 'EDIT_MESH' else smooth_display._fits(obj.data, mod.levels)))


def _allowed(context, part):
    target = _target(context)
    return bool(target and (part in _flags.get(target[0], ()) or _visible(context, *target[1:])))


def state(context, key):
    target = _target(context) if key in SUBDIV_COMPONENTS else None
    if target:
        return 'checkbox', SUBDIV_COMPONENTS[key][0] in _flags.get(target[0], ())
    return None


def _batches(mesh, flags, edit, level):
    if edit and not smooth_display._fits_edit(mesh, level):
        return ()
    names = {'POINTS': 'vertex_dots', 'EDGES': 'soft_hard_edges', 'CENTERS': 'face_centers'}
    options = {names[flag] for flag in flags}
    # Unlike polygon_display, always read the original mesh. Its edit-mode
    # guide generator already filters hidden edges but omits points and centers.
    parts = guides._batches(mesh, options, 0, edit, None)
    result = [('soft_edges' if kind == 'hard_edges' else kind, dots, shader, batch)
              for kind, dots, shader, batch in parts]
    if edit and flags.intersection({'POINTS', 'CENTERS'}):
        import bmesh
        import gpu
        import numpy as np
        from gpu_extras.batch import batch_for_shader

        bm = bmesh.from_edit_mesh(mesh)
        for flag in ('POINTS', 'CENTERS'):
            if flag not in flags:
                continue
            coords = array('f')
            if flag == 'POINTS':
                for v in bm.verts:
                    if not v.hide:
                        coords.extend(v.co)
            else:
                for face in bm.faces:
                    if not face.hide:
                        coords.extend(face.calc_center_median())
            if coords:
                positions = np.frombuffer(coords, dtype=np.float32).reshape((-1, 3))
                if not np.isfinite(positions).all():
                    return ()
                shader = gpu.shader.from_builtin('POINT_UNIFORM_COLOR')
                batch = batch_for_shader(shader, 'POINTS', {'pos': positions})
                result.append((names[flag], True, shader, batch))
    return result


# Only immutable identifiers survive an undo step. Keep GPU batches separate from
# the per-view manual toggles, so additional views reuse the same local coordinates.
_cages = {}
_active_cages = set()
_lines = {}
_budget = 64 * 1024 * 1024
_owner = object()


def _remember(obj):
    uid = obj.session_uid
    _cages[uid] = obj.name
    mod = obj.modifiers[0] if len(obj.modifiers) == 1 else None
    if mod and mod.type == 'SUBSURF' and mod.show_viewport and not mod.show_on_cage:
        _active_cages.add(uid)
    else:
        _active_cages.discard(uid)
        _lines.pop(uid, None)


def watch_cages(objects):
    """Called once after a successful Cage + Smooth operation."""
    first = not _cages
    for obj in objects:
        _remember(obj)
    if first and _cages:
        bpy.msgbus.subscribe_rna(key=(bpy.types.Object, 'name'), owner=_owner, args=(), notify=_names)
    _listen()


@persistent
def _names(_unused=None):
    # Reconcile even swapped names and restored objects outside the draw callback.
    if not _cages:
        return
    _active_cages.clear()
    for obj in bpy.data.objects:
        if obj.session_uid in _cages:
            _remember(obj)
    for uid in _lines.keys() - _active_cages:
        del _lines[uid]


def _manual(context):
    if not _flags:
        return None
    target = _target(context)
    if not target:
        return None
    key, obj, mod = target
    flags = _flags.get(key)
    if not flags or not _visible(context, obj, mod):
        return None
    token = (obj.mode, mod.levels, flags)
    if key not in _cache or _cache[key][0] != token:
        if len(_cache) >= 4:
            _cache.clear()
        try:
            batches = _batches(obj.data, flags, obj.mode == 'EDIT', mod.levels)
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError):
            _cache.pop(key, None)
            return None
        _cache[key] = token, batches
    return obj, flags, _cache[key][1]


def _items(context):
    manual = _manual(context)
    skip = None
    if manual:
        obj, flags, batches = manual
        if batches:
            yield obj, batches
            if 'EDGES' in flags:
                skip = obj.session_uid
    if context.mode != 'OBJECT' or not _active_cages:
        return

    # Resolve all visible members before eviction, so a large selection does
    # not evict its own later cages and rebuild every batch on every redraw.
    visible = {}
    for uid in tuple(_active_cages):
        if uid == skip:
            continue
        obj = bpy.data.objects.get((_cages[uid], None))
        if not obj or obj.session_uid != uid:
            _active_cages.discard(uid)
            _lines.pop(uid, None)
            continue
        if obj.mode != 'OBJECT':
            continue
        member = smooth_display._member(context, obj)
        mod = member[1] if member else None
        if mod and not mod.show_on_cage and _visible(context, obj, mod):
            visible[uid] = obj, mod

    unused = _lines.keys() - visible.keys()
    used = sum(entry[1] for entry in _lines.values())
    for uid, (obj, mod) in visible.items():
        mesh = obj.data
        token = mesh.session_uid, len(mesh.vertices), len(mesh.edges)
        saved = _lines.get(uid)
        if saved and saved[0] == token:
            batches = saved[2]
        else:
            if saved:
                used -= _lines.pop(uid)[1]
            try:
                batches = _batches(mesh, {'EDGES'}, False, mod.levels)
            except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError):
                continue
            cost = 8192 + 24 * token[1] + 8 * token[2]
            while used + cost > _budget and unused:
                used -= _lines.pop(unused.pop())[1]
            if used + cost <= _budget:
                _lines[uid] = token, cost, batches
                used += cost
        if batches:
            yield obj, batches


def _draw():
    import gpu

    context = bpy.context
    if (not context.region_data or not guides.in_maya(context) or not guides.can_draw(context) or
            context.region_data.use_clip_planes or context.space_data.shading.type == 'RENDERED' or
            bpy.app.is_job_running('RENDER')):
        return
    graph = context.view_layer.depsgraph
    if not graph:
        return
    items = _items(context)
    first = next(items, None)
    if first is None:
        return
    shading = context.space_data.shading
    xray = (shading.show_xray_wireframe if shading.type == 'WIREFRAME' else
            shading.type == 'SOLID' and shading.show_xray)
    blend, depth, mask = gpu.state.blend_get(), gpu.state.depth_test_get(), gpu.state.depth_mask_get()
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('NONE' if xray else 'LESS_EQUAL')
        with gpu.matrix.push_pop_projection():
            projection = gpu.matrix.get_projection_matrix()
            for i in range(4):
                projection[2][i] -= 0.00001 * projection[3][i]
            gpu.matrix.load_projection_matrix(projection)
            for obj, batches in chain((first,), items):
                guides._draw_batch(context, obj.evaluated_get(graph), batches)
    finally:
        gpu.state.depth_mask_set(mask)
        gpu.state.depth_test_set(depth)
        gpu.state.blend_set(blend)


@persistent
def _invalidate(_scene, graph=None):
    if not _cache and not _cages:
        return
    if graph is None:
        _cache.clear()
        _lines.clear()
        return
    changed = set()
    geometry = set()
    for update in graph.updates:
        original = update.id.original
        uid = original.session_uid
        if _cache:
            changed.add(uid)
        if uid in _cages and isinstance(original, bpy.types.Object):
            _remember(original)
        if _lines and update.is_updated_geometry:
            geometry.add(uid)
    if geometry:
        for uid, (token, _, _) in tuple(_lines.items()):
            if uid in geometry or token[0] in geometry:
                del _lines[uid]
    for key in tuple(_cache):
        if not changed.isdisjoint(key[4:6]):
            del _cache[key]


def _listen():
    global _handle
    enabled = bool(_flags or _cages)
    if enabled and _handle is None:
        _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_VIEW')
    elif not enabled and _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None


@persistent
def _clear(_unused):
    if _cages:
        bpy.msgbus.clear_by_owner(_owner)
    _cages.clear()
    _active_cages.clear()
    _lines.clear()
    _flags.clear()
    _cache.clear()
    _listen()


def _hooks():
    h = bpy.app.handlers
    return ((h.load_pre, _clear), (h.depsgraph_update_post, _invalidate),
            (h.undo_pre, _invalidate), (h.redo_pre, _invalidate),
            (h.undo_post, _names), (h.redo_post, _names))


class MESH_OT_axismeld_subdiv_components(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_subdiv_components'
    bl_label = 'Subdivision Preview Control Cage Guides'
    bl_options = {'INTERNAL'}

    part: EnumProperty(items=tuple((part, label, '') for part, label, _ in SUBDIV_COMPONENTS.values()),
                       options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        for hooks, fn in _hooks():
            if fn not in hooks:
                hooks.append(fn)

    @classmethod
    def unregister(cls):
        _clear(None)
        for hooks, fn in _hooks():
            if fn in hooks:
                hooks.remove(fn)

    def execute(self, context):
        target = _target(context)
        if not target:
            return {'CANCELLED'}
        key, obj, mod = target
        parts = _flags.get(key, frozenset())
        if self.part not in parts and (not _visible(context, obj, mod) or
                                      (obj.mode == 'EDIT' and not smooth_display._fits_edit(obj.data, mod.levels))):
            return {'CANCELLED'}
        parts = parts ^ {self.part}
        if parts:
            _flags[key] = parts
        else:
            _flags.pop(key, None)
        _cache.pop(key, None)
        _listen()
        context.area.tag_redraw()
        return {'FINISHED'}


COMMAND_POLLS = {
    key: (lambda context, part=part: _allowed(context, part))
    for key, (part, _, _) in SUBDIV_COMPONENTS.items()
}
