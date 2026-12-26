# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private 3D view: multi-object depth, offset, ties, invalidation and projection cost."""
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns
import traceback
from types import SimpleNamespace

import bpy
from mathutils import Vector

from axismeld import quad_stroke
from axismeld.quad_surface import QuadSurface

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
OUT = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
OK = {'FINISHED'}
report = {}


def record(name, data):
    report[name] = data
    (OUT / 'surface.json').write_text(json.dumps(report, indent=2, allow_nan=False), 'utf8')


def wait(count):
    for _ in range(count):
        yield


def plane(name, x=0, z=0, *, reverse=False):
    mesh = bpy.data.meshes.new(name)
    face = (0, 1, 2, 3)
    mesh.from_pydata([(-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0)], [],
                     [face[::-1] if reverse else face])
    obj = bpy.data.objects.new(name, mesh)
    C.collection.objects.link(obj)
    obj.location = (x, 0, z)
    return obj


def close(point, expected):
    assert point is not None and (Vector(point) - Vector(expected)).length < 2e-5, (point, expected)


def timing(fn, samples):
    values = []
    for _ in range(samples):
        t = perf_counter_ns()
        result = fn()
        values.append((perf_counter_ns() - t) / 1000)
        assert result is not None
    values.sort()
    return {'median_us': median(values), 'p95_us': values[int(samples * .95)]}


def suite():
    win = next(w for w in C.window_manager.windows if not w.parent)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        return C.temp_override(window=win, area=area, region=region)

    with view():
        for ob in list(C.scene.objects):
            ob.select_set(False)
            ob.hide_set(True)
        front, rear = plane('Front'), plane('Rear', z=-.03)
        front.scale = (-1.5, .75, 4)
        rear.scale = (1.1, .7, .015)
        reverse = plane('Back-facing', reverse=True)
        offset = plane('Back-facing offset', z=.04, reverse=True)
        others = [plane('Part', (i + 1) * 5) for i in range(31)]
        low = plane('Cage', z=0)
        low.select_set(True)
        C.view_layer.objects.active = low
        C.view_layer.update()
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
        assert bpy.ops.wm.tool_set_by_id(name='builtin.axismeld_quad_draw') == OK
        rv = C.region_data
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = (1, 0, 0, 0)
        rv.view_location, rv.view_distance = (0, 0, 0), 5
        rv.update()
    yield from wait(12)
    with view():
        space = C.space_data
        center = (region.width / 2, region.height / 2)

        def use(*objects):
            if space.axismeld_quad_reference_count():
                assert space.axismeld_quad_references_clear()
            C.evaluated_depsgraph_get()
            for ob in objects:
                assert space.axismeld_quad_reference_add(ob.session_uid, ob.data.session_uid), ob.name

        def surface(**kw):
            return QuadSurface(C, low, **kw)

        if os.environ.get('AXISMELD_014_SURFACE_REMAINING') != '1':
            close(surface().hit(center), (0, 0, 0))
            use(rear, front)
            top = surface(snap_to_backfaces=False)
            close(top.hit(center), (0, 0, 0))
            # The back sheet is geometrically closer to this trial point. Never move into it.
            assert top.project_visible(Vector((.25, 0, -.029))) is None
            close(top.project_visible(Vector((.25, 0, -.003))), (.25, 0, 0))
            close(surface(surface_offset=.012).project_visible(Vector((.1, 0, .012))), (.1, 0, .012))
            record('front_over_rear', True)

            # A longer clip range must not hide a point on the front sheet or show
            # the adjacent one. Check both projection types with the original epsilon.
            default_end = space.clip_end
            for projection in ('ORTHO', 'PERSP'):
                rv.view_perspective = projection
                space.clip_end = 100000
                rv.update()
                deep = surface()
                hit = deep.hit(center)
                assert hit is not None and abs(hit.z) <= 1e-6, (projection, hit)
                assert deep.is_visible(region, rv, Vector((0, 0, 0)), center), projection
                assert not deep.is_visible(region, rv, Vector((0, 0, -4e-6)), center), projection
            rv.view_perspective = 'ORTHO'
            space.clip_end = default_end
            rv.update()
            record('deep_clip_and_thin_gap', True)

        use(reverse, front)
        assert surface(snap_to_backfaces=False).hit(center) is None
        close(surface(surface_offset=.01).hit(center), (0, 0, -.01))
        use(front, reverse)
        close(surface(snap_to_backfaces=False, surface_offset=.01).hit(center), (0, 0, .01))
        use(rear, offset)
        assert surface(snap_to_backfaces=False).hit(center) is None
        close(surface(surface_offset=.008).hit(center), (0, 0, .032))
        record('ties_and_offsets', True)

        use(front, rear)
        down = SimpleNamespace(mouse_x=region.x + center[0], mouse_y=region.y + center[1],
                               type='LEFTMOUSE', shift=False, ctrl=False, is_tablet=False)
        stroke = quad_stroke.Stroke(C, down)
        use(rear, front)
        try:
            stroke.confirm(C, down)
        except ValueError as error:
            assert 'source changed' in str(error), str(error)
        else:
            raise AssertionError('Changed reference order accepted an in-flight stroke')
        assert not stroke.mutated
        record('source_changed', True)

        # Target 1 overlaps the cursor, remaining references are in separate tiles.
        for count in (1, 8, 32):
            use(*others[:count - 1], front)
            query = surface()
            close(query.hit(center), (0, 0, 0))
            point = Vector((.3, 0, .1))
            close(query.project_visible(point), (.3, 0, 0))
            record(str(count), dict(
                setup=timing(lambda: surface(validate=False), 31),
                hit=timing(lambda: query.hit(center), 121),
                project_visible=timing(lambda: query.project_visible(point), 65)))
        use()
        print('AXISMELD_014_SURFACE_PASS', json.dumps(report), flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
