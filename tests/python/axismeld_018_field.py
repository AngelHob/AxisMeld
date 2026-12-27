# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop. Create a layered fascia via a real temporary binding, reopen and inspect UV selection."""

import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

C = bpy.context
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
DONE = {'FINISHED'}
report = {}


def save():
    (OUT / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def view(win):
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=win, area=area, region=region)


ASSEMBLY = 'Control station'
PANEL = 'Equipment console'
INSERT = 'Copper fascia'
SIZE_X, SIZE_Y = 32, 8
WIDTH, HEIGHT = 24, 6
LAYERS = ('Surface', 'Baked')
COMMAND = 'mesh.duplicate_faces'


def make_panel():
    bpy.ops.object.select_all(action='DESELECT')
    for other in C.scene.objects:
        other.hide_set(True)
        other.hide_render = True
    group = bpy.data.collections.new(ASSEMBLY)
    C.scene.collection.children.link(group)
    data = bpy.data.meshes.new(PANEL)
    stride = SIZE_X + 1
    verts = [((u-16)/4, (v-4)/4, -.07 if u in (0, 32) or v in (0, 8) else 0)
             for v in range(SIZE_Y+1) for u in range(SIZE_X+1)]
    quads = [(i, i+1, i+stride+1, i+stride) for y in range(SIZE_Y)
             for x in range(SIZE_X) for i in (y * stride + x,)]
    data.from_pydata(verts, [], quads)
    data.update()
    for name, rgb in (('Charcoal', (.07, .08, .11)), ('Copper', (.71, .31, .11))):
        material = bpy.data.materials.new(name)
        material.diffuse_color = (*rgb, 1.)
        data.materials.append(material)
    for name in LAYERS:
        data.uv_layers.new(name=name, do_init=False)
    data.uv_layers.active_index = 0
    for poly in data.polygons:
        y, x = divmod(poly.index, SIZE_X)
        poly.material_index = int(4 <= x < 28 and 1 <= y < 7)
        for loop in poly.loop_indices:
            v, u = divmod(data.loops[loop].vertex_index, stride)
            data.uv_layers[0].uv[loop].vector = (2+u/32, 1+v/32)
            data.uv_layers[1].uv[loop].vector = (.1+u/64, .2+v/64)
    data.update()
    obj = bpy.data.objects.new(PANEL, data)
    group.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    C.view_layer.update()
    C.tool_settings.use_uv_select_sync = True
    C.tool_settings.mesh_select_mode = (False, False, True)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
    bm = bmesh.from_edit_mesh(data)
    for face in bm.faces:
        face.select_set(face.material_index == 1)
    bm.select_flush_mode()
    bm.uv_select_sync_valid = False
    bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)
    assert data.total_face_sel == WIDTH * HEIGHT
    assert bpy.ops.ed.undo_push(message='Console with two UV sets') == DONE


def signature(name):
    obj = bpy.data.objects[name]
    data = obj.data
    assert obj.parent is None and tuple(obj.users_collection) == (bpy.data.collections[ASSEMBLY],)
    assert not data.is_editmode and tuple(data.uv_layers.keys()) == LAYERS
    assert data.uv_layers.active.name == LAYERS[0]
    assert [m.name for m in data.materials] == ['Charcoal', 'Copper']
    assert len(data.polygons) == (SIZE_X * SIZE_Y if name == PANEL else WIDTH * HEIGHT)
    assert sum(p.material_index == 1 for p in data.polygons) == WIDTH*HEIGHT
    data.calc_loop_triangles()
    values = [
        [tuple(v.co) for v in data.vertices],
        [(tuple(f.vertices), f.material_index) for f in data.polygons],
        [tuple(t.vertices) for t in data.loop_triangles],
        [[tuple(c.vector) for c in uv.uv] for uv in data.uv_layers],
        tuple(map(tuple, obj.matrix_world)), obj.hide_render,
    ]
    return hashlib.sha256(json.dumps(values).encode('utf8')).hexdigest()


def emit(win, key, point, **mods):
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type=key, value=value, **point, **mods)
        yield from range(4)


def create(win):
    from axismeld import context_face_mapping as mapping, face_output_options as settings

    with view(win):
        make_panel()
        assert not settings.saved_call(COMMAND)
        point = dict(x=C.region.x + C.region.width//2, y=C.region.y + C.region.height//2)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
    yield from range(6)
    with view(win):
        assert bpy.ops.mesh.axismeld_face_output_options(
            'INVOKE_DEFAULT', True, action='DUPLICATE', separate=True, operation='SAVE') == {'RUNNING_MODAL'}
    yield from range(8)
    yield from emit(win, 'RET', point)
    with view(win):
        assert settings.saved_call(COMMAND) and not settings.saved_call('mesh.extract_faces')
        km = C.window_manager.keyconfigs.addon.keymaps.new(name='Mesh', space_type='EMPTY', region_type='WINDOW')
        item = km.keymap_items.new('wm.axismeld_command', 'K', 'PRESS', ctrl=True, alt=True, shift=True, head=True)
        item.properties.command = COMMAND
        before = {ob.name for ob in C.scene.objects}
        original = C.scene.objects[PANEL]
        identity = original.session_uid, original.data.session_uid
        groups = {group.session_uid for group in bpy.data.collections}
    yield from range(9)
    print('FIELD_BINDING_READY', flush=True)
    try:
        yield from emit(win, 'K', point, ctrl=True, shift=True, alt=True)
        yield from range(7)
    finally:
        km.keymap_items.remove(item)
    with view(win):
        added = {ob.name for ob in C.scene.objects} - before
        assert len(added) == 1, (added, C.mode, C.active_object.name)
        obj = C.scene.objects[next(iter(added))]
        original = C.scene.objects[PANEL]
        assert (original.session_uid, original.data.session_uid) == identity
        assert obj.hide_render and len(obj.data.polygons) == WIDTH * HEIGHT
        assert {group.session_uid for group in bpy.data.collections} == groups
        report.update(preservedSource=True, sameCollection=ASSEMBLY, createdGroup=False)
        copy_name = obj.name
        # The temporary binding is gone. Redo must restore the recorded edit,
        # independent of the keymap or a second execution of the command.
        assert bpy.ops.ed.undo() == DONE
    yield from range(10)
    with view(win):
        assert {ob.name for ob in C.scene.objects} == before
        assert C.mode == 'EDIT_MESH' and C.edit_object.name == PANEL
        assert C.edit_object.data.total_face_sel == WIDTH * HEIGHT
        assert settings.saved_call(COMMAND)
        assert bpy.ops.ed.redo() == DONE
    yield from range(10)
    with view(win):
        assert {ob.name for ob in C.scene.objects} == before | {copy_name}
        assert C.mode == 'EDIT_MESH' and C.edit_object.name == PANEL
        obj = C.scene.objects[copy_name]
        assert obj.hide_render and len(obj.data.polygons) == WIDTH * HEIGHT
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        report['undoRedo'] = True
        report['original'] = signature(PANEL)
        obj.name = INSERT
        obj.hide_render = False
        obj.location.z = .045
        bpy.ops.object.select_all(action='DESELECT')
        C.view_layer.objects.active = obj
        obj.select_set(True)
        C.view_layer.update()
        assert bpy.ops.object.mode_set(mode='EDIT') == DONE
        assert bpy.ops.mesh.select_all(action='SELECT') == DONE
        fields = C.window_manager.axismeld_uv_fields
        fields.planar_keep_ratio = True
        fields.mapping_axis = 'Z'
        assert mapping.run(C, 'mapping.face.planar') == DONE
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        assert report['original'] == signature(PANEL)
        report['insert'] = signature(INSERT)
        coords = [tuple(v.vector) for v in obj.data.uv_layers[0].uv]
        assert len(set(coords)) == (WIDTH+1)*(HEIGHT+1)
        extent = [max(values)-min(values) for values in zip(*coords)]
        assert abs(extent[0] - 1) < 1.e-5 and abs(extent[1] - .25) < 1.e-5
        for c, loop in zip(obj.data.uv_layers[1].uv, obj.data.loops):
            x, y, _ = obj.data.vertices[loop.vertex_index].co
            assert abs(c.vector.x - (.1+(4*x+16)/64)) < 1.e-6
            assert abs(c.vector.y - (.2+(4*y+4)/64)) < 1.e-6
        report.update(extent=extent, sourceFaces=SIZE_X*SIZE_Y, insertFaces=WIDTH*HEIGHT,
                      uvLayers=list(LAYERS), materialSlots=len(obj.data.materials), hotkey='Ctrl+Alt+Shift+K')
        C.space_data.shading.type = 'SOLID'
        C.space_data.shading.color_type = 'MATERIAL'
        C.space_data.overlay.show_wireframes = True
        assert bpy.ops.view3d.view_axis(type='TOP') == DONE
        assert bpy.ops.view3d.view_all(center=False) == DONE
        path = OUT / 'Console-018.blend'
        assert not path.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=False, compress=True) == DONE
        report['scene'] = digest(path)
    yield from range(16)
    with view(win):
        assert bpy.ops.screen.screenshot(filepath=str(OUT / 'Console.png')) == DONE
    report['passed'] = True
    save()
    print('AXISMELD_018_FIELD_PASS', flush=True)


def reopen(win, path, seed):
    from axismeld import face_output_options as settings
    from axismeld.uv_editor import shortcuts
    from axismeld.uv_editor.geometry import maps
    from axismeld.uv_editor.navigation import visible_bounds

    with view(win):
        assert not settings.saved_call(COMMAND) and not C.window_manager.axismeld_uv_fields.planar_keep_ratio
        assert C.mode == 'OBJECT' and C.object.name == INSERT
        assert signature(PANEL) == seed['original'] and signature(INSERT) == seed['insert']
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from range(19)
    child, = [w for w in C.window_manager.windows if w.parent == win]
    area = next(a for a in child.screen.areas if a.type == 'IMAGE_EDITOR')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def editor():
        return C.temp_override(window=child, area=area, region=region)

    def selected():
        mesh, = maps(C)
        return {tuple(mesh.co(l)) for l in mesh.loops if mesh.vertex(l)}

    with editor():
        assert bpy.ops.object.mode_set(mode='EDIT') == DONE
        ts = C.tool_settings
        ts.use_uv_select_sync = True
        ts.mesh_select_mode = (True, False, False)
        assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
        mesh, = maps(C)
        seed_vert, = [v for v in mesh.bm.verts if tuple(v.co) == (0., 0., 0.)]
        seed_vert.select_set(True)
        mesh.bm.select_flush_mode()
        mesh.bm.uv_select_sync_valid = False
        mesh.update()
    yield from range(10)
    with editor():
        assert len(selected()) == 1
        assert shortcuts.run(C, 'grow', direct=True) == DONE
        block = selected()
        assert len(block) == 9, len(block)
        assert shortcuts.run(C, 'view_selected', direct=True) == DONE
    yield from range(10)
    with editor():
        x, y, r, t = visible_bounds(C)
        bounds = [*region.view2d.region_to_view(int(x), int(y)), *region.view2d.region_to_view(int(r), int(t))]
        assert all(bounds[0] <= a <= bounds[2] and bounds[1] <= b <= bounds[3] for a, b in block)
        fill = max((max(row)-min(row))/(bounds[i+2]-bounds[i]) for i, row in enumerate(zip(*block)))
        assert .85 <= fill <= .95
        assert bpy.ops.screen.screenshot(filepath=str(OUT / 'Focus.png')) == DONE
        assert shortcuts.run(C, 'shrink', direct=True) == DONE
        assert len(selected()) == 1
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    yield from range(6)
    with view(win):
        assert signature(PANEL) == seed['original'] and signature(INSERT) == seed['insert']
        assert digest(path) == seed['scene']
    report.update(passed=True, scene=seed['scene'], original=seed['original'], insert=seed['insert'],
                  selection=[1, len(block), 1], frameFill=fill, cleanSession=True, preservedFile=True)
    save()
    print('AXISMELD_018_REOPEN_PASS', flush=True)


def suite():
    assert bpy.app.axismeld_version == '0.1.18'
    again = '--enable-event-simulate' not in sys.argv
    if again:
        path = Path(os.environ['AXISMELD_CONSOLE']).resolve(strict=True)
        seed = json.loads(path.with_name('result.json').read_bytes())
        assert path.name == 'Console-018.blend' and seed['passed']
        assert seed['scene'] == os.environ['CONSOLE_DIGEST'] == digest(path)
        assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False) == DONE
        yield from range(15)
    win, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from range(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from range(22)
    if again:
        yield from reopen(win, path, seed)
    else:
        yield from create(win)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        report.update(passed=False, error=traceback.format_exc())
        save()
        traceback.print_exc()
        sys.stderr.flush()
        bpy.ops.wm.quit_blender()
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=1., persistent='--enable-event-simulate' not in sys.argv)
