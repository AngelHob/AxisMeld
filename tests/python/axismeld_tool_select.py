# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check selection drags while other tools stay active on an isolated Windows desktop."""
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    import argparse
    import hashlib
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--lasso', action='store_true', help='Exercise lasso selection and its transform fallback')
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('A private Windows desktop is required')
    script = Path(__file__).resolve()
    sys.path[:0] = [str(script.parent), str(Path.cwd() / 'tests' / 'python')]
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    log = output / 'events.log'
    # --factory-startup would draw the native toolbar first and mask the bug.
    command = [str(binary), '--offline-mode', '--disable-autoexec',
               '--window-border', '--window-geometry', '80', '80', '1440', '900',
               '--enable-event-simulate', '--python-exit-code', '1', '--python', str(script)]
    with tempfile.TemporaryDirectory(prefix='tool-select-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        if args.lasso:
            command.extend(['--', '--lasso'])
        result = run_private(command, env, log, timeout=180)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    data = log.read_bytes()
    evidence = output / 'samples.json'
    tests = json.loads(evidence.read_text(encoding='utf8')) if evidence.is_file() else {}
    result['cases'] = len(tests)
    result['failed'] = [label for label, record in tests.items() if not record['passed']]
    result['passed'] = (bool(tests) and not result['returncode'] and not result['foreground'] and
                        not result['failed'] and b'AXISMELD_TOOL_SELECT_PASS' in data and
                        b'Traceback' not in data and b'property not found' not in data)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
prefs = C.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = False
prefs.view.show_tooltips = False
prefs.view.language = 'en_US'
prefs.view.use_translate_interface = True
prefs.edit.use_global_undo = True
records = {}


def wait(n=6):
    for _ in range(n):
        yield


def override(win, region='UI'):
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    return C.temp_override(window=win, area=area, region=next(r for r in area.regions if r.type == region))


def snap(win, name):
    with override(win):
        path = ART / (name + '.png')
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        assert path.stat().st_size


def check(label, passed, **data):
    records[label] = dict(passed=passed, **data)
    (ART / 'samples.json').write_text(json.dumps(records, indent=2), encoding='utf8')
    print('PASS' if passed else 'FAIL', label, flush=True)
    assert passed, label


def key(win, point, kind, **mods):
    x, y = point
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y, **mods)
    yield from wait(3)
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type=kind, value=value, x=x, y=y, **mods)
        yield from wait(2)
    yield from wait(6)


def start(win):
    yield from wait(50)
    assert win.workspace.get('axismeld_maya_layout') == 1
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    with override(win, 'WINDOW'):
        scene = C.scene
        for name in ('Light', 'Camera'):
            bpy.data.objects[name].hide_set(True)
        cube = scene.objects['Cube']
        cube.location.x = -3
        other = cube.copy()
        other.name = 'Other'
        other.data = cube.data.copy()
        other.location.x = 3
        cube.users_collection[0].objects.link(other)
        C.view_layer.update()
        region = C.space_data.region_3d
        region.view_perspective = 'ORTHO'
        region.view_rotation = (1, 0, 0, 0)
        region.view_location = (0, 0, 0)
        region.view_distance = 16
        region.update()
        C.area.tag_redraw()
    yield from wait(12)


def point(win, x, y):
    with override(win, 'WINDOW'):
        r = C.region
        p = location_3d_to_region_2d(r, C.space_data.region_3d, Vector((x, y, 0)))
        assert p and 0 < p.x < r.width and 0 < p.y < r.height, (x, y, p, r.width, r.height)
        return r.x + round(p.x), r.y + round(p.y)


def drag(win, start, end, label, *, button='LEFTMOUSE', lasso=False, cancel=False, **mods):
    x, y = start
    held = [('LEFT_' + k.upper(), k) for k in ('shift', 'ctrl', 'alt') if mods.get(k)]
    for event, _ in held:
        win.event_simulate(type=event, value='PRESS', x=x, y=y, **mods)
        yield from wait(2)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y, **mods)
    yield from wait(3)
    win.event_simulate(type=button, value='PRESS', x=x, y=y, **mods)
    yield from wait(3)
    if lasso:
        # Exceed the drag threshold before tracing all four corners. The initial
        # PRESS alone is not necessarily recorded in Blender's lasso polyline.
        path = ((x, y + 16), start, (end[0], y), end, (x, end[1]), (x, y - 1))
    else:
        path = [(round(x + (end[0] - x) * i / 5), round(y + (end[1] - y) * i / 5)) for i in range(1, 6)]
    for x, y in path:
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y, **mods)
        yield from wait(2)
    if label:
        snap(win, label + '-drag')
    if cancel:
        yield from key(win, (x, y), 'ESC', **mods)
    win.event_simulate(type=button, value='RELEASE', x=x, y=y, **mods)
    for event, name in reversed(held):
        mods[name] = False
        win.event_simulate(type=event, value='RELEASE', x=x, y=y, **mods)
        yield from wait(2)
    yield from wait(8)
    if label:
        snap(win, label + '-after')


def state(win):
    with override(win, 'WINDOW'):
        tool = C.workspace.tools.from_space_view3d_mode(C.mode, create=False)
        return dict(id=tool.idname, fallback=tool.idname_fallback, drag=C.tool_settings.workspace_tool_type,
                    mode=C.mode, selected=sorted(o.name for o in C.selected_objects),
                    transforms={n: [list(row) for row in C.scene.objects[n].matrix_world]
                                for n in ('Cube', 'Other')})


def select(win, *names):
    with override(win, 'WINDOW'):
        for name in ('Cube', 'Other'):
            ob = C.scene.objects[name]
            ob.select_set(name in names)
            ob.location.x = -3 if name == 'Cube' else 3
            ob.location.y = 0
            ob.rotation_euler = (0, 0, 0)
            ob.scale = (1, 1, 1)
        C.view_layer.objects.active = C.scene.objects[names[0]] if names else None
        C.view_layer.update()
        C.area.tag_redraw()
    yield from wait(7)


def set_tool(win, name, *, fallback=False):
    with override(win, 'WINDOW'):
        assert bpy.ops.wm.tool_set_by_id(name=name, as_fallback=fallback) == {'FINISHED'}
    yield from wait()


def rectangle(win, name, tool, initial=('Cube',), expected=('Other',), **mods):
    yield from select(win, *initial)
    before = state(win)
    assert before['id'] == 'builtin.' + tool and before['selected'] == sorted(initial)
    yield from drag(win, point(win, 4.6, 1.6), point(win, 1.4, -1.6), name, **mods)
    after = state(win)
    check(name, after == dict(before, selected=sorted(expected)), before=before, after=after)


def object_cases(win):
    for event, tool in (('W', 'move'), ('E', 'rotate'), ('R', 'scale')):
        yield from key(win, point(win, 0, 3), event)
        yield from rectangle(win, tool, tool)
        yield from rectangle(win, tool + '-empty', tool, initial=())
    yield from set_tool(win, 'builtin.transform')
    yield from rectangle(win, 'combined', 'transform')

    for event, tool in (('Q', 'select_box'), ('W', 'move')):
        yield from key(win, point(win, 0, 3), event)
        both = ('Cube', 'Other')
        yield from rectangle(win, tool + '-toggle-on', tool, expected=both, shift=True)
        yield from rectangle(win, tool + '-toggle-off', tool, both, ('Cube',), shift=True)
        yield from rectangle(win, tool + '-subtract', tool, both, ('Cube',), ctrl=True)
        yield from rectangle(win, tool + '-add', tool, expected=both, ctrl=True, shift=True)
        if event == 'Q':
            with override(win, 'WINDOW'):
                box = C.workspace.tools.from_space_view3d_mode('OBJECT').operator_properties('view3d.select_box')
                box.mode = 'AND'
            yield from rectangle(win, 'intersect', tool, expected=())
            with override(win, 'WINDOW'):
                C.workspace.tools.from_space_view3d_mode('OBJECT').operator_properties('view3d.select_box').mode = 'SET'

    yield from select(win, 'Cube')
    yield from key(win, point(win, 3, 0), 'LEFTMOUSE')
    check('click', state(win)['selected'] == ['Other'])
    yield from select(win, 'Cube')
    with override(win, 'WINDOW'):
        assert bpy.ops.ed.undo_push(message='Before box selection') == {'FINISHED'}
    yield from drag(win, point(win, 4.6, 1.6), point(win, 1.4, -1.6), 'history')
    assert state(win)['selected'] == ['Other']
    yield from key(win, point(win, 0, 3), 'Z', ctrl=True)
    check('undo', state(win)['selected'] == ['Cube'])
    yield from key(win, point(win, 0, 3), 'Y', ctrl=True)
    check('redo', state(win)['selected'] == ['Other'])


def handle_cases(win):
    yield from select(win, 'Cube')
    yield from key(win, point(win, 0, 3), 'W')
    x, y = point(win, -3, 0)
    for radius in range(35, 148, 4):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x + radius, y=y)
        yield from wait(2)
        with override(win, 'WINDOW'):
            if bpy.ops.transform.axismeld_axis_select.poll():
                break
    else:
        raise AssertionError('No move handle')
    yield from drag(win, (x + radius, y), (x + radius + 58, y + 22), 'handle')
    with override(win, 'WINDOW'):
        loc = C.scene.objects['Cube'].location
        check('handle', loc.x > -2.8 and abs(loc.y) < .001 and abs(loc.z) < .001 and
              state(win)['selected'] == ['Cube'], location=list(loc))
    with override(win, 'WINDOW'):
        C.space_data.show_gizmo = False
    yield from rectangle(win, 'hidden-gizmos', 'move')
    with override(win, 'WINDOW'):
        C.space_data.show_gizmo = True
    yield from select(win, 'Cube')
    yield from drag(win, point(win, 4.6, 1.6), point(win, 1.4, -1.6), 'middle', button='MIDDLEMOUSE')
    check('middle', state(win)['selected'] == ['Cube'] and C.scene.objects['Cube'].location.x != -3)
    yield from select(win, 'Cube')
    before = state(win)
    with override(win, 'WINDOW'):
        rotation = C.space_data.region_3d.view_rotation.copy()
    yield from drag(win, point(win, 4.6, 1.6), point(win, 1.4, -1.6), 'navigate', alt=True)
    with override(win, 'WINDOW'):
        view = C.space_data.region_3d
        check('navigate', view.view_rotation != rotation and state(win) == before)
        view.view_rotation = rotation
        view.view_perspective = 'ORTHO'
        view.update()
    yield from wait()


def mesh_cases(win):
    yield from select(win, 'Cube')
    with override(win, 'WINDOW'):
        C.space_data.shading.show_xray = True
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from wait()
    for event, tool in (('W', 'move'), ('E', 'rotate'), ('R', 'scale')):
        with override(win, 'WINDOW'):
            bpy.ops.mesh.select_all(action='DESELECT')
        yield from key(win, point(win, 0, 3), event)
        yield from drag(win, point(win, -4.6, 1.6), point(win, -3.5, -1.6), 'mesh-' + tool)
        with override(win, 'WINDOW'):
            mesh = bmesh.from_edit_mesh(C.edit_object.data)
            selected = [list(v.co) for v in mesh.verts if v.select]
            check('mesh-' + tool, state(win)['id'] == 'builtin.' + tool and len(selected) == 4 and
                  all(v[0] == -1 for v in selected) and len(mesh.verts) == 8, selected=selected)
    yield from set_tool(win, 'builtin.knife')
    yield from key(win, point(win, -3, 0), 'LEFTMOUSE')
    owners = [op.bl_idname for op in win.modal_operators]
    yield from key(win, point(win, -3, 0), 'ESC')
    check('knife', 'MESH_OT_knife_tool' in owners and state(win)['id'] == 'builtin.knife', owners=owners)
    with override(win, 'WINDOW'):
        C.space_data.shading.show_xray = False
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from wait()


def other_tools(win):
    yield from select(win, 'Cube')
    yield from set_tool(win, 'builtin.annotate')
    before = state(win)
    assert C.scene.annotation is None
    yield from drag(win, point(win, 4.6, 1.6), point(win, 1.4, -1.6), 'annotate')
    check('annotate', C.scene.annotation is not None and state(win) == before)

    with override(win, 'WINDOW'):
        assert bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0)) == {'FINISHED'}
        rig = C.active_object
        bone = rig.data.edit_bones[0]
        bone.head, bone.tail = (-.8, 0, 0), (.8, 0, 0)
        bpy.ops.armature.select_all(action='DESELECT')
    yield from wait()
    for mode in ('EDIT_ARMATURE', 'POSE'):
        if mode == 'POSE':
            with override(win, 'WINDOW'):
                assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
                bpy.ops.pose.select_all(action='DESELECT')
            yield from wait()
        yield from key(win, point(win, 0, 3), 'W')
        yield from drag(win, point(win, 1.6, 1.6), point(win, -1.6, -1.6), mode)
        with override(win, 'WINDOW'):
            selected = C.selected_editable_bones if mode == 'EDIT_ARMATURE' else C.selected_pose_bones
            check(mode, C.mode == mode and state(win)['id'] == 'builtin.move' and len(selected or ()) == 1)
    with override(win, 'WINDOW'):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        rig.hide_set(True)
    yield from wait()


def native_interface(win):
    with C.temp_override(window=win):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield from wait(12)
    prefs_win, area = next((w, a) for w in C.window_manager.windows for a in w.screen.areas if a.type == 'PREFERENCES')
    with C.temp_override(window=prefs_win, area=area):
        assert bpy.ops.wm.axismeld_interface_mode(native=True) == {'FINISHED'}
    yield from wait(12)
    with C.temp_override(window=prefs_win, area=area):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield from wait(12)
    assert C.preferences.view.use_axismeld_blender_ui
    assert C.window_manager.keyconfigs.active.name == 'Blender'
    assert not win.workspace.get('axismeld_maya_layout')


def native_box(win):
    yield from native_interface(win)
    yield from set_tool(win, 'builtin.select_box')
    both = ('Cube', 'Other')
    yield from rectangle(win, 'native-shift', 'select_box', both, both, shift=True)
    yield from rectangle(win, 'native-intersect', 'select_box', expected=(), ctrl=True, shift=True)


def preferences(win):
    yield from set_tool(win, 'builtin.move')
    yield from set_tool(win, 'builtin.select_lasso', fallback=True)
    yield from key(win, point(win, 0, 3), 'E')
    check('custom-fallback', state(win)['fallback'] == 'builtin.select_lasso')
    yield from set_tool(win, 'builtin.select_box', fallback=True)
    yield from key(win, point(win, 0, 3), 'W')
    yield from select(win, 'Cube')
    with override(win, 'WINDOW'):
        C.tool_settings.workspace_tool_type = 'DEFAULT'
    yield from drag(win, point(win, 4.6, 1.6), point(win, 1.4, -1.6), 'direct')
    check('direct', state(win)['selected'] == ['Cube'] and C.scene.objects['Cube'].location.x != -3)
    with override(win, 'WINDOW'):
        C.tool_settings.workspace_tool_type = 'FALLBACK'
    yield from select(win, 'Cube')
    km = C.window_manager.keyconfigs.user.keymaps['3D View Tool: Select Box (fallback)']
    item = next(i for i in km.keymap_items if i.idname == 'view3d.select_box' and i.shift and not i.ctrl)
    item.properties.mode = 'AND'
    C.window_manager.keyconfigs.update()
    yield from wait()
    yield from rectangle(win, 'user-mode', 'move', expected=(), shift=True)


def lasso_cases(win):
    # Enter the active tool via the actual Q + LMB east stroke, then keep it
    # selected as the auxiliary tool while switching transform tools.
    x, y = point(win, 0, 0)
    for event, value, offset in (('MOUSEMOVE', 'NOTHING', 0), ('Q', 'PRESS', 0),
                                 ('LEFTMOUSE', 'PRESS', 0), ('MOUSEMOVE', 'NOTHING', 120),
                                 ('LEFTMOUSE', 'RELEASE', 120), ('Q', 'RELEASE', 120)):
        win.event_simulate(type=event, value=value, x=x + offset, y=y)
        yield from wait(5)
    check('q-lasso', state(win)['id'] == 'builtin.select_lasso' and not win.modal_operators)
    both = ('Cube', 'Other')
    left, right = ('Cube',), ('Other',)

    def gesture(name, initial, expected, **options):
        yield from select(win, *initial)
        before = state(win)
        yield from drag(win, point(win, 4.6, 1.6), point(win, 1.4, -1.6), None, lasso=True, **options)
        after = state(win)
        check(name, after == dict(before, selected=list(expected)), before=before, after=after)

    yield from gesture('plain', left, right)
    yield from gesture('shift-on', left, both, shift=True)
    yield from gesture('shift-off', both, left, shift=True)
    yield from gesture('ctrl', both, left, ctrl=True)
    yield from gesture('add', left, both, ctrl=True, shift=True)
    yield from gesture('add-existing', both, both, ctrl=True, shift=True)
    yield from gesture('cancel', left, left, cancel=True)
    with override(win, 'WINDOW'):
        C.workspace.tools.from_space_view3d_mode('OBJECT').operator_properties('view3d.select_lasso').mode = 'AND'
    yield from gesture('intersect', left, ())
    with override(win, 'WINDOW'):
        C.workspace.tools.from_space_view3d_mode('OBJECT').operator_properties('view3d.select_lasso').mode = 'SET'
    for event, tool in (('W', 'move'), ('E', 'rotate'), ('R', 'scale')):
        yield from key(win, point(win, 0, 3), event)
        if event == 'W':
            yield from set_tool(win, 'builtin.select_lasso', fallback=True)
        assert state(win)['id'] == 'builtin.' + tool and state(win)['fallback'] == 'builtin.select_lasso'
        yield from gesture(tool + '-toggle', both, left, shift=True)
        yield from gesture(tool + '-add', left, both, ctrl=True, shift=True)

    yield from select(win, *left)
    with override(win, 'WINDOW'):
        assert bpy.ops.ed.undo_push(message='Before lasso selection') == {'FINISHED'}
    yield from gesture('history', left, both, ctrl=True, shift=True)
    yield from key(win, point(win, 0, 3), 'Z', ctrl=True)
    check('undo', state(win)['selected'] == list(left))
    yield from key(win, point(win, 0, 3), 'Y', ctrl=True)
    check('redo', state(win)['selected'] == list(both))

    yield from select(win, *left)
    with override(win, 'WINDOW'):
        C.space_data.shading.show_xray = True
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_all(action='SELECT')
    yield from wait()
    yield from set_tool(win, 'builtin.select_lasso')
    for name, options, count in (('mesh-toggle', dict(shift=True), 4), ('mesh-add', dict(shift=True, ctrl=True), 8)):
        yield from drag(win, point(win, -4.6, 1.6), point(win, -3.5, -1.6), name, lasso=True, **options)
        with override(win, 'WINDOW'):
            mesh = bmesh.from_edit_mesh(C.edit_object.data)
            selected = [list(v.co) for v in mesh.verts if v.select]
            check(name, len(mesh.verts) == 8 and len(selected) == count and
                  (count == 8 or all(co[0] == 1 for co in selected)), selected=selected)
    with override(win, 'WINDOW'):
        C.space_data.shading.show_xray = False
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from wait()
    yield from set_tool(win, 'builtin.select_lasso')
    km = C.window_manager.keyconfigs.user.keymaps['3D View Tool: Select Lasso']
    item = next(i for i in km.keymap_items if i.idname == 'view3d.select_lasso' and i.shift and not i.ctrl)
    item.properties.mode = 'AND'
    C.window_manager.keyconfigs.update()
    yield from wait()
    yield from gesture('user-mode', left, (), shift=True)
    yield from native_interface(win)
    yield from set_tool(win, 'builtin.select_lasso')
    yield from gesture('native-shift', both, both, shift=True)
    yield from gesture('native-intersect', left, (), ctrl=True, shift=True)


def suite():
    win = C.window
    yield from start(win)
    if '--lasso' in sys.argv:
        yield from lasso_cases(win)
        return
    yield from object_cases(win)
    yield from handle_cases(win)
    yield from mesh_cases(win)
    yield from other_tools(win)
    yield from preferences(win)
    yield from native_box(win)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        print('AXISMELD_TOOL_SELECT_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0, persistent=True)
