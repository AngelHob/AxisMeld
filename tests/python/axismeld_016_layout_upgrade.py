# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare a fresh layout to an in-place upgrade without touching installed preferences."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


PROFILE = 'Saved Old Layout'
PAGE = 'Custom 74'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('previous', 'blender', 'output'):
        parser.add_argument('--' + arg, required=True, type=Path)
    args = parser.parse_args()
    old, new = (path.resolve(strict=True) for path in (args.previous, args.blender))
    assert digest(old) != digest(new), 'Need both the previous and candidate builds'
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve()
    report = dict(passed=False, script=digest(script), previous=digest(old), candidate=digest(new), steps=[])
    try:
        for phase, binary in (('clean', new), ('seed', old), ('upgrade', new), ('restart', new)):
            assert not (root / 'STOP').exists()
            folder = root / ('fresh' if phase == 'clean' else 'profile')
            folder.mkdir(exist_ok=True)
            env = isolated_environment(folder)
            env.update(AXM_LAYOUT_STAGE=phase, LOCALAPPDATA=str(folder / 'local'))
            cmd = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
                   '--window-border', '--window-geometry', '30', '30', '1440', '900',
                   '--python-exit-code', '1', '--python', str(script)]
            log = root / (phase + '.log')
            record = dict(stage=phase, **run_private(cmd, env, log, timeout=150))
            report['steps'].append(record)
            lines = log.read_text('utf8', errors='replace').splitlines()
            marker = 'LAYOUT_OK ' + phase
            assert (record['returncode'] == 0 and not record['foreground'] and record['samples'] > 0
                    and marker in lines and not any('Traceback' in line for line in lines)), log
            data = json.loads((root / (phase + '.json')).read_text('utf8'))
            if phase != 'clean':
                files = (folder / 'user/config' / p for p in (data['shelf'], 'startup.blend', 'userpref.blend'))
                record['files'] = {p.name: digest(p) for p in files}
                if phase == 'seed':
                    saved = record['files']
                assert record['files'] == saved, (phase, saved, record['files'])
            print(marker, flush=True)
        report['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print('AXISMELD_LAYOUT_UPGRADE_PASS', flush=True)


def suite(bpy):
    from axismeld import shelf_config
    from bl_ui import space_axismeld_layout as layout, space_axismeld_shelf as shelf
    from bl_ui import space_axismeld_workspaces as ws

    ctx = bpy.context
    phase = os.environ['AXM_LAYOUT_STAGE']
    folder = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    root = folder.parent
    config = Path(bpy.utils.user_resource('CONFIG')).resolve()
    assert config == folder / 'user/config'
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(folder)
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    win, = (window for window in ctx.window_manager.windows if not window.parent)
    assert layout._tagged(win.workspace) and not ws._pending and not ws._load_error
    record = dict(shelf=str(Path(shelf.path()).resolve().relative_to(config)))

    def write():
        (root / (phase + '.json')).write_text(json.dumps(record, indent=2), encoding='utf8')

    def read(stage):
        return json.loads((root / (stage + '.json')).read_text('utf8'))

    def capture():
        with ctx.temp_override(window=win):
            data = ws._capture(ctx, win)
        assert not data['windows']
        # View matrices and the ID suffix describe the scene or project, not the layout.
        for area in data['main']['areas']:
            for page in area['spaces']:
                page.pop('views', None)
        return dict(main=data['main'], settings=data['settings'], builtin=data['builtin'])

    def switch(target, action='PRESET'):
        with ctx.temp_override(window=win):
            ws._apply(ctx, action, target, '')
        yield .45
        assert not ws._pending and not ws._load_error
        if action == 'PRESET':
            assert ws._builtin(win.workspace) == target

    def replace_editor(kind):
        area = next(a for a in win.screen.areas if a.type == kind)
        area.type = 'TEXT_EDITOR'
        assert area.type == 'TEXT_EDITOR'

    if phase == 'seed':
        # Save a modified second preset as well as a renamed personal copy of General.
        yield from switch('UV')
        replace_editor('IMAGE_EDITOR')
        yield .3
        record['old_uv'] = capture()
        yield from switch('GENERAL')
        replace_editor('PROPERTIES')
        view = next(a.spaces.active for a in win.screen.areas if a.type == 'VIEW_3D')
        view.show_region_ui = not view.show_region_ui
        values = shelf.pages().copy()
        keys = [shelf_config.action(item) for item in values['Poly Modeling'] if item != '|']
        values[PAGE] = [keys[2], '|', shelf_config.appearance(keys[0], 'My Tool', 'Custom action', 'MESH_CUBE'),
                        keys[1], '|', keys[2]]
        assert shelf._save(None, ctx, values, PAGE) == {'FINISHED'}
        record['items'] = values[PAGE]
        ctx.scene['layout_upgrade_marker'] = 74
        ctx.preferences.edit.undo_steps = 47
        yield .35
        with ctx.temp_override(window=win):
            ws._apply(ctx, 'SAVE', '', PROFILE)
            ws.save_session(ctx)
            assert bpy.ops.wm.save_userpref('EXEC_DEFAULT') == {'FINISHED'}
            assert bpy.ops.wm.save_homefile('EXEC_DEFAULT') == {'FINISHED'}
        yield .4
        record['general'] = capture()
        record['named'] = ws._read()['profiles'][PROFILE]
        write()
    else:
        version = bpy.app.axismeld_version
        assert version and win.workspace['axismeld_layout_release'] == version
        record['general'] = capture()
        write()
        if phase != 'clean':
            seed = read('seed')
            assert ctx.scene['layout_upgrade_marker'] == 74 and ctx.preferences.edit.undo_steps == 47
            assert shelf.active(ctx) == PAGE and shelf.pages()[PAGE] == seed['items']
            assert ws._read()['profiles'][PROFILE] == seed['named']
            assert not ws._current(win.workspace)
        if phase == 'restart':
            assert record['general'] == read('upgrade')['custom']
            assert ws._read()['session']['layout_release'] == version
            yield from switch(PROFILE, 'OPEN')
            assert ws._current(win.workspace) == PROFILE
            assert any(a.type == 'TEXT_EDITOR' for a in win.screen.areas)
        else:
            yield from switch('UV')
            record['uv'] = capture()
            write()
            assert any(a.ui_type == 'UV' for a in win.screen.areas)
            yield from switch('GENERAL')
            assert capture() == record['general']
            if phase == 'upgrade':
                clean = read('clean')
                assert record['general'] == clean['general'] != seed['general']
                assert record['uv'] == clean['uv'] != seed['old_uv']
                assert shelf.active(ctx) == PAGE
                replace_editor('PROPERTIES')
                yield .45
                record['custom'] = capture()
                assert record['custom'] != record['general']
                with ctx.temp_override(window=win):
                    ws.save_session(ctx)
                write()
    print('LAYOUT_OK', phase, flush=True)


def main():
    import bpy
    steps = suite(bpy)

    def tick():
        try:
            return next(steps)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(tick, first_interval=1.5)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules:
        main()
    else:
        launch()
