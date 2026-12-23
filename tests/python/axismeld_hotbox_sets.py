# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise selection set launchers with real Space input and native popup events."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(output)
    command = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-geometry', '20', '20', '1620', '960',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = output / 'events.log'
    if os.name != 'nt':
        raise SystemExit('This test requires a private Windows desktop')
    from axismeld_monitor_runner import run_private
    result = run_private(command, env, log, timeout=150)
    content = log.read_bytes()
    with args.blender.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    result['cases'] = [line for line in log.read_text('utf8', errors='replace').splitlines()
                       if line.startswith('SET_CASE ')]
    result['passed'] = (not result['returncode'] and b'Traceback' not in content and
                        result['foreground'] == 0 and result['samples'] > 0 and
                        b'Not freed memory blocks' not in content and
                        b'AXISMELD_HOTBOX_SETS_PASS' in content and len(result['cases']) == 8)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        sys.stdout.buffer.write(content[-3500:])
        raise SystemExit('Window check failed')
    print('AXISMELD_HOTBOX_SETS_PASS')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
import blf
import bmesh
from axismeld import hotbox_runtime as runtime, hotbox_sets as sets, menubar_runtime, quick_sets, component_sets

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_geometry_fixture import primary_titles, native_fixture_surface, native_page

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def settle(count=6):
    for _ in range(count):
        yield


def suite():
    win = C.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    C.preferences.view.language = 'en_US'
    C.preferences.view.use_translate_interface = False
    yield from settle(12)
    center = (region.x + region.width // 2, region.y + region.height // 2)
    position = list(center)
    scale = C.preferences.system.ui_scale
    cube = bpy.data.objects['Cube']
    label = 'Set_云层_F73'
    private = {label}
    initial = runtime.recent.items()
    observed = []
    dispatch = runtime.dispatch

    def track(context, command, **kwargs):
        result = dispatch(context, command, **kwargs)
        print('OBSERVED', command, result, flush=True)
        observed.append((command, result))
        return result

    runtime.dispatch = track

    def override():
        return C.temp_override(window=win, area=area, region=region)

    def event(kind, value='PRESS'):
        win.event_simulate(type=kind, value=value, x=position[0], y=position[1])

    def move(rect):
        x, y, w, h = rect
        position[:] = [int(x + w / 2), int(y + h / 2)]
        event('MOUSEMOVE', 'NOTHING')
        yield from settle()

    def send(command, key, case):
        center = (region.x + region.width // 2, region.y + region.height // 2)
        yield from move((*center, 0, 0))
        with override():
            snapshot = runtime.snapshot(C)
        assert not any(value in snapshot for value in private)
        menus = json.loads(snapshot)['menus']
        common = next(node for node in menus if node['id'] == 'common')
        parent_id, group, leaf = {
            sets.CREATE: ('common.create', 'maya.common.create.sets', 'maya.common.create.sets.quick_select_set'),
            sets.SELECT: ('common.select', 'maya.common.select.quick_select_sets', 'panel.sets.quick_select'),
            sets.EDITOR: ('common.windows', 'maya.common.windows.relationship_editors',
                          'maya.common.windows.relationship_editors.sets'),
        }[command]
        parent = next(node for node in common['children'] if node['id'] == parent_id)
        title = parent['label']
        blf.size(0, C.preferences.ui_styles[0].widget.points * scale)
        anchor = primary_titles(menus, center, scale, lambda t: blf.dimensions(0, t)[0] / scale + 20)[title]
        native_fixture_surface(None)
        native_fixture_surface((0, 0, win.width, win.height))
        start = len(observed)
        event('SPACE')
        yield from settle(12)
        with override():
            print('OPEN', case, C.mode, center, list(win.modal_operators), flush=True)
            if not win.modal_operators:
                shot = ROOT / (case + '-no-modal.png')
                assert bpy.ops.screen.screenshot(filepath=str(shot)) == {'FINISHED'}
                raise AssertionError(('Space did not enter a modal operator', case))
        yield from move(anchor)
        event('LEFTMOUSE')
        yield from settle()
        for target in (group, leaf):
            children = parent['children']
            widths = {}
            state = any(item.get('indicator') for item in children)
            for item in children:
                extra = 0 if item['kind'] == 'separator' else 20 + 20 * state
                if item['kind'] != 'menu' and item['children']:
                    extra += 24
                text = item['label']
                widths[text] = max(widths.get(text, 0), blf.dimensions(0, text)[0] / scale + extra)
            page = native_page(anchor, [item['label'] for item in children], widths.__getitem__,
                               (region.x, region.y, region.width, region.height), scale,
                               submenu_indices=[i for i, item in enumerate(children) if item['kind'] == 'menu'])
            index = next(i for i, item in enumerate(children) if item['id'] == target)
            parent, anchor = children[index], page['items'][index]
            assert parent['enabled'], parent
            if target == 'maya.common.create.sets':
                assert any(n['id'] == 'm3.object.create_collection' and n['command'] == 'object.create_collection'
                           for n in parent['children'])
            print('TARGET', case, target, anchor, flush=True)
            yield from move(anchor)
            yield from settle(15)
        if case.startswith('mesh-'):
            with override():
                shot = ROOT / (case + '-hover.png')
                print('HOVER', case, list(win.modal_operators), flush=True)
                assert bpy.ops.screen.screenshot(filepath=str(shot)) == {'FINISHED'}
        assert parent['command'] == command
        event('LEFTMOUSE', 'RELEASE')
        yield from settle()
        event('SPACE', 'RELEASE')
        yield from settle()
        assert len(observed) == start + 1 and observed[start][0] == command, (case, observed)
        result = observed[start][1]
        if command == sets.EDITOR:
            assert result == {'FINISHED'}, (case, result)
            yield from settle(18)
            sidebar = next(r for r in area.regions if r.type == 'UI')
            assert area.spaces.active.show_region_ui and sidebar.width > 1
            assert sidebar.active_panel_category == 'Sets', sidebar.active_panel_category
        elif command == sets.SELECT:
            assert result in ({'INTERFACE'}, {'FINISHED'}), (case, result)
        else:
            assert result in ({'RUNNING_MODAL'}, {'INTERFACE'}), (case, result)
        with override():
            shot = ROOT / (case + '.png')
            assert bpy.ops.screen.screenshot(filepath=str(shot)) == {'FINISHED'} and shot.stat().st_size
        if command == sets.EDITOR:
            with override():
                assert bpy.ops.object.axismeld_set_editor(source=menubar_runtime.source_token(C),
                                                   action='CLOSE') == {'FINISHED'}
            yield from settle(18)
            assert not area.spaces.active.show_region_ui or sidebar.active_panel_category != 'Sets'
        else:
            event(key)
            event(key, 'RELEASE')
            yield from settle(10)
        assert runtime.recent.items() == initial
        assert not win.modal_operators, (case, list(win.modal_operators))
        with override():
            payload = runtime.snapshot(C)
            assert not any(value in payload for value in private)
        print('SET_CASE', case, flush=True)

    with override():
        assert C.mode == 'OBJECT' and C.selected_objects == [cube]
        assert not quick_sets.rows(C.scene)
        before = tuple(cube.users_collection)
    yield from send(sets.CREATE, 'ESC', 'object-create-cancel')
    with override():
        assert not quick_sets.rows(C.scene) and tuple(cube.users_collection) == before
        assert bpy.ops.object.axismeld_quick_set(action='CREATE', name=label,
                                          source=menubar_runtime.source_token(C)) == {'FINISHED'}
        token, = [r[0] for r in quick_sets.rows(C.scene)]
        private.add(token)
        cube.select_set(False)
        C.view_layer.objects.active = bpy.data.objects['Camera']
        C.active_object.select_set(True)
        assert C.selected_objects == [bpy.data.objects['Camera']]
    yield from send(sets.EDITOR, None, 'object-editor-open-close')
    with override():
        assert C.selected_objects == [bpy.data.objects['Camera']]
        assert quick_sets.members(C.scene, token) == (cube,)
    yield from send(sets.SELECT, 'ONE', 'object-recall')
    with override():
        assert C.selected_objects == [cube] and C.active_object == cube
        assert tuple(cube.users_collection) == before
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = (True, False, False)
        mesh = bmesh.from_edit_mesh(cube.data)
        v, = [v for v in mesh.verts if tuple(v.co) == (1, 1, 1)]
        v.select_set(True)
        mesh.select_flush_mode()
        bmesh.update_edit_mesh(cube.data)
    # Changing mode updates the tool area, sidebar and native operator HUD.
    # A transient UI handler can legitimately pass the Space press through.
    yield from settle(28)
    yield from send(sets.CREATE, 'ESC', 'mesh-create-cancel')
    with override():
        assert not component_sets.rows(C)
        assert bpy.ops.mesh.axismeld_component_set(action='CREATE', name=label,
                                              source=menubar_runtime.source_token(C)) == {'FINISHED'}
        row, = component_sets.rows(C)
        private.add(row[0])
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    yield from send(sets.EDITOR, None, 'mesh-editor-open-close')
    with override():
        assert component_sets.rows(C) == [row]
        assert not any(v.select for v in bmesh.from_edit_mesh(cube.data).verts)
    yield from send(sets.SELECT, 'ONE', 'mesh-recall')
    with override():
        assert [tuple(v.co) for v in bmesh.from_edit_mesh(cube.data).verts if v.select] == [(1, 1, 1)]
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert bpy.ops.object.armature_add() == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
        assert bpy.ops.pose.select_all(action='SELECT') == {'FINISHED'}
        assert not C.object.selection_sets
        # Space intentionally passes through in Pose. Verify only the live Python
        # dispatcher and native bone operators here, never simulate a Space click.
        assert runtime.dispatch(C, sets.CREATE) == {'FINISHED'}
    yield from settle()
    print('SET_CASE native-pose-create-direct', flush=True)
    with override():
        entry, = C.object.selection_sets
        entry.name = label
        assert bpy.ops.pose.select_all(action='DESELECT') == {'FINISHED'}
        assert not C.selected_pose_bones
        assert runtime.dispatch(C, sets.SELECT) in ({'INTERFACE'}, {'FINISHED'})
    yield from settle()
    event('ONE')
    event('ONE', 'RELEASE')
    yield from settle(10)
    with override():
        assert [bone.name for bone in C.selected_pose_bones] == ['Bone']
        assert not win.modal_operators
        assert runtime.recent.items() == initial and label not in runtime.snapshot(C)
    print('SET_CASE native-pose-recall-direct', flush=True)
    runtime.dispatch = dispatch
    print('AXISMELD_HOTBOX_SETS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
