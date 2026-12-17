# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two actual Knife strokes with Q, undo and redo, then reopen the saved sets offline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('Requires the Windows private desktop runner')
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True)
    flags = ['--offline-mode', '--disable-autoexec', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    cmd = [str(exe), '--enable-event-simulate', '--window-geometry', '80', '80', '1680', '980', *flags]
    log = root / 'events.log'
    result = run_private(cmd, isolated_environment(root), log)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    with exe.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    result['passed'] = False
    if (result['returncode'] == 0 and not result['foreground'] and b'Traceback' not in data and
            b'KNIFE_WINDOW_OK' in data and (root / 'knife.blend').is_file()):
        check = root / 'reopen'
        check.mkdir()
        env = isolated_environment(check)
        env['AXISMELD_KNIFE_INPUT'] = str(root)
        cmd = [str(exe), '--background', '--factory-startup', *flags]
        with (check / 'events.log').open('xb') as stream:
            proc = subprocess.run(cmd, cwd=check, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=90)
        data = (check / 'events.log').read_bytes()
        sys.stdout.buffer.write(data)
        result['reopenCode'] = proc.returncode
        result['passed'] = proc.returncode == 0 and b'KNIFE_REOPEN_OK' in data and b'Traceback' not in data
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import bmesh
from axismeld import component_sets, menubar_runtime
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.edit.use_global_undo = True
MAYA = 'AxisMeld_Maya_2026'
KNIFE = 'MESH_OT_knife_tool'
DOMAINS = ('POINT', 'EDGE', 'FACE')
HEIGHTS = (-.47, .38)
LEFT = ((-3, -1.25, 0), (-.5, -1.25, 0), (-.5, 1.25, 0), (-3, 1.25, 0))
RIGHT = ((.5, -1.25, 0), (3, -1.25, 0), (3, 1.25, 0), (.5, 1.25, 0))


def mesh():
    assert C.mode == 'EDIT_MESH' and C.edit_object.name == 'TwoPlates'
    return bmesh.from_edit_mesh(C.edit_object.data)


def vertices(e):
    return e.verts if hasattr(e, 'verts') else (e,)


def key(e):
    return tuple(sorted(tuple(round(n, 5) for n in v.co) for v in vertices(e)))


def snapshot():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode),
            *(sorted((key(e), e.select, e.hide) for e in seq) for seq in (bm.verts, bm.edges, bm.faces)))


def protected():
    bm = mesh()
    fields = []
    for seq, layers, vector in ((bm.verts, bm.verts.layers.float_vector, True),
                                (bm.edges, bm.edges.layers.int, False), (bm.faces, bm.faces.layers.int, False)):
        names = sorted(n for n in layers.keys() if n.startswith('.axm_'))
        assert names
        values = sorted((key(e), [tuple(e[layers[n]]) if vector else e[layers[n]] for n in names])
                        for e in seq if all(v.co.x > 0 for v in vertices(e)))
        fields.append((names, values))
    return json.dumps((getattr(C.edit_object, component_sets.DIRECTORY), fields), separators=(',', ':'))


def act(action, domain):
    params = dict(action=action, source=menubar_runtime.source_token(C))
    name = 'Island ' + domain
    if action == 'CREATE':
        params['name'] = name
    else:
        params['token'], = [t for t, label, d in component_sets.rows(C) if label == name and domain == d]
    status = bpy.ops.axismeld.component_set('EXEC_DEFAULT', True, **params)
    assert status == {'FINISHED'}, (params, status)


def recall(saved):
    assert len(component_sets.rows(C)) == 3
    for d, domain in enumerate(DOMAINS):
        act('SELECT', domain)
        assert tuple(C.tool_settings.mesh_select_mode) == tuple(i == d for i in range(3))
        bm = mesh()
        wanted = set(RIGHT[:2**d])
        for seq, count in zip((bm.verts, bm.edges, bm.faces), ((1, 0, 0), (2, 1, 0), (4, 4, 1))[d]):
            actual = [key(e) for e in seq if e.select]
            assert len(actual) == count and all(set(k) <= wanted for k in actual), (domain, actual)
        assert protected() == saved
    print('RECALLED', DOMAINS, flush=True)


def prepare():
    obj = C.object
    assert obj.type == 'MESH' and C.mode == 'OBJECT'
    obj.name = 'TwoPlates'
    obj.data.clear_geometry()
    obj.data.from_pydata(LEFT + RIGHT, [], [(0, 1, 2, 3), (4, 5, 6, 7)])
    obj.data.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    for d, domain in enumerate(DOMAINS):
        C.tool_settings.mesh_select_mode = tuple(i == d for i in range(3))
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = mesh()
        target, = [e for e in (bm.verts, bm.edges, bm.faces)[d] if key(e) == tuple(sorted(RIGHT[:2**d]))]
        target.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data, destructive=False)
        act('CREATE', domain)
    saved = protected()
    recall(saved)
    bpy.ops.mesh.select_all(action='SELECT')
    return saved


def check(count, saved):
    bm = mesh()
    size = (len(bm.verts), len(bm.edges), len(bm.faces))
    print('GEOMETRY', count, size, [key(e) for e in bm.edges if len(e.link_faces) == 2], flush=True)
    assert size == (8 + 2*count, 8 + 3*count, 2 + count)
    assert all(len(f.verts) == 4 for f in bm.faces)
    assert abs(sum(f.calc_area() for f in bm.faces) - 12.5) < 1e-4
    spans = sorted((key(e) for e in bm.edges if len(e.link_faces) == 2), key=lambda pair: pair[0][1])
    assert len(spans) == count
    for y, endpoints in zip(HEIGHTS, spans):
        assert all((Vector(point) - Vector((x, y, 0))).length < .025
                   for point, x in zip(endpoints, (-3, -.5))), endpoints
    assert protected() == saved


def reopen():
    root = Path(os.environ['AXISMELD_KNIFE_INPUT']).resolve()
    assert ROOT.parent == root
    saved = (root / 'protected.json').read_text('utf8')
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(MAYA, 'keyconfig'))
    assert bpy.ops.wm.open_mainfile(filepath=str(root / 'knife.blend'), load_ui=False) == {'FINISHED'}
    win = C.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(window=win, area=area, region=region):
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        check(2, saved)
        recall(saved)
    print('KNIFE_REOPEN_OK', flush=True)


def settle(count=6):
    for _ in range(count):
        yield


def suite():
    assert os.environ.get("AXISMELD_TEST_DESKTOP")
    win = bpy.context.window
    wm = bpy.context.window_manager
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    pointer = [region.x + region.width // 2, region.y + region.height // 2]

    def preset(name):
        path = next(Path(p) / (name + '.py') for p in bpy.utils.preset_paths('keyconfig')
                    if (Path(p) / (name + '.py')).exists())
        assert bpy.utils.keyconfig_set(str(path))
        yield from settle(12)
        assert wm.keyconfigs.active.name == name

    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', **mods):
        win.event_simulate(type=key, value=value, x=pointer[0], y=pointer[1], **mods)

    def tap(key, *, ctrl=False, shift=False):
        # Queue press + release together: a switch may not depend on a later frame.
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        if len(key) == 1 and not ctrl:
            event(key, shift=shift, unicode=key if shift else key.lower())
        else:
            event(key, ctrl=ctrl, shift=shift)
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from settle()

    def move(x, y):
        pixel = location_3d_to_region_2d(region, region.data, Vector((x, y, 0)))
        assert pixel is not None and 0 < pixel.x < region.width and 0 < pixel.y < region.height
        pointer[:] = region.x + round(pixel.x), region.y + round(pixel.y)
        event('MOUSEMOVE', 'NOTHING')
        yield from settle(3)

    def expect(tool, modal=False):
        current = win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname
        owners = [op.bl_idname for op in win.modal_operators]
        print('TOOL', current, owners, pointer, flush=True)
        assert current == 'builtin.' + tool and owners == ([KNIFE] if modal else []), (current, owners)

    yield from preset(MAYA)
    with override():
        C.workspace['axismeld_maya_layout'] = 1
        saved = prepare()
        (ROOT / 'protected.json').write_text(saved, encoding='utf8')
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        area.spaces.active.show_gizmo = False
        region.data.view_rotation = Quaternion((1, 0, 0, 0))
        region.data.view_location = Vector((0, 0, 0))
        region.data.view_distance = 10
        region.data.view_perspective = 'ORTHO'
    yield from settle(10)
    expect('select_box')
    check(0, saved)
    states = [snapshot()]
    with override():
        assert bpy.ops.ed.undo_push(message='Before Knife strokes') == {'FINISHED'}
    for index, y in enumerate(HEIGHTS, start=1):
        print('STROKE', index, y, flush=True)
        yield from move(-1.75, y)
        yield from tap('X', ctrl=True, shift=True)
        expect('knife')
        for x in (-3, -.5):
            yield from move(x, y)
            event('LEFTMOUSE')
            yield from settle(2)
            event('LEFTMOUSE', 'RELEASE')
            yield from settle(3)
            expect('knife', True)
        yield from move(-1.75, y+.3)
        assert snapshot() == states[-1], 'Preview changed geometry'
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / f'preview-{index}.png')) == {'FINISHED'}
        yield from tap('Q')
        expect('select_box')
        check(index, saved)
        states.append(snapshot())
    for index in (1, 0):
        yield from tap('Z', ctrl=True)
        assert not win.modal_operators
        check(index, saved)
        assert snapshot() == states[index], ('Undo', index)
    for index in (1, 2):
        with override():
            assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from settle()
        check(index, saved)
        assert snapshot() == states[index], ('Redo', index)
    with override():
        recall(saved)
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'knife.blend')) == {'FINISHED'}
    print('KNIFE_WINDOW_OK', flush=True)


def run():
    steps = suite()

    def tick():
        try:
            next(steps)
            return .03
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except BaseException:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(tick, first_interval=1)


if bpy.app.background:
    reopen()
else:
    run()
