# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Chinese Maya DEL and Edit > Delete in opposite isolated viewports."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--window-helper', type=Path)
    parser.add_argument('--menu-token', action='store_true', help='Token diagnostic instead of a menu click')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    window = (args.window_helper or SCRIPT.with_name('axismeld_delete_impact_window.py')).resolve(strict=True)
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    mode = 'token' if args.menu_token else 'click'
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(window), str(helper), mode, 'filtered']
    result = dict(mode=mode, passed=False, click_passed=False, window=digest(window),
                  binary=digest(exe), script=digest(SCRIPT), helper=digest(helper),
                  grid=digest(fixtures / 'axismeld_isolate_loop_events.py'))
    log = root / 'events.log'
    try:
        result.update(run_private(cmd, env, log, timeout=180))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2500:])
        records = [json.loads(line) for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
        seen = [r for r in records if r['stage'] == 'checked']
        result.update(cases=[r['case'] for r in seen], failures=[r['case'] for r in seen if not r['ok']])
        ok = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
              and result['cases'] == ['del', mode] and not result['failures']
              and all(r['mode'] == mode for r in records)
              and all((root / (r['case']+'.png')).stat().st_size > 0 for r in seen)
              and ('DELETE_INPUT_OK ' + mode).encode() in data and b'Traceback' not in data
              and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
        result.update(passed=ok, click_passed=ok and not args.menu_token)
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(stage, **kwargs):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(stage=stage, mode=MODE, **kwargs)), file=f)
    print(stage, kwargs.get('case'), kwargs.get('ok'), flush=True)


def pixels(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = image.size
        return np.asarray(image.pixels[:], dtype=np.float32).reshape(h, w, 4)
    finally:
        bpy.data.images.remove(image)


def locate(stage, label, previous=None):
    # Match a complete BLF caption, constrained to the changed popup for nested rows.
    path = ROOT / (stage + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    screen = pixels(path)
    scale = C.preferences.system.ui_scale
    if previous is None:
        h, w = screen.shape[:2]
        # Limit to the menubar. The shelf also contains the exact suffix in UV 编辑.
        boxes = [(0, max(0, h - round(28 * scale)), w // 2, h)]
    else:
        changed = np.max(np.abs(screen[:, :, :3] - previous[:, :, :3]), axis=2) > .004
        boxes = observed_menu_rectangles(menu_background_mask(screen) & changed, 50 * scale, 10 * scale)
    blf.disable(0, blf.WORD_WRAP)
    blf.size(0, C.preferences.ui_styles[0].widget.points * scale)
    blf.color(0, 1, 1, 1, 1)
    blf.position(0, 4, 10 * scale, 0)
    canvas = imbuf.new((int(blf.dimensions(0, label)[0]) + 16, int(45 * scale)))
    with blf.bind_imbuf(0, canvas):
        blf.draw_buffer(0, label)
    path = ROOT / (stage + '-glyph.png')
    imbuf.write(canvas, filepath=str(path))
    canvas.free()
    mask = pixels(path)[:, :, 3] > .35
    y, x = np.nonzero(mask)
    glyph = mask[y.min():y.max()+1, x.min():x.max()+1]
    # Suppress the same characters at the start of Edit Mesh or Delete by Type.
    glyph = np.pad(glyph, ((0, 0), (0, round(8 * scale))))
    gh, gw = glyph.shape
    best, point = 0., None
    for left, bottom, right, top in boxes:
        light = np.min(screen[bottom:top, left:right, :3], axis=2)
        h, w = light.shape
        if h < gh or w < gw:
            continue
        size = (h + gh - 1, w + gw - 1)
        template = np.fft.rfft2(glyph[::-1, ::-1], s=size)
        for level in (.28, .39, .5):
            ink = light > level
            hits = np.fft.irfft2(np.fft.rfft2(ink, s=size) * template, s=size)[gh-1:h, gw-1:w]
            sums = np.pad(ink, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
            counts = sums[gh:, gw:] - sums[:-gh, gw:] - sums[gh:, :-gw] + sums[:-gh, :-gw]
            scores = 2 * hits / (counts + glyph.sum())
            y, x = np.unravel_index(scores.argmax(), scores.shape)
            if scores[y, x] > best:
                best = float(scores[y, x])
                point = (round(left + int(x) + gw / 2), round(bottom + int(y) + gh / 2))
    record(stage, label=label, boxes=boxes, score=best, point=point)
    assert best > .75, (stage, label, best)
    return screen, point


def mouse(point, click):
    win, = C.window_manager.windows
    x, y = point
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    if click:
        yield from panel.settle(3)
        win.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
        yield from panel.settle(2)
        win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=y)
    yield from panel.settle(14 if click else 23)



def press(win, key, xy):
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type=key, value=value, x=xy[0], y=xy[1])
        yield from panel.settle(3)
    yield from panel.settle(12)


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.edit.use_global_undo = True
    C.preferences.view.use_translate_interface = True
    C.preferences.view.language = 'zh_HANS'
    yield from panel.settle(16)
    assert C.window_manager.keyconfigs.active.name == preset
    assert bpy.app.translations.locale == 'zh_HANS'
    area, = panel.views(win)
    with C.temp_override(window=win, area=area, region=panel.region(area)):
        assert layout.is_maya(C) and layout._top_menu_set(C) == 'MODELING'
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.56) == {'FINISHED'}
    yield from panel.settle(12)
    left, right = panel.views(win)
    assert left.width > right.width

    def context(area):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context(left):
        m91.setup()
        initial = panel.state()['stable']
        assert initial['attrs']['FACE'] == list(range(100, 114))
    for area in (left, right):
        with context(area):
            panel.configure(area)
            C.space_data.overlay.show_text = True
            area.tag_redraw()
    yield from panel.settle(14)
    original, impact = menubar_runtime.run, face_isolation.delete_impact
    calls, checks = [], []

    def traced(ctx, kind, key, token):
        source = menubar_runtime._from_token(ctx, token, True)
        identity = (source.area.x, source.region.type) if source else None
        result = original(ctx, kind, key, token)
        calls.append((kind, key, identity, sorted(result)))
        record('submitted', calls=calls)
        return result

    def observed(ctx):
        value = impact(ctx)
        checks.append((getattr(ctx.area, 'x', None), getattr(ctx.region, 'type', None), value))
        record('impact', checks=checks)
        return value

    menubar_runtime.run, face_isolation.delete_impact = traced, observed
    try:
        for case, area, other, target, lost in (
                ('del', right, left, (2, 10), [101, 102]),
                (MODE, left, right, (10,), [101, 102, 108, 109])):
            calls.clear()
            checks.clear()
            with context(other):
                if C.space_data.local_view:
                    assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False) == {'FINISHED'}
            with context(area):
                C.tool_settings.mesh_select_mode = (False, False, True)
                assert bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='DESELECT') == {'FINISHED'}
                data = C.edit_object.data
                bm = bmesh.from_edit_mesh(data)
                list(bm.faces)[0].select_set(True)
                bm.select_flush_mode()
                bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)
                assert C.space_data.axismeld_restore_faces(base.WEST)
            yield from panel.settle(10)
            with context(other):
                assert not C.space_data.local_view
                C.tool_settings.mesh_select_mode = (len(target) == 1, len(target) == 2, False)
                base.select(target)
            yield from panel.settle()
            with context(area):
                assert bpy.ops.ed.undo_push(message='Before '+case) == {'FINISHED'}
                before = base.snapshot()
                assert before['selection']['POINT'] == list(target)
                r = panel.region(area)
                point = (r.x+r.width//2, r.y+r.height//2)
                record('before', case=case, left=left.x, right=right.x, source=area.x, state=before)
            yield from mouse(point, False)
            if case == 'del':
                yield from press(win, 'DEL', point)
            elif case == 'click':
                theme = C.preferences.themes[0].user_interface
                colors = [theme.wcol_menu_back, theme.wcol_menu_item]
                old = [(tuple(item.inner), tuple(item.inner_sel)) for item in colors]
                for item in colors:
                    item.inner = item.inner_sel = (.8, .04, .65, 1)
                yield from panel.settle(12)
                with context(area):
                    screen, point = locate('edit', '编辑')
                yield from mouse(point, True)
                with context(area):
                    screen, point = locate('command', '删除', screen)
                del screen
                for item, values in zip(colors, old):
                    item.inner, item.inner_sel = values
                yield from mouse(point, True)
            else:
                with context(area):
                    token = menubar_runtime.source_token(C)
                with context(other):
                    menubar_runtime.run(C, 'command', 'edit.delete', token)
                yield from panel.settle(14)
            with context(area):
                assert bpy.ops.screen.screenshot(filepath=str(ROOT/(case+'.png'))) == {'FINISHED'}
                record('pending', case=case, calls=calls, checks=checks)
                assert base.snapshot() == before and not other.spaces.active.local_view
                assert len(checks) == 1 and checks[0][:2] == (area.x, 'WINDOW')
                assert checks[0][2][:2] == ((1, 0) if case == 'del' else (2, 0))
                if case != 'del':
                    assert calls == [('command', 'edit.delete', (area.x, 'WINDOW'), ['RUNNING_MODAL'])]
            yield from press(win, 'RET', point)
            with context(area):
                after = panel.state()
                record('confirmed', case=case, checks=checks, state=after)
                assert len(checks) == 2 and checks[1] == checks[0]
                assert sorted(after['stable']['attrs']['FACE']) == sorted(set(range(100, 114))-set(lost))
                assert bpy.ops.ed.undo() == {'FINISHED'}
            yield from panel.settle(14)
            with context(area):
                restored = panel.state()['stable']
                ok = all(restored[k] == initial[k] for k in ('vertices', 'edges', 'faces', 'attrs', 'hidden'))
                record('checked', case=case, ok=ok, restored=restored)
                assert ok
    finally:
        menubar_runtime.run, face_isolation.delete_impact = original, impact


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('DELETE_INPUT_OK', MODE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import blf
    import imbuf
    import numpy as np
    import importlib.util
    import bmesh
    import bpy

    window, helper, MODE, flag = sys.argv[-4:]
    assert flag == 'filtered' and MODE in ('click', 'token')
    directory = str(Path(helper).parent)
    sys.path.insert(0, directory)
    from axismeld import face_isolation, menubar_runtime
    from bl_ui import space_axismeld_layout as layout
    from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as m91

    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (panel, m91))
    assert not bpy.app.timers.is_registered(panel.tick)
    ROOT, C = panel.ROOT, bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    # M91 normally populates these globals only when launched as the main script.
    m91.C, m91.bpy = C, bpy
    spec = importlib.util.spec_from_file_location('window_fixture', window)
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    base.C, base.bmesh, base.panel = C, bmesh, panel
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
