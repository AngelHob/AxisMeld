# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated, serial polygon creation checks in one private Blender window."""
import argparse
from collections import Counter
import hashlib
import json
from math import atan2, tau
import os
from pathlib import Path
import sys
import traceback

CASES = ('once', 'repeat', 'options', 'extras')
OK = {'FINISHED'}
NO = {'CANCELLED'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--only', nargs='+', choices=CASES)
    args = p.parse_args()
    assert __debug__ and sys.platform == 'win32'
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    root, exe, script = args.output.resolve(), args.blender.resolve(strict=True), Path(__file__).resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    cases = [k for k in CASES if not args.only or k in args.only]
    env = isolated_environment(root)
    env['AXM_PRIMITIVE_CASES'] = ' '.join(cases)
    command = [str(exe), '--offline-mode', '--disable-autoexec', '--factory-startup', '--window-border',
               '--window-geometry', '20', '20', '1440', '900', '--enable-event-simulate',
               '--python-exit-code', '1', '--python', str(script)]
    binary, source = sha(exe), sha(script)
    log = root / 'events.log'
    result = run_private(command, env, log, timeout=90+30*len(cases))
    data = log.read_bytes()
    events = root / 'events.jsonl'
    rows = [json.loads(line) for line in events.read_text(encoding='utf8').splitlines()] if events.exists() else []
    completed = [r['case'] for r in rows if r['step'] == 'passed']
    passed = (completed == cases and result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
              and b'PRIMITIVE_ACTIONS_OK' in data and data.rstrip().endswith(b'Blender quit')
              and not any(k in data for k in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
              and (binary, source) == (sha(exe), sha(script)))
    result.update(passed=passed, binary=binary, script=source, cases=cases, completed=completed)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    raise SystemExit(0 if passed else 1)


def record(step, **fields):
    with (ROOT / 'events.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(case=CASE, step=step, **fields), ensure_ascii=False), file=out)


def wait(n=8):
    for _ in range(n):
        yield


def event(key, value='PRESS', x=0, y=0, **kw):
    WIN.event_simulate(type=key, value=value, x=X+x, y=Y+y, **kw)
    yield from wait(3)


def tool():
    return C.workspace.tools.from_space_view3d_mode('OBJECT', create=False).idname


def inventory():
    return (sorted(o.name for o in C.scene.objects), len(bpy.data.meshes),
            sorted(o.name for o in C.selected_objects), getattr(C.active_object, 'name', None))


def command(key):
    from axismeld import adapter
    ok, why = adapter.available(C, key)
    assert ok, (key, why)
    return adapter.run(C, key)


def created(before, label, *, cursor=True):
    C.view_layer.update()
    obj = C.active_object
    assert obj and obj.type == 'MESH' and list(C.selected_objects) == [obj]
    assert obj.name not in before[0] and tuple(obj.users_collection) == (C.collection,)
    assert inventory()[:2] == (sorted(before[0]+[obj.name]), before[1]+1)
    assert ((obj.location - C.scene.cursor.location).length < 1e-5) == cursor
    mesh = obj.data
    assert len(mesh.polygons) and all(p.area > 0 for p in mesh.polygons)
    record('created', label=label, vertices=len(mesh.vertices), faces=len(mesh.polygons),
           size=list(obj.dimensions), origin=list(obj.location), tool=tool())
    return obj


def popup(kind, *, end='RET', stale=False, **values):
    from axismeld.polygon_extras import MESH_OT_axismeld_m3_polygon_extra as Op
    before = inventory()
    commits = []

    def watch(frame, event, result):
        if event == 'return' and frame.f_code is Op.execute.__code__:
            commits.append((frame.f_locals['self'].kind, result))

    previous = sys.getprofile()
    sys.setprofile(watch)
    try:
        record('dialog', shape=kind, values=values, end=end, moved=stale)
        if values:
            status = bpy.ops.mesh.axismeld_m3_polygon_extra('INVOKE_DEFAULT', True, kind=kind.upper(),
                                                       show_options=True, **values)
        else:
            status = command('mesh.create_' + kind + '.options')
        assert status in ({'RUNNING_MODAL'}, {'INTERFACE'}), status
        yield from wait()
        assert inventory() == before
        if stale:
            C.scene.cursor.location.x += 1
        yield from event(end)
        yield from event(end, 'RELEASE')
        yield from wait()
    finally:
        sys.setprofile(previous)
    assert not WIN.modal_operators
    rejected = stale or (kind == 'torus' and values.get('wire') == 1.0)
    expected = [] if end == 'ESC' else [(kind.upper(), NO if rejected else OK)]
    assert commits == expected, (kind, commits, expected)
    if rejected or not commits:
        assert inventory() == before
        return None
    return created(before, kind)


def options():
    yield from popup('cube', end='ESC')
    yield from popup('plane', stale=True)
    yield from popup('torus', wire=1.0, radius=1.0)
    for kind, verts, faces in (
            ('cube', 8, 6), ('plane', 121, 100), ('disc', 32, 1),
            ('cylinder', 40, 22), ('cone', 21, 21), ('torus', 400, 400),
            ('sphere', 382, 400), ('prism', 6, 5), ('pyramid', 5, 5)):
        obj = yield from popup(kind)
        mesh = obj.data
        assert (len(mesh.vertices), len(mesh.polygons)) == (verts, faces), kind
        if kind in {'prism', 'pyramid'}:
            for edge in mesh.edges:
                a, b = (mesh.vertices[i].co for i in edge.vertices)
                assert abs((a-b).length - (2 if abs(a.z-b.z) > 1.5 else 1)) < 1e-5
    for kind, values, size in (
            ('cube', dict(width=3, depth=2, height=4), (3, 2, 4)),
            ('plane', dict(width=5, height=3, columns=7, rows=2), (5, 3, 0))):
        obj = yield from popup(kind, **values)
        assert all(abs(a-b) < 1e-5 for a, b in zip(obj.dimensions, size))
        if kind == 'plane':
            assert (len(obj.data.vertices), len(obj.data.polygons)) == (24, 14)


def closed(obj):
    import bmesh
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        assert all(v.is_manifold for v in bm.verts) and all(e.is_contiguous for e in bm.edges)
        assert bm.calc_volume(signed=True) > 0
    finally:
        bm.free()


def extras():
    for radius in (1, 2):
        if radius == 1:
            before = inventory()
            assert command('mesh.create_soccer_ball') == OK
            obj = created(before, 'soccer body')
        else:
            obj = yield from popup('soccer_ball', radius=radius)
        closed(obj)
        mesh = obj.data
        assert (len(mesh.vertices), len(mesh.edges)) == (60, 90)
        assert Counter(len(p.vertices) for p in mesh.polygons) == {5: 12, 6: 20}
        assert all(abs(v.co.length-radius) < 1e-5 for v in mesh.vertices)
        for edge in mesh.edges:
            a, b = (mesh.vertices[i].co for i in edge.vertices)
            assert abs((a-b).length / radius - .40355) < .0002
    pipe = yield from popup('pipe', radius=2, wall=.25, height=3, segments=14)
    closed(pipe)
    assert Counter(round(v.co.xy.length, 3) for v in pipe.data.vertices) == {2: 28, 1.75: 28}
    assert abs(pipe.dimensions.z - 3) < 1e-5
    gear = yield from popup('gear', radius=2, bore=.6, teeth=11, tooth_height=.25)
    closed(gear)
    assert Counter(round(v.co.xy.length, 3) for v in gear.data.vertices) == {.6: 88, 2: 44, 2.25: 44}
    raised = {round(atan2(v.co.y, v.co.x)*44/tau) % 44 for v in gear.data.vertices if v.co.xy.length > 2.1}
    assert len(raised) == 22 and sum((i-1) % 44 not in raised for i in raised) == 11
    signs = []
    for reverse in (False, True):
        obj = yield from popup('helix', radius=2, wire=.1, height=4, coils=2, steps=16,
                               segments=6, reverse=reverse)
        closed(obj)
        assert Counter(len(p.vertices) for p in obj.data.polygons) == {4: 192, 6: 2}
        assert abs(obj.dimensions.z - 4) < 1e-4
        # At one quarter-turn every vertex of the section lies in the YZ plane.
        # No specific starting angle of the six-sided profile is required.
        level = -1.9 + 3.8 * 4 / 32
        station = [v.co for v in obj.data.vertices if abs(v.co.x) < 1e-4 and abs(v.co.z - level) < .101]
        assert len(station) == 6, station
        y = sum(p.y for p in station) / 6
        assert abs(abs(y) - 1.9) < 1e-4
        assert abs(sum(p.z for p in station) / 6 - level) < 1e-4
        assert all(abs((p.y - y)**2 + (p.z - level)**2 - .1**2) < 1e-5 for p in station)
        signs.append(y)
    assert signs[0]*signs[1] < 0




def settings():
    from axismeld import adapter, modeling_adapter
    from axismeld.creation_hotbox import INTERACTIVE, EXIT_AFTER
    return (modeling_adapter.command_state(C, INTERACTIVE), modeling_adapter.command_state(C, EXIT_AFTER),
            adapter.available(C, EXIT_AFTER)[0])


def enable():
    from axismeld.creation_hotbox import INTERACTIVE
    assert settings() == (('checkbox', False), ('checkbox', True), False)
    assert command(INTERACTIVE) == OK
    assert settings() == (('checkbox', True), ('checkbox', True), True)


def snap():
    return C.tool_settings.use_snap, frozenset(C.tool_settings.snap_elements)


def gesture(kind):
    from axismeld import primitive_workflow
    from axismeld.creation_hotbox import PLACEMENT
    args = getattr(primitive_workflow, 'placement_args', None)
    item = PLACEMENT.get('mesh.create_' + kind)
    return args(item[0]) if args and item else None


def waiting(kind):
    op, = WIN.modal_operators
    assert op.bl_idname == 'VIEW3D_OT_interactive_add'
    props = op.properties
    args = gesture(kind)
    assert props.wait_for_input and props.axismeld_repeat
    assert (props.axismeld_shape, props.primitive_type) == (args['axismeld_shape'], args['primitive_type'])


def end_repeat(kind):
    waiting(kind)
    before, initial, snapping = inventory(), tool(), snap()
    yield from event('ESC')
    yield from event('ESC', 'RELEASE')
    yield from wait()
    assert not WIN.modal_operators and inventory() == before
    assert tool() == initial and snap() == snapping


def place(kind, *, cancel='', shift=0, continuous=False):
    modern = bool(gesture(kind))
    single_drag = modern and kind in {'sphere', 'plane'}
    before = inventory()
    initial, snapping = tool(), snap()
    record('placing', shape=kind, cancel=cancel, tool=initial)
    x = shift-65
    yield from event('MOUSEMOVE', 'NOTHING', x, -66)
    if not continuous:
        assert command('mesh.create_' + kind) == {'RUNNING_MODAL'}
        yield from wait(3)
        assert any(op.bl_idname == 'VIEW3D_OT_interactive_add' for op in WIN.modal_operators)
    if cancel != 'waiting':
        yield from event('LEFTMOUSE', 'PRESS', x, -66)
        yield from event('MOUSEMOVE', 'NOTHING', shift, -31)
        yield from event('MOUSEMOVE', 'NOTHING', shift+46, 5)
        assert any(op.bl_idname == 'VIEW3D_OT_interactive_add' for op in WIN.modal_operators)
        assert inventory() == before
        if cancel != 'base':
            yield from event('LEFTMOUSE', 'RELEASE', shift+46, 5)
            if not single_drag:
                yield from event('MOUSEMOVE', 'NOTHING', shift+46, 87)
                assert any(op.bl_idname == 'VIEW3D_OT_interactive_add' for op in WIN.modal_operators)
    if cancel or not single_drag:
        assert inventory() == before
    if cancel:
        yield from event('ESC')
        yield from event('ESC', 'RELEASE')
        if cancel == 'base':
            yield from event('LEFTMOUSE', 'RELEASE')
    elif not single_drag:
        yield from event('LEFTMOUSE', 'PRESS', shift+46, 87)
        if modern:
            # Mesh torus sets the section radius, other solids set height.
            yield from event('MOUSEMOVE', 'NOTHING', shift+46, 55)
            assert inventory() == before
            yield from event('LEFTMOUSE', 'RELEASE', shift+46, 55)
        else:
            yield from event('LEFTMOUSE', 'RELEASE', shift+46, 87)
    yield from wait()
    if modern and continuous and not cancel:
        waiting(kind)
    else:
        assert not WIN.modal_operators
    assert initial == tool() and snap() == snapping
    if cancel:
        assert inventory() == before
        record('cancelled', phase=cancel)
        return
    obj = created(before, kind, cursor=False)
    if kind != 'plane':
        closed(obj)
    sizes = Counter(len(p.vertices) for p in obj.data.polygons)
    record('faces', shape=kind, sizes=sizes)
    if kind == 'cube':
        assert sizes == {4: 6}
    elif kind == 'cylinder':
        assert sizes == {4: 32, 32: 2}
    elif kind == 'plane':
        assert len(obj.data.vertices) == 4 and sizes == {4: 1}
    elif kind == 'torus':
        assert sizes == {4: 48 * 12}
    elif kind == 'cone':
        assert sizes == {3: 32, 32: 1}
    else:
        assert kind == 'sphere' and sizes == {3: 64, 4: 448}


def once():
    from axismeld.creation_hotbox import INTERACTIVE
    enable()
    assert bpy.ops.ed.undo_push(message='Before placement') == OK
    for phase in ('waiting', 'base', 'depth'):
        yield from place('cube', cancel=phase)
    extra = [kind for kind in ('plane', 'torus') if gesture(kind)]
    for kind in ('cube', 'cylinder', 'cone', 'sphere', *extra):
        before = inventory()
        yield from place(kind)
        yield from event('LEFT_CTRL', ctrl=True)
        yield from event('Z', ctrl=True)
        yield from event('Z', 'RELEASE', ctrl=True)
        yield from event('LEFT_CTRL', 'RELEASE')
        yield from wait()
        assert inventory() == before, (kind, before, inventory())
        record('undone', shape=kind)
    assert command(INTERACTIVE) == OK


def repeat():
    from axismeld.creation_hotbox import INTERACTIVE, EXIT_AFTER
    enable()
    assert command(EXIT_AFTER) == OK
    assert settings() == (('checkbox', True), ('checkbox', False), True)
    initial = tool()
    obj = yield from popup('cube')
    assert tool() == initial and tuple(obj.dimensions) == (1, 1, 1)
    modern = bool(gesture('cube'))
    assert command('mesh.create_cube') == ({'RUNNING_MODAL'} if modern else OK)
    yield from wait()
    assert tool() == (initial if modern else 'builtin.primitive_cube_add')
    if modern:
        waiting('cube')
    for shift in (-95, 95):
        yield from place('cube', continuous=True, shift=shift)
    if modern:
        yield from end_repeat('cube')
    assert command(EXIT_AFTER) == OK
    yield from wait()
    assert tool() == (initial if modern else 'builtin.select_box')
    assert command(EXIT_AFTER) == OK
    assert command('mesh.create_cylinder') == ({'RUNNING_MODAL'} if modern else OK)
    yield from wait()
    assert tool() == (initial if modern else 'builtin.primitive_cylinder_add')
    if modern:
        yield from end_repeat('cylinder')
    assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == OK
    yield from wait()
    assert command(EXIT_AFTER) == OK
    assert command(INTERACTIVE) == OK
    assert tool() == 'builtin.move'
    assert settings() == (('checkbox', False), ('checkbox', True), False)
    assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == OK


def scenario():
    global WIN, CASE, X, Y
    from mathutils import Quaternion
    WIN, = C.window_manager.windows
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert bpy.ops.workspace.axismeld_maya_layout() == OK
    yield from wait(24)
    tasks = dict(once=once, repeat=repeat, options=options, extras=extras)
    for CASE in os.environ['AXM_PRIMITIVE_CASES'].split():
        record('start')
        name = 'Primitives ' + CASE
        scene = bpy.data.scenes.new(name)
        collection = bpy.data.collections.new(name)
        scene.collection.children.link(collection)
        WIN.scene = scene
        yield from wait()
        assert WIN.scene == scene and not scene.objects and not WIN.modal_operators
        scene.cursor.location = (7, -3, 2)
        layer = WIN.view_layer
        layer.active_layer_collection = layer.layer_collection.children[name]
        area = max((a for a in WIN.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        assert region.width >= 430 and region.height >= 340
        X, Y = region.x+region.width//2, region.y+region.height//2
        rv = area.spaces.active.region_3d
        rv.view_perspective = 'ORTHO'
        rv.view_location = (0, 0, 0)
        rv.view_distance = 8
        rv.view_rotation = Quaternion((1, 0, 0), tau/7)
        yield from event('MOUSEMOVE', 'NOTHING')
        steps = tasks[CASE]()
        while True:
            with C.temp_override(window=WIN, area=area, region=region):
                assert C.scene.name == C.collection.name == name and C.mode == 'OBJECT'
                try:
                    next(steps)
                except StopIteration:
                    break
            yield
        yield from wait()
        assert not WIN.modal_operators and not bpy.data.filepath
        record('passed', scene=name, objects=[o.name for o in WIN.scene.objects])


def start():
    global C, ROOT
    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
    C = bpy.context
    assert not bpy.data.filepath
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    steps = scenario()

    def tick():
        try:
            next(steps)
            return .025
        except StopIteration:
            print('PRIMITIVE_ACTIONS_OK', flush=True)
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except BaseException:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    if 'bpy' in sys.modules:
        import bpy
        start()
    else:
        launch()
