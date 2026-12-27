# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""MWK-14. Run once in a private desktop, selecting only unfinished cases on retry."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
EXTRA = ('edit_plane edit_axis edit_cross edit_vertex edit_undo hide_drag edit_hide_drag '
         'proportional proportional_unavailable cursor texture status').split()
# Split the window last. Each earlier case starts in the same single viewport.
CASES = 'center plane axis vertex edit unavailable member instance limits undo'.split() + EXTRA + ['views']
OK = {'FINISHED'}
ORIGIN = (0., 0., 0.)
NEAR = (1.45, .38, 1.)
FAR = (-1.55, .32, .45)
POINT = (1.16, -.49, 2.4)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', action='append', choices=CASES)
    args = parser.parse_args()
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    if not __debug__ or root.is_relative_to(exe.parent):
        parser.error('Use assertions and a fresh directory outside the installation')
    root.mkdir(parents=True, exist_ok=False)
    wanted = [c for c in CASES if not args.only or c in args.only]
    log = root / 'events.log'
    result = dict(requested=wanted, passed=False, completed=[], hashes={})
    try:
        for path in (exe, SCRIPT, SCRIPT.with_name('axismeld_monitor_runner.py'),
                     SCRIPT.with_name('axismeld_test_environment.py')):
            with path.open('rb') as stream:
                result['hashes'][path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--factory-startup',
               '--enable-event-simulate', '--window-geometry', '40', '40', '1680', '960',
               '--python-exit-code', '1', '--python', str(SCRIPT), '--', *wanted]
        result.update(run_private(cmd, isolated_environment(root), log, timeout=150))
    except BaseException:
        result['error'] = traceback.format_exc()
        raise
    finally:
        data = log.read_bytes() if log.exists() else b''
        events = root / 'events.jsonl'
        if events.exists():
            for line in events.read_bytes().splitlines():
                try:
                    row = json.loads(line)
                except ValueError:
                    result['error'] = 'Incomplete event record'
                    break
                result['last'] = row
                if row['stage'] == 'pass':
                    result['completed'].append(row['case'])
        result['remaining'] = [c for c in wanted if c not in result['completed']]
        result['passed'] = ('error' not in result and result.get('returncode') == 0 and
                            result['foreground'] == 0 and result['samples'] > 0 and
                            result['completed'] == wanted and b'AXISMELD_017_LIVE_MOVE_PASS' in data and
                            data.rstrip().endswith(b'Blender quit') and
                            not any(s in data for s in (b'Traceback', b'Not freed memory blocks',
                                                        b'ERROR runtime property')))
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        sys.stdout.buffer.write(data[-2000:])
    if not result['passed']:
        raise SystemExit('MWK-14 failed, inspect result.json')


def note(stage, **fields):
    with (ROOT / 'events.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(case=case, stage=stage, **fields), allow_nan=False), file=stream)


def wait(n=5):
    for _ in range(n):
        yield


def event(key, value='PRESS', at=None, frames=3):
    if at is not None:
        pos[:] = at
    r = C.region
    assert r.x < pos[0] < r.x + r.width and r.y < pos[1] < r.y + r.height, pos
    note('input', key=key, value=value, pos=pos)
    C.window.event_simulate(type=key, value=value, x=pos[0], y=pos[1])
    yield from wait(frames)


def xy(co):
    r = C.region
    p = location_3d_to_region_2d(r, r.data, Vector(co))
    return r.x + round(p.x), r.y + round(p.y)


def motion(co):
    yield from event('MOUSEMOVE', 'NOTHING', xy(co))


def free_delta():
    # Blender starts free translation when the tweak passes the drag threshold.
    # Against a missed ray, verify native mouse travel from that event, then
    # compare with a real free drag with only the Quad Draw list present.
    r = C.region
    return region_2d_to_location_3d(r, r.data, (pos[0] - r.x, pos[1] - r.y), Vector(ORIGIN))


def modal(moving):
    owners = [op.bl_idname for op in C.window.modal_operators]
    constraints = [list(op.properties.constraint_axis) for op in C.window.modal_operators
                   if op.bl_idname == 'TRANSFORM_OT_translate']
    note('owners', owners=owners, constraints=constraints)
    if moving:
        assert constraints == [[route in ('plane', 'axis'), route == 'plane', False]], constraints
        assert set(owners) <= {'TRANSFORM_OT_translate', 'GIZMOGROUP_OT_gizmo_tweak'}, owners
    else:
        assert not owners, owners


def obj(label):
    return C.scene.objects['MWK14_' + label]


def make(label, co=ORIGIN, size=1., *, data=None, collection=None):
    if data is None:
        data = bpy.data.meshes.new(label)
        if size:
            data.from_pydata([(-size, -size, 0), (size, -size, 0),
                              (size, size, 0), (-size, size, 0)], [], [(0, 1, 2, 3)])
        else:
            data.from_pydata([ORIGIN], [], [])
        data.update()
    ob = bpy.data.objects.new('MWK14_' + label, data)
    (collection or C.scene.collection).objects.link(ob)
    ob.location = co
    return ob


def select(*items):
    for ob in list(C.selected_objects):
        ob.select_set(False)
    for ob in items:
        ob.select_set(True)
    C.view_layer.objects.active = items[0]
    C.view_layer.update()
    assert set(C.selected_objects) == set(items)


def register(*items, accept=True):
    select(*items)
    v = C.space_data
    assert v.axismeld_live_move_count() == 0
    op = bpy.ops.view3d.axismeld_live
    status = op() if op.poll() else {'POLL_FAILED'}
    count = v.axismeld_live_move_count()
    note('register', names=[o.name for o in items], status=sorted(status), count=count)
    if accept:
        assert status == OK
    else:
        assert status in ({'POLL_FAILED'}, {'CANCELLED'})
    assert count == (len(items) if accept else 0)
    assert C.active_object == items[0] and set(C.selected_objects) == set(items)
    assert v.axismeld_live_reference() is None and not v.axismeld_live_history()


def clear():
    assert bpy.ops.view3d.axismeld_live_clear() == OK
    assert C.space_data.axismeld_live_move_count() == 0


def fixture():
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == OK
    v = C.space_data
    if v.axismeld_live_move_count():
        clear()
    for ob in list(C.scene.objects):
        if ob.name.startswith('MWK14_'):
            bpy.data.objects.remove(ob, do_unlink=True)
    assert not v.axismeld_quad_reference_count()
    tilt = math.radians(20) if route == 'plane' else 0.
    view = C.region.data
    view.view_perspective = 'ORTHO'
    view.view_location = ORIGIN
    view.view_rotation = (math.cos(tilt / 2), math.sin(tilt / 2), 0, 0)
    view.view_distance = 9
    v.show_gizmo = v.show_gizmo_tool = True
    v.axismeld_snap_target = 'OFF'
    ts = C.tool_settings
    ts.use_snap = ts.use_proportional_edit_objects = ts.use_proportional_edit = False
    ts.snap_target = 'CENTER'
    ts.snap_elements = {'EDGE'}
    ts.use_snap_translate = ts.use_snap_nonedit = True
    ts.transform_pivot_point = 'MEDIAN_POINT'
    far = make('far', (0., 0., .45), 2.05)
    collection = None
    if case == 'instance':
        collection = bpy.data.collections.new('MWK14_Source')
        C.scene.collection.children.link(collection)
    near = make('near', (1.45, 0., 1.), .92, collection=collection)
    move = make('move', size=.12)
    if case in {'views', 'status'}:
        return
    if case == 'limits':
        limits(far)
        return
    if case == 'instance':
        inst = bpy.data.objects.new('MWK14_Instance', None)
        C.scene.collection.objects.link(inst)
        inst.instance_type = 'COLLECTION'
        inst.instance_collection = collection
        inst.location.z = 2.
        C.view_layer.update()
        heights = [i.matrix_world.translation.z for i in C.evaluated_depsgraph_get().object_instances
                   if i.is_instance and i.object.original == near]
        note('instance', heights=heights)
        assert heights == [3.]
    if case == 'center':
        front = make('quad', (0., 0., 2.), 3.5)
        C.view_layer.update()
        assert v.axismeld_quad_reference_add(front.session_uid, front.data.session_uid)
    if case == 'edit_cross':
        make('occluder', (0., 0., 2.), 3.5)
    if route == 'vertex':
        make('point', POINT, 0)
    register(far, near)
    if case == 'member':
        select(move, far)
    else:
        select(move)
    if case.startswith('proportional'):
        ts.use_proportional_edit_objects = True
        ts.proportional_size = 5.
        if case == 'proportional_unavailable':
            near.hide_set(True)
    if editing:
        # A single selected corner sits at the origin. Other corners must stay fixed.
        for vert in move.data.vertices:
            vert.co += Vector((.12, .12, 0))
        ts.mesh_select_mode = (True, False, False)
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
        assert bpy.ops.mesh.select_all(action='DESELECT') == OK
        bm = bmesh.from_edit_mesh(move.data)
        bm.verts.ensure_lookup_table()
        bm.verts[0].select_set(True)
        bmesh.update_edit_mesh(move.data, loop_triangles=False, destructive=False)
    assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == OK
    C.view_layer.update()
    C.area.tag_redraw()


def limits(far):
    batch = [make(str(i)) for i in range(33)]
    register(*batch, accept=False)
    register(*batch[:32])
    clear()
    for label in ('shared', 'instancer', 'modified', 'parented', 'animated', 'no_face'):
        bad = make(label, size=0 if label == 'no_face' else 1)
        if label == 'shared':
            make('peer', data=bad.data)
        elif label == 'instancer':
            bad.instance_type = 'VERTS'
        elif label == 'modified':
            bad.modifiers.new('Solidify', 'SOLIDIFY')
        elif label == 'parented':
            bad.parent = batch[0]
        elif label == 'animated':
            assert bad.keyframe_insert(data_path='location', frame=1)
        register(far, bad, accept=False)


def sample(label, expected, tolerance=.045):
    m = obj('move')
    if editing:
        assert C.mode == 'EDIT_MESH' and tuple(m.location) == ORIGIN
        bm = bmesh.from_edit_mesh(m.data)
        actual, = (tuple(v.co) for v in bm.verts if v.select)
        fixed = sorted(tuple(round(x, 5) for x in v.co) for v in bm.verts if not v.select)
        assert fixed == [(0., .24, 0.), (.24, 0., 0.), (.24, .24, 0.)], fixed
    else:
        actual = tuple(m.location)
    note(label, actual=actual, expected=expected, count=C.space_data.axismeld_live_move_count())
    assert math.dist(actual, expected) < tolerance, (label, actual, expected)
    assert math.dist(obj('far').location, (0., 0., .45)) < 1e-5
    assert math.dist(obj('near').location, (1.45, 0., 1.)) < 1e-5
    ts = C.tool_settings
    assert not ts.use_snap and ts.snap_target == 'CENTER' and ts.snap_elements == {'EDGE'}
    assert C.space_data.axismeld_snap_target == 'OFF'


def start():
    origin = xy(ORIGIN)
    if route in ('plane', 'axis'):
        scale = C.preferences.system.ui_scale
        plane = route == 'plane'
        for radius in (range(80, 17, -3) if plane else range(28, 145, 3)):
            dx = radius * scale
            dy = dx * math.cos(math.radians(20)) if plane else 0
            yield from event('MOUSEMOVE', 'NOTHING', (round(origin[0]+dx), round(origin[1]+dy)), 2)
            if (bpy.ops.transform.axismeld_shift_drag.poll() and
                    bpy.ops.transform.axismeld_axis_select.poll() != plane):
                break
        else:
            raise AssertionError('No ' + case + ' handle')
    else:
        yield from motion(ORIGIN)
        assert bpy.ops.transform.axismeld_shift_drag.poll()
        assert not bpy.ops.transform.axismeld_axis_select.poll()
    note('handle', origin=origin, mouse=pos)
    yield from event('LEFTMOUSE')
    yield from event('MOUSEMOVE', 'NOTHING', (pos[0]+15, pos[1]+9))
    if case != 'member' and not case.startswith('proportional'):
        modal(True)


def cancel():
    yield from event('ESC')
    yield from event('ESC', 'RELEASE')
    yield from event('LEFTMOUSE', 'RELEASE')
    modal(False)
    sample('cancel', ORIGIN, 1e-5)


def proportional():
    hidden = case == 'proportional_unavailable'
    assert obj('near').hide_get() == hidden and obj('far').visible_get()
    assert C.space_data.axismeld_live_move_count() == 2
    assert C.tool_settings.use_proportional_edit_objects and C.tool_settings.proportional_size == 5.
    yield from start()
    yield from motion(NEAR)
    note('proportional preview', hidden=hidden, owners=[op.bl_idname for op in C.window.modal_operators],
         far=tuple(obj('far').location), near=tuple(obj('near').location), moved=tuple(obj('move').location))
    sample('proportional blocked', ORIGIN, 1e-5)
    yield from event('LEFTMOUSE', 'RELEASE')
    modal(False)
    sample('proportional release', ORIGIN, 1e-5)
    assert C.tool_settings.use_proportional_edit_objects
    assert C.space_data.axismeld_live_move_count() == 2 and obj('near').hide_get() == hidden


def hide_during_drag():
    # The surface actually hit is still available. Losing the other member
    # must cancel the whole transaction, including a release without motion.
    obj('far').hide_set(True)
    C.view_layer.update()
    note('hidden during drag', release_without_motion=editing)
    if not editing:
        yield from motion((1.65, .12, 1.))
        sample('cancel on motion', ORIGIN, 1e-5)
    yield from event('LEFTMOUSE', 'RELEASE')
    modal(False)
    sample('cancel on release', ORIGIN, 1e-5)
    assert obj('far').hide_get() and C.space_data.axismeld_live_move_count() == 2


def drag():
    if case.startswith('proportional'):
        yield from proportional()
        return
    if route == 'undo':
        assert bpy.ops.ed.undo_push(message='Before multi-surface Move') == OK
    if case == 'unavailable':
        near = obj('near')
        original = near.data
        for change in ('hide', 'replace'):
            if change == 'hide':
                near.hide_set(True)
            else:
                near.data = original.copy()
            C.view_layer.update()
            yield from wait()
            yield from start()
            anchor = free_delta()
            yield from motion(FAR)
            sample(change, tuple(free_delta() - anchor))
            assert C.space_data.axismeld_live_move_count() == 2
            yield from cancel()
            if change == 'hide':
                near.hide_set(False)
            else:
                near.data = original
            C.view_layer.update()
            yield from wait()
    yield from start()
    if case == 'member':
        yield from motion(NEAR)
        owners = [op.bl_idname for op in C.window.modal_operators]
        note('blocked owners', owners=owners)
        assert set(owners) <= {'GIZMOGROUP_OT_gizmo_tweak'}, owners
        sample('blocked', ORIGIN, 1e-5)
        yield from event('LEFTMOUSE', 'RELEASE')
        modal(False)
        assert C.space_data.axismeld_live_move_count() == 2
        assert set(C.selected_objects) == {obj('far'), obj('move')}
        sample('unchanged', ORIGIN, 1e-5)
        return
    anchor = free_delta()
    if route == 'axis':
        yield from motion(NEAR)
        sample('free axis', (free_delta().x - anchor.x, 0., 0.))
    else:
        yield from motion(NEAR)
        sample('near', (*NEAR[:2], 0.) if route == 'plane' else NEAR)
    modal(True)
    if route == 'hide_drag':
        yield from hide_during_drag()
        return
    if case in ('center', 'edit_cross'):
        yield from motion(FAR)
        sample('far', FAR)
        yield from motion((-2.6, -.4, 0))
        miss = tuple(free_delta() - anchor)
        sample('miss', miss)
        yield from cancel()
        if editing:
            assert obj('occluder').visible_get() and obj('occluder').location.z == 2.
            return
        clear()
        assert C.space_data.axismeld_quad_reference_at(0) == obj('quad')
        yield from start()
        anchor = free_delta()
        yield from motion(NEAR)
        sample('quad only', tuple(free_delta() - anchor))
        yield from motion((-2.6, -.4, 0))
        sample('free comparison', miss)
        yield from cancel()
        assert C.space_data.axismeld_quad_references_clear()
        return
    if route == 'vertex':
        yield from event('V')
        yield from motion(POINT)
        assert C.window.axismeld_held_snap_target(C.area) == 'VERTEX'
        sample('temporary', POINT)
        yield from event('V', 'RELEASE')
        yield from motion((1.16, -.46, 1.))
        assert C.window.axismeld_held_snap_target(C.area) == 'OFF'
        sample('restored', (1.16, -.46, 1.))
    if route == 'undo':
        yield from event('LEFTMOUSE', 'RELEASE')
        modal(False)
        sample('commit', NEAR)
        assert bpy.ops.ed.undo() == OK
        yield from wait(8)
        sample('undo', ORIGIN, 1e-5)
        assert bpy.ops.ed.redo() == OK
        yield from wait(8)
        sample('redo', NEAR)
        return
    yield from cancel()


def auxiliary_move():
    # Even a selected reference can move its 3D cursor or texture coordinates.
    # The mesh and the object matrix must remain untouched.
    far = obj('far')
    select(far)
    cursor = case == 'cursor'
    if not cursor:
        far.data.use_auto_texspace = False
    def target():
        return tuple(C.scene.cursor.location if cursor else far.data.texspace_location)

    original = target()
    yield from motion(ORIGIN)
    mode = 'cursor_transform' if cursor else 'texture_space'
    assert bpy.ops.transform.translate('INVOKE_DEFAULT', **{mode: True}) == {'RUNNING_MODAL'}
    yield from wait()
    yield from motion(FAR)
    note('auxiliary move', original=original, preview=target())
    assert math.dist(target(), original) > .5
    yield from event('ESC')
    yield from event('ESC', 'RELEASE')
    modal(False)
    assert math.dist(target(), original) < 1e-5
    sample('references intact', ORIGIN)
    assert C.space_data.axismeld_live_move_count() == 2


def status_targets():
    from bl_ui import space_axismeld_layout as bar

    def rows():
        return bar._status_live_rows(C, bar._source(C))

    def apply(row):
        return bpy.ops.view3d.axismeld_status_live(identity=row[0])

    near, far, move = obj('near'), obj('far'), obj('move')
    view = C.space_data
    select(near, far)
    yield from wait()
    candidate, = rows()
    assert candidate[1][0] == -1 and len(candidate[1][1]) == 2
    # A menu drawn with another selection must never be able to activate the new pair.
    select(near, move)
    assert apply(candidate) == {'CANCELLED'} and not view.axismeld_live_move_count()
    select(near, far)
    assert apply(candidate) == OK and view.axismeld_live_move_count() == 2
    live, = rows()
    assert live[1] == (0, candidate[1][1])
    near.name = '参考 近面 01'
    label, = rows()
    assert label[0] == live[0] and near.name in label[2]
    assert apply(live) == OK and not view.axismeld_live_move_count()
    select(move)
    single, = rows()
    assert len(single[1]) == 3 and apply(single) == OK
    assert view.axismeld_live_reference() == move
    clear()
    select(near, far)
    draw, *history = rows()
    assert draw[1] == candidate[1] and len(history) == 1
    assert apply(draw) == OK
    assert apply(history[0]) == {'CANCELLED'}
    group, recent = rows()
    assert apply(recent) == OK and view.axismeld_live_reference() == move
    assert not view.axismeld_live_move_count() and apply(group) == {'CANCELLED'}
    note('status history restored', label=label[2])
    clear()


def views():
    assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == OK
    yield from wait(12)
    win = C.window
    left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)

    def context(area):
        return C.temp_override(window=win, area=area, region=area.axismeld_active_view_region)

    with context(left):
        register(obj('far'), obj('near'))
    with context(right):
        register(obj('far'), obj('near'), obj('move'))
    with context(left):
        assert C.space_data.axismeld_live_move_count() == 2
        clear()
    with context(right):
        assert C.space_data.axismeld_live_move_count() == 3
        clear()
        select(obj('move'))
        assert bpy.ops.view3d.axismeld_live() == OK
        assert C.space_data.axismeld_live_move_count() == 0
        single = C.space_data.axismeld_live_history()
        assert single
    with context(left):
        register(obj('far'), obj('near'))
        clear()
    with context(right):
        assert C.space_data.axismeld_live_object() == obj('move')
        assert C.space_data.axismeld_live_history() == single
        note('single preserved', history=single)


def suite():
    global case, route, editing
    assert __debug__ and bpy.app.factory_startup and not bpy.app.background
    assert not bpy.app.online_access and not bpy.data.filepath and '--enable-event-simulate' in sys.argv
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    C.preferences.view.show_tooltips = False
    C.preferences.edit.use_global_undo = True
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(12)
    if not C.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)
    assert C.workspace.get('axismeld_maya_layout')
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    for ob in list(C.scene.objects):
        ob.select_set(False)
        ob.hide_set(True)
    for case in sys.argv[sys.argv.index('--')+1:]:
        assert case in CASES
        route = case.removeprefix('edit_')
        editing = case == 'edit' or case.startswith('edit_')
        note('start', editing=editing, route=route)
        fixture()
        yield from wait(10)
        if case == 'views':
            yield from views()
        elif case in {'cursor', 'texture'}:
            yield from auxiliary_move()
        elif case == 'status':
            yield from status_targets()
        elif case != 'limits':
            yield from drag()
        note('pass')
        print('MWK14_OK', case, flush=True)


def tick():
    try:
        win, = C.window_manager.windows
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=area.axismeld_active_view_region):
            next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_017_LIVE_MOVE_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        note('failure', error=traceback.format_exc(), mouse=pos)
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bmesh
    import bpy
    from bpy_extras.view3d_utils import location_3d_to_region_2d, region_2d_to_location_3d
    from mathutils import Vector

    C = bpy.context
    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    C.preferences.use_preferences_save = C.preferences.view.show_splash = False
    case = 'startup'
    pos = [0, 0]
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
