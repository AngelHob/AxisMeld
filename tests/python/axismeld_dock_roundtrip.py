# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Return two floating categories to their own workspaces and reopen in a fresh process."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--reopen', type=Path)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private, isolated_environment

    exe = args.blender.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    seed = args.reopen.resolve(strict=True) if args.reopen else out
    project = seed / 'save/returned.blend'
    receipt = seed / 'save/layouts.json'
    summary = dict(binarySha256=sha(exe), passed=False, processes={})
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--window-border',
           '--window-geometry', '30', '30', '1480', '900', '--enable-event-simulate',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    try:
        for step in (('reopen',) if args.reopen else ('save', 'reopen')):
            if step == 'reopen':
                assert project.resolve(strict=True) == project
                summary['projectSha256'] = sha(project)
                assert json.loads(receipt.read_text('utf8'))['sha256'] == summary['projectSha256']
            folder = out / step
            folder.mkdir()
            env = isolated_environment(folder)
            env.update(LOCALAPPDATA=str(folder / 'local'), AXISMELD_DOCK_PHASE=step,
                       AXISMELD_DOCK_SEED=str(seed), AXISMELD_DOCK_FIXTURES=str(fixtures))
            log = folder / 'events.log'
            status = summary['processes'][step] = run_private(cmd, env, log, timeout=150)
            text = log.read_text(encoding='utf8', errors='replace')
            if step == 'reopen':
                assert sha(project) == summary['projectSha256']
            if (status['returncode'] or status['foreground'] or not status['samples']
                    or 'DOCK_ROUNDTRIP_PASS ' + step not in text or 'Traceback' in text
                    or 'BLI_assert failed' in text):
                raise RuntimeError(f'{step}: {log}\n{text[-1600:]}')
        summary['passed'] = True
    finally:
        (out / 'result.json').write_text(json.dumps(summary, indent=2), encoding='utf8')
    print('AXISMELD_DOCK_ROUNDTRIP_PASS', out)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from bl_ui import space_axismeld_workspaces as ws

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
PHASE = os.environ['AXISMELD_DOCK_PHASE']
SEED = Path(os.environ['AXISMELD_DOCK_SEED']).resolve(strict=True) / 'save'
PROJECT = SEED / 'returned.blend'
RECEIPT = SEED / 'layouts.json'
assert ROOT.name == PHASE and __debug__ and not bpy.data.filepath and not bpy.app.background
assert not bpy.app.online_access and not C.preferences.filepaths.use_scripts_auto_execute
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
sys.path.insert(0, os.environ['AXISMELD_DOCK_FIXTURES'])
import axismeld_sidebar_return as sidebar
bpy.app.timers.unregister(sidebar.tick)
dock = sidebar.dock
PAGES = {'GENERAL': ('Channel Box', bpy.types.VIEW3D_PT_axismeld_channels, 37),
         'FX': ('Attribute Editor', bpy.types.VIEW3D_PT_axismeld_attributes, 73)}


def parent():
    win, = (w for w in C.window_manager.windows if not w.parent)
    return win


def snapshot(stage):
    windows = [dict(child=bool(w.parent), workspace=w.workspace.name, screen=w.screen.name,
                    key=ws._screen_key(w.screen), bounds=[w.x, w.y, w.width, w.height],
                    areas=[(a.type, a.spaces.active.as_pointer()) for a in w.screen.areas])
               for w in C.window_manager.windows]
    with (ROOT / 'events.jsonl').open('a', encoding='utf8') as log:
        print(json.dumps(dict(stage=stage, windows=windows), ensure_ascii=False), file=log)
    print(stage, windows, flush=True)


def switch(key):
    snapshot('switch-' + key)
    with C.temp_override(window=parent()):
        assert bpy.ops.workspace.axismeld_workspace_profile('EXEC_DEFAULT', False, action='PRESET',
                                                  target=key) == {'FINISHED'}
    for _ in range(65):
        yield
        if not ws._pending and ws._builtin(parent().workspace) == key:
            break
    yield from dock.settle(10)
    workspace = parent().workspace
    snapshot('arrived-' + key)
    assert not ws._pending and ws._builtin(workspace) == key
    assert not ws._live.get(workspace.session_uid, {}).get('incomplete')


def main_view(key, saved=None):
    win = parent()
    assert ws._builtin(win.workspace) == key
    view, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    if saved:
        assert win.workspace.name == saved['name'] and view.spaces.active.lens == PAGES[key][2]
        assert sorted(a.ui_type for a in win.screen.areas) == saved['areas']
        if PHASE == 'save':
            assert view.spaces.active.as_pointer() == saved['view']
    return win, view


def floating(key, saved):
    win, view = main_view(key, saved)
    assert not view.spaces.active.show_region_ui
    child, = (w for w in C.window_manager.windows if w != win)
    assert child.parent == win and child.workspace == win.workspace and child.scene == win.scene
    tab, = child.screen.areas
    identity = (*ws._screen_key(child.screen), tab.spaces.active.as_pointer())
    assert identity == saved.setdefault('child', identity), (identity, saved)
    yield from dock.verify_panel(tab, PAGES[key][1])
    return child, tab


def detach(key):
    win, view = main_view(key)
    assert len(C.window_manager.windows) == 1
    page, _, lens = PAGES[key]
    view.spaces.active.lens = lens
    yield from dock.event(win, dock.center(view))
    yield from dock.settle(8)
    region = dock.sidebar(view)
    assert region.active_panel_category == page and region.width > 40
    saved = dict(name=win.workspace.name, areas=sorted(a.ui_type for a in win.screen.areas),
                 width=region.width, view=view.spaces.active.as_pointer())
    snapshot('detach-' + key)
    yield from dock.pointer(win, dock.category(view, page), (win.width + 200, win.height // 2))
    yield from dock.settle(10)
    snapshot('floating-' + key)
    yield from floating(key, saved)
    return saved


def returned(key, saved, before=None):
    win, view = main_view(key, saved)
    page, panel, _ = PAGES[key]
    snapshot('returned-' + key)
    yield from sidebar.check_return(win, view, before or dock.layout(win), page, panel, saved['width'])


def redock(key, saved):
    child, tab = yield from floating(key, saved)
    win, view = main_view(key, saved)
    before = dock.layout(win)
    xy = win.x - child.x + view.x + view.width - 34, win.y - child.y + view.y + view.height // 2
    snapshot('redock-' + key)
    yield from dock.pointer(child, dock.strip(tab, 10), xy)
    yield from dock.settle(12)
    yield from returned(key, saved, before)


def suite():
    C.preferences.view.use_translate_interface = True
    C.preferences.view.language = 'zh_HANS'
    yield from dock.settle(10)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    if PHASE == 'save':
        assert ROOT == SEED and not PROJECT.exists() and not RECEIPT.exists()
        records = {'GENERAL': (yield from detach('GENERAL'))}
        yield from switch('FX')
        records['FX'] = yield from detach('FX')
        yield from switch('GENERAL')
        yield from redock('GENERAL', records['GENERAL'])
        yield from switch('FX')
        yield from floating('FX', records['FX'])
        yield from switch('GENERAL')
        yield from returned('GENERAL', records['GENERAL'])
        yield from switch('FX')
        yield from redock('FX', records['FX'])
        with C.temp_override(window=parent()):
            assert bpy.ops.wm.save_as_mainfile(filepath=str(PROJECT), relative_remap=False) == {'FINISHED'}
        RECEIPT.write_text(json.dumps(dict(sha256=sha(PROJECT), workspaces=records), indent=2), encoding='utf8')
    else:
        assert PHASE == 'reopen'
        records = json.loads(RECEIPT.read_text('utf8'))['workspaces']
        assert bpy.ops.wm.open_mainfile(filepath=str(PROJECT), load_ui=True, use_scripts=False) == {'FINISHED'}
        yield from dock.settle(24)
        yield from returned('FX', records['FX'])
        ids = {w.session_uid for w in bpy.data.workspaces}
        for key in ('GENERAL', 'FX'):
            yield from switch(key)
            yield from returned(key, records[key])
            assert ids == {w.session_uid for w in bpy.data.workspaces}
    print('DOCK_ROUNDTRIP_PASS', PHASE, flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.2, persistent=True)
