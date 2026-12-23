# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Click the Chinese in-place mesh duplicate command and verify the visible key hints."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

KEY = 'mesh.duplicate_components'


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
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
    env['MENU_FIXTURES'] = str(fixtures)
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
              and all(s in stages for s in ('bindings', 'edit-hint', 'mesh-hints', 'clicked', 'undo'))
              and all((root / (s+'.png')).is_file() for s in ('edit', 'mesh', 'after'))
              and b'DUPLICATE_MENU_OK' in text and b'Traceback' not in text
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
from axismeld import menubar_runtime
from bl_ui import space_axismeld_layout as layout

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


def pixels(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = image.size
        return np.asarray(image.pixels[:], dtype=np.float32).reshape(h, w, 4)
    finally:
        bpy.data.images.remove(image)


def shoot(stage):
    path = ROOT / (stage + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    return pixels(path)


def locate(screen, stage, label, boxes, *, hint=False):
    scale = C.preferences.system.ui_scale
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
    if not hint:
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
        # Native shortcut labels have half the normal text alpha.
        levels = (.035, .055, .08, .11, .16, .22, .3) if hint else (.28, .39, .5)
        for level in levels:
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
    return best, point


def mouse(point, click):
    x, y = point
    C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    if click:
        yield from settle(3)
        C.window.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
        yield from settle(2)
        C.window.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=y)
    yield from settle(14 if click else 23)


def open_menu(stage, caption):
    screen = shoot(stage + '-header')
    h, w = screen.shape[:2]
    scale = C.preferences.system.ui_scale
    score, point = locate(screen, stage+'-title', caption, [(0, h-round(28*scale), w//2, h)])
    assert score > .75
    yield from mouse(point, True)
    popup = shoot(stage)
    change = np.max(np.abs(popup[:, :, :3] - screen[:, :, :3]), axis=2) > .004
    boxes = observed_menu_rectangles(menu_background_mask(popup) & change, 50*scale, 10*scale)
    assert boxes, stage
    return popup, boxes


def hint_score(screen, boxes, point, stage):
    scale = C.preferences.system.ui_scale
    x, y = point
    pad = round(scale*10)
    box, = [(max(x+1, r-round(66*scale)), y-pad, r, y+pad)
            for l, b, r, t in boxes if l <= x < r and b <= y < t]
    return locate(screen, stage, 'Ctrl D', [box], hint=True)[0]


def snapshot():
    assert C.mode == 'EDIT_MESH' and C.active_object == C.edit_object == C.scene.objects['Cube']
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    ids = {v: i for i, v in enumerate(bm.verts)}
    return dict(objects=sorted(C.scene.objects.keys()), meshes=sorted(bpy.data.meshes.keys()),
                mode=tuple(C.tool_settings.mesh_select_mode), points=[tuple(v.co) for v in bm.verts],
                edges=[tuple(ids[v] for v in e.verts) for e in bm.edges],
                faces=[tuple(ids[v] for v in f.verts) for f in bm.faces],
                chosen=[i for i, f in enumerate(bm.faces) if f.select],
                selected=[ids[v] for v in bm.verts if v.select])


def check_copy(before, after):
    for name in ('objects', 'meshes', 'mode'):
        assert after[name] == before[name], name
    for name, total in (('points', 12), ('edges', 16), ('faces', 7)):
        original = before[name]
        assert after[name][:len(original)] == original and len(after[name]) == total, name
    face, = after['chosen']
    assert face == 6 and after['selected'] == [8, 9, 10, 11]
    assert sorted(after['faces'][face]) == after['selected']
    assert sorted(after['points'][i] for i in after['selected']) == sorted(
        before['points'][i] for i in before['faces'][0])
    assert all(set(edge) <= set(after['selected']) for edge in after['edges'][12:])


def suite():
    yield from settle(16)
    assert layout.is_maya(C) and layout._top_menu_set(C) == 'MODELING'
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    theme = C.preferences.themes[0].user_interface
    for item in (theme.wcol_menu_back, theme.wcol_menu_item):
        item.inner = item.inner_sel = (.8, .04, .65, 1)
    assert C.active_object.name == 'Cube' and bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, False, True)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    face = list(bm.faces)[0]
    face.select_set(True)
    bm.faces.active = face
    face.verts[0].co.z += .125
    bm.normal_update()
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False)
    del bm, face
    assert bpy.ops.ed.undo_push(message='Before component menu') == {'FINISHED'}
    yield from settle(16)
    assert bpy.app.translations.locale == 'zh_HANS'
    preset = C.window_manager.keyconfigs.active
    keys = [(k.idname, getattr(k.properties, 'command', None)) for k in preset.keymaps['Mesh'].keymap_items
            if k.active and k.type == 'D' and k.ctrl and not (k.alt or k.shift or k.oskey) and k.value == 'PRESS']
    before = snapshot()
    record('bindings', preset=preset.name, keys=keys, before=before)
    assert keys == [('wm.axismeld_command', 'edit.duplicate')] and before['chosen'] == [0]

    screen, boxes = yield from open_menu('edit', '编辑')
    # The clipboard, section title and enabled Duplicate command all say 复制.
    # Find the shortcut first and require its caption on the same row.
    scale = C.preferences.system.ui_scale
    width, pad = round(66 * scale), round(10 * scale)
    hints = [(max(l, r-width), b, r, t) for l, b, r, t in boxes]
    control, hint = locate(screen, 'edit-hint', 'Ctrl D', hints, hint=True)
    assert control > .70, control
    x, y = hint
    row = [(l, y-pad, r-width, y+pad) for l, b, r, t in boxes if l <= x < r and b <= y < t]
    score, point = locate(screen, 'duplicate', '复制', row)
    assert score > .75 and abs(point[1] - y) < pad
    for value in ('PRESS', 'RELEASE'):
        C.window.event_simulate(type='ESC', value=value, x=point[0], y=point[1])
        yield from settle(5)
    assert snapshot() == before

    screen, boxes = yield from open_menu('mesh', '编辑网格')
    whole, other = locate(screen, 'whole', '复制整个物体', boxes)
    local, point = locate(screen, 'local', '原位复制组件', boxes)
    assert min(whole, local) > .75 and point != other
    hints = [hint_score(screen, boxes, p, stage) for p, stage in ((other, 'whole-hint'), (point, 'local-hint'))]
    record('mesh-hints', control=control, scores=hints)
    assert max(hints) < .55, hints

    original = menubar_runtime.run
    calls = []

    def traced(ctx, kind, key, token):
        source = menubar_runtime._from_token(ctx, token, True)
        target = (source.area.type, source.region.type) if source else None
        result = original(ctx, kind, key, token)
        calls.append((kind, key, target, sorted(result)))
        return result

    menubar_runtime.run = traced
    try:
        yield from mouse(point, True)
    finally:
        menubar_runtime.run = original
    shoot('after')
    after = snapshot()
    record('clicked', calls=calls, state=after)
    assert calls == [('command', KEY, ('VIEW_3D', 'WINDOW'), ['FINISHED'])]
    check_copy(before, after)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle(12)
    restored = snapshot()
    record('undo', state=restored)
    assert restored == before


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
        print('DUPLICATE_MENU_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
