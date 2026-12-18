# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Optional overlays for the UV area, with no scene images or material nodes."""
from colorsys import hsv_to_rgb

import bpy
from bpy.types import SpaceImageEditor

from . import can_edit, in_editor, translate as t
from .drawing import draw
from .geometry import maps
from .navigation import History

_states = {}
_handlers = []
_history_handle = None
_OVERLAYS = {'checker', 'dim', 'border', 'shell_border', 'stats'}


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


def _dirty(scene, depsgraph):
    if depsgraph.id_type_updated('MESH') or depsgraph.id_type_updated('OBJECT'):
        for settings in _states.values():
            settings.pop('cache', None)


def _geometry(context, settings):
    objects = context.objects_in_mode_unique_data
    signature = tuple((obj.data.session_uid, obj.data.uv_layers.active_index, obj.data.total_face_sel)
                      for obj in objects)
    cache = settings.get('cache')
    if cache and cache[0] == signature:
        return cache[1:]
    edges, colors = [], [[] for _ in range(8)]
    faces = shells = uv_count = 0
    for m in maps(context):
        if settings.get('stats'):
            shells += len(m.shells)
            faces += len(m.faces)
            uv_count += len({m.key(l) for l in m.loops})
        if settings.get('border') or settings.get('shell_border'):
            for l in m.borders:
                side = [tuple(m.co(l)), tuple(m.co(l.link_loop_next))]
                edges.extend(side)
                colors[l.edge.index % len(colors)].extend(side)
    settings['cache'] = (signature, edges, colors, (shells, faces, uv_count))
    return edges, colors, (shells, faces, uv_count)


def _rect(x, y, w, h):
    return ((x, y), (x + w, y), (x + w, y + h), (x + w, y + h), (x, y + h), (x, y))


def _lines(points, color, width):
    if not points:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader

    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    batch = batch_for_shader(shader, 'LINES', {'pos': points})
    shader.bind()
    shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
    shader.uniform_float('lineWidth', width)
    shader.uniform_float('color', color)
    batch.draw(shader)


def _overlay():
    context = bpy.context
    settings = state(context)
    if not settings or not in_editor(context):
        return
    if settings.get('checker'):
        count = settings.get('tiles', 16)
        for parity, value in ((0, .14), (1, .84)):
            coords = [p for i in range(count) for j in range(count) if (i + j) % 2 == parity
                      for p in _rect(i / count, j / count, 1 / count, 1 / count)]
            draw('TRIS', coords, (value, value, value, .36))
    if settings.get('dim'):
        amount = context.window_manager.axismeld_uv_fields.image_dim
        draw('TRIS', _rect(0, 0, 1, 1), (0., 0., 0., .8 * amount))
    if (settings.get('border') or settings.get('shell_border')) and can_edit(context):
        edges, colors, _ = _geometry(context, settings)
        scale = context.preferences.system.ui_scale
        if settings.get('border'):
            _lines(edges, (.32, 1., .78, 1.), 4 * scale)
        if settings.get('shell_border'):
            for i, segments in enumerate(colors):
                _lines(segments, (*hsv_to_rgb(i / len(colors), .86, 1.), 1.), 2 * scale)


def _hud():
    context = bpy.context
    settings = state(context)
    if not settings.get('stats') or not can_edit(context):
        return
    import blf

    _, _, (shells, faces, points) = _geometry(context, settings)
    scale = context.preferences.system.ui_scale
    label = t(context, f'{shells} shells    {faces} faces    {points} UVs',
              f'{shells} 个壳    {faces} 个面    {points} 个 UV')
    blf.size(0, 12 * scale)
    blf.position(0, 48 * scale, context.region.height - 54 * scale, 0)
    blf.color(0, 1, 1, 1, 1)
    blf.draw(0, label)


def _prune():
    # The last editor can close without another draw or command. Do not leave
    # the global draw and depsgraph callbacks running for a closed window.
    _sync(bpy.context, from_timer=True)
    return 1. if _states else None


def _sync(context, *, from_timer=False):
    live = {_id(w, a): a.ui_type for w in context.window_manager.windows
            for a in w.screen.areas if a.type == 'IMAGE_EDITOR'}
    for key in tuple(_states):
        if live.get(key) != 'UV' or context.preferences.view.use_axismeld_blender_ui:
            _states[key].pop('history', None)
        if key not in live or not any(_states[key].get(k) for k in _OVERLAYS | {'image', 'tiles', 'history'}):
            _states.pop(key)
    if not any('history' in s for s in _states.values()):
        _stop_observing()
    if not _states:
        clear(from_timer=from_timer)
        return
    if not bpy.app.timers.is_registered(_prune):
        bpy.app.timers.register(_prune, first_interval=1.)
    enabled = any(any(s.get(k) for k in _OVERLAYS) for s in _states.values())
    if enabled and not _handlers:
        for callback, phase in ((_overlay, 'POST_VIEW'), (_hud, 'POST_PIXEL')):
            _handlers.append(SpaceImageEditor.draw_handler_add(callback, (), 'WINDOW', phase))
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
    if key in _OVERLAYS:
        settings[key] = not settings.get(key, False)
        settings.pop('cache', None)
    elif key in {'checker_more', 'checker_less'}:
        if not settings.get('checker'):
            return {'CANCELLED'}
        count = settings.get('tiles', 16)
        settings['tiles'] = min(64, count * 2) if key == 'checker_more' else max(2, count // 2)
    elif key == 'show_image':
        if space.image:
            settings['image'] = space.image.session_uid
            space.image = None
        else:
            image = next((i for i in bpy.data.images if i.session_uid == settings.get('image')), None)
            if image is None:
                raise ValueError(t(context, 'Choose a texture in Textures first', '请先从纹理菜单中选择图像'))
            space.image = image
            settings.pop('image', None)
    elif key == 'repeat':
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
        fields = context.window_manager.axismeld_uv_fields
        for prop in fields.bl_rna.properties.keys():
            if prop != 'rna_type' and fields.is_property_set(prop):
                fields.property_unset(prop)
        if not space.image and 'image' in settings:
            space.image = next((i for i in bpy.data.images if i.session_uid == settings['image']), None)
        space.show_region_tool_header = True
        space.uv_editor.show_stretch = False
        space.uv_editor.show_faces = False
        _states.pop(token, None)
    _sync(context)
    return {'FINISHED'}


VIEWS = dict.fromkeys(_OVERLAYS | {'checker_more', 'checker_less', 'reset_ui', 'repeat', 'show_image', 'image_channel', 'rgb', 'rgba', 'alpha'}, toggle)
