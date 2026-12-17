# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Search real registered operators in a Chinese UI on an isolated Windows desktop."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('This replay requires Windows')
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'run.log'
    command = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-geometry', '80', '80', '1680', '980', '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
    result = run_private(command, isolated_environment(root), log)
    text = log.read_bytes()
    sys.stdout.buffer.write(text)
    result['passed'] = (not result['returncode'] and b'AXISMELD_API_SEARCH_PASS' in text and
                        b'Traceback' not in text)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print(result)
    if not result['passed']:
        raise SystemExit(1)


def wait(ticks=5):
    for _ in range(ticks):
        yield


def suite():
    import bmesh
    import bpy
    from axismeld.commands import PRESET_NAME

    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    ctx = bpy.context
    wm, win = ctx.window_manager, ctx.window
    prefs = ctx.preferences
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    prefs.view.show_tooltips = False
    prefs.edit.use_global_undo = True
    yield from wait(12)
    assert bpy.app.translations.locale == 'zh_HANS'
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    signature = win.workspace.as_pointer(), area.as_pointer(), region.as_pointer()
    calls, blocked, records = [], [], []
    label = 'Meridian Lantern'
    translated = '月港校验灯'

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    class Probe:
        def execute(self, context):
            calls.append([self.bl_idname, context.area.type, context.region.type, context.mode])
            return {'FINISHED'}

    # Deliberately register a longer ID first. Exact lookup must not run this neighbor.
    class MESH_OT_tide_probe_extra(Probe, bpy.types.Operator):
        bl_idname = 'mesh.tide_probe_extra'
        bl_label = 'Nearby Lantern (.tide)'

    class MESH_OT_tide_probe(Probe, bpy.types.Operator):
        bl_idname = 'mesh.tide_probe'
        bl_label = label

    class MESH_OT_tide_original(Probe, bpy.types.Operator):
        bl_idname = 'mesh.tide_original'
        bl_label = 'Tide_probe Native Label'

    class MESH_OT_tide_blocked(Probe, bpy.types.Operator):
        bl_idname = 'mesh.tide_blocked'
        bl_label = 'Unavailable Lantern'

        @classmethod
        def poll(cls, context):
            blocked.append(context.mode)
            return False

    class MESH_OT_tide_internal(Probe, bpy.types.Operator):
        bl_idname = 'mesh.tide_internal'
        bl_label = 'Hidden Lantern'
        bl_options = {'INTERNAL'}

    classes = (MESH_OT_tide_probe_extra, MESH_OT_tide_probe, MESH_OT_tide_original,
               MESH_OT_tide_blocked, MESH_OT_tide_internal)
    registry = 'axismeld_operator_search_fixture'
    bpy.app.translations.register(registry, {'zh_HANS': {('Operator', label): translated}})
    for cls in classes:
        bpy.utils.register_class(cls)

    def switch(name):
        path = next(Path(p) / (name + '.py') for p in bpy.utils.preset_paths('keyconfig')
                    if (Path(p) / (name + '.py')).exists())
        assert bpy.utils.keyconfig_set(str(path))
        yield from wait(12)
        assert wm.keyconfigs.active.name == name

    def event(key, value='PRESS', **props):
        win.event_simulate(type=key, value=value, x=region.x + region.width // 2,
                           y=region.y + region.height // 2, **props)

    def tap(key, **props):
        event(key, **props)
        event(key, 'RELEASE')

    def vertex_count():
        obj = ctx.active_object
        return (len(bmesh.from_edit_mesh(obj.data).verts) if ctx.mode == 'EDIT_MESH' else
                len(obj.data.vertices))

    def search(tag, text, *, expected=None, cancel=False, capture=False, subdivide=False):
        start = len(calls)
        polls = len(blocked)
        mode, verts = ctx.mode, vertex_count()
        assert not win.modal_operators
        event('MOUSEMOVE', 'NOTHING')
        yield from wait(3)
        with override():
            assert bpy.ops.wm.search_operator('INVOKE_DEFAULT') == {'INTERFACE'}
        yield from wait(7)
        for char in text:
            # Send individual UTF-8 keystrokes, including punctuation. No shared clipboard.
            key = char.upper() if char.isascii() and char.isalpha() else 'SPACE' if char == ' ' else 'A'
            tap(key, unicode=char)
        yield from wait(7)
        assert len(calls) == start and vertex_count() == verts, 'Search executed before confirmation'
        if capture:
            with override():
                assert bpy.ops.screen.screenshot(filepath=str(root / (tag + '.png'))) == {'FINISHED'}
        tap('ESC' if cancel else 'RET')
        yield from wait(10)
        if expected is None and not subdivide and not cancel:
            # A search with no selectable result can leave the popup open.
            tap('ESC')
            yield from wait()
        delta = calls[start:]
        row = dict(test=tag, query=text, preset=wm.keyconfigs.active.name, mode=mode, calls=delta,
                   before=verts, after=vertex_count(), rejectedPolls=len(blocked) - polls)
        records.append(row)
        (root / 'search.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf8')
        print('API_SEARCH', json.dumps(row), flush=True)
        # A running Operator exposes its registered RNA identifier, even for Python classes.
        called = [[expected.replace('mesh.', 'MESH_OT_'), 'VIEW_3D', 'WINDOW', mode]] if expected else []
        assert delta == called, row
        assert not win.modal_operators and len(wm.windows) == 1 and ctx.mode == mode
        assert signature == (win.workspace.as_pointer(), area.as_pointer(), region.as_pointer())
        assert row['after'] == (26 if subdivide else verts), row
        if tag == 'poll':
            assert row['rejectedPolls'] > 0

    try:
        assert bpy.app.translations.pgettext_iface(label, 'Operator') == translated
        yield from switch(PRESET_NAME)
        assert ctx.mode == 'OBJECT' and vertex_count() == 8
        probe = 'mesh.tide_probe'
        yield from search('label-first', 'tide_probe', expected='mesh.tide_original', capture=True)
        yield from search('localized', '港校验', expected=probe, capture=True)
        yield from search('english', label, expected=probe, capture=True)
        yield from search('id', probe, expected=probe, capture=True)
        yield from search('rna', 'MESH_OT_tide_probe', expected=probe)
        yield from search('qualified', 'bpy.ops.mesh.tide_probe', expected=probe)
        yield from search('call', 'bpy.ops.mesh.tide_probe()', expected=probe, capture=True)
        yield from search('spaces', '  mesh.tide_probe(  )  ', expected=probe)
        yield from search('partial', 'mesh.tide_probe_ext', expected='mesh.tide_probe_extra')
        yield from search('punctuation', 'Nearby Lantern (.tide)', expected='mesh.tide_probe_extra')
        yield from search('cancel', probe, cancel=True)
        yield from search('poll', 'mesh.tide_blocked()', capture=True)
        yield from search('internal', 'mesh.tide_internal')
        yield from search('arguments', 'bpy.ops.mesh.tide_probe(anything=1)', capture=True)
        yield from search('statements', 'bpy.ops.mesh.tide_probe();bpy.ops.mesh.tide_probe()')
        yield from search('wrong-mode', 'bpy.ops.mesh.subdivide()', capture=True)
        with override():
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.ed.undo_push(message='API search fixture')
        yield from wait(8)
        yield from search('subdivide', 'bpy.ops.mesh.subdivide()', capture=True, subdivide=True)
        with override():
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait(10)
        assert vertex_count() == 8 and ctx.mode == 'EDIT_MESH'
        with override():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        yield from switch('Blender')
        yield from search('native-label', translated, expected=probe, capture=True)
        yield from search('native-api', 'bpy.ops.mesh.tide_probe()', capture=True)
        yield from search('native-english', label)
    finally:
        for cls in reversed(classes):
            bpy.utils.unregister_class(cls)
        bpy.app.translations.unregister(registry)
    print('AXISMELD_API_SEARCH_PASS', len(records), flush=True)


def run():
    import bpy
    assert os.environ.get('AXISMELD_TEST_DESKTOP')
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    steps = suite()

    def tick():
        try:
            next(steps)
            return .025
        except StopIteration:
            bpy.ops.wm.quit_blender()
        except Exception:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules:
        run()
    else:
        launch()
