# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Windowed workspace round trips in an isolated profile. No startup.blend required."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--continue-presets', type=Path, help='Resume after the saved layout and restart checks')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    exe = args.blender.resolve(strict=True)
    startup = None
    if sys.platform == 'win32':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    env = isolated_environment(root)
    config = root / 'user/config/axismeld/workspaces.json'
    steps = ('save', 'restart', 'presets', 'editors', 'quad', 'main_windows', 'invalid', 'factory')
    if args.continue_presets:
        prior = args.continue_presets.resolve(strict=True)
        for step in steps[:2]:
            log = (prior / (step + '.log')).read_bytes()
            assert ('WORKSPACE_PASS ' + step).encode() in log and b'Traceback' not in log
        previous = prior / 'user/config/axismeld'
        config.parent.mkdir()
        for item in (config.name, config.name + '.bak'):
            (config.parent / item).write_bytes((previous / item).read_bytes())
        print('CONTINUE presets', flush=True)
        steps = steps[2:]
    for step in steps:
        env['AXISMELD_WS_STEP'] = step
        flags = ['--factory-startup'] if step == 'factory' else []
        if step == 'invalid':
            bad = b'{"version":1,"profiles":{},"last":"","session":{"main":{},"windows":[]}}'
            config.write_bytes(bad)
        proc = subprocess.run([str(exe), '--disable-autoexec', '--offline-mode', '--enable-event-simulate',
                               '--window-geometry', '30', '30', '1440', '900', *flags,
                               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())],
                              env=env, cwd=root, startupinfo=startup, capture_output=True, timeout=120)
        log = proc.stdout + proc.stderr
        (root / (step + '.log')).write_bytes(log)
        if proc.returncode or b'Traceback' in log or ('WORKSPACE_PASS ' + step).encode() not in log:
            sys.stdout.buffer.write(log[-3000:])
            raise SystemExit('Failed: ' + step)
        if step in ('invalid', 'factory'):
            assert config.read_bytes() == bad
        else:
            state = json.loads(config.read_bytes())
            print('Stored:', state['last'], state['session']['name'], len(state['session']['windows']), flush=True)
        print('PASS', step, flush=True)
    assert not (root / 'user/config/startup.blend').exists()


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
from bl_ui import space_axismeld_workspaces as ws
from bl_ui import space_axismeld_layout as ui

C = bpy.context
STEP = os.environ['AXISMELD_WS_STEP']
ROOT = Path(os.environ['AXISMELD_TEST_ROOT'])


def wait(count=8):
    for _ in range(count):
        yield
    assert not ws._pending, ws._pending.keys()


def run(action, target='', name='', expect='FINISHED'):
    with C.temp_override(window=parent()):
        result = bpy.ops.workspace.axismeld_workspace_profile('EXEC_DEFAULT', False, action=action, target=target, name=name)
        assert result == {expect}, (action, target, result)
    print('ACTION', action, target, name, flush=True)


def parent():
    return next(w for w in C.window_manager.windows if not w.parent)


def capture():
    result = ws._capture(C, parent())
    print('LAYOUT', result['name'], [[s['type'] for s in a['spaces']] for a in result['main']['areas']],
          len(result['windows']), result['menu'], result['shelf'], flush=True)
    return result


def check_asset_header():
    """Exercise the transient missing params and subsequent draws on the same header."""
    from types import SimpleNamespace
    from bl_ui.space_filebrowser import FILEBROWSER_HT_header

    class Header:
        def __init__(self):
            self.layout = self
            self.calls = []

        def separator_spacer(self):
            self.calls.append('spacer')

        def popover(self, panel, **kwargs):
            self.calls.append(panel)

        def prop_with_popover(self, owner, attr, **kwargs):
            self.calls.append((owner, attr, kwargs['panel']))

        def row(self):
            return self

        def prop(self, owner, attr, **kwargs):
            self.calls.append((owner, attr))

        def operator(self, identifier, **kwargs):
            self.calls.append(identifier)
            return SimpleNamespace()

    header = Header()
    space = SimpleNamespace(params=None, type='FILE_BROWSER', browse_mode='ASSETS')
    context = SimpleNamespace(space_data=space, area=SimpleNamespace(regions=[]))
    for ref in (None, 'LOCAL', 'ESSENTIALS', 'Imported'):
        params = space.params = SimpleNamespace(asset_library_reference=ref) if ref else None
        header.calls.clear()
        FILEBROWSER_HT_header.draw_asset_browser_buttons(header, context)
        if not ref:
            assert header.calls == ['spacer']
        else:
            assert ('ASSETBROWSER_PT_import_settings' in header.calls) == (ref == 'Imported')
            assert (params, 'display_type', 'ASSETBROWSER_PT_display') in header.calls
            assert (params, 'filter_search') in header.calls and 'ASSETBROWSER_PT_filter' in header.calls
            assert 'screen.region_toggle' in header.calls
    print('ASSET_HEADER_TRANSITION_OK', flush=True)


def suite():
    window = parent()
    if STEP == 'factory':
        assert not any(ui._tagged(w) for w in bpy.data.workspaces)
        return
    assert ui._tagged(window.workspace)
    assert bpy.data.workspaces['Layout']
    original = list(bpy.data.objects.keys())
    if STEP == 'invalid':
        assert window.workspace.name == 'Maya' and ws._load_error
        return
    if STEP == 'save':
        data = capture()
        assert len(data['main']['areas']) == 3
        with C.temp_override(window=window):
            assert bpy.ops.wm.call_menu(name='AXISMELD_MT_general_workspace') in ({'INTERFACE'}, {'FINISHED'})
            yield
            window.event_simulate(type='ESC', value='PRESS')
            window.event_simulate(type='ESC', value='RELEASE')
        yield from wait()
        run('SAVE', name='我的布局')
        run('SAVE', name='我的布局', expect='CANCELLED')
        for action in ('SAVE', 'UPDATE', 'RENAME', 'DELETE'):
            with C.temp_override(window=window):
                assert bpy.ops.workspace.axismeld_workspace_profile(
                    'INVOKE_DEFAULT', False, action=action, target='我的布局') == {'RUNNING_MODAL'}
            yield from wait(2)
            window.event_simulate(type='ESC', value='PRESS')
            window.event_simulate(type='ESC', value='RELEASE')
            yield from wait(2)
            assert set(ws._read()['profiles']) == {'我的布局'}
        run('RENAME', '我的布局', '动画 副本')
        run('PRESET', 'ANIMATION')
        yield from wait()
        data = capture()
        assert any(len(area['spaces']) == 3 for area in data['main']['areas'])
        graph = next(area for area in data['main']['areas'] if len(area['spaces']) == 3)
        assert [s['rank'] for s in graph['spaces']] == [1, 2, 3]
        with C.temp_override(window=window):
            assert bpy.ops.wm.axismeld_layout_window('EXEC_DEFAULT', False, x=200, y=150, width=630, height=490,
                        layout=json.dumps(dict(width=800, height=600, areas=[
                            dict(x=0, y=0, w=800, h=600, spaces=[dict(type='UV', rank=2),
                                                                  dict(type='IMAGE_EDITOR', rank=1)])]))) == {'FINISHED'}
        yield from wait()
        run('SAVE', name='镜头')
        window.workspace['axismeld_status_collapsed'] = 1
        run('UPDATE', '镜头')
        window.workspace['axismeld_hidden_bars'] = 4
        window.workspace['axismeld_layout_locked'] = 1
        bpy.data.objects['Cube'].name = 'ProjectOnlyName'
        assert len(capture()['windows']) == 1
        return
    if STEP == 'restart':
        data = capture()
        assert 'ProjectOnlyName' not in bpy.data.objects
        assert 'ProjectOnlyName' not in (ws._root() / 'workspaces.json').read_text('utf8')
        assert data['settings']['axismeld_layout_locked'] == 1
        assert data['settings']['axismeld_hidden_bars'] == 4
        assert data['settings']['axismeld_status_collapsed'] == 1
        assert ws._current(window.workspace) == '镜头'
        assert len(data['windows']) == 1
        pages = data['windows'][0]['screen']['areas'][0]['spaces']
        assert [(p['type'], p['rank']) for p in pages] == [('UV', 2), ('IMAGE_EDITOR', 1)]
        run('RESET', '镜头')
        yield from wait()
        data = capture()
        assert data['settings']['axismeld_layout_locked'] == 0 and data['settings']['axismeld_hidden_bars'] == 0
        assert len(data['windows']) == 1 and data['windows'][0]['screen']['areas'][0]['spaces'] == pages
        child = ws._children(C, window)[0]
        saved_screen = child.screen.as_pointer()
        image = bpy.data.images.new('SameFileOnly', width=8, height=8)
        child.screen.areas[0].spaces.active.image = image
        count = len(window.workspace.screens)
        run('OPEN', '动画 副本')
        yield from wait()
        assert not capture()['windows']
        run('DELETE', '动画 副本')
        run('OPEN', '镜头')
        yield from wait()
        assert len(capture()['windows']) == 1
        assert set(ws._read()['profiles']) == {'镜头'}
        assert capture()['settings']['axismeld_hidden_bars'] == 0
        assert sum(ws._current(w) == '镜头' for w in bpy.data.workspaces) == 1
        for _ in range(3):
            child = ws._children(C, window)[0]
            assert child.screen.as_pointer() == saved_screen
            assert child.screen.areas[0].spaces.active.image == image
            assert len(window.workspace.screens) == count
            run('PRESET', 'UV')
            yield from wait()
            run('OPEN', '镜头')
            yield from wait()
        assert list(bpy.data.objects.keys()) == original
        return
    if STEP == 'main_windows':
        run('PRESET', 'GENERAL')
        yield from wait()
        with C.temp_override(window=window):
            assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from wait()
        second = next(w for w in C.window_manager.windows if w != window and not w.parent)
        for w in (window, second):
            with C.temp_override(window=w):
                assert bpy.ops.workspace.axismeld_workspace_profile(
                    'EXEC_DEFAULT', False, action='PRESET', target='UV') == {'FINISHED'}
            yield from wait()
            assert any(a.ui_type == 'UV' for a in w.screen.areas)
        assert window.workspace != second.workspace
        assert window.screen != second.screen
        assert any(a.ui_type == 'UV' for a in window.screen.areas)
        with C.temp_override(window=second):
            assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from wait()
        return
    if STEP == 'quad':
        # The four panes are regions on one tab, not four separate areas.
        run('PRESET', 'GENERAL')
        yield from wait()
        view = next(area for area in window.screen.areas if area.type == 'VIEW_3D')
        with C.temp_override(window=window, area=view, region=next(r for r in view.regions if r.type == 'WINDOW')):
            assert bpy.ops.screen.region_quadview('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from wait()
        def panes():
            area = next(a for a in parent().screen.areas if a.type == 'VIEW_3D')
            return [(v.view_perspective, tuple(round(n, 4) for n in v.view_rotation))
                    for v in area.spaces.active.region_quadviews]
        before = panes()
        assert len(before) == 4
        run('SAVE', name='四视图')
        run('RESET', '四视图')
        yield from wait()
        assert panes() == before, (before, panes())

        class AXMTestTree(bpy.types.NodeTree):
            bl_idname = 'AxisMeldTestTree'
            bl_label = 'Test Node Tree'
            bl_icon = 'NODETREE'

        bpy.utils.register_class(AXMTestTree)
        view = next(area for area in window.screen.areas if area.type == 'VIEW_3D')
        with C.temp_override(window=window, area=view):
            view.ui_type = AXMTestTree.bl_idname
        yield from wait()
        run('SAVE', name='节点')
        run('RESET', '节点')
        yield from wait()
        assert any(a.ui_type == AXMTestTree.bl_idname for a in window.screen.areas)
        # Keep the unavailable node editor in ordinary panel history.
        node = next(a for a in window.screen.areas if a.ui_type == AXMTestTree.bl_idname)
        with C.temp_override(window=window, area=node):
            node.type = 'VIEW_3D'
        yield from wait()
        bpy.utils.unregister_class(AXMTestTree)
        # The original project screen remains available if an extension is disabled.
        run('PRESET', 'MODELING')
        yield from wait()
        assert ws._builtin(window.workspace) == 'MODELING'
        previous = (ws._root() / 'workspaces.json').read_bytes()
        data = capture()
        data['windows'] = [dict(x=90, y=100, width=210, height=240,
                                screen=dict(width=1000, height=600, areas=[
                                    dict(x=0, y=0, w=3, h=600, spaces=[dict(type='OUTLINER')]),
                                    dict(x=3, y=0, w=997, h=600, spaces=[dict(type='GRAPH_EDITOR')])]))]
        with C.temp_override(window=window):
            ws._restore(C, data)
        yield from wait()
        assert ws._live[window.workspace.session_uid]['incomplete']
        ws.save_session(C)
        assert previous == (ws._root() / 'workspaces.json').read_bytes()
        return
    if STEP == 'editors':
        # A named screen can contain dormant tabs. Activate every entry after
        # restoration so a correct enum without a working editor cannot pass.
        C.preferences.view.language = 'zh_HANS'
        C.preferences.view.use_translate_interface = True
        pages = [dict(type=k, rank=i) for i, k in enumerate(ui._TARGETS, 1)]
        assert len(pages) == 24
        main = dict(width=800, height=600, areas=[dict(x=0, y=0, w=800, h=600, spaces=pages)])
        before = len(bpy.data.workspaces)
        with C.temp_override(window=window):
            invalid = [dict(main, width=900), dict(main, height=400),
                       dict(main, areas=main['areas'] * 2),
                       dict(main, areas=[dict(main['areas'][0], spaces=[dict(type='TOPBAR')])]),
                       dict(main, areas=[dict(main['areas'][0], spaces=[pages[1], pages[1]])])]
            for item in invalid:
                assert bpy.ops.workspace.axismeld_layout(
                    'EXEC_DEFAULT', False, layout=json.dumps(item)) == {'CANCELLED'}
            assert len(bpy.data.workspaces) == before
            ws._restore(C, dict(main=main, windows=[], name='全部编辑器'))
        yield from wait()
        run('SAVE', name='保留编辑器')
        run('RESET', '保留编辑器')
        yield from wait()
        area = window.screen.areas[0]
        for index, key in enumerate(ui._TARGETS, 1):
            with C.temp_override(window=window, area=area):
                assert bpy.ops.screen.axismeld_dock(
                    'EXEC_DEFAULT', False, action='SELECT', index=index) == {'FINISHED'}, key
            yield from wait(3)
            entries = ws._capture_screen(C, window)['areas'][0]['spaces']
            assert entries[0]['type'] == key, (key, entries[0])
            assert [s['type'] for s in sorted(entries, key=lambda s: s['rank'])] == list(ui._TARGETS)
            subtype = {'GRAPH_EDITOR': 'FCURVES', 'DOPESHEET_EDITOR': 'DOPESHEET', 'FILE_BROWSER': 'FILES'}
            assert area.ui_type == subtype.get(key, key), (key, area.type, area.ui_type)
            if key == 'ASSETS':
                params = area.spaces.active.params
                assert params and params.asset_library_reference and hasattr(params, 'filter_search')
                print('ASSET_HEADER_READY', params.display_type, flush=True)
            print('EDITOR', index, key, flush=True)
        assert list(bpy.data.objects.keys()) == original
        return
    assert STEP == 'presets'
    check_asset_header()
    for key in ws.PRESETS:
        run('PRESET', key)
        yield from wait()
        data = capture()
        target = ws.preset(key, data['main']['width'], data['main']['height'])
        assert (data['menu'], data['shelf']) == (target['menu'], target['shelf'])
        assert [[s['type'] for s in a['spaces']] for a in data['main']['areas']] == [
            [s['type'] for s in a['spaces']] for a in target['main']['areas']]
        assert not data['windows']
        with C.temp_override(window=window):
            bpy.ops.screen.screenshot(filepath=str(ROOT / (key + '.png')))
        if key == 'ANIMATION':
            C.preferences.view.language = 'zh_HANS'
            C.preferences.view.use_translate_interface = True
    assert list(bpy.data.objects.keys()) == original
    run('PRESET', 'UV')
    yield from wait()
    assert capture()['builtin'] == 'UV'


steps = suite()


def tick():
    try:
        next(steps)
        return .05
    except StopIteration:
        print('WORKSPACE_PASS', STEP, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.9, persistent=True)
