# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check mixed layout replay, shading propagation and editor history on a private desktop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
CASES = ('north', 'shading', 'editors')


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--only', nargs='+', choices=CASES, default=CASES)
    args = p.parse_args()
    tests = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(tests))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    if not __debug__ or sys.platform != 'win32' or root.is_relative_to(exe.parent):
        p.error('Use Windows with assertions and a separate output folder')
    root.mkdir(parents=True)
    env = isolated_environment(root)
    cases = [case for case in CASES if case in args.only]
    env['AXISMELD_PANE_CASES'] = ' '.join(cases)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1', '--python', str(SCRIPT)]
    log = root / 'events.log'
    result = dict(cases=cases, hashes={}, passed=False)
    try:
        for path in (SCRIPT, exe, tests / 'axismeld_monitor_runner.py', tests / 'axismeld_test_environment.py'):
            with path.open('rb') as f:
                result['hashes'][path.name] = hashlib.file_digest(f, 'sha256').hexdigest()
        result.update(run_private(cmd, env, log))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1800:])
        result['states'] = [json.loads(line)['stage'] for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
        result['passed'] = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                            and b'PANES_PASS' in data.splitlines() and data.rstrip().endswith(b'Blender quit')
                            and [s for s in result['states'] if s.endswith('-ok')] == [s + '-ok' for s in cases]
                            and not any(t in data for t in (b'Traceback', b'ERROR runtime property',
                                                           b'Not freed memory blocks')))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
from axismeld import hotbox_runtime, viewport_actions, zone_north
from bl_ui import space_axismeld_dock as dock

C = bpy.context
if not (__debug__ and not bpy.data.filepath and not bpy.app.online_access
        and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')):
    raise RuntimeError('Private desktop with fresh config required')
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.view.smooth_view = 0
ROOT = Path(os.environ['AXISMELD_TEST_ROOT'])
ops = bpy.ops.view3d


def wait(n=6):
    for _ in range(n):
        yield


def source(area):
    return C.temp_override(window=win, area=area, region=next(r for r in area.regions if r.type == 'WINDOW'))


def pose(area):
    view = area.spaces.active
    rv = view.region_3d
    return (view.as_pointer(), rv.view_perspective, tuple(rv.view_location), tuple(rv.view_rotation),
            rv.view_distance, view.lens, view.clip_start, view.clip_end)


def layout():
    return {a.as_pointer(): (a.type, a.spaces.active.as_pointer()) for a in win.screen.areas}


def stage(name, **values):
    areas = [(a.type, a.ui_type, a.x, a.y, a.width, a.height, a.as_pointer()) for a in win.screen.areas]
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(stage=name, areas=areas, **values)), file=f)
    print('PANE', name, flush=True)


def action(area, key):
    with source(area):
        provider = zone_north if key.startswith('zone.') else viewport_actions
        ok, reason = provider.available(C, key)
        assert ok, (key, reason)
        result = hotbox_runtime.dispatch(C, key)
        assert result == {'FINISHED'}, (key, result)
    yield from wait()


def north(area, obj, mat):
    base = layout()
    original = pose(area)

    def mixed(label):
        extra = [a for a in win.screen.areas if a.as_pointer() not in base]
        assert len(extra) == 2 and base.items() <= layout().items() and pose(area) == original
        node, = (a for a in extra if a.type == 'NODE_EDITOR')
        tree, = (a for a in extra if a.type == 'OUTLINER')
        s = node.spaces.active
        assert s.tree_type == 'ShaderNodeTree' and s.shader_type == 'OBJECT' and not s.pin
        assert tree.spaces.active.display_mode == 'VIEW_LAYER'
        rects = sorted((a.type, a.x, a.y, a.width, a.height) for a in (area, node, tree))
        stage(label, roles=rects, view=original)
        return s, rects

    yield from action(area, 'zone.north.shader_outliner')
    editor, shape = mixed('north-created')
    editor.pin = True
    yield from wait()
    with source(area):
        assert editor.pin and not ops.axismeld_previous_arrangement.poll()
        assert hotbox_runtime.dispatch(C, 'zone.north.single') == {'CANCELLED'}
    assert editor.pin and len(layout()) == len(base) + 2
    stage('north-pinned', pin=editor.pin)
    editor.pin = False
    yield from wait()
    yield from action(area, 'zone.north.single')
    assert layout() == base and pose(area) == original
    with source(area):
        assert ops.axismeld_next_arrangement.poll()
        obj.data.materials.clear()
        C.view_layer.update()
        assert not obj.active_material and not ops.axismeld_next_arrangement.poll()
        obj.data.materials.append(mat)
        C.view_layer.update()
        assert obj.active_material == mat and ops.axismeld_next_arrangement.poll()
        C.region_data.view_location = (4, 5, 6)
        original = pose(area)
        assert ops.axismeld_next_arrangement() == {'FINISHED'}
    yield from wait()
    assert mixed('north-replayed')[1] == shape
    with source(area):
        assert not ops.axismeld_next_arrangement.poll()
    yield from action(area, 'zone.north.single')
    assert layout() == base and pose(area) == original


def shading(area, _obj, _mat):
    key = 'view.apply_shading'
    with source(area):
        assert not viewport_actions.available(C, key)[0]
        assert ops.axismeld_split_top() == {'FINISHED'}
    yield from wait()
    peers = [a for a in win.screen.areas if a != area and a.type == 'VIEW_3D']
    assert len(peers) == 2
    src = area.spaces.active
    src.shading.type = 'SOLID'
    src.shading.color_type = 'TEXTURE'
    src.shading.show_backface_culling = src.overlay.show_wireframes = True
    src.shading.show_xray = True
    src.shading.xray_alpha = 0.25
    for i, peer in enumerate(peers):
        v = peer.spaces.active
        v.lens = 32 + i
        v.region_3d.view_location = (i, 4, 9)
        v.overlay.show_overlays = bool(i)
        v.overlay.show_wireframes = False
        s = v.shading
        s.type = 'SOLID'
        s.light = 'FLAT'
        s.color_type = ('SINGLE', 'OBJECT')[i]
        s.show_backface_culling = s.show_xray = s.show_xray_wireframe = False
        s.xray_alpha_wireframe = 0.75
        s.type = 'WIREFRAME'
    yield from wait()
    poses = [pose(a) for a in peers]

    def inspect(label, mode, color, wire):
        rows = []
        for i, peer in enumerate(peers):
            v = peer.spaces.active
            s = v.shading
            record = (s.type, s.color_type, s.show_xray, s.xray_alpha, s.show_xray_wireframe,
                      s.xray_alpha_wireframe, s.show_backface_culling, v.overlay.show_wireframes,
                      v.overlay.show_overlays, s.light)
            rows.append(record)
            assert record == (mode, color if i else 'SINGLE', True, 0.25, wire,
                              0.5 if wire else 0.75, True, True, bool(i), 'FLAT'), record
            assert pose(peer) == poses[i]
        stage(label, peers=rows, views=poses)

    yield from action(area, key)
    inspect('shading-texture', 'SOLID', 'TEXTURE', False)
    src.shading.color_type = 'MATERIAL'
    yield from action(area, key)
    inspect('shading-restore', 'SOLID', 'OBJECT', False)
    src.shading.type = 'WIREFRAME'
    src.shading.show_xray_wireframe = True
    src.shading.xray_alpha_wireframe = 0.5
    src.overlay.show_wireframes = False
    yield from action(area, key)
    inspect('shading-wire', 'WIREFRAME', 'OBJECT', True)
    with source(area):
        assert ops.axismeld_previous_arrangement() == {'FINISHED'}
    yield from wait()
    with source(area):
        assert not viewport_actions.available(C, key)[0]
        assert viewport_actions.run(C, key) == {'CANCELLED'}
        C.space_data.shading.type = 'SOLID'


def editors(area, obj, mat):
    obj.data.materials.clear()
    with source(area):
        assert not viewport_actions.available(C, 'panel.hypershade')[0]
        assert not viewport_actions.available(C, 'panel.shape_editor')[0]
        obj.data.materials.append(mat)
        obj.shape_key_add(name='Basis')
        obj.shape_key_add(name='Blink')
        C.view_layer.update()
        assert ops.axismeld_side_by_side() == {'FINISHED'}
    yield from wait()
    peer, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a != area)
    views = [pose(a) for a in (area, peer)]

    def data():
        return [sorted(item.session_uid for item in group)
                for group in (bpy.data.materials, bpy.data.shape_keys, bpy.data.node_groups, bpy.data.texts)]

    initial = data()
    with source(peer):
        wrong = dock._choice_origin(C)
    with source(area):
        assert bpy.ops.screen.axismeld_change_panel(editor='TEXT_EDITOR', choice_origin=wrong,
                                             token=dock._panel_token(C, area)) == {'CANCELLED'}
    for target, key, kind, choice in (
            (area, 'panel.hypershade', 'ShaderNodeTree', False),
            (area, 'panel.shape_editor', 'SHAPEKEY', False),
            (peer, 'panel.node_editor', 'GeometryNodeTree', True),
            (peer, 'panel.script_editor', 'TEXT_EDITOR', True)):
        if choice:
            with source(target):
                assert viewport_actions.available(C, key)[0]
                assert bpy.ops.screen.axismeld_change_panel(editor=kind, choice_origin=dock._choice_origin(C),
                                                     token=dock._panel_token(C, target)) == {'FINISHED'}
            yield from wait()
        else:
            yield from action(target, key)
        assert dock._has_view(target)
        page = target.spaces.active
        if kind == 'SHAPEKEY':
            assert page.type == 'DOPESHEET_EDITOR' and page.mode == kind
        else:
            assert target.ui_type == kind, (kind, target.ui_type)
        stage('edit-' + kind, page=target.as_pointer(), data=data())
        with C.temp_override(window=win, area=target):
            assert bpy.ops.screen.axismeld_change_panel(editor='VIEW_3D', token=dock._panel_token(C, target)) == {'FINISHED'}
        yield from wait()
        assert [pose(a) for a in (area, peer)] == views and data() == initial
    with source(peer):
        assert not viewport_actions.available(C, 'panel.hypershade')[0]
        assert hotbox_runtime.dispatch(C, 'panel.hypershade') == {'CANCELLED'}
        node, = (s for s in peer.spaces if s.type == 'NODE_EDITOR')
        assert node.tree_type == 'GeometryNodeTree'
    with source(area):
        assert not ops.axismeld_previous_arrangement.poll()


def suite():
    global win
    yield from wait(10)
    win, = C.window_manager.windows
    preset = 'AxisMeld_Maya_2026'
    if C.window_manager.keyconfigs.active.name != preset:
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from wait(8)
    assert C.window_manager.keyconfigs.active.name == preset
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    with source(area):
        assert dock.hotbox_panel_available(C)
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        obj = C.active_object
        mat = bpy.data.materials.new('Panel sample')
        obj.data.materials.append(mat)
        C.region_data.view_perspective = 'PERSP'
        C.view_layer.update()
    yield from wait()
    for case in os.environ['AXISMELD_PANE_CASES'].split():
        stage(case + '-begin')
        yield from {'north': north, 'shading': shading, 'editors': editors}[case](area, obj, mat)
        stage(case + '-ok')
    print('PANES_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return 0.08
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1.0)
