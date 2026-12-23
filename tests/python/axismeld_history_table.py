# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the object context modifier table on a private Windows desktop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    assert __debug__ and sys.platform == 'win32'
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    exe, script = args.blender.resolve(strict=True), Path(__file__).resolve()
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    command = [str(exe), '--offline-mode', '--disable-autoexec', '--factory-startup',
               '--window-border', '--window-geometry', '20', '20', '1440', '900',
               '--enable-event-simulate', '--python-exit-code', '1', '--python', str(script)]
    binary, source = digest(exe), digest(script)
    log = root / 'events.log'
    result = run_private(command, isolated_environment(root), log, timeout=90)
    data = log.read_bytes()
    passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'HISTORY_TABLE_OK' in data and data.rstrip().endswith(b'Blender quit')
              and not any(k in data for k in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks',
                                              b'could not register', b'reserved for internal use'))
              and all((root / (name + '.png')).is_file() for name in ('cancel', 'confirm', 'closed'))
              and (binary, source) == (digest(exe), digest(script)))
    result.update(passed=passed, binary=binary, script=source)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    raise SystemExit(0 if passed else 1)


def wait(n=10):
    for _ in range(n):
        yield


def scenario(root):
    import bpy
    ctx = bpy.context
    win, = ctx.window_manager.windows
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(24)
    from axismeld import context_history_table as table, context_hotbox, hotbox_runtime
    prop = bpy.ops.object.axismeld_modifier_table.get_rna_type().properties['modifier_rows']
    assert prop.type == 'COLLECTION' and prop.fixed_type.identifier == table.AXISMELD_PG_history_item.bl_rna.identifier
    key = context_hotbox.COMPONENT_MENU_COMMANDS['context.component_menu.inputs.all']
    assert key == 'context.modifier_input_table'
    print('HISTORY_REGISTERED', key, prop.fixed_type.identifier, flush=True)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width//2, region.y + region.height//2

    def view():
        return ctx.temp_override(window=win, area=area, region=region)

    def state():
        with view():
            obj = ctx.active_object
            assert obj.name == 'Cube' and ctx.selected_objects == [obj] and ctx.mode == 'OBJECT'
            return [(m.name, m.show_viewport, m.show_render) for m in obj.modifiers]

    def tap(kind, ctrl=False):
        for val in ('PRESS', 'RELEASE'):
            win.event_simulate(type=kind, value=val, x=x, y=y, ctrl=ctrl)
            yield from wait(5)

    def shot(label):
        assert bpy.ops.screen.screenshot(filepath=str(root / (label + '.png'))) == {'FINISHED'}

    with view():
        cube = ctx.active_object
        assert cube.name == 'Cube' and not cube.modifiers
        cube.modifiers.new('First', 'BEVEL')
        cube.modifiers.new('Second', 'TRIANGULATE')
        ctx.view_layer.update()
        assert bpy.ops.ed.undo_push(message='Before modifier table') == {'FINISHED'}
    initial = [('First', True, True), ('Second', True, True)]
    assert state() == initial
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from wait()
    invoke = table.OBJECT_OT_axismeld_modifier_table.invoke.__code__
    draw = table.AXISMELD_UL_history_items.draw_item.__code__
    execute = table.OBJECT_OT_axismeld_modifier_table.execute.__code__
    for label in ('cancel', 'confirm'):
        rendered, opened, commits = set(), [], []

        def observe(frame, event, result):
            if event != 'return':
                return
            if frame.f_code is invoke and result == {'RUNNING_MODAL'}:
                op = frame.f_locals['self']
                opened.append([(r.name, r.original, r.enabled, r.writable) for r in op.modifier_rows])
                # Only change the actual popup's private draft, never retain its RNA across events.
                if label == 'confirm':
                    op.modifier_rows[1].enabled = False
            elif frame.f_code is draw:
                item = frame.f_locals['item']
                rendered.add(item.name)
            elif frame.f_code is execute:
                commits.append(sorted(result) if result else [])

        previous = sys.getprofile()
        sys.setprofile(observe)
        try:
            with view():
                assert hotbox_runtime.dispatch(ctx, key) == {'RUNNING_MODAL'}
            yield from wait()
            shot(label)
            print('HISTORY_DIALOG', label, opened, sorted(rendered), flush=True)
            assert len(opened) == 1 and len(opened[0]) == 2
            assert all(row[1:] == (True, True, True) for row in opened[0])
            assert [r[0].split()[-1] for r in opened[0]] == ['First', 'Second']
            assert rendered == {r[0] for r in opened[0]} and state() == initial
            yield from tap('ESC' if label == 'cancel' else 'RET')
        finally:
            sys.setprofile(previous)
        print('HISTORY_CLOSED', label, commits, state(), flush=True)
        assert not win.modal_operators
        if label == 'cancel':
            assert not commits and state() == initial
            shot('closed')
        else:
            assert commits == [['FINISHED']] and state() == [initial[0], ('Second', False, True)]
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x+8, y=y)
    yield from wait(4)
    yield from tap('Z', ctrl=True)
    yield from wait()
    assert state() == initial and not win.modal_operators


def start():
    import bpy
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
    assert not bpy.data.filepath
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    steps = scenario(root)

    def tick():
        try:
            next(steps)
            return .025
        except StopIteration:
            print('HISTORY_TABLE_OK', flush=True)
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except BaseException:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    start() if 'bpy' in sys.modules else launch()
