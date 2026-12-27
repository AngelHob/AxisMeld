# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop. Generate with simulated events, then reopen with native double clicks."""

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


WIDTH, HEIGHT = 48, 32
STRIDE = WIDTH + 1
HOLE = (HEIGHT // 2) * STRIDE + WIDTH // 2
DRIVEN = (HEIGHT - 4) * STRIDE + WIDTH // 2
NAME = 'Inspection panel'
LAYERS = ('Surface', 'Lightmap')


GUIDES = ('Guide left', 'Guide right')


def setup_guides():
    guides = []
    for name, sign in zip(GUIDES, (-1, 1), strict=True):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(-.09, -1.1, 0), (.09, -1.1, 0), (.09, 1.1, .05), (-.09, 1.1, .05)],
                         [], [(0, 1, 2, 3)])
        mesh.update()
        guide = bpy.data.objects.new(name, mesh)
        C.scene.collection.objects.link(guide)
        guide.location.x = sign * 2.63
        guide.select_set(True)
        guides.append(guide)
    C.view_layer.objects.active = guides[0]
    C.view_layer.update()
    assert set(C.selected_objects) == set(guides)
    assert bpy.ops.view3d.axismeld_live() == DONE
    assert C.space_data.axismeld_live_move_count() == len(GUIDES)
    for guide in guides:
        guide.select_set(False)


def make_panel():
    # An empty factory scene has nothing for Select All to change.
    assert not bpy.data.filepath and C.mode == 'OBJECT'
    report['startupObjects'] = len(C.scene.objects)
    for item in list(C.scene.objects):
        bpy.data.objects.remove(item, do_unlink=True)
    assert not C.scene.objects
    setup_guides()
    me = bpy.data.meshes.new(NAME)
    obj = bpy.data.objects.new(NAME, me)
    C.scene.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    vertices, faces = [], []
    for y in range(HEIGHT + 1):
        for x in range(WIDTH + 1):
            ring = min(x, y, WIDTH - x, HEIGHT - y)
            rise = {1: .06, 2: .06, 3: .02}.get(ring, 0)
            vertices.append(((x - WIDTH / 2) / 10, (y - HEIGHT / 2) / 10, rise))
            if x < WIDTH and y < HEIGHT:
                i = y * STRIDE + x
                faces.append((i, i + 1, i + 1 + STRIDE, i + STRIDE))
    me.from_pydata(vertices, [], faces)
    me.update()
    for label, color in (('Graphite', (.035, .07, .105, 1)), ('Rim', (.12, .25, .36, 1)),
                         ('Locator', (.91, .41, .065, 1))):
        mat = bpy.data.materials.new(label)
        mat.diffuse_color = color
        me.materials.append(mat)
    for face in me.polygons:
        row, col = divmod(face.index, WIDTH)
        ring = min(col, row, WIDTH - 1 - col, HEIGHT - 1 - row)
        radius = max(abs(col + .5 - WIDTH / 2), abs(row + .5 - HEIGHT / 2))
        face.material_index = 2 if radius == 1.5 else int(ring < 3)
    for name in LAYERS:
        layer = me.uv_layers.new(name=name)
        for loop in me.loops:
            row, col = divmod(loop.vertex_index, STRIDE)
            u, v = col / WIDTH, row / HEIGHT
            layer.uv[loop.index].vector = ((.04 + .92 * u, .04 + .92 * v) if name == LAYERS[0]
                                           else (.1 + .7 * v, .8 - .6 * u))
    me.uv_layers.active_index = 0
    v = me.vertices[DRIVEN]
    for frame, height in ((1, 0.), (8.5, .28), (17, 0.)):
        v.co.z = height
        assert v.keyframe_insert('co', index=2, frame=frame)
    C.scene.frame_start, C.scene.frame_end = 1, 17
    C.scene.frame_set(1)
    C.view_layer.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    C.tool_settings.mesh_select_mode = (True, False, False)
    bm = bmesh.from_edit_mesh(me)
    if any(v.select for v in bm.verts):
        assert 'FINISHED' in bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.verts[HOLE].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(me)
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    assert [v.index for v in me.vertices if v.select] == [HOLE]
    C.space_data.shading.color_type = 'MATERIAL'
    C.space_data.overlay.show_wireframes = True
    C.space_data.overlay.wireframe_threshold = 1.
    assert bpy.ops.view3d.view_axis(type='TOP', align_active=False) == DONE
    assert bpy.ops.view3d.view_selected(use_all_regions=False) == DONE


def samples(me, index):
    fc, = me.animation_data.action.layers[0].strips[0].channelbags[0].fcurves
    assert fc.array_index == 2 and fc.data_path == f'vertices[{index}].co', fc.data_path
    result = [fc.evaluate(1. + i / 4) for i in range(65)]
    assert abs(result[30] - .28) < 1e-6
    return result


def panel_digest(me, *, before=False):
    # Compare by original point identity so face iteration order is irrelevant.
    assert tuple(me.uv_layers.keys()) == LAYERS and me.uv_layers.active_index == 0
    uv = [layer.uv for layer in me.uv_layers]
    faces = []
    for face in me.polygons:
        if before and HOLE in face.vertices[:]:
            continue
        corners = []
        for loop_index in face.loop_indices:
            index = me.loops[loop_index].vertex_index
            old = index + int(not before and index >= HOLE)
            corners.append((old, *(tuple(data[loop_index].vector) for data in uv)))
        faces.append((face.material_index, corners))
    assert len(faces) == WIDTH * HEIGHT - 4
    return hashlib.sha256(json.dumps(sorted(faces)).encode()).hexdigest()


def create(win):
    from axismeld import menubar_runtime as menu

    with view(win):
        make_panel()
        mesh = C.object.data
        before = panel_digest(mesh, before=True)
        values = samples(mesh, DRIVEN)
        xy = dict(x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from range(10)
    with view(win):
        command = 'mesh.delete_keep_motion'
        token = menu.source_token(C)
        ok, reason = menu.available(C, 'command', command, token)
        assert token and ok, reason
        assert menu.run(C, 'command', command, token) == {'RUNNING_MODAL'}
    yield from range(6)
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='RET', value=value, **xy)
    yield from range(12)
    with view(win):
        mesh = C.object.data
        assert len(mesh.vertices) == STRIDE * (HEIGHT + 1) - 1
        assert len(mesh.polygons) == WIDTH * HEIGHT - 4
        assert not any(a.name.startswith('.axm_motion_') for a in mesh.attributes)
        assert samples(mesh, DRIVEN - 1) == values and panel_digest(mesh) == before
        assert C.space_data.axismeld_live_move_count() == len(GUIDES)
        report.update(liveBeforeSave=len(GUIDES), driven=[DRIVEN, DRIVEN - 1], vertices=len(mesh.vertices),
                      faces=len(mesh.polygons), uvLayers=list(LAYERS), samples=len(values),
                      animation=hashlib.sha256(json.dumps(values).encode()).hexdigest(), corners=before)
        save()
        path = OUT / 'Panel-017.blend'
        assert not path.exists()
        C.preferences.filepaths.save_version = 0
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=False, compress=True) == DONE
        report['panel'] = digest(path)
    yield from range(12)
    with view(win):
        assert bpy.ops.screen.screenshot_area(filepath=str(OUT / 'Panel.png')) == DONE
    report.update(passed=True)
    save()
    print('AXISMELD_017_FIELD_PASS', flush=True)


def verify_saved(mesh, seed):
    assert len(mesh.vertices) == seed['vertices'] and len(mesh.polygons) == seed['faces']
    assert panel_digest(mesh) == seed['corners']
    values = samples(mesh, DRIVEN - 1)
    assert hashlib.sha256(json.dumps(values).encode()).hexdigest() == seed['animation']


def boundary():
    from axismeld.uv_editor.geometry import maps
    mesh, = maps(C)
    assert mesh.mode == 'EDGE'
    return {l.edge.index for l in mesh.loops if mesh.edge(l)}


def reopen(main, path, seed):
    from axismeld.uv_editor import pivot, selection, shortcuts
    from axismeld.uv_editor.navigation import visible_bounds

    with view(main):
        assert C.object.name == NAME and C.mode == 'OBJECT'
        verify_saved(C.object.data, seed)
        assert all(len(C.scene.objects[name].data.polygons) == 1 for name in GUIDES)
        assert C.space_data.axismeld_live_move_count() == 0
        report.update(guidesReopened=len(GUIDES), liveAfterReopen=0)
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from range(20)
    win, = [w for w in C.window_manager.windows if w.parent == main]
    area = next(a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def uv():
        return C.temp_override(window=win, area=area, region=region)

    with uv():
        assert C.tool_settings.use_uv_select_sync
        assert bpy.ops.object.mode_set(mode='EDIT') == DONE
        selection.select_mask(C, 'edge', 0)
        if boundary():
            assert 'FINISHED' in bpy.ops.mesh.select_all(action='DESELECT')
        C.space_data.show_gizmo = False
        image = bpy.data.images.new('Panel UV check', width=960, height=640)
        image.generated_color = (.025, .04, .07, 1.)
        C.space_data.image = image
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box', space_type='IMAGE_EDITOR') == DONE
        assert bpy.ops.image.view_all(fit_view=True) == DONE
    yield from range(15)
    with uv():
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        expected = {e.index for e in bm.edges if len(e.link_faces) == 1}
        outer = 2 * (WIDTH + HEIGHT)
        assert len(expected) == outer + 8 and not boundary()
        # Midpoint of the right edge above the aperture center.
        target = (.5 + .92 / WIDTH, .5 + .46 / HEIGHT)
        px, py = region.view2d.view_to_region(*target, clip=False)
        left, bottom, right, top = visible_bounds(C)
        assert left < px < right and bottom < py < top, (px, py, left, bottom, right, top)
        assert bpy.ops.uv.axismeld_uv_double_select.poll()
        sys.path.insert(0, os.environ.get('AXISMELD_PANEL_HELPERS', str(Path(__file__).parent)))
        from axismeld_outliner_double_click import _window_client
        post = _window_client(win)
        post(0x0006, 1, 1, 1)
        C.preferences.inputs.mouse_double_click_time = 450
        x = px + region.x
        y = win.height - (py + region.y) - 1
        post(0x0200, x, y)
    yield from range(6)
    for _ in range(2):
        post(0x0200, x, y)
        post(0x0201, x, y, 1)
        post(0x0202, x, y)
        yield
    yield from range(10)
    with uv():
        actual = boundary()
        report.update(reopened=True, panel=seed['panel'], selected=len(actual), outer=outer,
                      aperture=len(expected) - outer, matchedBoundary=actual == expected)
        save()
        assert actual == expected, (len(actual), len(expected), sorted(actual - expected)[:6])
        point = (.5 + .92 / WIDTH, .5 + .92 / HEIGHT)
        assert C.space_data.axismeld_uv_pivot_set(pivot.CUSTOM, point)
        assert shortcuts.run(C, 'get_position', direct=True, value=0) == DONE
        slot, position = pivot.info(C)
        assert slot == pivot.CUSTOM and C.space_data.pivot_point == 'CURSOR'
        assert all(abs(a - b) < 1e-6 for a, b in zip(position, point, strict=True))
        assert boundary() == expected
    yield from range(10)
    with uv():
        assert bpy.ops.screen.screenshot_area(filepath=str(OUT / 'Border.png')) == DONE
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    yield from range(8)
    with view(main):
        verify_saved(C.object.data, seed)
        assert digest(path) == seed['panel']
    report.update(customPivot=True, savedUnchanged=True, passed=True)
    save()
    print('AXISMELD_017_BORDER_PASS', flush=True)


def suite():
    native = '--enable-event-simulate' not in sys.argv
    if native:
        path = Path(os.environ['AXISMELD_PANEL']).resolve(strict=True)
        seed = json.loads(path.with_name('result.json').read_bytes())
        assert path.name == 'Panel-017.blend' and seed['passed']
        assert seed['panel'] == os.environ['PANEL_DIGEST'] == digest(path)
        assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False) == DONE
        yield from range(15)
    main, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from range(10)
    if not main.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from range(24)
    if native:
        yield from reopen(main, path, seed)
    else:
        yield from create(main)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        report['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=1.0, persistent=True)
