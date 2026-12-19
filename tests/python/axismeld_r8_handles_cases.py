# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Only native display switches in the isolated source view may change."""
import bpy
from axismeld import display_gizmos, modeling_adapter


def _handles(api):
    ctx, win = bpy.context, api['win']
    key = 'display.camera_light_controls'
    area, _ = api['loc']()
    view = area.spaces.active
    layer = win.view_layer
    names = (*display_gizmos._PROPERTIES['CAMERA'], *display_gizmos._PROPERTIES['LIGHT'],
             'show_gizmo', 'show_gizmo_context')

    def flags():
        return tuple(getattr(view, name) for name in names)

    def choose(obj):
        for item in layer.objects:
            if item.select_get():
                item.select_set(False)
        layer.objects.active = obj
        obj.select_set(True)
        area.tag_redraw()

    def open_handles(obj):
        choose(obj)
        yield from api['wait'](4)
        with api['view']():
            assert modeling_adapter.available(ctx, key)[0]
        result = api['dispatch'](key)
        assert result == {'RUNNING_MODAL'}, result
        yield from api['wait'](7)

    active = layer.objects.active
    selected = tuple(item for item in layer.objects if item.select_get())
    camera = win.scene.camera
    point = next(item for item in layer.objects if item.type == 'LIGHT' and item.data.type == 'POINT')
    assert camera and camera.data.type == 'PERSP'
    saved = flags()
    limits = camera.data.show_limits
    geometry = (camera.matrix_world.copy(), point.matrix_world.copy(), camera.data.lens, point.data.energy)
    try:
        with api['view']():
            assert not modeling_adapter.available(ctx, key)[0]
        camera.data.show_limits = True
        for name in names:
            setattr(view, name, True)
        start = flags()
        x, y = api['mid']()
        for mode in ('cancel', 'changed', 'confirm'):
            yield from open_handles(camera)
            if mode == 'cancel':
                api['grab']('camera-handles')
            yield from api['tap']('LEFTMOUSE', (x - 25, y + 34))
            if mode == 'changed':
                choose(point)
            yield from api['tap']('ESC' if mode == 'cancel' else 'RET')
            expected = (True, False, True, True, True, True) if mode == 'confirm' else start
            assert flags() == expected, (mode, flags())
        yield from open_handles(point)
        api['grab']('point-handles')
        yield from api['tap']('LEFTMOUSE', (x - 25, y + 34))
        yield from api['tap']('RET')
        assert flags() == (True, False, False, True, True, True), flags()
        assert (camera.matrix_world, point.matrix_world, camera.data.lens, point.data.energy) == geometry
    finally:
        camera.data.show_limits = limits
        for name, value in zip(names, saved):
            setattr(view, name, value)
        for obj in layer.objects:
            obj.select_set(obj in selected)
        layer.objects.active = active


def cases():
    return [('camera_light_handles', _handles)]
