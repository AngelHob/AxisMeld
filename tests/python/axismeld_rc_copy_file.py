# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""L04: reopen a mixed Duplicate Special family and a static surface snapshot."""

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
import traceback


HERE = Path(__file__).resolve()


def digest(path):
    with path.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def save(path, payload):
    with path.open('x', encoding='utf8') as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


def launch():
    from axismeld_monitor_runner import isolated_environment, run_private

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--reopen-from', type=Path, help='Reuse a verified write from this script and binary')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and Python assertions required')
    exe = args.blender.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    source = args.reopen_from.resolve(strict=True) if args.reopen_from else out
    project = source / 'family.blend'
    reference = source / 'expected.json'
    binary, script = digest(exe), digest(HERE)

    def run(phase):
        folder = out / phase
        folder.mkdir()
        env = isolated_environment(folder)
        env.update(AXM_COPY_PHASE=phase, AXM_COPY_SOURCE=str(source), LOCALAPPDATA=str(folder / 'local'))
        command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--window-geometry', '40', '40', '1480', '900']
        if phase == 'reopen':
            command.append(str(project))
        command.extend(['--python-exit-code', '1', '--python', str(HERE)])
        log = folder / 'events.log'
        result = run_private(command, env, log, timeout=150)
        output = log.read_text(encoding='utf8', errors='replace')
        result['logSha256'] = digest(log)
        save(folder / 'process.json', result)
        print(output[-1600:], flush=True)
        assert result['samples'] and result['foreground'] == result['returncode'] == 0, result
        assert output.rstrip().endswith('Blender quit') and not any(word in output for word in (
            'Traceback', 'BLI_assert', 'ERROR runtime property', 'Not freed memory', 'Error: Python:')), log
        assert [s for s in output.splitlines() if s.startswith('RC_COPY_OK ')] == ['RC_COPY_OK ' + phase]
        return result

    if not args.reopen_from:
        process = run('write')
        save(source / 'write.json', dict(binary=binary, script=script, process=process,
                                         project=digest(project), expected=digest(reference)))
    receipt = json.loads((source / 'write.json').read_bytes())
    for stage in ('before', 'after'):
        assert script == digest(HERE) == receipt['script'] and binary == digest(exe) == receipt['binary']
        assert digest(source / 'write/events.log') == receipt['process']['logSha256']
        assert digest(project) == receipt['project'] and digest(reference) == receipt['expected'], stage
        if stage == 'before':
            reopened = run('reopen')
    status = 'REOPEN_PASS' if args.reopen_from else 'PASS'
    save(out / 'result.json', dict(status=status, write=receipt, reopen=reopened))
    print(status, 'RC_COPY_FILE')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import gpu
from axismeld import quick_sets as quick, view_isolation as isolate
from bl_ui.space_axismeld_layout import is_maya_panel


ctx = bpy.context
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
source = Path(os.environ['AXM_COPY_SOURCE']).resolve(strict=True)
phase = os.environ['AXM_COPY_PHASE']
assert __debug__ and not bpy.app.background and not bpy.app.online_access
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert root.name == phase and phase in {'write', 'reopen'}
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False
print('RC_COPY_BACKEND', gpu.platform.backend_type_get(), os.getpid(), flush=True)


def geometry(mesh):
    payload = ([tuple(v.co) for v in mesh.vertices], [tuple(e.vertices) for e in mesh.edges],
               [tuple(p.vertices) for p in mesh.polygons])
    return sha256(json.dumps(payload).encode()).hexdigest()


def create():
    assert is_maya_panel(ctx) and not bpy.data.filepath and root.parent == source
    scene = ctx.scene
    scene.frame_set(1)
    assert bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, location=(2, 0, 0)) == {'FINISHED'}
    original = ctx.active_object
    original.name = 'RC Surface'
    original['RC artist'] = 'Blue'
    material = bpy.data.materials.new('RC shared material')
    material.diffuse_color = (.125, .25, .75, 1)
    original.data.materials.append(material)
    attr = original.data.attributes.new('RC ID', 'INT', 'POINT')
    for i, value in enumerate(attr.data):
        value.value = 101 + i
    parent = bpy.data.objects.new('RC Motion', None)
    ctx.collection.objects.link(parent)
    parent.location.x = 10
    ctx.view_layer.update()
    token = quick.edit(bpy.data, scene, 'CREATE', name='Ordered family', members=[parent, original])
    tag = isolate.edit(bpy.data, scene, 'CREATE', name='Surface only', members=[original])
    info = dict(original=original.name, parent=parent.name, material=material.name,
                collection=ctx.collection.name, token=token, tag=tag, mesh=geometry(original.data))
    op = bpy.ops.object.axismeld_m3_duplicate_special
    for kind, axis in (('COPY', 1), ('INSTANCE', -1)):
        before = set(scene.objects)
        assert op.poll()
        assert op('EXEC_DEFAULT', True, geometry=kind, count=2, offset=(0, 3 * axis, 0),
                  rotation=(0, 0, 0), factor=(1, 1, 1)) == {'FINISHED'}
        result = sorted(set(scene.objects) - before, key=lambda obj: abs(obj.location.y))
        assert len(result) == 2 and ctx.active_object == result[-1] and ctx.selected_objects == [result[-1]]
        info[kind] = [obj.name for obj in result]
        result[-1].select_set(False)
        original.select_set(True)
        ctx.view_layer.objects.active = original
        ctx.view_layer.update()

    # Special duplication excludes hierarchy and animation independently. Only
    # after the family exists do we attach both to the original for a wire copy.
    original.parent = parent
    assert not op.poll()
    original.parent = None
    for frame, x in ((1, 2), (13, 7)):
        original.location.x = x
        assert original.keyframe_insert(data_path='location', index=0, frame=frame)
    assert not op.poll()
    original.parent = parent
    scene.frame_set(1)
    ctx.view_layer.update()
    assert tuple(original.matrix_world.translation) == (12, 0, 0)
    before = set(scene.objects)
    assert bpy.ops.mesh.axismeld_uniform_copy('EXEC_DEFAULT', True, target_length=.32,
                                              iterations=1) == {'FINISHED'}
    ctx.view_layer.update()
    wire, = set(scene.objects) - before
    assert wire.matrix_world == original.matrix_world
    assert len(wire.data.polygons) > len(original.data.polygons)
    info.update(wire=wire.name, wire_mesh=geometry(wire.data), action=original.animation_data.action.name)
    return info


def verify(info):
    scene = ctx.scene
    obj, parent, wire = (scene.objects[info[k]] for k in ('original', 'parent', 'wire'))
    copies, links = ([scene.objects[name] for name in info[key]] for key in ('COPY', 'INSTANCE'))
    assert ctx.active_object == obj and ctx.selected_objects == [obj]
    assert obj.parent == parent and obj.animation_data.action.name == info['action']
    assert obj.data.users == 3 and all(item.data == obj.data for item in links)
    assert len({item.data for item in [obj, *copies, wire]}) == 4
    assert all(item.data.users == 1 for item in [*copies, wire])
    material = bpy.data.materials[info['material']]
    assert tuple(material.diffuse_color) == (.125, .25, .75, 1)
    for item in [obj, *copies, *links, wire]:
        assert [c.name for c in item.users_collection] == [info['collection']]
        if item != obj:
            assert item.parent is None and item.animation_data is None
        if item != wire:
            assert item['RC artist'] == 'Blue' and list(item.data.materials) == [material]
            assert geometry(item.data) == info['mesh']
            assert [v.value for v in item.data.attributes['RC ID'].data] == list(range(101, 101 + len(item.data.vertices)))
    assert wire.hide_render and wire.display_type == 'WIRE' and geometry(wire.data) == info['wire_mesh']
    assert not wire.data.materials and not wire.data.uv_layers and 'RC ID' not in wire.data.attributes
    assert 'RC artist' not in wire and not wire.data.animation_data
    ordered = [parent, obj, *copies]
    assert list(quick.members(scene, info['token'])) == ordered
    assert quick.rows(scene) == [[info['token'], 'Ordered family', [item.name for item in ordered]]]
    assert isolate.bookmarks(scene) == [(info['tag'], 'Surface only', 1)]
    assert {item for item in scene.objects if info['tag'] in getattr(item, isolate.TAGS).split()} == {obj, *copies}
    assert all(not getattr(item, quick.TAGS) for item in [*links, wire])
    for frame, world_x in ((1, 12), (13, 17), (1, 12)):
        scene.frame_set(frame)
        assert tuple(obj.matrix_world.translation) == (world_x, 0, 0)
        assert tuple(wire.matrix_world.translation) == (12, 0, 0)
        for item, y in zip(copies + links, (3, 6, -3, -6)):
            assert tuple(item.matrix_world.translation) == (2, y, 0)
    print('RC_COPY_FAMILY', info['COPY'], info['INSTANCE'], 'quick', [item.name for item in ordered],
          'wire', len(wire.data.polygons), flush=True)


def suite():
    project = source / 'family.blend'
    if phase == 'write':
        preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                      if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
        assert bpy.utils.keyconfig_set(str(preset))
        for _ in range(10):
            yield
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        for _ in range(25):
            yield
        info = create()
        verify(info)
        assert not project.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(project)) == {'FINISHED'}
        save(source / 'expected.json', info)
    else:
        assert Path(bpy.data.filepath).resolve() == project
        info = json.loads((source / 'expected.json').read_bytes())
    verify(info)
    print('RC_COPY_OK', phase, flush=True)


steps = suite()


def tick():
    try:
        win, = ctx.window_manager.windows
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=win, area=area, region=region):
            next(steps)
        return .055
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.8)
