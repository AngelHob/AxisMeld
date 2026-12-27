# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Focused offline tests for projected Smart Extrude controls and shared Session previews."""

from math import cos, isclose, pi, sin

import bmesh
import bpy
from mathutils import Matrix, Vector

from axismeld import smart_extrude_gizmo as gizmo
from axismeld.smart_extrude_geometry import PARAMS, Session, _stamp


C = bpy.context
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
INITIAL = (.5, 0., 0., 1., 0., 0., 0.)


def close(a, b):
    assert isclose(a, b, abs_tol=2e-5, rel_tol=2e-5), (a, b)


def project(matrix, params=INITIAL, dpi=1.):
    return gizmo.Frame(matrix, 960, 720, dpi, params)


def start(frame, key, values=INITIAL):
    point = frame.knobs[key]
    assert frame.pick(point) == key, (key, frame.knobs, frame.pick(point))
    return gizmo.Drag(frame, key, point, zip(PARAMS, values))


def rotation(frame, k, angle):
    p = frame.knobs[k] - frame.center
    a = angle * frame.angle_sign[k]
    return frame.center + Vector((cos(a) * p.x - sin(a) * p.y, sin(a) * p.x + cos(a) * p.y))


def projections():
    for degrees in (0, 25, 44, 45, 46, 75, 89.99, 90, 145, 180):
        for spin in (0, .2, .7854, pi, -1.25):
            for flip in (1, -1):
                mat = (Matrix.Rotation(degrees * pi / 180, 4, 'X') @ Matrix.Rotation(spin, 4, 'Z')
                       @ Matrix.Diagonal((.75 * flip, 1, 1, 1)))
                for dpi in (1, 1.75):
                    frame = project(mat, dpi=dpi)
                    for key, p in frame.knobs.items():
                        drag = start(frame, key)
                        if key in gizmo.AXES:
                            direction = frame.directions[key]
                            value = drag.update(p + 20 * direction, False)[key]
                            assert value > drag.base[key]
                            if key not in frame.fallback:
                                close((value - drag.base[key]) * frame.basis[key].length, 20)
                            fine = drag.update(p + 40 * direction, True)[key]
                            close(fine - value, .1 * (value - drag.base[key]))
                        if key in gizmo.ANGLES:
                            close((p - frame.center).length, 86 * dpi)
                            close(drag.update(rotation(frame, key, .21), False)[key], .21)
                        if key == 'scale':
                            end = p + frame.directions[key] * 11 * dpi
                            close(drag.update(end, False)[key], 1.2)
                    assert frame.pick(frame.center + Vector((120, 120)) * dpi) is None
    front = project(Matrix.Identity(4))
    assert front.fallback == {'distance'} and front.angle_sign['rotation'] == 1
    mirror = project(Matrix.Diagonal((-1, 1, 1, 1)))
    assert mirror.angle_sign['rotation'] == -1
    side = project(Matrix.Rotation(pi / 2, 4, 'X'))
    delta = start(side, gizmo.PLANE).update(side.center + Vector((12, 5)), False)
    assert set(delta) == {'offset_x'}
    close(delta['offset_x'], 12 / 480)
    print('gizmo_axes_angles_dpi_fallback_pass')


def perspective():
    matrix = Matrix(((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, -1, 0), (0, 0, -1, 6)))
    matrix @= Matrix.Rotation(.75, 4, 'X') @ Matrix.Rotation(.4, 4, 'Z')
    frame = project(matrix)
    for key in (*gizmo.AXES, gizmo.PLANE):
        drag = start(frame, key)
        movement = Vector((24., -15.)) if key == gizmo.PLANE else frame.directions[key] * 18
        end = frame.knobs[key] + movement
        changed = drag.update(end, False)
        updated = dict(zip(PARAMS, INITIAL))
        updated.update(changed)
        new = project(matrix, tuple(updated.values()))
        # Two projected float32 pixel positions, less than two ULP at 960 px.
        assert (new.center - frame.center - movement).length < 2 ** -13
        assert start(frame, key).update(end, False) == changed
    print('gizmo_perspective_pass')


def preview():
    bpy.ops.mesh.primitive_cube_add()
    obj = C.object
    obj.scale = (-1.2, 1.5, .7)
    obj.rotation_euler = (.25, -.37, .04)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(obj.data)
    top = next(f for f in bm.faces if f.normal.z > .99)
    top.select_set(True)
    bm.faces.active = top
    bmesh.update_edit_mesh(obj.data)
    baseline = _stamp(bm)
    session = Session(C)
    values = dict(zip(PARAMS, INITIAL))
    solution = session.solve(C, INITIAL)
    frame_to_world = session.world @ session.inverse
    for key in ('distance', 'offset_x', 'offset_y', 'scale', 'rotation', 'tilt_x', 'tilt_y'):
        frame = project(frame_to_world, tuple(values.values()))
        drag = start(frame, key, tuple(values.values()))
        end = (rotation(frame, key, .035) if key in gizmo.ANGLES else
               frame.knobs[key] + frame.directions[key] * 4)
        changed = drag.update(end, False)
        assert changed[key] > values[key]
        values.update(changed)
        result = session.solve(C, tuple(values.values()))
        assert result is not solution and _stamp(bm) == baseline
        assert session.solve(C, tuple(values.values())) is result
        solution = result
        caps = [f for f in result.faces if f.select]
        assert len(caps) == 1
        actual_center = session.world @ caps[0].calc_center_median()
        expected = frame_to_world @ Vector((values['offset_x'], values['offset_y'], values['distance']))
        close((actual_center - expected).length, 0)
    session.commit(C)
    assert _stamp(bm) != baseline and len(bm.verts) == len(solution.verts)
    print('gizmo_session_pass', values)


def gesture():
    """Exercise the modal state machine without opening a window or touching the GPU."""
    from types import SimpleNamespace
    from axismeld.smart_extrude import MESH_OT_axismeld_smart_extrude as Tool

    class Context:
        def __getattr__(self, key):
            return getattr(C, key)

    class Operator:
        _pointer = Tool._pointer
        _preview = Tool._preview
        _values = Tool._values
        _event = Tool._event
        cancel = Tool.cancel

    if C.edit_object:
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(C.object.data)
    top = next(f for f in bm.faces if f.normal.z > .99)
    top.select_set(True)
    bm.faces.active = top
    bmesh.update_edit_mesh(C.object.data)
    original = _stamp(bm)
    ctx = Context()
    ctx.workspace = SimpleNamespace(status_text_set=lambda _: None)
    ctx.region = SimpleNamespace(x=0, y=0, width=960, height=720, type='WINDOW', as_pointer=lambda: 42)
    ctx.area = SimpleNamespace(regions=(ctx.region,), as_pointer=lambda: 12, type='VIEW_3D',
                               tag_redraw=lambda: None)
    ctx.region_data = SimpleNamespace(perspective_matrix=Matrix.Diagonal((.25, 1 / 3, .1, 1)))

    def begin():
        tool = Operator()
        tool._session, tool._region, tool._area, tool._workspace = Session(C), 42, 12, ctx.workspace
        tool._grab = tool._hover = tool._drag = None
        tool._typed, tool._param, tool._dirty = '', 'distance', True
        for name, value in zip(PARAMS, INITIAL):
            setattr(tool, name, value)
        tool._preview(ctx)
        return tool

    def send(key, value='PRESS', p=(0, 0)):
        return op._event(ctx, SimpleNamespace(type=key, value=value, shift=False, ctrl=False,
                                               oskey=False, alt=False, mouse_x=p[0], mouse_y=p[1]))

    op = begin()
    for key in ('distance', 'offset_x', 'offset_y', gizmo.PLANE, 'scale', *gizmo.ANGLES):
        frame = gizmo.project(ctx, op._session)
        p = frame.knobs[key]
        if key in gizmo.ANGLES:
            q = rotation(frame, key, .04)
        elif key == gizmo.PLANE:
            q = p + Vector((6, 6))
        else:
            q = p + frame.directions[key] * 5.
        old = op._session.result
        send('MOUSEMOVE', 'NOTHING', p)
        assert op._hover == key and op._session.result is old
        send('LEFTMOUSE', 'PRESS', p)
        assert op._grab.key == key
        assert send('LEFTMOUSE', 'RELEASE', q) == {'RUNNING_MODAL'}
        assert not op._error and op._session.result is not old and _stamp(bm) == original, (key, op._error)
    assert send('WINDOW_DEACTIVATE') == {'CANCELLED'} and _stamp(bm) == original
    op = begin()
    send('LEFTMOUSE', 'PRESS', gizmo.project(ctx, op._session).knobs['distance'])
    assert send('ESC') == {'CANCELLED'} and _stamp(bm) == original
    op = begin()
    assert send('LEFTMOUSE', 'PRESS', (10, 10)) == {'FINISHED'}
    close(bm.calc_volume(), 10.)
    print('gizmo_gesture_state_pass', flush=True)


projections()
perspective()
preview()
gesture()
print('AXISMELD_015_GIZMO_PASS', flush=True)
