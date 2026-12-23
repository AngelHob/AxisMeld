# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read the manual target of two hovered bookmark buttons. Never navigate."""
import argparse
import ast
from contextlib import ExitStack
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch
import webbrowser

SCRIPT = Path(__file__).resolve()
PAGE = 'GUID-A15B3808-D3C4-482F-98DD-BC7F45E13A36'
ANCHOR = PAGE + '__GUID-5C4AFBBE-8393-4A8F-A44D-0988BA112EDD'
URL = f'https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/{PAGE}.htm#{ANCHOR}'
EXPECTED = {'create': 'bpy.ops.view3d.axismeld_isolation_bookmark', 'recall': 'bpy.ops.view3d.axismeld_isolation_recall'}
GROUPS = {'Amber Patch': (0, 2), 'Cobalt Wing': (1, 2)}
SAVE = 'Bookmark Current Faces'
MANUAL = 'wm.doc_view_manual_ui_context'
HELPERS = {'read_pixels', 'shot', 'glyph', 'caption', 'center', 'mouse', 'escape', 'open_menu', 'icon_slots'}


def menu_code(path):
    tree = ast.parse(path.read_text('utf8'), str(path))
    # The old module starts its own timer at import time.
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in HELPERS]
    assert {n.name for n in tree.body} == HELPERS
    return compile(tree, str(path), 'exec')


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    fixtures = args.fixtures.resolve(strict=True)
    if (sys.platform != 'win32' or not __debug__ or os.path.lexists(args.output)
            or any(root.is_relative_to(base) for base in (exe.parent, fixtures, SCRIPT.parent))):
        parser.error('Windows, assertions and a fresh external directory required')
    sys.path.insert(0, str(fixtures))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    menu_code(fixtures/'axismeld_face_bookmark_menu.py')
    inputs = [fixtures/f'axismeld_{s}.py' for s in
              ('face_bookmark_menu', 'panel_isolate_window', 'hotbox_image_fixture')]
    report = dict(passed=False, binary=digest(exe), script=digest(SCRIPT),
                  helpers={p.name: digest(p) for p in inputs})
    root.mkdir(parents=True)
    try:
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        log = root/'events.log'
        cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
               '--python', str(SCRIPT), '--', str(fixtures), 'filtered']
        report.update(run_private(cmd, env, log, timeout=150))
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-2000:])
        rows = [json.loads(s) for s in (root/'states.jsonl').read_text('utf8').splitlines()]
        hits = report['hits'] = [r for r in rows if r['stage'] == 'hit']
        report['keys'] = next(r['keys'] for r in rows if r['stage'] == 'bindings')
        report['screens'] = {k: digest(root/(k+'-hover.png')) for k in EXPECTED if (root/(k+'-hover.png')).is_file()}
        report['context'] = {k: digest(root/(k+'-context.png')) for k in EXPECTED if (root/(k+'-context.png')).is_file()}
        report['passed'] = (report['returncode'] == report['foreground'] == 0 and report['samples'] > 0
                            and set(report['context']) == set(EXPECTED)
                            and [r['stage'] for r in rows if r['stage'].endswith('-entry')] ==
                            ['create-entry', 'recall-entry']
                            and b'BOOKMARK_WINDOW_OK' in raw and raw.rstrip().endswith(b'Blender quit')
                            and not any(s in raw for s in (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed'))
                            and [r['target'] for r in hits] == list(EXPECTED) and set(report['screens']) == set(EXPECTED)
                            and all(r['rna'] == EXPECTED[r['target']] and r['url'] == URL
                                    and r['method'] == 'context' for r in hits)
                            and rows[-1] == dict(stage='restored', blocked=[], keys=report['keys']))
    except Exception:
        report['exception'] = traceback.format_exc()
        raise
    finally:
        (root/'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    if not report['passed']:
        raise SystemExit(1)


def record(stage, **fields):
    with (ROOT/'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **fields), ensure_ascii=False), file=stream)
    print(stage, fields, flush=True)


def bindings():
    configs = C.window_manager.keyconfigs
    merged = configs.user
    assert merged and len(merged.keymaps)
    rows = sorted((km.name, km.space_type, km.region_type, k.idname, k.type, k.to_string(), k.value, k.active)
                  for km in merged.keymaps for k in km.keymap_items if k.type == 'F1' or k.idname == MANUAL)
    return dict(preset=configs.active.name, keymaps=len(merged.keymaps), items=rows,
                enabled_help=[r for r in rows if r[3] == MANUAL and r[-1]],
                enabled_f1=[r for r in rows if r[4] == 'F1' and r[-1]])


def probe(target, point):
    manual, opener = wm.WM_OT_doc_view_manual, wm.WM_OT_url_open
    original = manual._lookup_rna_url
    old_execute, old_open = opener.execute, webbrowser.open
    assert manual.bl_rna.identifier == bpy.ops.wm.doc_view_manual.get_rna_type().identifier == 'WM_OT_doc_view_manual'
    assert opener.bl_rna.identifier == 'WM_OT_url_open'
    hits = []

    def intercept(rna_id, verbose=True):
        hits.append((rna_id, original(rna_id, verbose=False)))
        return None

    def deny(*args, **kwargs):
        BLOCKED.append(target)
        raise AssertionError('Unexpected navigation request blocked')

    with ExitStack() as guards:
        for attr in ('open', 'open_new', 'open_new_tab'):
            guards.enter_context(patch.object(webbrowser, attr, deny))
        guards.enter_context(patch.object(opener, 'execute', deny))
        guards.enter_context(patch.object(manual, '_lookup_rna_url', staticmethod(intercept)))
        if manual._lookup_rna_url is not intercept or opener.execute is not deny or webbrowser.open is not deny:
            raise RuntimeError('Navigation guards unavailable')
        yield from mouse(point, True)
        if not hits:
            record('missing-handler', target=target, blocked=BLOCKED)
            os._exit(1)  # Leave all navigation blockers in place until private process exit.
        assert not BLOCKED
    assert manual._lookup_rna_url is original and opener.execute is old_execute and webbrowser.open is old_open
    assert hits == [(EXPECTED[target], URL)], (target, hits)
    record('hit', target=target, point=point, method='context', rna=hits[0][0], url=hits[0][1])


def suite():
    yield from panel.settle(14)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    C.window.workspace['axismeld_maya_layout'] = 1
    C.preferences.view.language = 'en_US'
    C.preferences.view.use_translate_interface = True
    theme = C.preferences.themes[0].user_interface
    for item in (theme.wcol_menu_back, theme.wcol_menu_item):
        item.inner = item.inner_sel = (.8, .04, .65, 1)
    yield from panel.settle(14)
    assert C.window_manager.keyconfigs.active.name == preset and bpy.app.translations.locale == 'en_US'
    panel.seed()
    panel.configure(C.area)
    tokens = {name: fb.edit(C, 'CREATE', name=name, visible_faces=ids) for name, ids in GROUPS.items()}
    yield from panel.settle(20)
    assert isolation.supported(C)
    first, second = GROUPS
    _, _, rows, _ = yield from open_menu('activate')
    yield from mouse(center(rows[first]), True)
    assert tuple(isolation.visible(C)) == GROUPS[first] and set(isolation.checks(C)) == {tokens[first]}
    keys = bindings()
    record('bindings', keys=keys)

    def state():
        return (panel.state(), getattr(C.edit_object, fb.DIRECTORY), tuple(isolation.visible(C)),
                sorted(isolation.checks(C)))

    before = state()
    for target in EXPECTED:
        screen, boxes, rows, _ = yield from open_menu(target)
        bounds = caption('create-label', screen, SAVE, boxes) if target == 'create' else rows[second]
        point = center(bounds)
        yield from mouse(point, False)
        hovered = shot(target + '-hover')
        for button in ('PRESS', 'RELEASE'):
            C.window.event_simulate(type='RIGHTMOUSE', value=button, x=point[0], y=point[1])
            yield from panel.settle(5)
        yield from panel.settle(12)
        context = shot(target + '-context')
        changed = np.abs(context[:, :, :3] - hovered[:, :, :3]).max(axis=2) > .004
        scale = C.preferences.system.ui_scale
        options = images.observed_menu_rectangles(images.menu_background_mask(context) & changed,
                                                   50 * scale, 12 * scale)
        manual_button = caption(target + '-entry', context, 'Online Manual', options)
        yield from probe(target, center(manual_button))
        yield from escape(point)
        assert state() == before
    assert state() == before and not BLOCKED and bindings() == keys
    record('restored', blocked=BLOCKED, keys=bindings())


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('BOOKMARK_WINDOW_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        record('exception', detail=traceback.format_exc(), blocked=BLOCKED)
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import blf
    import imbuf
    import numpy as np
    from bl_operators import wm
    from bl_ui import space_axismeld_view as ui
    from axismeld import face_bookmarks as fb, face_isolation as isolation

    fixtures = Path(sys.argv[-2]).resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    import axismeld_panel_isolate_window as panel
    import axismeld_hotbox_image_fixture as images

    C, ROOT, BLOCKED = bpy.context, panel.ROOT, []
    assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not C.preferences.filepaths.use_scripts_auto_execute and fb.available()
    assert not bpy.app.timers.is_registered(panel.tick)
    assert all(Path(m.__file__).resolve().parent == fixtures for m in (panel, images))
    runtime = Path(bpy.app.binary_path).resolve().parent
    assert all(Path(m.__file__).resolve().is_relative_to(runtime) for m in (wm, ui, fb, isolation))
    exec(menu_code(fixtures/'axismeld_face_bookmark_menu.py'), globals())
    steps = suite()
    bpy.app.timers.register(tick, first_interval=.6)
