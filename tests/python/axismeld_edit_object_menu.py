# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Click Duplicate Whole Objects in the bilingual Maya menu on a private Windows desktop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

PATHS = {'zh': ('编辑网格', '复制整个物体'), 'en': ('Edit Mesh', 'Duplicate Whole Objects')}
KEY = 'mesh.duplicate_whole'


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--only', choices=('zh', 'en', 'both'), default='both')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires assertions and the Windows private desktop runner')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True)
    env = isolated_environment(root)
    languages = list(PATHS) if args.only == 'both' else [args.only]
    env.update(MENU_FIXTURES=str(fixtures), MENU_LANGS=','.join(languages))
    script = Path(__file__).resolve()
    cmd = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '980', '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    status = run_private(cmd, env, log, timeout=120)
    text = log.read_bytes()
    with binary.open('rb') as stream:
        status['binary'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    trace = root / 'states.jsonl'
    stages = [json.loads(s)['stage'] for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
    passed = (status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
              and all(lang + '-undo' in stages for lang in languages)
              and b'WHOLE_MENU_OK' in text and b'Traceback' not in text
              and b'Not freed memory blocks' not in text and text.rstrip().endswith(b'Blender quit'))
    status.update(script=hashlib.sha256(script.read_bytes()).hexdigest(), stages=stages, passed=passed)
    (root / 'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-3500:])
    if not passed:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import blf
import bmesh
import bpy
import imbuf
import numpy as np
from axismeld import hotbox_catalog, menubar_runtime, modeling_registry
from bl_ui import space_axismeld_layout as layout, space_axismeld_menubar as bar

sys.path.insert(0, os.environ['MENU_FIXTURES'])
from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert not C.preferences.filepaths.use_scripts_auto_execute
for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
    assert Path(path).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
C.preferences.edit.use_global_undo = True


def record(stage, **data):
    print(stage, data, flush=True)
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **data)), file=stream)


def settle(n=10):
    for _ in range(n):
        yield


def catalog():
    def paths(nodes, path=()):
        for node in nodes:
            current = (*path, node['label'])
            if node.get('command') == KEY:
                assert node['kind'] == 'command' and node.get('enabled', True)
                yield node['id'], current
            yield from paths(node.get('children', ()), current)

    assert 'modeling.edit_mesh' in bar._CATALOG['sets']['MODELING']
    menu, = paths([bar._NODES['modeling.edit_mesh']])
    hotbox, = paths(hotbox_catalog.default_catalog())
    assert menu == ('menubar.command.' + KEY, PATHS['en'])
    assert hotbox[0] == 'm3.' + KEY and hotbox[1][-3:] == ('Edit Mesh', 'Components', 'Duplicate Whole Objects')
    call, = modeling_registry.SPECS[KEY].calls
    assert call.operator == 'object.axismeld_duplicate_from_edit' and call.modes == ('EDIT_MESH',) and call.undo
    record('catalog', menu=menu, hotbox=hotbox, operator=call.operator)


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
        boxes = [(0, max(0, h - round(95 * scale)), w, h)]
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
    gh, gw = glyph.shape
    best, point = 0., None
    for left, bottom, right, top in boxes:
        light = np.min(screen[bottom:top, left:right, :3], axis=2)
        h, w = light.shape
        if h < gh or w < gw:
            continue
        size = (h + gh - 1, w + gw - 1)
        template = np.fft.rfft2(glyph[::-1, ::-1], s=size)
        for level in (.12, .18, .3, .5):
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
    x, y = point
    C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    if click:
        yield from settle(3)
        C.window.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
        yield from settle(2)
        C.window.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=y)
    yield from settle(14 if click else 23)


def snapshot():
    C.view_layer.update()
    assert C.mode == 'EDIT_MESH' and C.edit_object == C.active_object and C.active_object.name == 'Cube'
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    return dict(objects=sorted(C.scene.objects.keys()), selected=sorted(o.name for o in C.selected_objects),
                points=[tuple(v.co) for v in bm.verts], chosen=[i for i, v in enumerate(bm.verts) if v.select],
                mask=tuple(C.tool_settings.mesh_select_mode), history=[e.index for e in bm.select_history],
                size=(len(bm.verts), len(bm.edges), len(bm.faces)))


def suite():
    yield from settle(16)
    assert layout.is_maya(C) and layout._top_menu_set(C) == 'MODELING'
    catalog()
    theme = C.preferences.themes[0].user_interface
    for item in (theme.wcol_menu_back, theme.wcol_menu_item):
        item.inner = item.inner_sel = (.8, .04, .65, 1)
    C.preferences.view.use_translate_interface = True
    assert C.active_object.name == 'Cube' and bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    bm.verts.ensure_lookup_table()
    bm.verts[0].select_set(True)
    bm.select_history.add(bm.verts[0])
    bm.verts[0].co.z += .125
    bm.normal_update()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False)
    del bm
    assert bpy.ops.ed.undo_push(message='Before whole-object menu') == {'FINISHED'}
    before = snapshot()
    assert before['chosen'] == before['history'] == [0] and before['size'] == (8, 12, 6)
    original = menubar_runtime.run
    calls = []

    def traced(context, kind, key, token):
        source = menubar_runtime._from_token(context, token, True)
        target = (source.area.type, source.region.type) if source else None
        result = original(context, kind, key, token)
        calls.append((kind, key, target, sorted(result)))
        return result

    menubar_runtime.run = traced
    try:
        for lang in os.environ['MENU_LANGS'].split(','):
            language = 'zh_HANS' if lang == 'zh' else 'en_US'
            C.preferences.view.language = language
            for area in C.screen.areas:
                area.tag_redraw()
            yield from settle(18)
            assert bpy.app.translations.locale == language and snapshot() == before
            calls.clear()
            header, command = PATHS[lang]
            screen, point = locate(lang + '-root', header)
            yield from mouse(point, True)
            screen, point = locate(lang + '-command', command, screen)
            del screen
            yield from mouse(point, True)
            after = snapshot()
            record(lang + '-executed', calls=calls, state=after)
            assert calls == [('command', KEY, ('VIEW_3D', 'WINDOW'), ['FINISHED'])]
            name, = set(after['objects']) - set(before['objects'])
            assert dict(after, objects=before['objects']) == before
            copy = C.scene.objects[name]
            assert copy.mode == 'OBJECT' and not copy.select_get() and copy.data != C.edit_object.data
            assert [tuple(v.co) for v in copy.data.vertices] == before['points']
            assert (len(copy.data.edges), len(copy.data.polygons)) == (12, 6)
            del copy
            assert bpy.ops.ed.undo() == {'FINISHED'}
            yield from settle()
            restored = snapshot()
            assert restored == before
            record(lang + '-undo', state=restored)
    finally:
        menubar_runtime.run = original


steps = suite()


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            next(steps)
        return .035
    except StopIteration:
        print('WHOLE_MENU_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
