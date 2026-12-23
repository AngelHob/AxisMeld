# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""L04. Confirm, undo and reopen large color layers and free corner normals."""

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
import traceback


HERE = Path(__file__).resolve()
CASES = ('point', 'corner', 'normals')
INK = '涂装 · Fade 01'
KEEP = '底色 · Alpha'
SIZE = 256


def digest(path):
    with path.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def save(path, data):
    with path.open('x', encoding='utf8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def launch():
    from axismeld_monitor_runner import run_private, isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', choices=CASES, nargs='+')
    parser.add_argument('--reopen-from', type=Path)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    source = args.reopen_from.resolve(strict=True) if args.reopen_from else root
    exe = args.blender.resolve(strict=True)
    binary = digest(exe)
    project = source / 'attributes.blend'
    expected = source / 'expected.json'
    cases = list(args.only or CASES)
    assert len(cases) == len(set(cases))

    def run(phase):
        out = root / phase
        out.mkdir()
        env = isolated_environment(out)
        env.update(AXM_MESH_SOURCE=str(source), AXM_MESH_CASES=' '.join(cases), AXM_MESH_PHASE=phase,
                   LOCALAPPDATA=str(out / 'local'))
        command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--enable-event-simulate', '--window-geometry', '40', '40', '1480', '900']
        if phase == 'reopen':
            command.append(str(project))
        command.extend(['--python-exit-code', '1', '--python', str(HERE)])
        log = out / 'events.log'
        result = run_private(command, env, log, timeout=180)
        data = log.read_text(encoding='utf8', errors='replace')
        markers = [s for s in data.splitlines() if s.startswith('MESH_ATTRIBUTE_OK ')]
        result.update(logSha256=digest(log), markers=markers)
        save(out / 'process.json', result)
        print(data[-1200:], flush=True)
        assert result['samples'] and result['returncode'] == result['foreground'] == 0, result
        assert data.rstrip().endswith('Blender quit') and not any(s in data for s in (
            'Traceback', 'BLI_assert', 'ERROR runtime property', 'Not freed memory', 'Error: Python:')), log
        assert markers == [f'MESH_ATTRIBUTE_OK {phase} {key}' for key in cases], log
        return result

    if not args.reopen_from:
        info = run('write')
        save(root / 'write.json', dict(cases=cases, binary=digest(exe), script=digest(HERE),
                                      blend=digest(project), expected=digest(expected), process=info))
    receipt = json.loads((source / 'write.json').read_bytes())
    if args.reopen_from and not args.only:
        cases = receipt['cases']
    assert cases and set(cases) <= set(CASES) and cases == receipt['cases']
    assert receipt['script'] == digest(HERE) and receipt['process']['logSha256'] == digest(source / 'write/events.log')
    for phase in ('before', 'after'):
        assert digest(exe) == binary == receipt['binary']
        assert digest(project) == receipt['blend'] and digest(expected) == receipt['expected'], phase
        if phase == 'before':
            reopened = run('reopen')
    status = 'PASS' if not args.reopen_from and set(cases) == set(CASES) else 'PARTIAL_PASS'
    save(root / 'result.json', dict(status=status, write=receipt, reopen=reopened))
    print(status, cases)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import gpu
import numpy as np
from axismeld import transfer_attributes

ctx = bpy.context
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
source = Path(os.environ['AXM_MESH_SOURCE']).resolve(strict=True)
phase = os.environ['AXM_MESH_PHASE']
cases = os.environ['AXM_MESH_CASES'].split()
assert __debug__ and not bpy.app.background and not bpy.app.online_access
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
assert root.name == phase and Path(bpy.app.tempdir).resolve().is_relative_to(root)
assert phase in {'write', 'reopen'} and cases and set(cases) <= set(CASES)
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False
print('BACKEND', gpu.platform.backend_type_get(), os.getpid(), flush=True)


def read(data, prop, width, dtype=np.float32):
    result = np.empty(len(data) * width, dtype=dtype)
    data.foreach_get(prop, result)
    return result


def fingerprint(obj):
    mesh = obj.data
    layers = mesh.color_attributes
    normals = mesh.attributes.get('custom_normal')
    colors = {}
    for attr in layers:
        prop = 'color' if attr.data_type == 'FLOAT_COLOR' else 'color_srgb'
        colors[attr.name] = [attr.domain, attr.data_type, sha256(read(attr.data, prop, 4)).hexdigest()]
    return dict(vertices=sha256(read(mesh.vertices, 'co', 3)).hexdigest(),
                corners=sha256(read(mesh.loops, 'vertex_index', 1, np.int32)).hexdigest(),
                polygons=len(mesh.polygons), uvs=sha256(read(mesh.uv_layers.active.uv, 'vector', 2)).hexdigest(),
                colors=colors, active=layers.active_color_name, render=layers.default_color_name,
                normal=sha256(read(normals.data, 'vector', 3)).hexdigest() if normals else None)


def select(*objects):
    for ob in ctx.selected_objects:
        ob.select_set(False)
    for ob in objects:
        ob.select_set(True)
    ctx.view_layer.objects.active = objects[0]
    ctx.view_layer.update()


def grid(key):
    assert bpy.ops.mesh.primitive_grid_add(
        x_subdivisions=SIZE, y_subdivisions=SIZE, size=12, calc_uvs=True) == {'FINISHED'}
    src = ctx.active_object
    src.name = key + '-source'
    src.location = (18320, -10032, 6)
    src.scale = (1.5, .25, 1.25)
    src.data.name = key
    assert len(src.data.polygons) >= (SIZE - 1) ** 2
    return src


def wait(count=5):
    for _ in range(count):
        yield


def confirm(win, region):
    yield from wait()
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='RET', value=value,
                           x=region.x + region.width // 2, y=region.y + region.height // 2)
        yield
    yield from wait(8)


def transfer(win, region, key):
    src = grid(key)
    dst = src.copy()
    dst.data = src.data.copy()
    dst.name = key + '-destination'
    ctx.collection.objects.link(dst)
    dst.location.x += 24
    dst.scale = (.5, .75, 3)
    select(src, dst)
    corner = key == 'corner'
    kind, domain, prop = ('BYTE_COLOR', 'CORNER', 'color_srgb') if corner else ('FLOAT_COLOR', 'POINT', 'color')
    for obj in (src, dst):
        mesh = obj.data
        for label in (INK, KEEP):
            layer = mesh.color_attributes.new(name=label, type=kind, domain=domain)
            ramp = np.arange(len(layer.data), dtype=np.int32)
            data = np.zeros((len(ramp), 4), np.float32)
            data[:, 0] = (ramp % 247) / 255
            data[:, 1] = .85 if obj == src else .1
            data[:, 2] = .475 if label == INK else .7
            data[:, 3] = ((ramp % 254) + int(corner)) / 255
            layer.data.foreach_set(prop, data.ravel())
        mesh.color_attributes.active_color_index = int(obj == dst)
        mesh.color_attributes.render_color_index = 1
        mesh.update()
    ctx.view_layer.update()
    a, b = fingerprint(src), fingerprint(dst)
    names = src.name, dst.name
    op = bpy.ops.mesh.axismeld_transfer_attributes
    assert op.poll()
    if corner:
        # Fully transparent byte values have no lossless native transfer.
        cell = src.data.color_attributes[INK].data[4]
        saved = tuple(cell.color_srgb)
        cell.color_srgb = (*saved[:3], 0)
        assert op('INVOKE_DEFAULT') == {'CANCELLED'}
        assert fingerprint(dst) == b
        src.data.color_attributes[INK].data[4].color_srgb = saved
        restored = fingerprint(src)
        assert restored == a, ('alpha restore', saved, tuple(src.data.color_attributes[INK].data[4].color_srgb),
                               {k: (v, restored[k]) for k, v in a.items() if v != restored[k]})
    dst.data.polygons[123].hide = True
    assert op('INVOKE_DEFAULT') == {'CANCELLED'}
    dst.data.polygons[123].hide = False
    for item, snapshot in ((src, a), (dst, b)):
        actual = fingerprint(item)
        assert snapshot == actual, (item.name, {k: (v, actual[k]) for k, v in snapshot.items() if v != actual[k]})
    duplicate = dst.copy()
    ctx.collection.objects.link(duplicate)
    assert not op.poll()
    bpy.data.objects.remove(duplicate, do_unlink=True)
    assert op.poll()
    assert bpy.ops.ed.undo_push(message='Before large color transfer') == {'FINISHED'}

    cls = transfer_attributes.MESH_OT_axismeld_transfer_attributes
    original = cls.invoke
    pending = []

    def capture(self, context, event):
        result = original(self, context, event)
        pending.append(self)
        return result

    try:
        cls.invoke = capture
        for stale in (True, False):
            assert op('INVOKE_DEFAULT', True) in ({'INTERFACE'}, {'RUNNING_MODAL'})
            yield from wait()
            pending.pop().confirm_color = True
            if stale:
                ctx.view_layer.objects.active = dst
            yield from confirm(win, region)
            assert fingerprint(src) == a
            if stale:
                assert fingerprint(dst) == b
                select(src, dst)
    finally:
        cls.invoke = original
    expected = {**b, 'colors': {**b['colors'], INK: a['colors'][INK]}}
    assert fingerprint(dst) == expected, (key, fingerprint(dst), expected)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    assert tuple(fingerprint(bpy.data.objects[x]) for x in names) == (a, b)
    assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from wait()
    assert tuple(fingerprint(bpy.data.objects[x]) for x in names) == (a, expected)
    print('LARGE_COLORS', key, len(ramp), flush=True)
    return {names[0]: a, names[1]: expected}


def normals(win, region, key):
    obj = grid(key)
    select(obj)
    name = obj.name
    mesh = obj.data
    xyz = read(mesh.vertices, 'co', 3).reshape(-1, 3)
    xyz[:, 2] = np.sin(xyz[:, 0]) * np.cos(xyz[:, 1])
    mesh.vertices.foreach_set('co', xyz.ravel())
    mesh.update()
    ctx.view_layer.update()
    before = fingerprint(obj)
    assert before['normal'] is None
    keep = read(mesh.corner_normals, 'vector', 3)
    assert np.ptp(keep[0::3]) > .5
    action = bpy.ops.mesh.axismeld_explicit_normals
    mesh.polygons[12].hide = True
    assert action('INVOKE_DEFAULT', clear=False) == {'CANCELLED'}
    mesh.polygons[12].hide = False
    assert before == fingerprint(obj)
    assert bpy.ops.ed.undo_push(message='Before free corner normals') == {'FINISHED'}
    assert action('INVOKE_DEFAULT', True, clear=False) in ({'INTERFACE'}, {'RUNNING_MODAL'})
    yield from confirm(win, region)
    after = {**before, 'normal': sha256(keep).hexdigest()}
    assert fingerprint(obj) == after
    # Reject a clear if its target data was changed with the modal still open.
    assert action('INVOKE_DEFAULT', True, clear=True) in ({'INTERFACE'}, {'RUNNING_MODAL'})
    yield from wait()
    layer = mesh.attributes['custom_normal']
    layer.data[0].vector = (0, 1, 0)
    mesh.update()
    changed = fingerprint(obj)
    assert changed['normal'] not in (None, after['normal'])
    yield from confirm(win, region)
    assert fingerprint(obj) == changed
    layer.data[0].vector = keep[:3]
    mesh.update()
    assert fingerprint(obj) == after
    assert action('INVOKE_DEFAULT', True, clear=True) in ({'INTERFACE'}, {'RUNNING_MODAL'})
    yield from confirm(win, region)
    assert fingerprint(obj) == before
    assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    assert fingerprint(bpy.data.objects[name]) == after
    print('FREE_NORMALS', len(keep) // 3, flush=True)
    return {name: after}


def suite():
    yield from wait()
    win, = ctx.window_manager.windows
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    if phase == 'write':
        assert not bpy.data.filepath and source == root.parent
        expected = {}
        for key in cases:
            part = yield from (normals if key == 'normals' else transfer)(win, region, key)
            expected.update(part)
        assert bpy.ops.wm.save_as_mainfile(filepath=str(source / 'attributes.blend')) == {'FINISHED'}
        save(source / 'expected.json', expected)
    else:
        assert Path(bpy.data.filepath).resolve() == source / 'attributes.blend'
        expected = json.loads((source / 'expected.json').read_bytes())
    for key in cases:
        part = [name for name in expected if name.startswith(key + '-')]
        assert len(part) == (1 if key == 'normals' else 2)
        for name in part:
            assert fingerprint(bpy.data.objects[name]) == expected[name], (phase, key, name)
        print('MESH_ATTRIBUTE_OK', phase, key, flush=True)


steps = suite()


def tick():
    try:
        win, = ctx.window_manager.windows
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        # Timer callbacks do not retain the invoking area between UI events.
        with ctx.temp_override(window=win, area=area, region=region):
            next(steps)
        return .055
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=.8)
