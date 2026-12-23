# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare shelf slots across modes before invoking a disposable CAD line tool."""
import os
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace

import bpy
from axismeld import cad_commands
from bl_ui import space_axismeld_layout as ui, space_axismeld_shelf as shelf, space_axismeld_cad as cad

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import shot, wait

assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and __debug__


class Probe:
    """Read button arguments without altering the registered shelf or user configuration."""

    def row(self, **kwargs):
        return self

    def context_string_set(self, name, value):
        if name == 'axismeld_help':
            self.help = value

    def operator(self, name, **kwargs):
        assert name == 'wm.axismeld_shelf_action'
        self.appearance = kwargs['text'], kwargs.get('icon'), kwargs.get('icon_value')
        self.props = SimpleNamespace()
        return self.props


def suite():
    ctx = bpy.context
    win = ctx.window
    assert win.workspace.get('axismeld_maya_layout')
    assert ctx.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    view = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in view.regions if r.type == 'WINDOW')
    override = dict(window=win, area=view, region=region)
    cube = next(o for o in win.scene.objects if o.type == 'MESH')
    assert shelf.pages() == shelf._DEFAULTS

    def tab(name):
        ctx.window_manager.axismeld_shelf = name
        shelf._redraw(ctx)
        yield from wait(10)

    def capture(name):
        shot(win, name)
        slots, disabled, actions = [], [], {}
        with ctx.temp_override(**override):
            source = SimpleNamespace(**vars(ui._source(ctx)), tool_cache={})
            assert source.area == view and not cad.active(ctx)
            for index, key in enumerate(shelf.pages()[shelf.active(ctx)]):
                if key == '|':
                    continue
                cell = Probe()
                ui._button(cell, ctx, source, key, index=index)
                assert cell.props.axismeld_shelf_index == index and cell.props.axismeld_shelf_key == key
                if key in ui._TOOLS:
                    assert cell.appearance[2], (key, cell.appearance)
                if not cell.enabled:
                    disabled.append(key)
                    assert cell.props.axismeld_shelf_unavailable in cell.help
                slots.append((index, key, cell.appearance))
                if key in cad_commands.ITEMS:
                    actions[key] = vars(cell.props)
                if key == 'bevel':
                    style = dict(icon='MESH_CUBE', tip='Stored tip', label='Stored bevel')
                    cell = Probe()
                    ui._button(cell, ctx, source, key, index=index, appearance=style, shelf_view='BOTH')
                    assert cell.appearance == ('Stored bevel', 'MESH_CUBE', None)
        print('SHELF_SLOTS', name, slots, disabled, flush=True)
        return slots, disabled, actions

    yield from tab('Poly Modeling')
    with ctx.temp_override(**override):
        bpy.ops.object.select_all(action='DESELECT')
        win.view_layer.objects.active = cube
        cube.select_set(True)
    yield from wait()
    baseline, disabled, _ = capture('selected')
    assert 'bevel' not in disabled
    cube.select_set(False)
    win.view_layer.objects.active = None
    yield from wait()
    slots, disabled, _ = capture('unselected')
    assert slots == baseline and 'bevel' in disabled
    cube.select_set(True)
    win.view_layer.objects.active = cube
    with ctx.temp_override(**override):
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    for index, mode in enumerate(('VERT', 'EDGE', 'FACE')):
        with ctx.temp_override(**override):
            target = tuple(i == index for i in range(3))
            # MESH_OT_select_mode cancels an already active singleton mode.
            if tuple(ctx.tool_settings.mesh_select_mode) != target:
                assert bpy.ops.mesh.select_mode(type=mode) == {'FINISHED'}
            assert tuple(ctx.tool_settings.mesh_select_mode) == target
        yield from wait()
        assert capture(mode)[0] == baseline
    with ctx.temp_override(**override):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from tab('Surfaces')
    _, disabled, surfaces = capture('surfaces')
    assert 'cad_thicken' in disabled and 'cad_loft' not in disabled
    yield from tab('Curves')
    _, disabled, curves = capture('curves')
    assert 'cad_join_curves' in disabled and 'cad_draw_line' not in disabled
    assert set(surfaces) == set(cad_commands.DEFAULT_SURFACES) - {'|'}
    assert set(curves) == set(cad_commands.DEFAULT_CURVES) - {'|'}
    assert len(surfaces) == 12 and len(curves) == 11
    with ctx.temp_override(**override):
        # Wrong page, stale viewport and slot mismatch must never reach a CAD tool.
        action = bpy.ops.wm.axismeld_shelf_action
        line = curves['cad_draw_line']
        assert action(**surfaces['cad_loft']) == {'CANCELLED'}
        assert action(**dict(line, axismeld_handoff_source='stale')) == {'CANCELLED'}
        assert action(**dict(line, axismeld_shelf_index=0)) == {'CANCELLED'}
        assert not cad.active(ctx)
        assert action(**line) == {'FINISHED'} and cad.active(ctx)
    yield from wait()
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='ESC', value=value, x=region.x + region.width // 2, y=region.y + region.height // 2)
        yield from wait()
    print('AXISMELD_SHELF_FIXED_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
