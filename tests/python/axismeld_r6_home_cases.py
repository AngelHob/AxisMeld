# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Home in the private Maya preset window, using the R3 event driver."""

import bpy
from mathutils import Quaternion


def _home(api):
    win, tap = api['win'], api['tap']
    with api['view']():
        ctx = bpy.context
        assert ctx.mode == 'OBJECT'
        view, rv = ctx.space_data, ctx.region_data
        assert not view.region_quadviews and view.camera and not view.lock_camera
        selected = {obj.session_uid for obj in ctx.selected_objects}
        active = ctx.active_object
        addon = ctx.window_manager.keyconfigs.addon

    def pose():
        return (rv.view_perspective, rv.view_location.copy(), rv.view_rotation.copy(),
                rv.view_distance, rv.view_camera_zoom, tuple(rv.view_camera_offset))

    initial, lens, gizmo = pose(), view.lens, view.show_gizmo
    km = item = None
    created = False
    try:
        rv.view_perspective = 'PERSP'
        rv.view_location = (5, 6, 7)
        rv.view_rotation = Quaternion((0, 1, 0), .5)
        rv.view_distance = 9
        yield from tap('HOME')
        # RegionView3D.view_rotation returns the inverse of the native view quaternion.
        expected = Quaternion((.800103, -.461940, .191342, .331414)).inverted()
        expected.normalize()
        assert rv.view_perspective == 'PERSP' and rv.view_location.length < .0001
        assert abs(rv.view_distance - 18) < .0001 and abs(rv.view_rotation.dot(expected)) > .99999
        for projection in ('ORTHO', 'CAMERA'):
            rv.view_perspective = projection
            rv.view_location = (4, 3, 2)
            yield from api['wait'](5)
            before = pose()
            yield from tap('HOME')
            assert pose() == before, projection

        # Install a temporary second owner *after* loading the preset.
        rv.view_perspective = 'PERSP'
        km = addon.keymaps.get('3D View')
        if km is None:
            km = addon.keymaps.new(name='3D View', space_type='VIEW_3D', region_type='WINDOW')
            created = True
        item = km.keymap_items.new('wm.context_toggle', 'HOME', 'PRESS')
        item.properties.data_path = 'space_data.show_gizmo'
        yield from api['wait'](8)
        before = pose()
        yield from tap('HOME')
        assert view.show_gizmo != gizmo and pose() == before, 'Home overrode the extra keymap item'
        assert view.lens == lens and win.view_layer.objects.active == active
        with api['view']():
            assert selected == {obj.session_uid for obj in bpy.context.selected_objects}
    finally:
        if item is not None:
            km.keymap_items.remove(item)
        if created:
            addon.keymaps.remove(km)
        view.show_gizmo = gizmo
        (rv.view_perspective, rv.view_location, rv.view_rotation, rv.view_distance,
         rv.view_camera_zoom, rv.view_camera_offset) = initial
        api['loc']()[0].tag_redraw()
    yield from api['wait'](5)


def cases():
    return [('home_key', _home)]
