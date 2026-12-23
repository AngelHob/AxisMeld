# SPDX-License-Identifier: GPL-2.0-or-later
"""Shelf display and personal marking menus in a disposable Windows profile."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--only', choices=('appearance', 'endpoints', 'captions'), default='appearance')
    p.add_argument('--continue-editor', type=Path, help='Use the completed shelf styles of an interrupted edit')
    p.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    for flag in ('blender', 'output'):
        p.add_argument('--' + flag, type=Path, required=True)
    args = p.parse_args()
    assert sys.platform == 'win32' and __debug__
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    root, exe = args.output.resolve(), args.blender.resolve(strict=True)
    script = Path(__file__).resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--factory-startup', '--window-border',
           '--window-geometry', '20', '20', '1440', '900', '--enable-event-simulate',
           '--python-exit-code', '1', '--python', str(script)]
    receipt = dict(binary=digest(exe), script=digest(script), passed=False, runs={})
    if args.continue_editor:
        previous = args.continue_editor.resolve(strict=True)
        result = json.loads((previous / 'result.json').read_bytes())
        assert args.only == 'appearance' and not result['passed'] and result['binary'] == receipt['binary']
        assert 'edit' in result['runs'] and result['runs']['edit']['foreground'] == 0
        log = (previous / 'edit.log').read_text(encoding='utf8', errors='replace')
        images = dict(line.split()[1:] for line in log.splitlines() if line.startswith('SHELF_STYLE '))
        assert set(images) == {'DEFAULT', 'ICONS', 'TEXT', 'BOTH'} and len(set(images.values())) == 4
        assert 'edit_ring(ctx, hr)' in log and (previous / 'editor.png').is_file()
        config = Path('user/config/axismeld')
        (root / config).mkdir()
        for name in ('shelves.json', 'shelves.json.bak', 'shelf-view.json'):
            (root / config / name).write_bytes((previous / config / name).read_bytes())
        (root / 'styles.json').write_text(json.dumps(images), encoding='utf8')
        receipt['continuedFrom'] = digest(previous / 'result.json')
    try:
        for step in (('edit', 'reopen') if args.only == 'appearance' else (args.only,)):
            env['AXM_PROFILE_STEP'] = step
            log = root / (step + '.log')
            result = run_private(cmd, env, log, timeout=90)
            receipt['runs'][step] = result
            data = log.read_bytes()
            assert result['returncode'] == result['foreground'] == 0 and result['samples'] > 0, log
            assert ('UI_PROFILES_OK ' + step).encode() in data and data.rstrip().endswith(b'Blender quit'), log
            assert not any(k in data for k in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks', b'ERROR runtime property')), log
            assert receipt['binary'] == digest(exe) and receipt['script'] == digest(script)
        receipt['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(receipt, indent=2), encoding='utf8')


def wait(n=10):
    for _ in range(n):
        yield


def edit_ring(ctx, runtime):
    from axismeld import marking_editor as editor
    cls = editor.WM_OT_axismeld_marking_editor

    class Draft:
        _snapshot = cls._snapshot
        _remember = cls._remember
        _organize = cls._organize
        _set_rows = cls._set_rows
        _search_changes = cls._search_changes
        _assignment_snapshot = cls._assignment_snapshot
        _remember_assignments = cls._remember_assignments

        def report(self, level, text):
            self.issue = text

    manager = SimpleNamespace(invoke_props_dialog=lambda *a, **kw: {'RUNNING_MODAL'})
    draft = Draft()
    assert cls.invoke(draft, SimpleNamespace(preferences=ctx.preferences, window_manager=manager), None) == {'RUNNING_MODAL'}
    draft.page = '1'
    draft.copy_from_2 = True
    cls.check(draft, ctx)
    name, slots, rows = draft._snapshot(2)
    assert draft._snapshot(1) == (name, slots, rows)
    draft.rotate_right = True
    cls.check(draft, ctx)
    assert draft._snapshot(1) == (name, slots[-1:] + slots[:-1], rows)
    draft.undo_ring = True
    cls.check(draft, ctx)
    assert draft._snapshot(1) == (name, slots, rows)
    draft.label_1 = '常用工具'
    draft.item_1_NE = ''
    draft.north_LEFTMOUSE = editor._choices('zone', True)[0]['zone.custom1']
    draft.center_MIDDLEMOUSE = editor._choices('center', True)[0]['zone.custom1']
    assert cls.execute(draft, ctx) == {'FINISHED'}, getattr(draft, 'issue', '')
    saved = runtime.marking_settings()
    draft.label_1 = '旧窗口'
    assert cls.execute(draft, ctx) == {'CANCELLED'} and runtime.marking_settings() == saved


def scenario(root, step):
    import bpy
    import numpy as np
    ctx = bpy.context
    win, = ctx.window_manager.windows
    ok = {'FINISHED'}
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert bpy.ops.workspace.axismeld_maya_layout() == ok
    yield from wait(26)
    from bl_ui import space_axismeld_shelf as shelf
    from axismeld import hotbox_runtime as hr, runtime, shelf_config as sc, marking_profile as mp
    path = shelf.path().resolve()
    hot = runtime.profile_directory().resolve() / 'hotbox_user.json'
    assert path.is_relative_to(root) and hot.is_relative_to(root) and hr._file_overrides_enabled(ctx)
    files = (path, path.with_suffix('.json.bak'), path.with_name('shelf-view.json'), hot)
    tab, key = '外观现场', '#maya.common.select.all'
    expected = ['move', '|', 'rotate', dict(key=key, label='选定测试', tip='保留提示', icon='MESH_CUBE',
                                           badge='甲', popup=['selection.clear'])]
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=610, y=380)
    yield from wait()

    def shot(label):
        png = root / (label + '.png')
        assert bpy.ops.screen.screenshot(filepath=str(png)) == ok
        image = bpy.data.images.load(str(png), check_existing=False)
        try:
            w, h = image.size
            rgba = np.asarray(image.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]
            return hashlib.sha256(rgba[84:107, 42:650, :3].tobytes()).hexdigest()
        finally:
            bpy.data.images.remove(image)

    if step == 'captions':
        from axismeld import hotkey_keyboard as keys
        maps = ctx.window_manager.keyconfigs.user.keymaps
        for command, query, event, ctrl in (
                ('view.shaded', '全部平滑着色', 'FIVE', False),
                ('display.isolate', '查看选定对象', 'ONE', True)):
            hits = []
            for km in maps:
                for item in km.keymap_items:
                    if item.active and keys.matches_command(km, item, query):
                        hits.append((km, item, keys.binding_command(km, item).id))
            print('CAPTIONS', query, [(km.name, it.type, it.ctrl, key) for km, it, key in hits], flush=True)
            km, item = next((km, it) for km, it, k in hits if k == command and it.type == event
                            and bool(it.ctrl) == ctrl)
            assert not keys.matches_command(km, item, '未定义菜单甲')
            item.type = 'F11'
            assert keys.matches_command(km, item, query) and item.type == 'F11'
            item.type = event
        return
    if step == 'endpoints':
        cancel = {'CANCELLED'}
        assert bpy.ops.wm.axismeld_shelf_edit(action='new', name=tab) == ok
        full = expected + ['|', '|'] + ['rotate'] * (sc.MAX_ITEMS - len(expected) - 2)
        sc.save(path, {**shelf.pages(), tab: full}, shelf._DEFAULTS, shelf._ALLOWED, expected=shelf._revision)
        shelf._reload()
        assert shelf.active(ctx) == tab and shelf.pages()[tab] == full

        def drop(slot, gap, token, **kw):
            item = full[slot]
            key = item if isinstance(item, str) else item['key']
            return bpy.ops.wm.axismeld_shelf_drop(key=key, route='move', source=slot, index=gap, drag_token=token, **kw)

        for slot, gap in ((3, 0), (1, len(full)), (5, 0)):
            token = shelf._drag_token(tab)
            assert drop(slot, gap, token) == ok
            target = full.copy()
            target.insert(gap, target.pop(slot))
            assert shelf.pages()[tab] == target and sc.load_snapshot(path, shelf._DEFAULTS,
                                                                     shelf._ALLOWED)[0][tab] == target
            assert drop(slot, gap, token) == cancel
            assert bpy.ops.wm.axismeld_shelf_edit(action='undo_transfer', tab=tab, revision=shelf._revision_token()) == ok
            assert shelf.pages()[tab] == full
        token = shelf._drag_token(tab)
        assert drop(0, 0, token) == cancel and drop(3, 2, token) == cancel
        assert drop(3, 0, token, destination=tab) == cancel and token == shelf._drag_token(tab)
        changed = {**shelf.pages(), tab: ['rotate', '|', 'move']}
        sc.save(path, changed, shelf._DEFAULTS, shelf._ALLOWED, expected=shelf._revision)
        assert drop(3, 0, token) == cancel
        shelf._reload()
        assert shelf.pages()[tab] == changed[tab]
        return

    evidence = root / 'profiles.json'
    shelf.pages()
    if step == 'edit' and (root / 'styles.json').is_file():
        images = json.loads((root / 'styles.json').read_bytes())
        assert not hot.exists() and bpy.ops.wm.axismeld_shelf_tab(tab=tab) == ok
        yield from wait()
        assert shelf._view_style == 'BOTH' and shelf.pages()[tab] == expected
        edit_ring(ctx, hr)
        yield from wait()
    elif step == 'edit':
        assert sc.load_view(path) == ('DEFAULT', 'missing') and not hot.exists()
        assert bpy.ops.wm.axismeld_shelf_edit(action='new', name=tab) == ok
        for k in ('move', '|', 'rotate', key):
            assert bpy.ops.wm.axismeld_shelf_drop(key=k) == ok
        assert bpy.ops.wm.axismeld_shelf_appearance(tab=tab, revision=shelf._revision_token(), index=3, expected=key,
                                   caption='选定测试', hint='保留提示', icon='MESH_CUBE', badge='甲',
                                   popup_0='selection.clear') == ok
        original = [digest(p) for p in files[:2]]
        images = {}
        for style in ('DEFAULT', 'ICONS', 'TEXT', 'BOTH'):
            prior = shelf._view_revision
            assert bpy.ops.wm.axismeld_shelf_view(style=style, revision=prior) == ok
            if style != 'DEFAULT':
                assert bpy.ops.wm.axismeld_shelf_view(style='DEFAULT', revision=prior) == {'CANCELLED'}
            yield from wait()
            assert sc.load_view(path) == (style, shelf._view_revision) and shelf._view_style == style
            assert [digest(p) for p in files[:2]] == original
            assert shelf.active(ctx) == tab and shelf.pages()[tab] == expected
            images[style] = shot(style)
            print('SHELF_STYLE', style, images[style], flush=True)
        assert len(set(images.values())) == 4, images
        assert bpy.ops.wm.axismeld_shelf_edit(action='reload') == ok
        base = hr.marking_settings()
        assert bpy.ops.wm.axismeld_marking_editor('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
        yield from wait()
        shot('editor')
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='ESC', value=value, x=610, y=380)
            yield from wait(4)
        assert hr.marking_settings() == base and not hot.exists() and not win.modal_operators
        edit_ring(ctx, hr)
        yield from wait()
    else:
        saved = json.loads(evidence.read_bytes())
        assert bpy.ops.wm.axismeld_shelf_tab(tab=tab) == ok
        yield from wait()
        assert shot('reopened') == saved['images']['BOTH']
    assert shelf._view_style == 'BOTH' and shelf.active(ctx) == tab and shelf.pages()[tab] == expected
    assert json.loads(path.read_bytes())['shelves'][tab] == expected
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with ctx.temp_override(window=win, area=area, region=region):
        value = json.loads(hr.snapshot(ctx))
    settings = value['settings']
    assert settings['center_buttons']['MIDDLEMOUSE'] == settings['zone_buttons']['north.LEFTMOUSE'] == 'zone.custom1'
    internal = next(m for m in value['menus'] if m['id'] == 'internal')
    ring, = (m for m in internal['children'] if m['id'] == 'zone.custom1')
    actions = mp.default_menus()['zone.custom2']['actions']
    actions.pop('NE')
    assert ring['label'] == '常用工具' and len(ring['children']) == 7
    assert {n['direction']: n['command'] for n in ring['children']} == actions
    hashes = {p.name: digest(p) for p in files}
    if step == 'edit':
        evidence.write_text(json.dumps(dict(images=images, hashes=hashes, ring=ring),
                                       ensure_ascii=False, indent=2), encoding='utf8')
    else:
        assert saved['hashes'] == hashes
    assert not win.modal_operators and not bpy.data.filepath


def start():
    import bpy
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
    assert not bpy.data.filepath and bpy.context.preferences.system.ui_scale == 1.0
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    step = os.environ['AXM_PROFILE_STEP']
    steps = scenario(root, step)

    def tick():
        try:
            next(steps)
            return .025
        except StopIteration:
            print('UI_PROFILES_OK', step, flush=True)
            bpy.ops.wm.quit_blender()
        except BaseException:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    start() if 'bpy' in sys.modules else launch()
