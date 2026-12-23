# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the AxisMeld status buttons and native search in a disposable desktop."""
import os
from pathlib import Path
import sys
import traceback


def run():
    import argparse
    import hashlib
    import json
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('The desktop replay requires Windows')
    script = Path(__file__).resolve()
    sys.path[:0] = [str(script.parent), str(Path.cwd() / 'tests' / 'python')]
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    log = output / 'events.log'
    with tempfile.TemporaryDirectory(prefix='status-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--window-border', '--window-geometry', '80', '80', '1320', '822',
                   '--enable-event-simulate', '--python-exit-code', '1', '--python', str(script)]
        result = run_private(command, env, log)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    text = log.read_text(encoding='utf-8', errors='replace')
    print(text, flush=True)
    warning = "AXISMELD_MT_general_workspace' is a menu item with unsupported"
    result['passed'] = (not result['returncode'] and 'AXISMELD_STATUS_SEARCH_PASS' in text and
                        'Traceback' not in text and warning not in text)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    run()
    raise SystemExit(0)


import bmesh
import bpy
from bl_ui import space_axismeld_layout as layout

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert os.environ.get('AXISMELD_TEST_DESKTOP')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
prefs = bpy.context.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = False
prefs.view.show_tooltips = False
prefs.view.language = 'en_US'
observed = []


class WM_OT_status_test_probe(bpy.types.Operator):
    """Return the actual menu result context, including the exact quad pane"""
    bl_idname = 'wm.status_test_probe'
    bl_label = 'Status Context Probe'
    bl_options = {'REGISTER'}

    def execute(self, context):
        observed.append((context.window.as_pointer(), context.area.type, context.area.as_pointer(),
                         context.region.as_pointer() if context.region else None))
        return {'FINISHED'}


def probe_menu(self, context):
    self.layout.operator('wm.status_test_probe')


def wait(count=6):
    for _ in range(count):
        yield


def suite():
    context = bpy.context
    win = context.window
    manager = context.window_manager
    original = win.workspace
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(18)
    assert layout.is_maya(context)
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    scale = prefs.system.ui_scale
    position = [0, 0]

    def region(target):
        return next(r for r in target.regions if r.type == 'WINDOW')

    def signature():
        return (win.workspace.as_pointer(), win.screen.as_pointer(), win.scene.as_pointer(),
                win.view_layer.as_pointer(), context.active_object.name,
                tuple((a.type, a.as_pointer(), a.x, a.y, a.width, a.height) for a in win.screen.areas))

    def shot(name, window=None):
        with context.temp_override(window=window or win):
            assert bpy.ops.screen.screenshot(filepath=str(ART / (name + '.png'))) == {'FINISHED'}

    def event(key, value='PRESS', **args):
        win.event_simulate(type=key, value=value, x=position[0], y=position[1], **args)

    def click(x):
        position[:] = [round(x * scale), round(12 * scale)]
        event('MOUSEMOVE', 'NOTHING')
        yield from wait(4)
        event('LEFTMOUSE')
        yield from wait(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from wait(12)

    def search(query, *, cancel=False, capture=None):
        before = signature()
        assert not win.modal_operators
        yield from click(176)
        for char in query:
            key = char.upper() if char != ' ' else 'SPACE'
            event(key, unicode=char)
            event(key, 'RELEASE')
            yield
        # The wide status bar edits a draft. Enter opens native suggestions.
        event('RET')
        event('RET', 'RELEASE')
        yield from wait(8)
        if capture:
            shot(capture)
        key = 'ESC' if cancel else 'RET'
        event(key)
        event(key, 'RELEASE')
        yield from wait(18)
        assert not win.modal_operators, [op.bl_idname for op in win.modal_operators]
        assert len(manager.windows) == 1 and signature() == before

    def probe(expected=None, pane=None, capture=None):
        observed.clear()
        yield from search('status context probe', capture=capture)
        print('SEARCH CONTEXT', capture, [item[1] for item in observed], flush=True)
        result, = observed
        assert result[0] == win.as_pointer()
        if expected:
            assert result[1:] == ('VIEW_3D', expected.as_pointer(), pane.as_pointer())
        else:
            assert result[1] == 'STATUSBAR'

    initial = signature()
    for x, editor in ((55, 'CONSOLE'), (303, 'INFO')):
        yield from click(x)
        child, = [w for w in manager.windows if w.as_pointer() != win.as_pointer()]
        child_area, = child.screen.areas
        assert child_area.type == editor and child.screen != win.screen
        with context.temp_override(window=child, area=child_area, region=region(child_area)):
            assert child.scene == win.scene and child.view_layer == win.view_layer
            assert context.active_object.name == initial[4]
            if editor == 'CONSOLE':
                query = '(bpy.context.area.type, bpy.context.active_object.name)'
                assert bpy.ops.console.insert(text=query) == {'FINISHED'}
                assert bpy.ops.console.execute() == {'FINISHED'}
                assert any(line.type == 'OUTPUT' and 'CONSOLE' in line.body and initial[4] in line.body
                           for line in child_area.spaces.active.scrollback)
        yield from wait()
        shot('01-' + editor, child)
        with context.temp_override(window=child):
            assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from wait(10)
        assert signature() == initial and len(manager.windows) == 1
        print('PASS separate editor', editor, flush=True)

    area.spaces.active.region_3d.view_distance = 50
    yield from wait()
    yield from search('frame selected', cancel=True)
    assert area.spaces.active.region_3d.view_distance == 50
    yield from search('frame selected', capture='02-frame-selected')
    assert area.spaces.active.region_3d.view_distance < 10
    print('PASS object frame selected and cancel', flush=True)

    def vertex_count():
        return len(bmesh.from_edit_mesh(context.active_object.data).verts)

    with context.temp_override(window=win, area=area, region=region(area)):
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
        assert bpy.ops.ed.undo_push(message='Before menu search') == {'FINISHED'}
    yield from wait()
    assert vertex_count() == 8
    yield from search('subdivide', cancel=True)
    assert context.mode == 'EDIT_MESH' and vertex_count() == 8
    yield from search('subdivide', capture='03-subdivide')
    assert context.mode == 'EDIT_MESH' and vertex_count() == 26
    with context.temp_override(window=win, area=area, region=region(area)):
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(12)
    assert context.mode == 'EDIT_MESH' and vertex_count() == 8
    with context.temp_override(window=win, area=area, region=region(area)):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from wait(10)
    print('PASS edit mesh cancel, subdivision 8 to 26, one undo to 8', flush=True)

    bpy.utils.register_class(WM_OT_status_test_probe)
    bpy.types.TOPBAR_MT_editor_menus.append(probe_menu)
    try:
        with context.temp_override(window=win, area=area, region=region(area)):
            assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.36) == {'FINISHED'}
        yield from wait(12)
        small, large = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'),
                              key=lambda a: a.width * a.height)
        assert small.width < large.width
        small.spaces.active.region_3d.view_distance = 65
        large.spaces.active.region_3d.view_distance = 45
        yield from wait()
        yield from probe(large, region(large), '04-multiple')
        yield from search('frame selected')
        assert small.spaces.active.region_3d.view_distance == 65
        assert large.spaces.active.region_3d.view_distance < 10
        with context.temp_override(window=win, area=large, region=region(large)):
            assert bpy.ops.screen.region_quadview() == {'FINISHED'}
        yield from wait(12)
        panes = [r for r in large.regions if r.type == 'WINDOW']
        assert len(panes) == 4
        # A header has no WINDOW of its own. R620 follows Blender's recorded
        # pane or the default 3D view, independent of odd-pixel rounding.
        default = large.spaces.active.region_3d
        pane = large.axismeld_active_view_region or next(p for p in panes if p.data == default)
        yield from probe(large, pane, '05-quad')
        other = next(p for p in panes if p != pane)
        with context.temp_override(window=win, area=large, region=other):
            assert bpy.ops.wm.status_test_probe('EXEC_DEFAULT', True) == {'FINISHED'}
        yield from wait(6)
        assert large.axismeld_active_view_region == other
        yield from probe(large, other, '05-active')
        # Keep the default pane, which may differ from the last registered one.
        with context.temp_override(window=win, area=large, region=pane):
            assert bpy.ops.screen.region_quadview() == {'FINISHED'}
        yield from wait(12)
        single, = (r for r in large.regions if r.type == 'WINDOW')
        yield from probe(large, single, '05-single')
        print('PASS largest view, exact quad pane, active change and restore', flush=True)
        small.type = 'TEXT_EDITOR'
        large.type = 'INFO'
        yield from wait(12)
        assert not any(a.type == 'VIEW_3D' for a in win.screen.areas)
        observed.clear()
        yield from search('status context probe', cancel=True)
        assert not observed
        yield from probe(capture='06-no-view')
        assert small.type == 'TEXT_EDITOR' and large.type == 'INFO'
        print('PASS native global search with no 3D editor', flush=True)
    finally:
        bpy.types.TOPBAR_MT_editor_menus.remove(probe_menu)
        bpy.utils.unregister_class(WM_OT_status_test_probe)
    win.workspace = original
    yield from wait(14)
    assert not layout.is_maya(context) and not bpy.ops.wm.axismeld_status_search.poll()
    print('AXISMELD_STATUS_SEARCH_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0)
