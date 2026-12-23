# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Dense component duplication, Sets text history and edit history in one private window."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
import traceback


STAGES = ('initial', 'duplicate', 'typed', 'text-undo', 'text-redo', 'committed', 'mesh-undo', 'mesh-redo')
FIXTURES = ('axismeld_set_focus', 'axismeld_sparse_window')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary, root = args.blender.resolve(strict=True), args.output.resolve()
    script = Path(__file__).resolve()
    hashes = {name: sha256((fixtures / (name + '.py')).read_bytes()).hexdigest() for name in FIXTURES}
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env.update(AXISMELD_DENSE_GROUP='1', AXISMELD_FOCUS_FIXTURES=str(fixtures))
    cmd = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-border', '--window-geometry', '70', '70', '1440', '900',
           '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    result = run_private(cmd, env, log, timeout=240)
    text = log.read_bytes()
    with binary.open('rb') as stream:
        result['binary'] = file_digest(stream, 'sha256').hexdigest()
    path = root / 'focus.jsonl'
    labels = [json.loads(line)['stage'] for line in path.read_text('utf8').splitlines()] if path.exists() else []
    passed = (tuple(labels) == STAGES and result['returncode'] == result['foreground'] == 0
              and result['samples'] > 0 and b'DENSE_FOCUS_OK' in text and b'Traceback' not in text
              and text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text)
    result.update(script=sha256(script.read_bytes()).hexdigest(), fixtures=hashes, stages=labels, passed=passed)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-3500:])
    if not passed:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
from axismeld import menubar_runtime

# Both standalone fixtures register a deferred suite at import. Unregister each
# before returning to Blender's event loop. Only this test may advance a suite.
sys.path.insert(0, os.environ['AXISMELD_FOCUS_FIXTURES'])
import axismeld_set_focus as ui
bpy.app.timers.unregister(ui.tick)
import axismeld_sparse_window as grid
bpy.app.timers.unregister(grid.tick)
assert grid.DENSE and not any(bpy.app.timers.is_registered(m.tick) for m in (ui, grid))
C = bpy.context


def ctrl(w, point, key):
    print('CTRL', key, point, flush=True)
    ui.event(w, point, 'LEFT_CTRL', 'PRESS', ctrl=True)
    ui.event(w, point, key, 'PRESS', ctrl=True)
    ui.event(w, point, key, 'RELEASE', ctrl=True)
    ui.event(w, point, 'LEFT_CTRL', 'RELEASE')
    yield from ui.settle(10)


def read(stage, point, groups, footprint, copies, previous=None):
    window = C.window
    browser = ui.current(window)
    assert browser['visible'] and browser['page'] == 'Sets' and browser['tool'] == 'builtin.select_box', browser
    state = grid.inspect(stage, groups, footprint, copies, 2, previous)
    bm = grid.mesh()
    selection = {}
    for domain in grid.DOMAINS:
        elements = grid.seq(bm, domain)
        elements.index_update()
        selection[domain] = [i for i, element in enumerate(elements) if element.select]
    assert [len(selection[k]) for k in grid.DOMAINS] == [6, 7, 2], selection
    state.update(selection=selection, active=bm.faces.active.index if bm.faces.active else None,
                 history=[(type(e).__name__, e.index) for e in bm.select_history],
                 objects=sorted(C.scene.objects.keys()))
    with (ui.ROOT / 'focus.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(stage=stage, point=point, browser=browser, selection=selection,
                              active=state['active'], history=state['history'])), file=out)
    print('FOCUS', stage, browser['query'], selection, flush=True)
    return state


def suite():
    yield from ui.settle(10)
    w = C.window
    assert w.workspace.get('axismeld_maya_layout') and C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    groups, faces, footprint = grid.setup()
    yield from ui.settle()
    source = menubar_runtime.source_token(C)
    assert bpy.ops.object.axismeld_set_editor('EXEC_DEFAULT', source=source, action='OPEN') == {'FINISHED'}
    yield from ui.settle(16)
    yield from ui.select_page(w, 'Sets')
    assert ui.current(w)['query'] == ''
    area, panel, main = ui.sidebar(w)
    right = min(main.x + main.width, panel.x)
    assert right > main.x + 100 and main.height > 100
    view = ((main.x + right) // 2, main.y + main.height // 2)
    yield from ui.hover(w, view)
    # Establish a deliberate active face in the last pre-copy undo state.
    bm = grid.mesh()
    face = grid.seq(bm, 'FACE')[faces[0]]
    bm.faces.active = face
    bm.select_history.clear()
    bm.select_history.add(face)
    del bm, face
    assert bpy.ops.ed.undo_push(message='Dense focus baseline') == {'FINISHED'}
    yield from ui.settle()
    start = read('initial', view, groups, footprint, 0)
    assert start['active'] == faces[0]
    assert bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command='mesh.duplicate_components') == {'FINISHED'}
    yield from ui.settle(10)
    copied = read('duplicate', view, groups, footprint, 1, start)
    assert start['objects'] == copied['objects']
    ui.snap(w, 'duplicate')

    field = ui.point_at(w, 115, 45)
    yield from ui.hover(w, field)
    yield from ui.key(w, field, 'LEFTMOUSE')
    yield from ui.key(w, field, 'TWO', '2')
    yield from ctrl(w, field, 'A')
    for index, char in enumerate('wer', 1):
        yield from ui.key(w, field, char.upper(), char)
        observed = ui.current(w)
        print('FILTER', observed, flush=True)
        assert observed['query'] == 'wer'[:index] and observed['tool'] == 'builtin.select_box'
    assert read('typed', field, groups, footprint, 1) == copied
    yield from ctrl(w, field, 'Z')
    assert read('text-undo', field, groups, footprint, 1) == copied
    assert ui.current(w)['query'] != 'wer'
    yield from ctrl(w, field, 'Y')
    assert read('text-redo', field, groups, footprint, 1) == copied
    assert ui.current(w)['query'] == 'wer'
    ui.snap(w, 'text-redo')
    yield from ui.key(w, field, 'RET')
    assert read('committed', field, groups, footprint, 1) == copied
    assert ui.current(w)['query'] == 'wer'

    blank = ui.point_at(w, 55, -60)
    yield from ui.hover(w, blank)
    ui.snap(w, 'blank')
    yield from ctrl(w, blank, 'Z')
    assert read('mesh-undo', blank, groups, footprint, 0) == start
    assert ui.current(w)['query'] == 'wer' and ui.point_at(w, 55, -60) == blank
    yield from ctrl(w, blank, 'Y')
    assert read('mesh-redo', blank, groups, footprint, 1) == copied
    assert ui.current(w)['query'] == 'wer'
    ui.snap(w, 'mesh-redo')


steps = suite()


def tick():
    try:
        window = next(w for w in C.window_manager.windows if not w.parent)
        area, _, main = ui.sidebar(window)
        with C.temp_override(window=window, area=area, region=main):
            next(steps)
        return .04
    except StopIteration:
        print('DENSE_FOCUS_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.9)
