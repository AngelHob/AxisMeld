# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Depth-tested scalar samples for an explicitly chosen active mesh."""

from dataclasses import dataclass
from math import ceil, isfinite

import bpy

from . import parameter_draw as draw

_DOMAINS = {'POINT': 'vertices', 'EDGE': 'edges', 'FACE': 'polygons'}
_LABELS = {'POINT': ('Point', '点'), 'EDGE': ('Edge', '边'), 'FACE': ('Face', '面')}
_RESERVED = {'position', 'id', 'material_index', 'sharp_face', 'sharp_edge', 'uv_seam',
             'crease_edge', 'crease_vert', 'bevel_weight_vert', 'bevel_weight_edge',
             'sculpt_face_set', 'sculpt_mask', 'normal', 'custom_normal', 'freestyle_face',
             'freestyle_edge'}
_COLORS = ((0.08, 0.30, 1.0, 1.0), (0.02, 0.81, 0.97, 1.0), (0.31, 0.96, 0.46, 1.0),
           (1.0, 0.84, 0.06, 1.0), (1.0, 0.23, 0.04, 1.0))
_ERRORS = (AttributeError, ReferenceError, RuntimeError, IndexError, ValueError, TypeError, ArithmeticError)
_handles = []
_legend = None


@dataclass(frozen=True)
class SampleSettings:
    limit: int = 96
    size: int = 8
    mode: str = 'AUTO'
    bounds: tuple | None = None
    target: tuple | None = None


DEFAULT = SampleSettings()


def target_key(obj):
    mesh = obj.data
    attr = mesh.attributes.active
    return (obj.session_uid, mesh.session_uid, attr.as_pointer(), attr.name, attr.domain,
            attr.data_type, len(getattr(mesh, _DOMAINS[attr.domain])))


def color_mode(obj, settings):
    if obj.data.attributes.active.data_type == 'BOOLEAN':
        return 'AUTO'
    if settings.mode == 'MANUAL' and target_key(obj) != settings.target:
        return 'AUTO'
    return settings.mode


def _position(mesh, domain, index):
    if domain == 'POINT':
        return mesh.vertices[index].co
    if domain == 'EDGE':
        a, b = mesh.edges[index].vertices
        return mesh.vertices[a].co.lerp(mesh.vertices[b].co, 0.5)
    face = mesh.polygons[index]
    return face.center if 3 <= face.loop_total <= 256 else None


def _samples(context, expected=None, settings=DEFAULT):
    from . import polygon_display as guides
    view, obj = context.space_data, context.active_object
    if (not obj or obj.type != 'MESH' or context.mode != 'OBJECT' or obj.mode != 'OBJECT' or
            not guides.can_draw(context) or not context.region_data or context.region_data.use_clip_planes or
            view.shading.type != 'SOLID' or view.shading.show_xray or
            obj.display_type in {'BOUNDS', 'WIRE'} or obj.show_in_front or obj.modifiers or
            not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    mesh = obj.data
    identity = obj.session_uid, mesh.session_uid
    if ((expected and identity != expected) or mesh.is_editmode or mesh.shape_keys or
            any(mesh.attributes.get(key) is not None for key in ('.hide_vert', '.hide_edge', '.hide_poly'))):
        return None
    attr = mesh.attributes.active
    if (not attr or attr.is_internal or attr.is_required or attr.domain not in _DOMAINS or
            attr.data_type not in {'INT', 'FLOAT', 'BOOLEAN'} or not attr.name.isprintable() or
            not attr.name.strip() or attr.name.lstrip().startswith(('.', '_')) or
            attr.name in _RESERVED):
        return None
    total = len(getattr(mesh, _DOMAINS[attr.domain]))
    if not total:
        return None
    count = min(total, settings.limit, 96)
    ints, floats = mesh.axismeld_attribute_samples(attr.name, start=-1, count=count)
    values = floats if attr.data_type == 'FLOAT' else ints
    if len(values) != count:
        return None
    pairs = []
    matrix = obj.matrix_world
    for i, value in enumerate(values):
        if not isfinite(value):
            continue
        # Match rna_Mesh_axismeld_attribute_samples uniform indices, including both ends.
        index = i * (total - 1) // max(1, count - 1)
        point = _position(mesh, attr.domain, index)
        if point is not None:
            world = matrix @ point
            if all(map(isfinite, world)):
                pairs.append((world, value))
    if not pairs:
        return None
    mode = color_mode(obj, settings)
    if attr.data_type == 'BOOLEAN':
        low, high = 0, 1
    elif mode == 'MANUAL':
        low, high = settings.bounds
    else:
        low, high = min(v for _, v in pairs), max(v for _, v in pairs)
        if mode == 'SYMMETRIC':
            high = max(abs(low), abs(high))
            low = -high
    return identity, pairs, (attr.name, attr.domain, len(pairs), total, low, high)


def owner(context):
    from . import polygon_display as guides
    try:
        view = guides._views.get(guides._key(context))
        sampled = _samples(context, settings=view.sample_settings if view else DEFAULT)
        return sampled[0] if sampled else None
    except _ERRORS:
        return None


def _enabled(ctx):
    from . import polygon_display as guides
    if guides.in_maya(ctx):
        view = guides._views.get(guides._key(ctx))
        if view and view.attribute_owner:
            return view.attribute_owner, view.sample_settings
    return None


def _draw():
    global _legend
    import gpu
    ctx = bpy.context
    _legend = None
    try:
        target = _enabled(ctx)
        data = _samples(ctx, *target) if target else None
        if not data:
            return
        _, pairs, legend = data
        settings = target[1]
        low, high = legend[-2:]
        groups = [[] for _ in _COLORS]
        for point, value in pairs:
            bucket = 2 if high == low else round(4 * (value - low) / (high - low))
            groups[max(0, min(4, bucket))].append(point)
        depth, write = gpu.state.depth_test_get(), gpu.state.depth_mask_get()
        try:
            gpu.state.depth_test_set('LESS_EQUAL')
            gpu.state.depth_mask_set(False)
            gpu.state.program_point_size_set(True)
            with gpu.matrix.push_pop_projection():
                projection = gpu.matrix.get_projection_matrix()
                for col in range(4):
                    projection[2][col] -= 0.00001 * projection[3][col]
                gpu.matrix.load_projection_matrix(projection)
                for points, color in zip(groups, _COLORS):
                    if points:
                        draw._points(points, color, settings.size * ctx.preferences.system.ui_scale)
            _legend = (ctx.region.as_pointer(), target, legend,
                       color_mode(ctx.active_object, settings) == 'MANUAL')
        finally:
            gpu.state.program_point_size_set(False)
            gpu.state.depth_mask_set(write)
            gpu.state.depth_test_set(depth)
    except _ERRORS:
        _legend = None


def _number(value):
    return str(value) if isinstance(value, int) else format(value, '.9g')


def _caption(context, legend, manual=False):
    import blf
    from bl_ui.space_axismeld_layout import _t
    name, domain, count, total, low, high = legend
    scale = context.preferences.system.ui_scale
    pad, h = round(6 * scale), round(23 * scale)
    region = context.region
    blf.size(0, round(12 * scale))
    colors = _COLORS if low != high else _COLORS[2:3]
    ramp = len(colors) * pad * 2
    start, end = _number(low), _number(high) if low != high else ''
    sample = _t(context, 'Samples', '抽样') + f' {count}/{total}'
    if manual:
        sample += _t(context, ' · Manual', ' · 手动')
    for label in (f'{_t(context, *_LABELS[domain])} · {name}   {sample}', sample):
        text = label + '    ' + start
        before = ceil(blf.dimensions(0, text)[0]) + 2 * pad
        w = before + ramp + ceil(blf.dimensions(0, end)[0]) + 2 * pad
        if w + 2 * pad <= region.width and h + 2 * pad <= region.height:
            break
    else:
        return
    x = (region.width - w) // 2
    draw._fill(x, pad, w, h, (0.024, 0.027, 0.033, 0.94))
    draw._text(x + pad, pad * 2, text, draw._PALE)
    for i, color in enumerate(colors):
        draw._fill(x + before + i * pad * 2, pad * 2, pad * 2, h - pad * 2, color)
    if end:
        draw._text(x + before + ramp + pad, pad * 2, end, draw._PALE)


def _draw_caption():
    import gpu
    ctx = bpy.context
    if not _legend or _legend[:2] != (ctx.region.as_pointer(), _enabled(ctx)):
        return
    blend, depth, write = gpu.state.blend_get(), gpu.state.depth_test_get(), gpu.state.depth_mask_get()
    try:
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('NONE')
        gpu.state.blend_set('ALPHA')
        _caption(ctx, _legend[2], _legend[3])
    except _ERRORS:
        pass
    finally:
        gpu.state.blend_set(blend)
        gpu.state.depth_test_set(depth)
        gpu.state.depth_mask_set(write)


def listen(active):
    global _legend
    space = bpy.types.SpaceView3D
    if active and not _handles:
        try:
            for callback, stage in ((_draw, 'POST_VIEW'), (_draw_caption, 'POST_PIXEL')):
                _handles.append(space.draw_handler_add(callback, (), 'WINDOW', stage))
        except _ERRORS:
            listen(False)
            raise
    elif not active:
        _legend = None
        while _handles:
            space.draw_handler_remove(_handles.pop(), 'WINDOW')
