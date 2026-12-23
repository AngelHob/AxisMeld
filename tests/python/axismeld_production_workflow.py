# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cross-process Windows workflow checks. Only use new disposable profiles and generated data.

python axismeld_production_workflow.py --blender <candidate> --output <new directory>
Optional --previous <previous executable> creates the first revision with that installation.
"""
import argparse
from array import array
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

MAYA = 'AxisMeld_Maya_2026'
SCENE = '场景 版本.blend'
BODY = '样件 Surface'
STEPS = ('seed', 'edit', 'reopen', 'previous', 'recover', 'clean')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, data):
    with path.open('x', encoding='utf8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--previous', type=Path)
    parser.add_argument('--timed-autosave', action='store_true',
                        help='Wait for a real one-minute automatic save instead of invoking the writer')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    original = args.previous.resolve(strict=True) if args.previous else binary
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    (root / 'work').mkdir()
    startup = None
    if sys.platform == 'win32':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    report = []
    for step in STEPS:
        profile = root / ('clean' if step == 'clean' else 'studio')
        profile.mkdir(exist_ok=True)
        env = isolated_environment(profile)
        env['AXISMELD_WORKFLOW'] = step
        env['AXISMELD_TIMED_AUTOSAVE'] = '1' if args.timed_autosave else '0'
        env['AXISMELD_WORKFLOW_DIR'] = str(root)
        exe = original if step == 'seed' else binary
        # All starts except the seed use the real saved preferences or an empty second profile.
        flags = ['--factory-startup'] if step == 'seed' else []
        # WM_keyconfig_reload deliberately skips Python key presets in background mode.
        cmd = [str(exe), '--disable-autoexec', *flags,
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        with (root / (step + '.log')).open('xb') as log:
            completed = subprocess.run(cmd, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT,
                                       startupinfo=startup, timeout=180)
        log = (root / (step + '.log')).read_text('utf8', errors='replace')
        if (completed.returncode or 'WORKFLOW_PASS ' + step not in log or 'Traceback' in log
                or 'Blender quit' not in log):
            raise RuntimeError(step + ' failed, see ' + str(root / (step + '.log')))
        report.append(json.loads((root / (step + '.json')).read_text('utf8')))
        print('PASS', step, flush=True)
    work = root / 'work'
    assert digest(work / (SCENE + '1')) == report[0]['file']
    assert digest(work / SCENE) == report[1]['file']
    assert digest(work / 'autosave.blend') == report[1]['autosave']
    assert digest(root / 'studio/user/config/userpref.blend') == report[0]['preferences']
    write_json(root / 'report.json', {'status': 'PASS', 'binary': digest(binary),
                                      'previous': digest(original), 'steps': report})
    print('AXISMELD_PRODUCTION_WORKFLOW_PASS')


def finished(result):
    assert result == {'FINISHED'}, result


def build_scene(bpy):
    ops = bpy.ops
    finished(ops.object.select_all(action='SELECT'))
    finished(ops.object.delete())
    finished(ops.mesh.primitive_grid_add(x_subdivisions=320, y_subdivisions=320,
                                         size=10, calc_uvs=True))
    body = bpy.context.active_object
    body.name = BODY
    body.data.name = '带 UV 网格'
    body.data.uv_layers.active.name = '主 UV'
    body.data.uv_layers.new(name='Lightmap', do_init=True)
    body.data.uv_layers[1].data[1].uv = (0.25, 0.75)
    body.data.uv_layers.active_index = 0
    body.data.polygons[12].use_smooth = True
    body.data.edges[77].use_seam = True
    mat = bpy.data.materials.new('测试材质')
    mat.diffuse_color = (.125, .25, .5, 1.0)
    body.data.materials.append(mat)
    group = body.vertex_groups.new(name='Bone')
    group.add([1, 2, 7, 31], .375, 'REPLACE')
    body.shape_key_add(name='Basis')
    shape = body.shape_key_add(name='Offset')
    shape.data[21].co.z = .5
    shape.value = .375
    finished(ops.object.armature_add())
    rig = bpy.context.active_object
    rig.name = '控制骨架'
    rig.data.bones[0].name = 'Bone'
    rig.pose.bones['Bone'].location.y = .25
    body.modifiers.new(name='Deform', type='ARMATURE').object = rig
    body['revision'] = 1
    for frame, value in ((1, -1.0), (24, 3.0)):
        body.location.x = value
        assert body.keyframe_insert(data_path='location', index=0, frame=frame)
    bpy.context.scene.frame_set(1)
    # Real collection links and instances sharing one mesh.
    collection = bpy.data.collections.new('场景层级')
    bpy.context.scene.collection.children.link(collection)
    for index in range(24):
        obj = bpy.data.objects.new('Reference.%03d' % index, body.data)
        collection.objects.link(obj)
        obj.location = (12 * (index % 6), 12 * (index // 6 + 1), 0)
    finished(ops.object.select_all(action='DESELECT'))
    bpy.context.view_layer.objects.active = body
    body.select_set(True)


def signature(bpy):
    def field(seq, attr, size, code='f'):
        values = array(code, [0]) * (len(seq) * size)
        seq.foreach_get(attr, values)
        return hashlib.sha256(values.tobytes()).hexdigest()

    scene = bpy.context.scene
    obj = bpy.data.objects[BODY]
    mesh = obj.data
    rig = bpy.data.objects['控制骨架']
    assert obj.modifiers['Deform'].object == rig
    assert len(mesh.vertices) > 100000 and len(mesh.uv_layers) == 2
    frames = []
    for frame in (1, 12, 24):
        scene.frame_set(frame)
        frames.append(round(obj.location.x, 6))
    scene.frame_set(1)
    assert frames[0] == -1 and frames[-1] == 3
    refs = bpy.data.collections['场景层级'].objects
    assert len(refs) == 24 and all(item.data == mesh for item in refs)
    return dict(revision=obj['revision'], size=[len(mesh.vertices), len(mesh.polygons)],
                positions=field(mesh.vertices, 'co', 3), edges=field(mesh.edges, 'vertices', 2, 'i'),
                indices=field(mesh.loops, 'vertex_index', 1, 'i'),
                starts=field(mesh.polygons, 'loop_start', 1, 'i'),
                seam=mesh.edges[77].use_seam, smooth=mesh.polygons[12].use_smooth,
                uv={layer.name: field(layer.uv, 'vector', 2) for layer in mesh.uv_layers},
                material=list(mesh.materials[0].diffuse_color),
                weight=[obj.vertex_groups['Bone'].weight(i) for i in (1, 2, 7, 31)],
                bone=list(rig.pose.bones['Bone'].location), frames=frames,
                shape=field(mesh.shape_keys.key_blocks['Offset'].data, 'co', 3),
                influence=mesh.shape_keys.key_blocks['Offset'].value,
                references={item.name: list(item.location) for item in refs})


def apply_edit(bpy):
    body = bpy.data.objects[BODY]
    body['revision'] = 2
    body.data.vertices[277].co.z = 1.75
    body.data.uv_layers['主 UV'].uv[77].vector = (.125, .875)
    body.data.update()


def run_step(step):
    import bpy
    root = Path(os.environ['AXISMELD_WORKFLOW_DIR']).resolve(strict=True)
    profile = root / ('clean' if step == 'clean' else 'studio')
    config = profile / 'user/config'
    assert Path(os.environ['AXISMELD_TEST_ROOT']).resolve() == profile
    assert Path(bpy.app.tempdir).resolve().is_relative_to(profile)
    for key in ('CONFIG', 'SCRIPTS', 'DATAFILES', 'EXTENSIONS'):
        assert Path(bpy.utils.user_resource(key)).resolve() == Path(os.environ['BLENDER_USER_' + key])
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == config
    assert not bpy.data.filepath and not bpy.app.background
    work = root / 'work'
    path = work / SCENE
    cfg = bpy.context.window_manager.keyconfigs
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    record = {'step': step, 'startupPreset': cfg.active.name}
    if step == 'seed':
        preset = next(Path(p) / (MAYA + '.py') for p in bpy.utils.preset_paths('keyconfig')
                      if (Path(p) / (MAYA + '.py')).is_file())
        assert bpy.utils.keyconfig_set(str(preset))
        assert cfg.active.name == MAYA and not path.exists()
        prefs.filepaths.save_version = 1
        prefs.view.language = 'zh_HANS'
        prefs.view.use_translate_interface = True
        finished(bpy.ops.wm.save_userpref())
        record['preferences'] = digest(config / 'userpref.blend')
        build_scene(bpy)
        record['state'] = signature(bpy)
        finished(bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False))
        record['file'] = digest(path)
    elif step == 'clean':
        assert cfg.active.name == MAYA
        assert not prefs.view.use_axismeld_blender_ui
        assert not (config / 'userpref.blend').exists()
        assert not (config / 'startup.blend').exists()
    else:
        assert cfg.active.name == MAYA, cfg.active.name
        assert prefs.view.language == 'zh_HANS'
        assert prefs.filepaths.save_version == 1
        cfg.update()
        km = cfg.user.keymaps['3D View Generic']
        active = [i for i in km.keymap_items if i.active]
        bindings = [(i.properties.command, i.type, i.value, i.shift, i.ctrl, i.alt, i.oskey,
                     i.any, i.repeat) for i in active if i.idname == 'view3d.axismeld_panel_display']
        assert sorted(bindings) == [
            ('view.focus_panel', 'SPACE', 'PRESS', False, True, False, False, False, False),
            ('view.maximize_panel', 'SPACE', 'PRESS', True, False, False, False, False, False),
        ], bindings
        shift = [i for i in active if i.type == 'SPACE' and i.value == 'PRESS' and
                 i.shift and not (i.ctrl or i.alt or i.oskey)]
        assert [i.idname for i in shift] == ['view3d.axismeld_panel_display', 'wm.context_toggle']
        assert shift[1].properties.data_path == 'space_data.show_region_asset_shelf'
        record['bindings'] = bindings
        seed = json.loads((root / 'seed.json').read_text(encoding='utf8'))
        if step == 'recover':
            finished(bpy.ops.wm.recover_auto_save('EXEC_DEFAULT', filepath=str(work / 'autosave.blend'),
                                                   use_scripts=False))
            assert Path(bpy.data.filepath).resolve() == path, bpy.data.filepath
        else:
            file = Path(str(path) + '1') if step == 'previous' else path
            finished(bpy.ops.wm.open_mainfile(filepath=str(file), use_scripts=False, load_ui=True))
        assert bpy.context.window_manager.keyconfigs.active.name == MAYA
        assert bpy.context.window_manager.axismeld_viewport_menus == 'MAYA'
        if step in ('edit', 'previous'):
            expected = seed['state']
        else:
            edit = json.loads((root / 'edit.json').read_text(encoding='utf8'))
            expected = edit['unsaved' if step == 'recover' else 'state']
        actual = signature(bpy)
        assert actual == expected, [k for k in expected if expected[k] != actual[k]]
        record['verifiedRevision'] = actual['revision']
        if step == 'edit':
            # Loading a file replaces the context. Resolve the new window before using
            # the editor undo stack, then reacquire all data after undo and redo.
            win = bpy.context.window_manager.windows[0]
            area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
            with bpy.context.temp_override(window=win, area=area):
                finished(bpy.ops.ed.undo_push(message='Before production edit'))
                apply_edit(bpy)
                changed = signature(bpy)
                finished(bpy.ops.ed.undo_push(message='Edited production mesh'))
                finished(bpy.ops.ed.undo())
                assert signature(bpy) == expected
                finished(bpy.ops.ed.redo())
                assert signature(bpy) == changed
                record['undoRedo'] = True
            body = bpy.data.objects[BODY]
            bpy.context.window_manager.axismeld_viewport_menus = 'FX'
            record['state'] = signature(bpy)
            assert record['state']['positions'] != expected['positions']
            assert record['state']['uv'] != expected['uv']
            finished(bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False))
            assert digest(Path(str(path) + '1')) == seed['file']
            record['file'] = digest(path)

            def third_revision():
                body['revision'] = 3
                body.data.uv_layers['Lightmap'].uv[9].vector = (.75, .125)
                body.data.update()
                record['unsaved'] = signature(bpy)
                assert record['unsaved']['uv'] != record['state']['uv']

            pattern = '*_%d_autosave.blend' % os.getpid()
            assert not list(profile.glob(pattern))

            def copy_recovery():
                autosave, = profile.glob(pattern)
                dest = work / 'autosave.blend'
                assert not dest.exists()
                shutil.copyfile(autosave, dest)
                record['autosave'] = digest(dest)
                assert digest(path) == record['file']

            if os.environ['AXISMELD_TIMED_AUTOSAVE'] == '1':
                # A queued ND_FILESAVE marks the file clean on the next event-loop turn.
                # Make the next edit *after* that notification, as a user would.
                saved_at = time.monotonic()
                started = None

                def wait_for_recovery():
                    nonlocal started
                    try:
                        if started is None:
                            if bpy.data.is_dirty and time.monotonic() - saved_at < 15:
                                return 0.25
                            assert not bpy.data.is_dirty
                            # Workspace changes queued by loading a legacy file have now run.
                            # Resolve the live viewport instead of keeping the old screen's Area.
                            assert win.workspace.get('axismeld_maya_layout') == 1
                            active_area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
                            with bpy.context.temp_override(window=win, area=active_area):
                                third_revision()
                                finished(bpy.ops.ed.undo_push(message='Unsaved test revision'))
                                assert bpy.data.is_dirty and bpy.context.mode == 'OBJECT'
                                prefs.filepaths.use_auto_save_temporary_files = True
                                prefs.filepaths.auto_save_time = 1
                            started = time.monotonic()
                            print('WAITING_FOR_AUTOSAVE', flush=True)
                            return 0.25
                        elapsed = time.monotonic() - started
                        assert bpy.data.is_dirty, 'Pending edits must remain marked as unsaved'
                        if not list(profile.glob(pattern)) and elapsed < 120:
                            return 0.25
                        assert 59 <= elapsed < 120, (elapsed, list(win.modal_operators))
                        copy_recovery()
                        record['timerSeconds'] = round(elapsed, 3)
                        finish_step(bpy, root, step, record)
                    except Exception:
                        import traceback
                        traceback.print_exc()
                        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
                    return None

                bpy.app.timers.register(wait_for_recovery, first_interval=0.25)
                return
            third_revision()
            finished(bpy.ops.wm.save_auto_save())
            copy_recovery()
    finish_step(bpy, root, step, record)


def finish_step(bpy, root, step, record):
    write_json(root / (step + '.json'), record)
    print('WORKFLOW_PASS', step, flush=True)
    # Let startup and file-load UI handlers finish before scheduling the exit handler.
    def close():
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        return None
    bpy.app.timers.register(close, first_interval=0.75)


if __name__ == '__main__':
    if os.environ.get('AXISMELD_WORKFLOW') in STEPS and 'bpy' in sys.modules:
        run_step(os.environ['AXISMELD_WORKFLOW'])
    else:
        launch()
