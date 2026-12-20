# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe radial dwell through the isolated GUI runner, without reading native menu state."""
import os
from pathlib import Path
import sys
import traceback

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import (
    menu_background_mask,
    observed_menu_rectangles,
    observed_radial_rectangles,
)

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT))
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.show_tooltips = False


def midpoint(rect):
    return (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2


def settle(count=6):
    for _ in range(count):
        yield


def suite():
    win = bpy.context.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from settle()
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    scale = bpy.context.preferences.system.ui_scale
    center = (region.x + region.width / 2, region.y + region.height / 2)
    position = list(center)
    slot = bpy.context.scene.transform_orientation_slots[1]
    slot.type = 'LOCAL'
    theme = bpy.context.preferences.themes[0].user_interface
    for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
        colors.inner = colors.inner_sel = (.8, .04, .65, 1)

    def event(kind, value='PRESS', point=None):
        if point is not None:
            position[:] = point
        win.event_simulate(type=kind, value=value, x=round(position[0]), y=round(position[1]))

    def modals():
        return [op.bl_idname for op in win.modal_operators]

    def tool():
        return bpy.context.workspace.tools.from_space_view3d_mode(bpy.context.mode).idname

    def scene():
        return (tuple(sorted(o.name for o in bpy.context.selected_objects)),
                tuple((o.name, tuple(tuple(row) for row in o.matrix_world))
                      for o in bpy.context.scene.objects))

    def observe(name, directions=('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')):
        path = ART / (name + '.png')
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.screenshot(filepath=str(path))
        picture = bpy.data.images.load(str(path), check_existing=False)
        try:
            width, height = picture.size
            pixels = np.asarray(picture.pixels[:], dtype=np.float32).reshape(height, width, 4)
        finally:
            bpy.data.images.remove(picture)
        ring = observed_radial_rectangles(pixels, scale, directions)
        # The W companion and its ordinary cascade each have many rows.
        # The Select child has just one row, never a full-height column.
        columns = observed_menu_rectangles(menu_background_mask(pixels), 60 * scale, 60 * scale)
        print(name, 'ring center', ring['center'], 'columns', columns, flush=True)
        return ring, columns

    def assert_armed(expected_tool='builtin.move'):
        assert modals() == ['VIEW3D_OT_axismeld_hotbox'], modals()
        assert scene() == initial and slot.type == 'LOCAL' and tool() == expected_tool, (slot.type, tool())

    initial = scene()
    event('MOUSEMOVE', 'NOTHING', center)
    event('W')
    yield from settle()
    event('LEFTMOUSE')
    yield from settle()
    root, columns = observe('01-move')
    assert_armed()
    assert len(columns) == 1, columns
    south = midpoint(root['rects']['S'])
    if os.environ['AXISMELD_TEST_SUITE'] == 'radial-dwell-release':
        # Return via the Symmetry ring's empty lower-left center margin.
        # The parent Object extension can appear underneath the pointer.
        for deliberate in (False, True):
            slot.type = 'GLOBAL'
            event('MOUSEMOVE', 'NOTHING', midpoint(root['rects']['N']))
            yield from settle(16)
            symmetry, _ = observe('symmetry-' + str(deliberate), ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W'))
            event('MOUSEMOVE', 'NOTHING', midpoint(symmetry['rects']['W']))
            yield from settle()
            west = symmetry['rects']['W']
            southwest = symmetry['rects']['SW']
            # Follow the visible gap even when the rows get more compact.
            assert west[1] - southwest[3] >= 3 * scale, (west, southwest)
            corner = (west[2] + 8 * scale, (west[1] + southwest[3]) / 2)
            event('MOUSEMOVE', 'NOTHING', corner)
            yield from settle()
            assert observe('returned-' + str(deliberate)) == (root, columns)
            if deliberate:
                event('MOUSEMOVE', 'NOTHING', midpoint(root['rects']['NW']))
            event('LEFTMOUSE', 'RELEASE')
            yield from settle()
            assert slot.type == ('LOCAL' if deliberate else 'GLOBAL'), (corner, deliberate, slot.type)
            assert scene() == initial and tool() == 'builtin.move'
            event('MOUSEMOVE', 'NOTHING', center)
            event('LEFTMOUSE')
            yield from settle()

        # The upper margin still hits Select. Its child opens at the dwell
        # point, and a stationary release must not choose a child action.
        # The lower margin belongs to the companion's occlusion corridor.
        assert initial[0], 'Clear Selection check needs an actual selected object'
        failures = []
        for case, dy in (('upper', 24), ('jitter', 24), ('lower', -22), ('clear', 24)):
            if case != 'upper':
                event('MOUSEMOVE', 'NOTHING', center)
                event('W')
                yield from settle()
                event('LEFTMOUSE')
                yield from settle()
            point = (south[0] - 31 * scale, south[1] + dy * scale)
            event('MOUSEMOVE', 'NOTHING', point)
            yield from settle(16)
            child, child_columns = observe('02-select-margin-' + case)
            if case == 'lower':
                assert (child, child_columns) == (root, columns), 'Companion corridor opened a radial menu'
            else:
                # This central fixture has room for the ring without edge fitting.
                posted = tuple(map(round, point))  # Same window coordinates as event_simulate.
                assert not child_columns and np.allclose(child['center'], posted, rtol=0, atol=2 * scale), (
                    'Expected a Select child at the dwell point', posted, child, child_columns)
            if case == 'jitter':
                # A duplicate motion or two pixels of noise must not choose Marquee.
                event('MOUSEMOVE', 'NOTHING', point)
                event('MOUSEMOVE', 'NOTHING', (point[0] + 2 * scale, point[1]))
                yield from settle(10)
            if case == 'clear':
                # Deliberate child motion must still enable an actual SW action.
                event('MOUSEMOVE', 'NOTHING', midpoint(child['rects']['SW']))
                yield from settle()
            before = (tool(), scene())
            assert before == ('builtin.move', initial)
            event('LEFTMOUSE', 'RELEASE')
            yield from settle()
            after = (tool(), scene())
            print('SELECT_RELEASE', case, position, 'before', before[0], before[1][0],
                  'after', after[0], after[1][0], flush=True)
            if case == 'clear':
                assert after == ('builtin.move', ((), initial[1])), 'Explicit SW action did not clear selection'
            elif after != before:
                failures.append(case)
            assert modals() == ['VIEW3D_OT_axismeld_hotbox'], modals()
            event('W', 'RELEASE')
            yield from settle()
            assert not modals(), modals()
        assert not failures, ('Stationary release executed an unchosen child command', failures)
        print('AXISMELD_RADIAL_DWELL_RELEASE_PASS', flush=True)
        return

    x0, y0, x1, y1 = columns[0]
    first_row = ((x0 + x1) / 2, y1 - 9 * scale)
    assert first_row[1] < south[1], (south, first_row)

    # Queue both real motion events before yielding. A screenshot between
    # motions would stall Blender's event loop and turn crossing into a dwell.
    event('MOUSEMOVE', 'NOTHING', south)
    event('MOUSEMOVE', 'NOTHING', first_row)
    yield from settle(16)
    crossed, cascade = observe('02-crossed-to-selection-constraints')
    assert crossed == root and len(cascade) == 2 and columns[0] in cascade, (
        'Fast crossing opened Select or blocked the ordinary cascade', crossed, cascade)
    assert_armed()
    event('MOUSEMOVE', 'NOTHING', center)
    event('LEFTMOUSE', 'RELEASE')
    yield from settle()
    assert_armed()
    print('PASS fast crossing kept W root and opened Selection Constraints', flush=True)

    # Release on the parent before the timer can fire. Repost immediately
    # under the original W, then wait long enough to expose stale timers.
    event('LEFTMOUSE')
    yield from settle()
    event('MOUSEMOVE', 'NOTHING', south)
    event('LEFTMOUSE', 'RELEASE')
    event('MOUSEMOVE', 'NOTHING', center)
    event('LEFTMOUSE')
    yield from settle(16)
    assert observe('03-early-release-repost') == (root, columns)
    assert_armed()
    print('PASS early LMB release and held W repost remained at the root', flush=True)

    # No new pointer event may be necessary to open Select. Leave time for
    # multiple deadlines so an unintended second opening is also visible.
    event('MOUSEMOVE', 'NOTHING', south)
    yield from settle(20)
    child, child_columns = observe('04-stationary-select')
    assert not child_columns and np.allclose(child['center'], south, atol=2 * scale), (
        'Stationary Select did not open exactly one child ring', child, child_columns)
    assert_armed()
    event('MOUSEMOVE', 'NOTHING', midpoint(child['rects']['NW']))
    event('LEFTMOUSE', 'RELEASE')
    yield from settle()
    assert_armed('builtin.select_box')
    event('W', 'RELEASE')
    yield from settle()
    assert not modals() and scene() == initial and tool() == 'builtin.select_box', (modals(), tool())
    print('PASS stationary Select opened and its Marquee command executed', flush=True)
    print('AXISMELD_RADIAL_DWELL_EVENTS_PASS', flush=True)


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
