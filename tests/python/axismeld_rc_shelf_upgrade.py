# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selection shelf -> candidate -> restart. The only shared profile is disposable."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
TAB = 'RC · 曲线切线'
ALIGNED = '#menubar.command.curve.handle_aligned'
PREFIX = '#maya.modeling.curves.bezier_curves.tangent_options.'
ROUTES = {
    ALIGNED: 'curve.handle_aligned',
    PREFIX + 'uneven_anchor_tangents': 'curve.handle_free',
    PREFIX + 'even_anchor_tangents': 'curve.even_anchor_tangents',
}
STYLE = dict(key=ALIGNED, label='切线对齐', tip='保持锚点位置并对齐左右手柄', icon='CURVE_DATA', badge='')
OK = {'FINISHED'}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)


def identity(exe):
    # Python-only updates can leave the executable byte-identical.
    shelf, = exe.parent.glob('*/scripts/startup/bl_ui/space_axismeld_shelf.py')
    config = shelf.parents[2] / 'modules/axismeld/shelf_config.py'
    return dict(binary=digest(exe), shelf=digest(shelf), config=digest(config))


def launch():
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_monitor_runner import isolated_environment, run_private

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('previous', 'blender', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--seed', type=Path, help='Previous output with a successful seed.json and legacy.json')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows with Python assertions enabled')
    old, new = (p.resolve(strict=True) for p in (args.previous, args.blender))
    root = args.output.resolve()
    assert old != new and all(not root.is_relative_to(p.parent) for p in (old, new))
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['LOCALAPPDATA'] = str(root / 'local')
    file = root / 'user/config/axismeld/shelves.json'
    legacy = root / 'legacy.json'
    report = dict(passed=False, script=digest(SCRIPT), previous=identity(old), candidate=identity(new), stages=[])
    try:
        if args.seed:
            prior = args.seed.resolve(strict=True)
            seed = read(prior / 'seed.json')
            assert seed['identity'] == report['previous'] and seed['stage'] == 'seed'
            assert seed['passed'] and seed['log'] == digest(prior / 'seed.log')
            assert seed['shelves'] == digest(prior / 'legacy.json')
            # Never import add-ons, startup files or arbitrary prior user directories.
            raw = (prior / 'legacy.json').read_bytes()
            assert hashlib.sha256(raw).hexdigest() == seed['shelves']
            legacy.write_bytes(raw)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(raw)
            report['reusedSeed'] = str(prior)
        for stage, exe in (('seed', old), ('upgrade', new), ('restart', new)):
            if stage == 'seed' and args.seed:
                continue
            assert not (root / 'STOP').exists()
            entry = dict(stage=stage, identity=identity(exe), passed=False)
            assert entry['identity'] == report['previous' if stage == 'seed' else 'candidate']
            report['stages'].append(entry)
            env['AXM_SHELF_PHASE'] = stage
            log = root / (stage + '.log')
            command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
                       '--enable-event-simulate', '--window-border', '--window-geometry', '20', '20', '1920', '1017',
                       '--python-exit-code', '1', '--python', str(SCRIPT)]
            entry.update(run_private(command, env, log, timeout=150))
            text = log.read_text(encoding='utf8', errors='replace')
            print(text[-1400:], flush=True)
            entry['log'] = digest(log)
            assert entry['returncode'] == entry['foreground'] == 0 and entry['samples'] > 0, log
            assert f'SHELF_UPGRADE_OK {stage}' in text.splitlines() and text.rstrip().endswith('Blender quit')
            assert not any(s in text for s in ('Traceback', 'BLI_assert', 'ERROR runtime property', 'Not freed memory'))
            assert identity(exe) == entry['identity'] and digest(SCRIPT) == report['script']
            entry['shelves'] = digest(file)
            if stage == 'seed':
                legacy.write_bytes(file.read_bytes())
                seed = entry
            assert digest(legacy) == seed['shelves']
            if stage != 'seed':
                assert digest(root / 'styled.json') == entry['shelves']
            entry['passed'] = True
            write(root / (stage + '.json'), entry)
        report['passed'] = True
    finally:
        write(root / 'result.json', report)
    print('AXISMELD_SHELF_UPGRADE_PASS', flush=True)


def click_aligned(bpy, shelf, win, root, stage):
    ctx = bpy.context
    data = bpy.data.curves.new('Shelf Upgrade', 'CURVE')
    data.dimensions = '3D'
    spline = data.splines.new('BEZIER')
    spline.bezier_points.add(2)
    for i, p in enumerate(spline.bezier_points):
        p.handle_left_type = p.handle_right_type = 'FREE'
        p.co = (i, 0, 0)
        p.handle_left, p.handle_right = (i - .25, .25, 0), (i + .375, 0, 0)
    obj = bpy.data.objects.new(data.name, data)
    ctx.scene.collection.objects.link(obj)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with ctx.temp_override(window=win, area=area, region=region):
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        ctx.view_layer.objects.active = obj
        ctx.view_layer.update()
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
        assert bpy.ops.curve.select_all(action='DESELECT') == OK
        middle = data.splines[0].bezier_points[1]
        middle.select_control_point = middle.select_left_handle = middle.select_right_handle = True
        assert bpy.ops.wm.axismeld_shelf_tab(tab=TAB) == OK
    yield .5

    def handles():
        return [(p.handle_left_type, p.handle_right_type) for p in data.splines[0].bezier_points]

    def coords():
        return [tuple(p.co) for p in data.splines[0].bezier_points]

    assert shelf.active(ctx) == TAB and ctx.preferences.system.ui_scale == 1
    free = ('FREE', 'FREE')
    assert handles() == [free] * 3
    before = coords()
    assert bpy.ops.screen.screenshot(filepath=str(root / (stage + '-before.png'))) == OK
    # Same first visible shelf cell as axismeld_shelf_events at 100% scale.
    for key, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
        win.event_simulate(type=key, value=value, x=56, y=win.height - 96)
        yield .14
    yield .4
    assert bpy.ops.screen.screenshot(filepath=str(root / (stage + '-after.png'))) == OK
    print('SHELF_HANDLES', stage, handles(), flush=True)
    assert handles() == [free, ('ALIGNED', 'ALIGNED'), free] and coords() == before
    with ctx.temp_override(window=win, area=area, region=region):
        assert bpy.ops.object.mode_set(mode='OBJECT') == OK


def suite(bpy):
    import gpu
    from axismeld import shelf_config
    from bl_ui import space_axismeld_menubar as bar, space_axismeld_shelf as shelf

    ctx = bpy.context
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert __debug__ and bpy.app.factory_startup and not bpy.app.online_access and not bpy.app.background
    assert '--disable-autoexec' in sys.argv and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert all(Path(m.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
               for m in (bar, shelf, shelf_config))
    stage = os.environ['AXM_SHELF_PHASE']
    file = shelf.path()
    assert file.resolve() == root / 'user/config/axismeld/shelves.json'
    assert stage in ('seed', 'upgrade', 'restart')
    print('SHELF_PROFILE', stage, os.getpid(), gpu.platform.backend_type_get(), flush=True)
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    ctx.preferences.view.language = 'en_US'
    win, = ctx.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield .35
    assert bpy.ops.workspace.axismeld_maya_layout() == OK
    yield .8
    if stage == 'seed':
        assert not file.exists() and TAB not in shelf.pages()
        assert ALIGNED in shelf._ALLOWED and shelf._COMMANDS[ALIGNED]['command'] == ROUTES[ALIGNED]
        assert bpy.ops.wm.axismeld_shelf_edit(action='new', name=TAB) == OK
        assert bpy.ops.wm.axismeld_shelf_drop(key=ALIGNED) == OK
        assert bpy.ops.wm.axismeld_shelf_edit(action='separator') == OK
        # Selection only accepts registered strings. Later legacy keys may not yet exist.
        extra = [key for key in ROUTES if key != ALIGNED and key in shelf._ALLOWED]
        for key in extra:
            assert bpy.ops.wm.axismeld_shelf_drop(key=key) == OK
        assert shelf.pages()[TAB] == [ALIGNED, '|', *extra]
        assert read(file)['shelves'] == shelf.pages() and not shelf._problem
        print('SHELF_SEED', shelf.pages()[TAB], flush=True)
    else:
        original = root / ('legacy.json' if stage == 'upgrade' else 'styled.json')
        data = original.read_bytes()
        assert file.read_bytes() == data
        pages = shelf.pages()
        assert not shelf._problem and list(pages.items()) == list(json.loads(data)['shelves'].items())
        assert pages[TAB][:2] == [ALIGNED if stage == 'upgrade' else STYLE, '|']
        for key, command in ROUTES.items():
            assert key in shelf._ALLOWED and shelf._COMMANDS[key]['command'] == command, key
        assert shelf._COMMANDS[ALIGNED]['label'] == 'Aligned Handles'
        assert ALIGNED[1:] not in bar._NODES
        entries = [key for key, node in bar._NODES.items() if node.get('command') == ROUTES[ALIGNED]]
        assert entries == [PREFIX[1:] + 'smooth_anchor_tangents'], entries
        yield from click_aligned(bpy, shelf, win, root, stage)
        assert file.read_bytes() == data
        if stage == 'upgrade':
            # Check unknown IDs against an isolated document. Do not damage the live shelf.
            bad = json.loads(data)
            bad['shelves'][TAB][0] = '#menubar.command.curve.not_a_registered_handle'
            invalid = root / 'invalid.json'
            write(invalid, bad)
            try:
                shelf_config.load_snapshot(invalid, shelf._DEFAULTS, shelf._ALLOWED)
            except ValueError:
                assert read(invalid) == bad and file.read_bytes() == data
            else:
                raise AssertionError('Accepted an unknown shelf command')
            # The Selection schema cannot encode button presentation. Only this
            # explicit candidate operation may alter the live disposable profile.
            expected = json.loads(data)['shelves']
            expected[TAB][0] = STYLE
            assert bpy.ops.wm.axismeld_shelf_appearance(
                tab=TAB, revision=shelf._revision_token(), index=0, expected=ALIGNED,
                caption=STYLE['label'], hint=STYLE['tip'], icon=STYLE['icon']) == OK
            assert list(shelf.pages().items()) == list(expected.items())
            assert read(file)['shelves'] == expected and not shelf._problem
            (root / 'styled.json').write_bytes(file.read_bytes())
    print('SHELF_UPGRADE_OK', stage, flush=True)


if 'bpy' not in sys.modules:
    launch()
else:
    import bpy

    steps = suite(bpy)

    def tick():
        try:
            return next(steps)
        except StopIteration:
            pass
        except Exception:
            traceback.print_exc()
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')

    bpy.app.timers.register(tick, first_interval=1.2)
