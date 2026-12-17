# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check Maya Outliner display presets against a real, isolated Blender window."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    program = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-border', '--window-geometry', '70', '70', '1440', '900',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    result = run_private(cmd, isolated_environment(root), log, timeout=120)
    data = log.read_bytes()
    result['passed'] = (not result['returncode'] and not result['foreground'] and
                        b'AXISMELD_OUTLINER_FLOW_PASS' in data and b'Traceback' not in data and
                        all((root / (lang + '.png')).is_file() for lang in ('en_US', 'zh_HANS')))
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from bl_ui import space_outliner as ui

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve() == ROOT / 'user/config'
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False


def state():
    return (C.view_layer.objects.active.name,
            sorted((o.name, o.select_get(), o.hide_get(), o.parent.name if o.parent else None,
                    tuple(c.name for c in o.users_collection), tuple(s.name for s in o.material_slots),
                    tuple(tuple(row) for row in o.matrix_world)) for o in C.scene.objects))


def suite():
    window = C.window_manager.windows[0]
    assert window.workspace.get('axismeld_maya_layout')
    area = next(a for a in window.screen.areas if a.type == 'OUTLINER')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    space = area.spaces.active
    op = bpy.ops.outliner.axismeld_display

    def override():
        return C.temp_override(window=window, area=area, region=region)

    def event(key, value):
        window.event_simulate(type=key, value=value, x=region.x + region.width // 2, y=region.y + region.height // 2)

    space.display_mode = 'SCENES'
    with override():
        assert not op.poll()
    space.display_mode = 'VIEW_LAYER'
    space.use_sync_select = False
    space.filter_text = 'Cube'
    space.filter_state = 'VISIBLE'
    space.filter_invert = True
    space.use_filter_object_camera = False
    space.use_filter_object_data = False
    space.use_filter_object_materials = True
    space.use_filter_children = False
    space.use_filter_object = False
    before = state()
    with override():
        assert op.poll()
        assert op(preset='HIERARCHY') == {'FINISHED'}
        assert space.use_filter_object and space.use_filter_children
        assert not space.use_filter_collection and not space.use_filter_object_content
        assert space.filter_state == 'VISIBLE' and space.filter_invert
        assert op(preset='SELECTED') == {'FINISHED'}
        assert space.filter_state == 'SELECTED' and not space.filter_invert
        assert not space.use_filter_collection
    yield
    with override():
        assert op(preset='COLLECTIONS') == {'FINISHED'}
        assert space.use_filter_collection and space.use_filter_object_content
        assert space.filter_state == 'SELECTED'
        assert op(preset='ALL') == {'FINISHED'}
        assert space.filter_state == 'ALL' and not space.filter_invert
        assert not space.use_filter_object_data and space.use_filter_object_materials
        assert not space.use_sync_select and not space.use_filter_object_camera and space.filter_text == 'Cube'
    assert state() == before
    space.filter_text = ''
    space.use_sync_select = True
    event('MOUSEMOVE', 'NOTHING')
    yield
    yield
    with override():
        assert bpy.ops.outliner.show_active() == {'FINISHED'}
    print('OUTLINER_CASE presets and show_active', flush=True)

    drawn = []
    original = ui._draw_maya_display

    def record(layout, context):
        original(layout, context)
        drawn.append(context.preferences.view.language)

    ui._draw_maya_display = record
    try:
        for lang in ('en_US', 'zh_HANS'):
            C.preferences.view.language = lang
            C.preferences.view.use_translate_interface = True
            yield
            with override():
                assert bpy.ops.wm.call_menu(name='OUTLINER_MT_context_menu_view') in ({'INTERFACE'}, {'FINISHED'})
            yield
            yield
            assert lang in drawn, drawn
            with C.temp_override(window=window):
                assert bpy.ops.screen.screenshot(filepath=str(ROOT / (lang + '.png'))) == {'FINISHED'}
            event('ESC', 'PRESS')
            event('ESC', 'RELEASE')
            yield
            yield
            print('OUTLINER_CASE menu', lang, flush=True)
    finally:
        ui._draw_maya_display = original
    assert state() == before


steps = suite()


def tick():
    try:
        next(steps)
        return .1
    except StopIteration:
        print('AXISMELD_OUTLINER_FLOW_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.8)
