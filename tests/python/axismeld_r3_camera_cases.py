# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 camera cases for the private-window runner. No file or startup changes."""

from contextlib import contextmanager
from math import isclose

import bpy
from mathutils import Euler, Vector

from axismeld import stereo_camera, viewport_actions as actions


def _camera(context, name, owned):
    obj = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    owned.append(obj)
    context.collection.objects.link(obj)
    context.view_layer.update()
    return obj


@contextmanager
def _fixture(api):
    owned = []
    with api['view']():
        c = bpy.context
        if c.mode != 'OBJECT':
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        scene, layer, v, rv = c.scene, c.view_layer, c.space_data, c.region_data
        original = scene.camera, v.use_local_camera, v.camera, v.lock_camera
        selection = layer.objects.active, tuple(c.selected_objects)
        render = scene.render
        multiview = render.use_multiview, render.views_format
        pose = rv.view_perspective, rv.view_location.copy(), rv.view_rotation.copy(), rv.view_distance
        framing = rv.view_camera_zoom, tuple(rv.view_camera_offset), rv.view_camera_roll
    try:
        with api['view']():
            v.lock_camera = False
            rv.view_perspective = 'PERSP'
            rv.view_location, rv.view_distance = (1, 2, 3), 8
            rv.view_rotation = Euler((0.7, 0.0, 0.4)).to_quaternion()
            render.use_multiview = False
            sentinel = _camera(c, "R3 Render Sentinel", owned)
            v.use_local_camera = True
            scene.camera = sentinel
            v.camera = sentinel
            for obj in selection[1]:
                obj.select_set(False)
            sentinel.select_set(True)
            layer.objects.active = sentinel
            c.area.tag_redraw()
        yield owned
    finally:
        with api['view']():
            rv.view_perspective = 'PERSP'
            scene.camera = original[0]
            v.camera = original[2]
            v.use_local_camera = original[1]
            rv.view_location, rv.view_rotation, rv.view_distance = pose[1:]
            rv.view_perspective = pose[0]
            rv.view_camera_zoom, rv.view_camera_offset, rv.view_camera_roll = framing
            v.lock_camera = original[3]
            if render.views_format != multiview[1]:
                render.views_format = multiview[1]
            render.use_multiview = multiview[0]
            for obj in reversed(owned):
                data = obj.data
                bpy.data.objects.remove(obj, do_unlink=True)
                if not data.users:
                    bpy.data.cameras.remove(data)
            for obj in selection[1]:
                obj.select_set(True)
            layer.objects.active = selection[0]
            layer.update()
            c.area.tag_redraw()


def _preserved(c, sentinel):
    assert c.mode == 'OBJECT' and c.scene.camera == sentinel, "Render camera changed"
    assert c.active_object == sentinel and list(c.selected_objects) == [sentinel], "Selection changed"


def _new_camera(before, owned):
    added = [o for o in bpy.data.objects if o.session_uid not in before]
    assert len(added) == 1 and added[0].type == 'CAMERA', repr(added)
    owned.extend(added)
    return added[0]


def _panels(api):
    axes = {'front': (0, -1, 0), 'back': (0, 1, 0), 'right': (1, 0, 0),
            'left': (-1, 0, 0), 'top': (0, 0, 1), 'bottom': (0, 0, -1)}
    with _fixture(api) as owned:
        yield from api['wait'](6)
        for name in ('perspective', *axes):
            key = 'panel.new_' + name
            with api['view']():
                c = bpy.context
                rv = c.region_data
                expected = Vector(axes[name]) if name in axes else rv.view_rotation @ Vector((0, 0, 1))
                before = {o.session_uid for o in bpy.data.objects}
                assert actions.available(c, key)[0], (key, actions.available(c, key))
                assert actions.run(c, key) == {'FINISHED'}, key
                cam = _new_camera(before, owned)
                c.area.tag_redraw()
            yield from api['wait'](6)
            with api['view']():
                c = bpy.context
                v, rv = c.space_data, c.region_data
                assert v.use_local_camera and v.camera == cam and rv.view_perspective == 'CAMERA', key
                assert cam.data.type == ('ORTHO' if name in axes else 'PERSP'), key
                assert rv.is_perspective == (name == 'perspective'), (key, rv.is_perspective)
                direction = cam.matrix_world.to_3x3().col[2].normalized()
                assert direction.dot(expected) > 0.99999, (key, tuple(direction))
                _preserved(c, owned[0])
                api['log'](key, cam.data.type, tuple(direction))


def _lock(api):
    key = actions.LOCK_CAMERA
    with _fixture(api) as owned:
        with api['view']():
            c = bpy.context
            cam = _camera(c, "R3 Local Lock", owned)
            c.space_data.camera = cam
            c.region_data.view_perspective = 'CAMERA'
        yield from api['wait'](6)
        with api['view']():
            c = bpy.context
            for locked in (True, False):
                assert actions.available(c, key)[0], actions.available(c, key)
                assert actions.run(c, key) == {'FINISHED'}
                assert actions.command_state(c, key) == ('checkbox', locked)
                for prop in ('lock_location', 'lock_rotation', 'lock_scale'):
                    assert tuple(getattr(cam, prop)) == (locked,) * 3, prop
                    assert not any(getattr(owned[0], prop)), "Render camera locked"
                assert c.space_data.camera == cam and not c.space_data.lock_camera
                _preserved(c, owned[0])
            cam.lock_location[0] = True
            assert not actions.available(c, key)[0], "Mixed locks accepted"
            api['log'](key, 'locked, unlocked, mixed refused')


def _stereo(api):
    key = actions.PANEL_STEREO
    with _fixture(api) as owned:
        with api['view']():
            c = bpy.context
            render = c.scene.render
            assert not actions.available(c, key)[0] and not stereo_camera.available(c)[0]
            assert stereo_camera.run(c) == {'CANCELLED'}
            render.views_format = 'STEREO_3D'
            render.use_multiview = True
        yield from api['wait'](6)
        with api['view']():
            c = bpy.context
            before = {o.session_uid for o in bpy.data.objects}
            previous = stereo_camera.snapshot(c)
            assert previous and actions.available(c, key)[0], actions.available(c, key)
            # Blender defaults match the dialog defaults. Distinct values prove RNA assignment.
            assert bpy.ops.object.axismeld_stereo_camera(
                'INVOKE_DEFAULT', True, lens=62, separation=0.09, convergence='TOE',
                distance=4.25, pivot='RIGHT') == {'RUNNING_MODAL'}
        yield from api['wait'](6)
        with api['view']():
            assert {o.session_uid for o in bpy.data.objects} == before, "Created before confirmation"
        yield from api['tap']('RET', count=6)
        with api['view']():
            c = bpy.context
            cam = _new_camera(before, owned)
            st = cam.data.stereo
            assert cam.data.type == 'PERSP' and cam.data.lens == 62
            assert st.convergence_mode == 'TOE' and st.pivot == 'RIGHT'
            assert isclose(st.interocular_distance, 0.09, abs_tol=1e-6)
            assert isclose(st.convergence_distance, 4.25, abs_tol=1e-6)
            assert (cam.location - c.scene.cursor.location).length < 1e-5
            assert render.use_multiview and render.views_format == 'STEREO_3D'
            assert stereo_camera.snapshot(c) == previous and c.region_data.view_perspective == 'PERSP'
            _preserved(c, owned[0])
            api['log'](key, st.convergence_mode, st.interocular_distance, st.convergence_distance)


def cases():
    return [('cameras', _panels), ('lock', _lock), ('stereo', _stereo)]
