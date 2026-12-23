# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check repeated Restore Last Layout with a tagged startup and project-owned workspaces."""
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    import argparse
    import hashlib
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('A private Windows desktop is required')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['LOCALAPPDATA'] = str(root / 'local')
    config = Path(env['BLENDER_USER_CONFIG'])
    startup = config / 'startup.blend'
    session = config / 'axismeld/workspaces.json'
    cmd = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-border', '--window-geometry', '30', '30', '1440', '900',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    records = {}
    for phase in ('seed', 'match', 'restore', 'repeat', 'profile'):
        path = root / (phase + '.log')
        result = run_private(cmd, dict(env, AXISMELD_WS_PHASE=phase), path)
        text = path.read_text(encoding='utf8', errors='replace')
        print(text, flush=True)
        assert not result['foreground'] and not result['returncode'], result
        assert 'STABILITY_OK ' + phase in text and 'Traceback' not in text
        if phase == 'seed':
            saved = startup.read_bytes()
        assert startup.read_bytes() == saved
        state = json.loads(session.read_bytes())
        if phase == 'restore':
            restored = state['session']
        if phase == 'repeat':
            assert state['session'] == restored
        records[phase] = result
    with binary.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    (root / 'result.json').write_text(json.dumps(
        dict(binarySha256=digest, passed=True, phases=records), indent=2), encoding='utf8')
    print('AXISMELD_WORKSPACE_STABILITY_PASS', flush=True)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from bl_ui import space_axismeld_layout as ui, space_axismeld_workspaces as ws

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
PHASE = os.environ['AXISMELD_WS_PHASE']
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.data.filepath and not bpy.app.online_access
C = bpy.context
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.language = 'zh_HANS'
C.preferences.view.use_translate_interface = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import axismeld_docking_events as dock
bpy.app.timers.unregister(dock.tick)


def apply(win, action, name='', target=''):
    with C.temp_override(window=win):
        assert bpy.ops.workspace.axismeld_workspace_profile(
            'EXEC_DEFAULT', False, action=action, name=name, target=target) == {'FINISHED'}
    yield from dock.settle(10)
    assert not ws._pending


def tagged():
    return [w for w in bpy.data.workspaces if ui._tagged(w)]


def identity(win):
    return (win.workspace.session_uid, win.screen.session_uid,
            sorted(w.session_uid for w in bpy.data.workspaces),
            sorted(s.session_uid for s in bpy.data.screens),
            sorted((w.as_pointer(), w.screen.session_uid, dock.layout(w)) for w in C.window_manager.windows))


def unchanged(win):
    before = identity(win)
    layout = ws._capture(C, win)
    saved = (ws._root() / 'workspaces.json').read_bytes()
    for _ in range(3):
        yield from apply(win, 'SESSION')
        assert identity(win) == before, (before, identity(win))
        assert ws._capture(C, win) == layout
        assert (ws._root() / 'workspaces.json').read_bytes() == saved
    print('REUSED', win.workspace.name, len(tagged()), len(bpy.data.screens), flush=True)


def verify_tabs_and_common(win):
    view = dock.area_of(win, 'VIEW_3D')
    assert view.axismeld_container == 'TAB' and len(view.spaces) == 2
    assert view.spaces.active.show_region_ui and dock.sidebar(view).width > 2
    properties = dock.area_of(win, 'PROPERTIES')
    assert properties.spaces.active.context == 'AXISMELD_CHANNEL'
    panel = bpy.types.PROPERTIES_PT_axismeld_channels
    drawn = set()

    def record(self, context):
        drawn.add(context.area.as_pointer())

    panel.append(record)
    try:
        properties.tag_redraw()
        yield from dock.settle()
        assert properties.as_pointer() in drawn, drawn
    finally:
        panel.remove(record)


def suite():
    win, = (w for w in C.window_manager.windows if not w.parent)
    original = bpy.data.workspaces['Maya']
    view = dock.area_of(win, 'VIEW_3D')
    if PHASE == 'seed':
        original['owner_marker'] = 47
        with C.temp_override(window=win):
            assert bpy.ops.wm.save_homefile('EXEC_DEFAULT') == {'FINISHED'}
        yield from dock.settle()
        return
    assert original['owner_marker'] == 47
    if PHASE == 'match':
        assert tagged() == [original] and win.workspace == original
        yield from unchanged(win)
        # Common now lives in Properties. Create a real editor tab with a visible
        # sidebar instead of dragging a retired Channel Box category from the N panel.
        with C.temp_override(window=win, area=view, region=next(r for r in view.regions if r.type == 'WINDOW')):
            assert not view.spaces.active.show_region_ui
            assert bpy.ops.screen.axismeld_dock('EXEC_DEFAULT', False, action='ADD_TAB') == {'FINISHED'}
        yield from dock.settle()
        view.spaces.active.show_region_ui = True
        yield from dock.settle(10)
        yield from verify_tabs_and_common(win)
        return
    assert len(tagged()) == 2 and win.workspace != original
    assert len(view.spaces) == 2
    yield from verify_tabs_and_common(win)
    yield from unchanged(win)
    if PHASE == 'restore':
        active = win.workspace
        yield from apply(win, 'PRESET', target='UV')
        assert win.workspace != active and any(a.ui_type == 'UV' for a in win.screen.areas)
        yield from apply(win, 'PRESET', target='GENERAL')
        assert win.workspace == active
        yield from unchanged(win)
    if PHASE == 'profile':
        with C.temp_override(window=win):
            assert win.workspace.name == 'Maya.001' and ws._label(C, win.workspace) == '常规'
            token = str(win.workspace.session_uid)
            for name in ('Maya.Stage', 'Maya.Stage.001', 'Maya.2', 'Maya.001'):
                assert bpy.ops.workspace.axismeld_rename_workspace(
                    'EXEC_DEFAULT', False, token=token, name=name) == {'FINISHED'}
                assert win.workspace.name == name
                assert ws._label(C, win.workspace) == ('常规' if name == 'Maya.001' else name)
            screen = dict(width=800, height=600, areas=[
                dict(x=0, y=0, w=800, h=600, spaces=[dict(type='UV')])])
            assert bpy.ops.wm.axismeld_layout_window(
                'EXEC_DEFAULT', False, x=220, y=175, width=630, height=455,
                layout=json.dumps(screen)) == {'FINISHED'}
        yield from dock.settle(10)
        # A saved personal name may legitimately collide with a project workspace.
        yield from apply(win, 'SAVE', name='Maya')
        yield from unchanged(win)
        old = win.workspace
        old['owner_marker'] = 91
        yield from dock.pointer(win, dock.strip(view, 37))
        assert view.spaces.active.show_region_tool_header and not view.spaces.active.show_region_ui
        yield from apply(win, 'SESSION')
        assert len(tagged()) == 3 and win.workspace not in {old, original}
        assert original['owner_marker'] == 47 and old['owner_marker'] == 91
        assert ws._current(win.workspace) == 'Maya' and not ws._current(old)
        yield from verify_tabs_and_common(win)
        # Project IDs are not part of a layout file. A redundant restore must
        # preserve the original editor and its image in the floating window.
        child, = ws._children(C, win)
        image = bpy.data.images.new('ProjectImage', width=8, height=8)
        child.screen.areas[0].spaces.active.image = image
        yield from unchanged(win)
        assert child.screen.areas[0].spaces.active.image == image
        # Explicit reset still creates a separate copy, preserving every project workspace.
        with C.temp_override(window=win):
            assert bpy.ops.workspace.axismeld_workspace_profile(
                'EXEC_DEFAULT', False, action='RESET', target='Maya') == {'FINISHED'}
        yield from dock.settle(10)
        assert len(tagged()) == 4 and original['owner_marker'] == 47 and old['owner_marker'] == 91


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('STABILITY_OK', PHASE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.9)
