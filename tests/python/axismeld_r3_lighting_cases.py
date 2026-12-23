# SPDX-License-Identifier: GPL-2.0-or-later
"""Light Editor, viewport controls and view-layer visibility for axismeld_r3_window."""

from contextlib import contextmanager

import bpy

from axismeld import menubar_runtime, modeling_adapter, window_lights


@contextmanager
def _objects(api):
    owned, blocks = [], []
    with api['view']():
        c = bpy.context
        if c.mode != 'OBJECT':
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        layer = c.view_layer
        active, selected = layer.objects.active, tuple(c.selected_objects)

    def add(name, data, owner=None):
        if owner is not None:
            blocks.append((owner, data))
        obj = bpy.data.objects.new(name, data)
        owned.append(obj)
        c.collection.objects.link(obj)
        return obj

    try:
        yield add
    finally:
        with api['view']():
            for obj in owned:
                bpy.data.objects.remove(obj, do_unlink=True)
            for owner, data in blocks:
                if not data.users:
                    owner.remove(data)
            for obj in selected:
                obj.select_set(True)
            layer.objects.active = active
            layer.update()


def _lights(api):
    with _objects(api) as add:
        with api['view']():
            c = bpy.context
            solo = add('R3 Editable', bpy.data.lights.new('Single', 'POINT'), bpy.data.lights)
            shared = add('R3 Shared', bpy.data.lights.new('Pair', 'AREA'), bpy.data.lights)
            twin = add('R3 Twin', shared.data)
            animated = add('R3 Animated', bpy.data.lights.new('Driven', 'SUN'), bpy.data.lights)
            animated.data.driver_add('energy').driver.expression = '2.0'
            c.view_layer.update()
            rows = (solo, shared, twin, animated)
            assert all(o.visible_get(viewport=c.space_data) for o in rows)
            states = [window_lights._status(o, True) for o in rows]
            assert states == ['', 'Shared', 'Shared', 'Animated'], states
            assert not any(solo.data.is_property_readonly(p) for p in ('color', 'energy'))
            before = [(tuple(o.data.color), o.data.energy) for o in rows]
            assert window_lights.run(c) == {'RUNNING_MODAL'}
        yield from api['wait'](8)
        api['grab']('r3-light-editor')
        yield from api['tap']('ESC', count=6)
        with api['view']():
            assert [(tuple(o.data.color), o.data.energy) for o in rows] == before
            source = menubar_runtime.source_token(c)
            target = repr(window_lights._identity(solo))
            pick = bpy.ops.object.axismeld_select_light_row
            assert pick('EXEC_DEFAULT', source=source, target=target) == {'FINISHED'}
            assert c.active_object == solo and list(c.selected_objects) == [solo]
            target = repr(window_lights._identity(shared))
            shared.name = 'R3 Renamed'
            assert pick('EXEC_DEFAULT', source=source, target=target) == {'CANCELLED'}
            assert c.active_object == solo and list(c.selected_objects) == [solo]
            api['log']('light guards and preview only, no cell edits', states)


def _gizmos(api):
    with api['view']():
        c = bpy.context
        v = c.space_data
        light = ('show_gizmo_light_size', 'show_gizmo_light_look_at')
        camera = ('show_gizmo_camera_lens', 'show_gizmo_camera_dof_distance')
        parents = ('show_gizmo', 'show_gizmo_context')
        old = {key: getattr(v, key) for key in parents + camera + light}
        try:
            v.show_gizmo = v.show_gizmo_context = False
            for kind, own, other in (('light', light, camera), ('camera', camera, light)):
                setattr(v, other[0], True)
                setattr(v, other[1], False)
                for verb, value in (('show', True), ('hide', False)):
                    key = f'display.{verb}_{kind}_manipulators'
                    assert modeling_adapter.run(c, key) == {'FINISHED'}, key
                    assert tuple(getattr(v, p) for p in own) == (value, value), key
                    assert tuple(getattr(v, p) for p in other) == (True, False), key
                    assert not v.show_gizmo and not v.show_gizmo_context, key
                    api['log'](key, value, 'parents off')
        finally:
            for prop, value in old.items():
                setattr(v, prop, value)
    yield from api['wait'](3)


def _family(api):
    with _objects(api) as add:
        with api['view']():
            c = bpy.context
            assert not any(o.type == 'CURVES' for o in c.view_layer.objects), 'Requires clean hair fixture'
            hair = add('R3 Hair', bpy.data.hair_curves.new('Hair'), bpy.data.hair_curves)
            hair.data.add_curves([4])
            manual = add('R3 Hidden Hair', bpy.data.hair_curves.new('Hidden'), bpy.data.hair_curves)
            legacy = add('R3 Legacy', bpy.data.curves.new('Legacy', 'CURVE'), bpy.data.curves)
            c.view_layer.update()
            manual.hide_set(True)
            assert modeling_adapter.run(c, 'display.hide_hair_curves') == {'FINISHED'}
            assert hair.hide_get() and manual.hide_get() and not legacy.hide_get()
            assert not hair.hide_viewport and not hair.hide_render
            assert modeling_adapter.run(c, 'display.show_hair_curves') == {'RUNNING_MODAL'}
        yield from api['wait'](6)
        with api['view']():
            assert hair.hide_get() and manual.hide_get(), 'Shown before confirmation'
        yield from api['tap']('RET', count=6)
        with api['view']():
            assert all(not o.hide_get() for o in (hair, manual, legacy))
            assert len(hair.data.points) == 4 and not hair.hide_viewport and not hair.hide_render
            api['log']('hair: hide, confirmed show including manual, legacy unchanged')


def _energy(api):
    # The isolated runner uses 1920x1017 at scale 1. The popup is anchored to the mouse.
    with api['view']():
        c = bpy.context
        lights = [o for o in c.view_layer.objects if o.type == 'LIGHT']
        assert len(lights) == 1, 'start energy case in the factory light setup'
        original = lights[0]
        original_name = original.name
        original_energy = original.data.energy

        def add(name, data):
            obj = bpy.data.objects.new(name, data)
            c.collection.objects.link(obj)
            return obj

        target = add('R3 Power', bpy.data.lights.new('R3 power', 'POINT'))
        target.data.energy = 12
        pair = bpy.data.lights.new('R3 Pair', 'AREA')
        add('R3 Shared', pair)
        add('R3 Twin', pair)
        sun = add('R3 Z Sun', bpy.data.lights.new('Sun', 'SUN'))
        sun.data.driver_add('energy').driver.expression = '2.0'
        c.view_layer.update()
        for item in tuple(c.selected_objects):
            item.select_set(False)
        original.select_set(True)
        target.select_set(True)
        c.view_layer.objects.active = original
        bpy.ops.ed.undo_push(message='Before light table')
        assert window_lights.run(c) == {'RUNNING_MODAL'}
    yield from api['wait'](9)
    x, y = api['mid']()
    pt = x + 548, y - 111
    api['grab']('light-columns')
    yield from api['tap']('LEFTMOUSE', pt, alt=True)
    yield from api['tap']('A', pt, ctrl=True)
    for key, digit in (('FOUR', '4'), ('TWO', '2')):
        api['put'](key, 'PRESS', pt, unicode=digit)
        api['put'](key, 'RELEASE', pt)
        yield from api['wait'](2)
    yield from api['tap']('RET', pt, alt=True)
    api['grab']('light-power')
    api['log']('Energy after edit', target.data.energy, original.data.energy, pair.energy)
    assert target.data.energy == 42 and original.data.energy == original_energy and pair.energy == 10
    yield from api['tap']('ESC', pt, count=6)
    with api['view']():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from api['wait'](5)
    assert bpy.data.objects['R3 Power'].data.energy == 12
    assert bpy.data.objects[original_name].data.energy == original_energy


def _color(api):
    api['put']('MOUSEMOVE', 'NOTHING', api['mid']())
    yield from api['wait'](4)
    with api['view']():
        ctx = bpy.context
        lamp, = [ob for ob in ctx.view_layer.objects if ob.type == 'LIGHT']
        name = lamp.name
        lamp.data.color = (.22, .44, .66)
        original = tuple(lamp.data.color)
        energy = lamp.data.energy
        bpy.ops.ed.undo_push(message='Before light color')
        assert window_lights.run(ctx) == {'RUNNING_MODAL'}
    yield from api['wait'](8)
    x, y = api['mid']()
    swatch = x + 382, y - 85
    yield from api['tap']('LEFTMOUSE', swatch)
    api['grab']('color-picker')
    # Choose a warm tone directly on the color wheel and return to the light table.
    yield from api['tap']('LEFTMOUSE', (x + 390, y + 112))
    api['put']('MOUSEMOVE', 'NOTHING', (x + 543, y - 88))
    yield from api['wait'](9)
    api['log']('color edit', tuple(lamp.data.color))
    assert lamp.data.color.r > .5 and lamp.data.color.b < .15 and lamp.data.energy == energy
    yield from api['tap']('ESC', swatch)
    with api['view']():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from api['wait'](5)
    assert tuple(bpy.data.objects[name].data.color) == original


def cases():
    return [('color', _color), ('energy', _energy), ('lights', _lights), ('gizmos', _gizmos), ('families', _family)]
