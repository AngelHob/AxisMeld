# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated, serial object action checks in one private Blender window."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

CASES = ('lod', 'color', 'smooth', 'wrap', 'soft', 'boolean')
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
    env['AXM_OBJECT_CASES'] = ' '.join(cases)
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
              and b'OBJECT_ACTIONS_OK' in data and data.rstrip().endswith(b'Blender quit')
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


def dialog(cls, *, expect=OK, **props):
    # Observe the actual native dialog's Python execution, including intentional rejections.
    commits = []
    code = cls.execute.__code__

    def watch(frame, event, value):
        if event == 'return' and frame.f_code is code:
            commits.append(value)

    module, name = cls.bl_idname.split('.')
    op = getattr(getattr(bpy.ops, module), name)
    previous = sys.getprofile()
    sys.setprofile(watch)
    try:
        assert op('INVOKE_DEFAULT', **props) in ({'RUNNING_MODAL'}, {'INTERFACE'})
        yield from wait()
        for value in ('PRESS', 'RELEASE'):
            WIN.event_simulate(type='RET', value=value, x=X, y=Y)
            yield from wait(5)
    finally:
        sys.setprofile(previous)
    record(name, options=props, results=[sorted(s) if s else [] for s in commits])
    assert commits == [expect] and not WIN.modal_operators, (name, commits, props)
    C.view_layer.update()


def select(obj, *others):
    C.view_layer.update()
    for o in list(C.selected_objects):
        o.select_set(False)
    for o in (obj, *others):
        o.select_set(True)
    C.view_layer.objects.active = obj
    C.view_layer.update()
    assert C.active_object == obj and set(C.selected_objects) == {obj, *others}


def cube(size=2, at=(0, 0, 0)):
    assert bpy.ops.mesh.primitive_cube_add(size=size, location=at) == OK
    C.view_layer.update()
    return C.active_object


def inventory():
    return tuple(frozenset(x.session_uid for x in group) for group in (
        bpy.data.objects, bpy.data.meshes, bpy.data.collections, bpy.data.node_groups))


def coords(mesh):
    return tuple(tuple(v.co) for v in mesh.vertices)


def original(obj):
    mesh = obj.data
    return (mesh.session_uid, tuple(map(tuple, obj.matrix_world)), coords(mesh),
            tuple(tuple(e.vertices) for e in mesh.edges), tuple(tuple(f.vertices) for f in mesh.polygons),
            tuple(m.session_uid for m in mesh.materials), obj.hide_render, obj.hide_viewport,
            tuple(c.session_uid for c in obj.users_collection))


def evaluated(obj):
    C.view_layer.update()
    return obj.evaluated_get(C.evaluated_depsgraph_get()).data


def close(a, b, tol=2e-5):
    assert len(a) == len(b) and all(abs(x-y) < tol for x, y in zip(a, b)), (a, b)


def lod():
    from axismeld import manual_lods, model_lods, lod_members as groups
    generate = model_lods.OBJECT_OT_axismeld_m3_generate_lods
    manual = manual_lods.OBJECT_OT_axismeld_manual_lods
    assert bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, location=(2, 1, 0)) == OK
    source = C.active_object
    source.data.materials.append(bpy.data.materials.new('LOD owned'))
    C.view_layer.update()
    base, ids = original(source), inventory()
    yield from dialog(generate, show_options=True, levels=2, first=25, second=50, expect=NO)
    assert inventory() == ids and original(source) == base
    yield from dialog(generate, show_options=True, levels=2, first=50, second=25)
    group, = [c for c in C.scene.collection.children if c.session_uid not in ids[2]]
    assert group.hide_viewport and group.hide_render and len(group.objects) == 2
    assert C.active_object == source and C.selected_objects == [source]
    assert [len(a-b) for a, b in zip(inventory(), ids)] == [2, 2, 1, 0]
    group.hide_viewport = False
    C.view_layer.update()
    tri = lambda o: sum(len(f.vertices)-2 for f in o.data.polygons)
    middle, low = sorted(group.objects, key=tri, reverse=True)
    levels = (source, middle, low)
    assert tri(source) > tri(middle) > tri(low) > 0
    assert len({o.data.session_uid for o in levels}) == 3
    for o in levels:
        assert o.data.users == 1 and not o.modifiers and o.matrix_world == source.matrix_world
        assert tuple(o.data.materials) == tuple(source.data.materials)
    select(low, middle, source)
    yield from dialog(manual, action='CREATE')
    row, = groups.rows(C.scene)
    assert groups.members(C.scene, row) == levels
    assert not manual_lods.can_create(C)
    # With no active member the requested level is not seeded from the old active object.
    for obj in levels:
        obj.select_set(False)
    C.view_layer.objects.active = None
    yield from dialog(manual, action='SELECT', level=1)
    assert C.active_object == middle and C.selected_objects == [middle]
    owned = inventory()
    yield from dialog(manual, action='DELETE')
    assert not groups.rows(C.scene) and not any(getattr(o, groups.MEMBER) for o in levels)
    assert inventory() == owned and original(source) == base and group.hide_render and not group.hide_viewport
    record('levels', triangles=list(map(tri, levels)))


def color():
    from axismeld import color_link, modeling_adapter
    source = cube()
    target = cube(at=(3, 0, 0))
    target.data.vertices[0].co.z += .25
    target.data.update()
    layer = source.data.color_attributes.new(name='SourceColors', type='FLOAT_COLOR', domain='POINT')
    source.data.color_attributes.active_color = layer
    for i, item in enumerate(layer.data):
        item.color = (i/8, .3, .6, 1)
    source.data.update()
    select(source, target)
    original_pair = original(source), original(target)
    before = set(C.scene.objects)
    yield from dialog(color_link.OBJECT_OT_axismeld_color_link_preview)
    copy, = set(C.scene.objects)-before
    assert copy.hide_render and copy.location.x > target.location.x
    assert copy.data.users == 1 and copy.data not in (source.data, target.data)
    assert coords(copy.data) == coords(target.data) and not target.data.color_attributes
    mod, = copy.modifiers
    assert mod.type == 'NODES' and not mod.show_render and mod.show_viewport
    attr = copy.data.color_attributes.active_color.name

    def check_colors():
        colors = evaluated(copy).color_attributes[attr]
        assert colors.domain == 'POINT' and len(colors.data) == len(layer.data)
        for src, dst in zip(layer.data, colors.data):
            close(src.color, dst.color)

    check_colors()
    layer.data[0].color = (1, 0, 0, 1)
    source.data.update()
    check_colors()
    layer.name = 'Missing'
    source.data.update()
    assert not evaluated(copy).vertices
    layer.name = 'SourceColors'
    source.data.update()
    check_colors()
    assert original_pair == (original(source), original(target)) and not target.data.color_attributes
    linked = bpy.data.objects.new('Shared', source.data)
    C.collection.objects.link(linked)
    select(source)
    assert modeling_adapter.run(C, 'color.select_shared_instances') == OK
    assert set(C.selected_objects) == {linked, source} and not bpy.ops.object.axismeld_color_link_preview.poll()
    record('live', layer=attr, linked_users=source.data.users)


def smooth():
    from axismeld import modeling_adapter as adapter
    obj = cube()
    base = original(obj)
    previous = obj.modifiers.new('Artist', 'SUBSURF')
    previous.levels = 1
    assert not adapter.available(C, 'mesh.preview_smooth')[0] and previous.levels == 1
    obj.modifiers.remove(previous)
    assert adapter.run(C, 'mesh.preview_smooth') == OK
    mod, = obj.modifiers
    assert mod.type == 'SUBSURF' and mod.levels == 2 and mod.show_viewport and not mod.show_render
    faces = len(evaluated(obj).polygons)
    assert faces == 96 and not adapter.available(C, 'mesh.preview_both')[0]
    assert adapter.run(C, 'mesh.preview_base') == OK
    assert len(evaluated(obj).polygons) == 6 and not mod.show_viewport
    assert adapter.run(C, 'mesh.preview_smooth') == OK and len(obj.modifiers) == 1
    mod.render_levels = 4
    assert bpy.ops.view3d.axismeld_smooth_display(mode='BASE') == NO
    assert mod.show_viewport and not mod.show_render and mod.render_levels == 4 and original(obj) == base
    record('preview', faces=faces)
    yield


def wrap():
    from axismeld import modeling_adapter, wrap_influences
    op = wrap_influences.OBJECT_OT_axismeld_wrap_influence
    obj, first, second = cube(), cube(5), cube(7)
    select(obj, first)
    base = [original(o) for o in (obj, first, second)]
    assert modeling_adapter.run(C, 'deform.surface_bind') == OK
    initial, = obj.modifiers
    assert initial.is_bound and initial.target == first
    assert not modeling_adapter.available(C, 'deform.wrap_add_influence')[0]
    select(obj, second)
    yield from dialog(op, remove=False)
    a, b = obj.modifiers
    assert a == initial and a.is_bound and b.is_bound and b.target == second
    rest = coords(obj.data)
    for p, q in zip(rest, coords(evaluated(obj)), strict=True):
        close(p, q, .0001)
    for v in second.data.vertices:
        v.co.z += .5
    second.data.update()
    for p, q in zip(rest, coords(evaluated(obj)), strict=True):
        close((p[0], p[1], p[2]+.5), q, .0001)
    select(obj, first)
    assert not modeling_adapter.available(C, 'deform.wrap_remove_influence')[0]
    select(obj, second)
    yield from dialog(op, remove=True)
    assert len(obj.modifiers) == 2 and a.is_bound and a.target == first and b.target == second and not b.is_bound
    for p, q in zip(rest, coords(evaluated(obj)), strict=True):
        close(p, q, .0001)
    for v in second.data.vertices:
        v.co.z -= .5
    second.data.update()
    assert base == [original(o) for o in (obj, first, second)]
    assert not first.modifiers and not second.modifiers
    record('second_unbound', first=a.target.name, second=b.target.name)


def soft():
    from axismeld import soft_mod
    op = soft_mod.OBJECT_OT_axismeld_soft_mod
    obj = cube()
    artist = obj.modifiers.new('Artist', 'TRIANGULATE')
    base, ids = original(obj), inventory()
    yield from dialog(op, radius=.25, center='BOUNDS', expect=NO)
    assert inventory() == ids and tuple(obj.modifiers) == (artist,) and C.active_object == obj
    C.scene.cursor.location = (1, 1, 1)
    yield from dialog(op, radius=3, center='CURSOR', falloff='LINEAR', strength=1)
    ctrl = C.active_object
    assert ctrl.type == 'EMPTY' and ctrl.parent == obj and C.selected_objects == [ctrl]
    hook, old = obj.modifiers
    assert old == artist and hook.type == 'HOOK' and hook.object == ctrl
    assert set(hook.vertex_indices) == set(range(8)) and hook.falloff_radius == 3
    close(ctrl.matrix_world.translation, (1, 1, 1))
    rest = coords(obj.data)
    for p, q in zip(rest, coords(evaluated(obj)), strict=True):
        close(p, q)
    ctrl.location.z += 1
    factors = []
    for p, q in zip(rest, coords(evaluated(obj)), strict=True):
        w = max(0.0, 1-sum((x-1)**2 for x in p)**.5/3)
        close(q, (p[0], p[1], p[2]+w))
        factors.append(w)
    assert min(factors) == 0 and max(factors) == 1 and original(obj) == base
    assert [len(a-b) for a, b in zip(inventory(), ids)] == [1, 0, 0, 0]
    record('hook', weights=factors)


def boolean():
    from axismeld import modeling_adapter
    a = cube()
    b = cube(at=(4, 0, 0))
    select(a, b)
    ids = inventory()
    command = 'mesh.boolean_hole_punch'
    assert modeling_adapter.run(C, command) == NO and inventory() == ids
    b.location = (.7, .8, .9)
    C.view_layer.update()
    baseline = original(a), original(b)
    assert modeling_adapter.run(C, command) == OK
    C.view_layer.update()
    obj, = set(C.scene.objects)-{a, b}
    assert obj.display_type == 'WIRE' and obj.hide_render and obj.matrix_world == a.matrix_world
    assert obj.data not in (a.data, b.data) and obj.data.users == 1
    assert [len(x-y) for x, y in zip(inventory(), ids)] == [1, 1, 0, 0]
    assert C.active_object == a and set(C.selected_objects) == {a, b}
    assert baseline == (original(a), original(b)) and not a.modifiers and not b.modifiers
    edges = Counter(e for f in obj.data.polygons for e in f.edge_keys)
    area = sum(f.area for f in obj.data.polygons)
    assert abs(area-19.69) < .0001 and set(edges.values()) == {1, 2}
    assert list(edges.values()).count(1) == 6
    # Every retained face is on an original cube plane. A cutter cap would fail this.
    for f in obj.data.polygons:
        assert any(all(abs(obj.data.vertices[i].co[axis]-sign) < .0001 for i in f.vertices)
                   for axis in range(3) for sign in (-1, 1))
    record('hole', area=area, boundary=6)
    yield


def scenario():
    global WIN, CASE, X, Y
    WIN, = C.window_manager.windows
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert bpy.ops.workspace.axismeld_maya_layout() == OK
    yield from wait(24)
    tasks = dict(lod=lod, color=color, smooth=smooth, wrap=wrap, soft=soft, boolean=boolean)
    for CASE in os.environ['AXM_OBJECT_CASES'].split():
        record('start')
        scene = bpy.data.scenes.new('Action ' + CASE)
        collection = bpy.data.collections.new('Targets ' + CASE)
        scene.collection.children.link(collection)
        WIN.scene = scene
        yield from wait()
        assert WIN.scene == scene and not scene.objects and not WIN.modal_operators
        layer = WIN.view_layer
        layer.active_layer_collection = layer.layer_collection.children[collection.name]
        area = max((a for a in WIN.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        X, Y = region.x+region.width//2, region.y+region.height//2
        WIN.event_simulate(type='MOUSEMOVE', value='NOTHING', x=X, y=Y)
        yield from wait()
        steps = tasks[CASE]()
        while True:
            with C.temp_override(window=WIN, area=area, region=region):
                assert C.scene == scene and C.collection == collection and C.mode == 'OBJECT'
                try:
                    next(steps)
                except StopIteration:
                    break
            yield
        yield from wait()
        assert not WIN.modal_operators and not bpy.data.filepath
        record('passed', scene=scene.name, objects=[o.name for o in scene.objects])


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
            print('OBJECT_ACTIONS_OK', flush=True)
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
