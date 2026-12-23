# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run selected viewport cases sequentially on one private Windows desktop."""

import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import isolated_environment, run_private

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', nargs='+', required=True)
    args = parser.parse_args()
    if len(args.only) != len(set(args.only)):
        parser.error('Run each case once per session')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXM_R3_CASES'] = json.dumps(args.only)
    command = [str(args.blender.resolve(strict=True)), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-border', '--window-geometry', '30', '30', '1920', '1017',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    info = run_private(command, env, log, timeout=65 + 18 * len(args.only))
    (root / 'process.json').write_text(json.dumps(info, default=str, indent=2), encoding='utf8')
    text = log.read_text('utf8', errors='replace')
    print(text[-1450:])
    passed = [line[8:] for line in text.splitlines() if line.startswith('R3_PASS ')]
    print('Passed in order:', ', '.join(passed))
    assert info['foreground'] == info['returncode'] == 0 and info['samples'] > 0
    assert passed == args.only and text.rstrip().endswith('Blender quit')
    assert not any(key in text for key in ('Traceback', 'BLI_assert', 'ERROR runtime property',
                                          'Not freed memory blocks', 'RNA_def_', 'Error: Python:'))


assert __debug__
sys.path.insert(0, str(Path(__file__).resolve().parent))
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
from axismeld import hotbox_runtime
from axismeld_r3_camera_cases import cases as cameras
from axismeld_r3_curve_cases import cases as curves
from axismeld_r3_deform_cases import cases as deform
from axismeld_r3_file_cases import cases as files
from axismeld_r3_key_cases import cases as keys
from axismeld_r3_primitive_cases import cases as primitives
from axismeld_r3_lighting_cases import cases as lightings
from axismeld_r3_bone_cases import cases as bones
from axismeld_r3_display_cases import cases as displays
from axismeld_r3_navigation_cases import cases as navigation
from axismeld_r3_conversion_cases import cases as conversions
from axismeld_r3_option_cases import cases as options
from axismeld_r3_target_cases import cases as targets
from axismeld_r3_panel_cases import cases as panels
from axismeld_r4_uv_cases import cases as uv_cases
from axismeld_r4_channel_cases import cases as channel_cases
from axismeld_r4_layer_cases import cases as layer_cases
from axismeld_r4_filter_cases import cases as filter_cases
from axismeld_r4_floating_cases import cases as floating_cases
from axismeld_r4_virtual_cases import cases as virtual_cases
from axismeld_r4_workspace_cases import cases as workspace_cases
from axismeld_r4_shape_cases import cases as shape_cases
from axismeld_r5_panel_cases import cases as r5_panel
from axismeld_r5_animation_cases import cases as r5_animation
from axismeld_r5_model_cases import cases as r5_model
from axismeld_r5_display_cases import cases as r5_display
from axismeld_r5_pinned_cases import cases as r5_pinned
from axismeld_r5_key_cases import cases as r5_key
from axismeld_r5_layer_cases import cases as r5_layer
from axismeld_r6_shading_cases import cases as r6_shading
from axismeld_r6_channel_cases import cases as r6_channel
from axismeld_r6_control_cases import cases as r6_control
from axismeld_r6_sweep_cases import cases as r6_sweep
from axismeld_r6_layer_scroll_cases import cases as r6_layer_scroll
from axismeld_r6_relationship_cases import cases as r6_relationship
from axismeld_r6_workspace_remove_cases import cases as r6_workspace_remove
from axismeld_r6_home_cases import cases as r6_home
from axismeld_r7_view_state_cases import cases as r7_state
from axismeld_r7_hud_cases import cases as r7_hud
from axismeld_r7_readability_cases import cases as r7_read
from axismeld_r7_inputs_cases import cases as r7_inputs
from axismeld_r7_mesh_cases import cases as r7_mesh
from axismeld_r8_key_cases import cases as r8_keys
from axismeld_r8_workspace_cases import cases as r8_workspace
from axismeld_r8_handles_cases import cases as r8_handles
from axismeld_r8_curve_cases import cases as r8_curves
from axismeld_r9_row_cases import cases as r9_rows
from axismeld_r9_channel_preview_cases import cases as r9_preview
from axismeld_r9_pane_cases import cases as r9_pane
from axismeld_r9_model_cases import cases as r9_model
from axismeld_r10_channel_cases import cases as r10_channel
from axismeld_r10_frame_cases import cases as r10_frame
from axismeld_r10_keys_cases import cases as r10_keys
from axismeld_r10_brush_cases import cases as r10_brush
from axismeld_r11_layer_cases import cases as r11_layer
from axismeld_r11_window_cases import cases as r11_window
from axismeld_r11_mask_cases import cases as r11_mask
from axismeld_r11_model_cases import cases as r11_model
from axismeld_r12_multi_cases import cases as r12_multi
from axismeld_r12_work_cases import cases as r12_work
from axismeld_r12_show_cases import cases as r12_show
from axismeld_r12_model_cases import cases as r12_model
from axismeld_r13_divider_cases import cases as r13_divider
from axismeld_r13_anim_cases import cases as r13_anim
from axismeld_r13_work_cases import cases as r13_work
from axismeld_r13_model_cases import cases as r13_model
from axismeld_r14_work_cases import cases as r14_work
from axismeld_r14_mask_cases import cases as r14_mask
from axismeld_r14_model_cases import cases as r14_model
from axismeld_r15_layer_cases import cases as r15_layer
from axismeld_r15_channel_cases import cases as r15_channel
from axismeld_r15_keys_cases import cases as r15_keys
from axismeld_r15_model_cases import cases as r15_model
from axismeld_r16_edge_cases import cases as r16_edge
from axismeld_r16_channel_cases import cases as r16_channel
from axismeld_r16_model_cases import cases as r16_model
from axismeld_r16_keys_cases import cases as r16_keys
from axismeld_r17_status_cases import cases as r17_status
from axismeld_r17_tools_cases import cases as r17_tools
from axismeld_r17_layer_cases import cases as r17_layer
from axismeld_r18_gesture_cases import cases as r18_gesture
from axismeld_r18_layer_cases import cases as r18_layer
from axismeld_r18_feedback_cases import cases as r18_feedback
from axismeld_r18_model_cases import cases as r18_model
from axismeld_r875_entry_cases import cases as r875_entry
from axismeld_r913_shelf_cases import cases as r913_shelf
from axismeld_rc_layers_cases import cases as rc_layers
from axismeld_rc_multiview_cases import cases as rc_multiview
from axismeld_rc_surface_cases import cases as rc_surface
from axismeld_rc_name_cases import cases as rc_names
from axismeld_rc_shading_cases import cases as rc_shading
from axismeld_rc_material_search import cases as rc_material_search
from axismeld_rc_crease_search import cases as rc_crease_search
from axismeld_rc_camera_search import cases as rc_camera_search
from axismeld_rc_copy_rollback import cases as rc_rollback
from axismeld_rc_draft_cases import cases as rc_draft
from axismeld_rc_sculpt_cases import cases as rc_sculpt
from axismeld_rc_weld_cases import cases as rc_weld

ctx = bpy.context
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)


def wait(count):
    for _ in range(count):
        yield


def suite():
    tests = [*files(), *cameras(), *curves(), *deform(),
             *keys(), *primitives(), *lightings(), *bones(), *displays(),
             *navigation(), *conversions(), *options(), *targets(), *panels(), *uv_cases(),
             *virtual_cases(), *workspace_cases(), *shape_cases(), *channel_cases(),
             *filter_cases(), *floating_cases(), *layer_cases(),
             *r5_panel(), *r5_animation(), *r5_model(), *r5_display(),
             *r5_pinned(), *r5_key(), *r5_layer(), *r6_shading(), *r6_channel(),
             *r6_control(), *r6_sweep(), *r6_layer_scroll(), *r6_relationship(),
             *r6_workspace_remove(), *r6_home(), *r7_state(), *r7_hud(),
             *r7_read(), *r7_inputs(), *r7_mesh(), *r8_keys(), *r8_workspace(),
             *r8_handles(), *r8_curves(), *r9_rows(), *r9_preview(), *r9_pane(), *r9_model(),
             *r10_channel(), *r10_frame(), *r10_keys(), *r10_brush(),
             *r11_layer(), *r11_window(), *r11_mask(), *r11_model(),
             *r12_multi(), *r12_work(), *r12_show(), *r12_model(),
             *r13_divider(), *r13_anim(), *r13_work(), *r13_model(),
             *r14_work(), *r14_mask(), *r14_model(),
             *r15_layer(), *r15_channel(), *r15_keys(), *r15_model(),
             *r16_edge(), *r16_channel(), *r16_model(), *r16_keys(),
             *r17_status(), *r17_tools(), *r17_layer(), *r18_gesture(),
             *r18_layer(), *r18_feedback(), *r18_model(), *r875_entry(), *r913_shelf(),
             *rc_layers(), *rc_multiview(), *rc_surface(), *rc_names(), *rc_shading(),
             *rc_material_search(), *rc_crease_search(), *rc_camera_search(),
             *rc_rollback(), *rc_draft(), *rc_sculpt(), *rc_weld()]
    cases = dict(tests)
    selected = json.loads(os.environ['AXM_R3_CASES'])
    if len(cases) != len(tests):
        from collections import Counter
        raise AssertionError([k for k, count in Counter(k for k, _ in tests).items() if count > 1])
    assert set(selected) <= cases.keys(), set(selected) - cases.keys()
    ctx.preferences.view.show_tooltips = False
    ctx.preferences.view.language = 'en_US'
    win, = ctx.window_manager.windows
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(25)

    def loc():
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        return area, next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        area, region = loc()
        return ctx.temp_override(window=win, area=area, region=region)

    def mid():
        _, region = loc()
        return region.x + region.width // 2, region.y + region.height // 2

    def put(key, value='PRESS', pt=None, **kw):
        x, y = pt or mid()
        win.event_simulate(type=key, value=value, x=round(x), y=round(y), **kw)

    def tap(key, pt=None, count=5, **kw):
        pt = pt or mid()
        put('MOUSEMOVE', 'NOTHING', pt)
        yield from wait(3)
        put(key, 'PRESS', pt, **kw)
        yield from wait(3)
        put(key, 'RELEASE', pt, **kw)
        yield from wait(count)

    def dispatch(command):
        with view():
            return hotbox_runtime.dispatch(ctx, command)

    def log(*args):
        print(*args, flush=True)

    def grab(name):
        with view():
            bpy.ops.screen.screenshot(filepath=str(root / (name + '.png')))

    api = dict(view=view, tap=tap, put=put, wait=wait, log=log, dispatch=dispatch, grab=grab,
               win=win, mid=mid, loc=loc, root=root)
    put('MOUSEMOVE', 'NOTHING')
    yield from wait(5)
    for key in selected:
        log('R3_START', key)
        yield from cases[key](api)
        yield from wait(4)
        log('R3_PASS', key)


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
    bpy.ops.wm.quit_blender()


ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False
steps = suite()
bpy.app.timers.register(tick, first_interval=1)
