# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay a shot through seven workspaces and six departments on a private Windows desktop."""
from pathlib import Path
import hashlib
import json
import os
import sys
import traceback

KEYS = {
    'GENERAL': ('MODELING', 'Poly Modeling', 'Channel Box', ()),
    'MODELING': ('MODELING', 'Poly Modeling', 'Modeling Toolkit', ()),
    'UV': ('MODELING', 'UV Editing', '', ('UV', 'IMAGE_EDITOR')),
    'RIGGING': ('RIGGING', 'Rigging', 'Channel Box', ('DRIVERS', 'PROPERTIES')),
    'ANIMATION': ('ANIMATION', 'Animation', 'Channel Box', ('GRAPH_EDITOR', 'DOPESHEET_EDITOR', 'NLA_EDITOR')),
    'FX': ('FX', 'FX', 'Attribute Editor', ('GeometryNodeTree', 'SPREADSHEET')),
    'RENDERING': ('RENDERING', 'Rendering', 'Attribute Editor',
                  ('ShaderNodeTree', 'CompositorNodeTree', 'IMAGE_EDITOR')),
}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def launch():
    import argparse
    import shutil
    import subprocess
    import tempfile
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--project', required=True, type=Path)
    parser.add_argument('--shot', required=True, type=Path, help='Shot relative to project')
    parser.add_argument('--include', action='append', required=True, type=Path, help='Project asset folders to copy')
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32':
        raise SystemExit('Use Windows for the private desktop test')
    script = Path(__file__).resolve()
    app = args.blender.resolve(strict=True)
    root = args.output.resolve()
    project = args.project.resolve(strict=True)
    selected = (project / args.shot).resolve(strict=True)
    assert selected.suffix == '.blend' and selected.is_relative_to(project)
    assert not root.is_relative_to(project)
    source = {selected}
    for rel in args.include:
        folder = (project / rel).resolve(strict=True)
        assert folder.is_relative_to(project) and folder.is_dir() and not folder.is_symlink()
        for child in folder.rglob('*'):
            assert child.resolve().is_relative_to(project) and not child.is_symlink()
            if child.is_file() and child.suffix.lower() not in {'.blend1', '.blend2'}:
                source.add(child)
    originals = {path.relative_to(project): sha(path) for path in source}
    version = sha(app)
    proof = dict(binarySha256=version, scriptSha256=sha(script), inputs=len(source), steps={})
    proof['sourceHashes'] = {k.as_posix(): originals[k] for k in sorted(originals)}
    root.mkdir(parents=True, exist_ok=False)
    copy = root / 'copy'
    for rel in originals:
        target = copy / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project / rel, target)
    assert all(sha(copy / k) == v for k, v in originals.items())
    shot = copy / selected.relative_to(project)
    replica = shot.with_name('UI-checked.blend')
    assert not replica.exists()
    with tempfile.TemporaryDirectory(dir=root) as profile:
        for op in (['smoke'] if args.smoke else ['inspect', 'window', 'reopen']):
            env = isolated_environment(profile)
            env.update(SHOT_CHECK=op, SHOT_IN=str(shot), SHOT_OUT=str(replica), SHOT_RECORD=str(root))
            cmd = [str(app), '--offline-mode', '--disable-autoexec', '--python-exit-code', '1']
            log = root / (op + '.log')
            if op in {'inspect', 'reopen'}:
                scene = replica if op == 'reopen' else shot
                with log.open('xb') as f:
                    result = subprocess.run([*cmd, '--background', '--factory-startup', str(scene),
                                             '--python', str(script)], env=env, stdout=f,
                                            stderr=subprocess.STDOUT, timeout=150)
                data = {'returncode': result.returncode}
            else:
                data = run_private([*cmd, '--enable-event-simulate', '--window-geometry',
                                    '80', '80', '1680', '980', '--python', str(script)], env, log, timeout=240)
            text = log.read_text(encoding='utf8', errors='replace')
            if data['returncode'] or data.get('foreground') or 'Traceback' in text or 'STAGE_PASS ' + op not in text:
                print(text[-2000:])
                raise SystemExit(1)
            proof['steps'][op] = data
    assert sha(app) == proof['binarySha256'] and sha(script) == proof['scriptSha256']
    assert all(sha(project / k) == sha(copy / k) == v for k, v in originals.items())
    proof['status'] = 'PASS'
    if not args.smoke:
        proof.update(cases=len(KEYS), revisionSha256=sha(replica))
    save(root / 'summary.json', proof)
    print('ALL_PASS', proof)


PREFIX = 'AM_QA_'
TARGET = PREFIX + 'Hull'
ARM = PREFIX + 'Rig'


def rounded(value):
    return [round(x, 5) for x in value]


def fingerprint():
    """Exclude only test markers. Compare linked libraries, source geometry, materials and shot settings."""
    import bpy
    from array import array

    def raw(table, field, kind, size):
        values = array(kind, [0]) * (len(table) * size)
        table.foreach_get(field, values)
        return hashlib.sha256(values.tobytes()).hexdigest()

    def resource(item):
        absolute = Path(bpy.path.abspath(item.filepath, library=item.library)).resolve(strict=True)
        assert absolute.is_relative_to(ROOT / 'copy'), absolute
        return absolute.relative_to(ROOT / 'copy').as_posix()

    def identity(item):
        return item.name_full if item else None

    def authored(group):
        return sorted((item for item in group if not item.name.startswith(PREFIX) and item.users > 0),
                      key=identity)

    def action_for(obj):
        from bpy_extras import anim_utils
        data = obj.animation_data
        if not data or not data.action:
            return None
        bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
        curves = [[f.data_path, f.array_index, [[*point.co, point.interpolation] for point in f.keyframe_points]]
                  for f in bag.fcurves] if bag else []
        return [identity(data.action), curves]

    scene = bpy.context.scene
    assert not any(x.is_missing for x in bpy.data.objects)
    mesh = []
    for m in authored(bpy.data.meshes):
        mesh.append([m.name_full, raw(m.vertices, 'co', 'f', 3), raw(m.edges, 'vertices', 'i', 2),
                     raw(m.loops, 'vertex_index', 'i', 1), raw(m.polygons, 'loop_total', 'i', 1),
                     raw(m.polygons, 'material_index', 'i', 1),
                     [[uv.name, raw(uv.uv, 'vector', 'f', 2)] for uv in m.uv_layers]])
    objects = [[ob.name_full, ob.type, identity(ob.data), identity(ob.parent), identity(ob.instance_collection),
                [mod.type for mod in ob.modifiers], [c.type for c in ob.constraints], action_for(ob),
                [identity(slot.material) for slot in ob.material_slots]]
               for ob in authored(bpy.data.objects)]
    libs = [resource(lib) for lib in bpy.data.libraries]
    images = [resource(i) for i in bpy.data.images
              if i.users and i.source == 'FILE' and i.filepath and not i.packed_file]

    def node_digest(tree):
        if not tree:
            return None
        return [sorted([[n.name, n.bl_idname] for n in tree.nodes]),
                sorted([[l.from_node.name, l.from_socket.name, l.to_node.name, l.to_socket.name]
                        for l in tree.links])]

    materials = [[m.name_full, node_digest(m.node_tree)] for m in authored(bpy.data.materials)]
    rig = [[arm.name_full, sorted([bone.name for bone in arm.bones])] for arm in authored(bpy.data.armatures)]
    settings = [identity(scene.camera), scene.render.engine, scene.render.fps, scene.render.fps_base,
                scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage,
                scene.frame_start, scene.frame_end]
    return dict(objects=objects, mesh=mesh, libraries=sorted(libs), images=sorted(images),
                materials=materials, rigs=rig, settings=settings)


def compare(expected, actual, label):
    if expected != actual:
        save(ROOT / ('difference-' + label + '.json'), actual)
        raise AssertionError((label, [k for k in actual if actual[k] != expected.get(k)]))


def verify_edits():
    import bpy
    scene = bpy.context.scene
    ob, rig = scene.objects[TARGET], scene.objects[ARM]
    m = ob.data
    assert len(m.vertices) == 8 and len(m.edges) == 12 and len(m.polygons) == 6
    assert any(abs(v.co.x - 1.5) < .00001 for v in m.vertices)
    uv = m.uv_layers['QA_Atlas']
    assert len(uv.uv) == 24 and rounded(uv.uv[0].vector) == [0.125, 0.25]
    assert ob.modifiers[0].type == 'ARMATURE' and ob.modifiers[0].object == rig
    assert 'Control' in rig.pose.bones and all(ob.vertex_groups['Control'].weight(i) == 1.0 for i in range(8))
    assert ob.modifiers[1].type == 'NODES'
    graph = ob.modifiers[1].node_group
    assert len(graph.links) == 2 and graph.nodes['QA_Offset'].inputs['Translation'].default_value.z == 0.25
    mat = m.materials[0]
    color = mat.node_tree.nodes['QA_BSDF'].inputs['Base Color'].default_value
    assert rounded(color) == [0.25, 0.55, 0.75, 1.0]
    original = scene.frame_current
    motions = []
    for frame, expected in ((1, 0), (25, .625)):
        scene.frame_set(frame)
        assert abs(rig.pose.bones['Control'].location.x - expected) < 1e-6
        evaluated = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        motions.append(rounded(evaluated.data.vertices[0].co))
    scene.frame_set(original)
    assert abs(motions[1][0] - motions[0][0] - .625) < 1e-5, motions
    assert abs(motions[0][2] - m.vertices[0].co.z - .25) < 1e-5, motions
    return dict(position=rounded(ob.location), motion=motions, uv=rounded(uv.uv[0].vector),
                material=mat.name, modifier=graph.name)


def inspect():
    import bpy
    assert bpy.app.background and not bpy.app.online_access and Path(bpy.data.filepath).resolve() == SOURCE
    baseline = fingerprint()
    save(ROOT / 'before.json', baseline)
    print('STAGE_PASS', OP, flush=True)


def reopen():
    import bpy
    assert bpy.app.background and not bpy.app.online_access and Path(bpy.data.filepath).resolve() == OUT
    compare(json.loads((ROOT / 'before.json').read_text('utf8')), fingerprint(), 'disk')
    compare(json.loads((ROOT / 'control.json').read_text('utf8')), verify_edits(), 'control')
    print('STAGE_PASS', OP, flush=True)


def viewport(win):
    import bpy
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    return bpy.context.temp_override(window=win, area=area, region=next(r for r in area.regions if r.type == 'WINDOW'))


def operations(win, key):
    import bpy
    ctx = bpy.context
    with viewport(win):
        scene = ctx.scene
        if key == 'GENERAL':
            assert not any(o.name.startswith(PREFIX) for o in bpy.data.objects)
            assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
            mesh = bpy.data.meshes.new(PREFIX + 'Mesh')
            import bmesh
            bm = bmesh.new()
            bmesh.ops.create_cube(bm, size=2, calc_uvs=False)
            bm.to_mesh(mesh)
            bm.free()
            ob = bpy.data.objects.new(TARGET, mesh)
            scene.collection.objects.link(ob)
            ctx.view_layer.objects.active = ob
            ob.select_set(True)
            ctx.view_layer.update()
            assert ctx.active_object == ob
        elif key == 'MODELING':
            assert ctx.active_object == scene.objects[TARGET]
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
            assert bpy.ops.transform.resize(value=(1.5, 1, 1), orient_type='LOCAL') == {'FINISHED'}
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            assert abs(max(v.co.x for v in ctx.object.data.vertices) - 1.5) < 1e-5
        elif key == 'UV':
            ob = scene.objects[TARGET]
            uv = ob.data.uv_layers.new(name='QA_Atlas')
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
            assert bpy.ops.uv.cube_project(cube_size=3.0) == {'FINISHED'}
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            uv = ob.data.uv_layers['QA_Atlas']
            assert len({tuple(i.vector) for i in uv.uv}) >= 4
            uv.uv[0].vector = (.125, .25)
        elif key == 'RIGGING':
            ob = scene.objects[TARGET]
            arm = bpy.data.armatures.new(PREFIX + 'Bones')
            rig = bpy.data.objects.new(ARM, arm)
            scene.collection.objects.link(rig)
            ctx.view_layer.objects.active = rig
            ob.select_set(False)
            rig.select_set(True)
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            bone = arm.edit_bones.new('Control')
            bone.head = (0, 0, 0)
            bone.tail = (0, 0, 1)
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            ob.vertex_groups.new(name='Control').add(list(range(8)), 1., 'REPLACE')
            ob.modifiers.new('QA_Deform', 'ARMATURE').object = rig
        elif key == 'ANIMATION':
            bone = scene.objects[ARM].pose.bones['Control']
            for frame, x in ((1, 0.), (25, .625)):
                bone.location.x = x
                assert bone.keyframe_insert(data_path='location', frame=frame)
            ctx.view_layer.objects.active = scene.objects[TARGET]
            scene.objects[ARM].select_set(False)
            scene.objects[TARGET].select_set(True)
        elif key == 'FX':
            graph = bpy.data.node_groups.new(PREFIX + 'Flow', 'GeometryNodeTree')
            for io in ('INPUT', 'OUTPUT'):
                graph.interface.new_socket(name='Geometry', in_out=io, socket_type='NodeSocketGeometry')
            source = graph.nodes.new('NodeGroupInput')
            source.location = (-250, 0)
            target = graph.nodes.new('NodeGroupOutput')
            target.location = (230, 0)
            offset = graph.nodes.new('GeometryNodeTransform')
            offset.name = 'QA_Offset'
            offset.inputs['Translation'].default_value.z = .25
            graph.links.new(source.outputs[0], offset.inputs[0])
            graph.links.new(offset.outputs[0], target.inputs[0])
            scene.objects[TARGET].modifiers.new('QA_Nodes', 'NODES').node_group = graph
        elif key == 'RENDERING':
            mat = bpy.data.materials.new(PREFIX + 'Paint')
            bsdf = next(n for n in mat.node_tree.nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled')
            bsdf.name = 'QA_BSDF'
            bsdf.inputs['Base Color'].default_value = (.25, .55, .75, 1)
            scene.objects[TARGET].data.materials.append(mat)
        ctx.view_layer.update()
    print('DEPARTMENT_PASS', key, flush=True)


def shortcuts(win, key):
    import bpy
    from bl_ui import space_axismeld_layout as layout
    from axismeld import hotbox_runtime
    from bl_ui import space_axismeld_shelf as shelf
    ctx = bpy.context
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + int(region.width * .35), region.y + max(70, region.height // 2)

    def event(key, value='PRESS', dx=0, **kwargs):
        if key in {'Q', 'W', 'E', 'R'} and value == 'PRESS':
            kwargs['unicode'] = key.lower()
        win.event_simulate(type=key, value=value, x=x + dx, y=y, **kwargs)

    def modal():
        return [o.bl_idname for o in win.modal_operators]

    def tool():
        return win.workspace.tools.from_space_view3d_mode('OBJECT').idname

    def settle(count=4):
        for _ in range(count):
            yield .025

    def tap(key, **kwargs):
        event(key, **kwargs)
        event(key, 'RELEASE', **kwargs)
        yield from settle()

    event('MOUSEMOVE', 'NOTHING')
    yield from settle()
    location = win.workspace.as_pointer(), win.screen.as_pointer()
    selected = sorted(ob.name for ob in ctx.selected_objects)
    expected = KEYS[key]
    if key == 'GENERAL':
        bindings = [('F3', 'RIGGING'), ('F4', 'ANIMATION'), ('F5', 'FX'),
                     ('F6', 'RENDERING'), ('F2', 'MODELING')]
        for button, label in bindings:
            yield from tap(button)
            assert label == ctx.window_manager.axismeld_viewport_menus
            assert location == (win.workspace.as_pointer(), win.screen.as_pointer())
            assert shelf.active(ctx) == expected[1]
    with viewport(win):
        assert layout._top_menu_set(ctx) == expected[0]
        assert shelf.active(ctx) == expected[1] and shelf.pages()[expected[1]]
    generation = hotbox_runtime._generation
    event('SPACE')
    # A shorter press can switch to quad view before the hotbox is displayed.
    yield .9
    assert modal() == ['VIEW3D_OT_axismeld_hotbox'], (key, modal())
    assert hotbox_runtime._generation > generation
    event('SPACE', 'RELEASE')
    yield from settle(6)
    assert not modal() and location == (win.workspace.as_pointer(), win.screen.as_pointer())
    assert not area.spaces.active.region_quadviews
    yield from tap('W')
    assert tool() == 'builtin.move' and not modal(), (key, tool(), modal())
    if key == 'GENERAL':
        # F13 is a synthetic modal trigger. E/R, undo and redo use the product bindings.
        keys = ctx.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
        keys.keymap_items.new('transform.translate', 'F13', 'PRESS')
        ctx.window_manager.keyconfigs.update()
        with viewport(win):
            assert bpy.ops.ed.undo_push(message='Before handoff') == {'FINISHED'}
        before = rounded(ctx.active_object.location)
        yield from tap('F13')
        assert modal() == ['TRANSFORM_OT_translate'], modal()
        event('MOUSEMOVE', 'NOTHING', 80)
        yield from settle()
        preview = rounded(ctx.active_object.location)
        assert before != preview
        event('E', dx=80)
        event('R', dx=80, key_modifier='E')
        yield from settle()
        assert tool() == 'builtin.scale' and 'VIEW3D_OT_axismeld_hotbox' in modal()
        event('R', 'RELEASE', 80, key_modifier='E')
        event('E', 'RELEASE', 80)
        yield from settle()
        assert not modal() and rounded(ctx.active_object.location) == preview
        yield from tap('Z', ctrl=True)
        assert rounded(ctx.active_object.location) == before
        yield from tap('Y', ctrl=True)
        assert rounded(ctx.active_object.location) == preview
        print('HANDOFF_PASS', before, preview, flush=True)
        event('MOUSEMOVE', 'NOTHING')
        yield from settle()
    else:
        event('E')
        event('R', key_modifier='E')
        event('E', 'RELEASE')
        event('R', 'RELEASE')
        yield from settle()
        assert not modal() and tool() == 'builtin.scale', (key, tool(), modal())
    event('Q')
    event('LEFTMOUSE', key_modifier='Q')
    event('MOUSEMOVE', 'NOTHING', 120, key_modifier='Q')
    event('LEFTMOUSE', 'RELEASE', 120, key_modifier='Q')
    event('Q', 'RELEASE', 120)
    yield from settle(8)
    assert not modal() and tool() == 'builtin.select_lasso', (key, tool(), modal())
    yield from tap('Q')
    assert not modal() and tool() == 'builtin.select_box'
    assert sorted(ob.name for ob in ctx.selected_objects) == selected
    print('KEYS_PASS', key, flush=True)


def compatibility(win):
    import bpy
    from bl_ui import space_axismeld_layout as layout
    ctx = bpy.context
    expected_ws = win.workspace.session_uid, win.screen.session_uid
    with ctx.temp_override(window=win):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield .5
    pref, area = next((w, a) for w in ctx.window_manager.windows for a in w.screen.areas if a.type == 'PREFERENCES')
    for native in (True, False):
        with ctx.temp_override(window=pref, area=area):
            assert bpy.ops.wm.axismeld_interface_mode(native=native) == {'FINISHED'}
        yield .6
        assert ctx.preferences.view.use_axismeld_blender_ui == native
        assert ctx.window_manager.keyconfigs.active.name == ('Blender' if native else 'AxisMeld_Maya_2026')
        assert layout._tagged(win.workspace) != native
        assert win.scene.objects.get(TARGET) is not None
        with ctx.temp_override(window=win):
            name = 'native.png' if native else 'returned.png'
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / name)) == {'FINISHED'}
            print('COMPAT_PASS', native, win.workspace.name, layout._top_menu_set(ctx),
                  ctx.window_manager.axismeld_shelf, flush=True)
    assert expected_ws == (win.workspace.session_uid, win.screen.session_uid), (expected_ws, win.workspace.name)
    with ctx.temp_override(window=pref, area=area):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield .35


def timeline():
    import bpy
    import gpu
    from bl_ui import space_axismeld_workspaces as ws
    ctx = bpy.context
    yield .8
    assert bpy.ops.wm.open_mainfile(filepath=str(SOURCE), use_scripts=False) == {'FINISHED'}
    yield 1.2
    print('UI_BACKEND', gpu.platform.backend_type_get(), flush=True)
    win, = (w for w in ctx.window_manager.windows if not w.parent)
    assert win.workspace.get('axismeld_maya_layout') == 1
    assert ctx.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    assert Path(bpy.data.filepath).resolve() == SOURCE
    baseline = fingerprint()
    if OP != 'smoke':
        compare(json.loads((ROOT / 'before.json').read_text('utf8')), baseline, 'opened')
    data = {}
    for key, (menu, shelf, sidebar, extra) in KEYS.items():
        with ctx.temp_override(window=win):
            assert bpy.ops.workspace.axismeld_workspace_profile(
                'EXEC_DEFAULT', False, action='PRESET', target=key) == {'FINISHED'}
        yield .7
        assert not ws._pending and ws._builtin(win.workspace) == key
        assert win.workspace.get('axismeld_maya_layout') == 1
        record = ws._capture(ctx, win)
        data[key] = record
        save(ROOT / 'layouts.json', data)
        areas = [a['spaces'] for a in record['main']['areas']]
        view = next(t for group in areas for t in group if t['type'] == 'VIEW_3D')
        print('PROFILE', key, record['menu'], record['shelf'], view.get('sidebar'),
              [[s['type'] for s in group] for group in areas], flush=True)
        with ctx.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (key + '.png'))) == {'FINISHED'}
        if OP == 'smoke':
            continue
        with viewport(win):
            from bl_ui import space_axismeld_layout as layout
            assert layout._top_menu_set(ctx) == menu
        assert record['shelf'] == shelf and view.get('sidebar', '') == sidebar
        assert view['show_sidebar'] == bool(sidebar) and view['tool_header'] and view['header']
        assert sorted(s['type'] for a in areas for s in a) == sorted(('OUTLINER', 'TIMELINE', 'VIEW_3D', *extra))
        operations(win, key)
        yield .25
        yield from shortcuts(win, key)
    if OP != 'smoke':
        with viewport(win):
            edited = verify_edits()
        yield from compatibility(win)
        with viewport(win):
            compare(edited, verify_edits(), 'interface')
        save(ROOT / 'control.json', edited)
        compare(baseline, fingerprint(), 'memory')
        assert not OUT.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(OUT), check_existing=False) == {'FINISHED'}
        yield .35
    print('STAGE_PASS', OP, flush=True)


def run():
    import bpy
    assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.online_access and not bpy.app.background
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == Path(os.environ['BLENDER_USER_CONFIG'])
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    steps = timeline()

    def tick():
        try:
            return next(steps)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except BaseException:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=.6, persistent=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Do not use -O')
    if 'bpy' not in sys.modules:
        launch()
    else:
        OP = os.environ['SHOT_CHECK']
        SOURCE = Path(os.environ['SHOT_IN'])
        OUT = Path(os.environ['SHOT_OUT'])
        ROOT = Path(os.environ['SHOT_RECORD'])
        if OP == 'inspect':
            inspect()
        elif OP == 'reopen':
            reopen()
        else:
            run()
