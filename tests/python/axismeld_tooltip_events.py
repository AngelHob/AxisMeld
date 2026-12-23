# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Child for run_private with --factory-startup --enable-event-simulate at 1600 x 950.

Verify descriptions requested by actual hovers. Inspect the tooltip screenshots
for the native heading and layout, which are outside the Python callback.
"""
import os
from pathlib import Path
import sys
import traceback

import bpy
import numpy as np
from axismeld import shelf_config
from bl_ui import space_axismeld_layout as layout, space_axismeld_shelf as shelf
from bl_ui import space_axismeld_status_snap as snap, space_axismeld_view as view


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve()
ART.mkdir(parents=True, exist_ok=True)
TOOL = 'builtin.extrude_region'


def wait(count):
    for _ in range(count):
        yield


def shot(win, tag):
    path = ART / ('tooltip-' + tag + '.png')
    with bpy.context.temp_override(window=win):
        assert bpy.ops.screen.screenshot('EXEC_DEFAULT', False, filepath=str(path)) == {'FINISHED'}
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = image.size
        data = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(data)
        return data.reshape(height, width, 4)[:, :, :3]
    finally:
        bpy.data.images.remove(image)


def locate(before, after, tag, regions):
    # Screen screenshots and simulated input both use bottom-left coordinates.
    diff = np.max(np.abs(after - before), axis=2) > .01
    mask = np.zeros_like(diff)
    for region in regions:
        mask[region.y:region.y + region.height, region.x:region.x + region.width] = True
    y, x = np.nonzero(diff & mask)
    assert len(x) > 15, ('No button change', tag, len(x))
    bounds = (int(x.min()), int(x.max()), int(y.min()), int(y.max()))
    print('BUTTON', tag, bounds, flush=True)
    assert np.ptp(x) <= 32 and np.ptp(y) <= 32, ('Ambiguous button', tag, bounds)
    return (bounds[0] + bounds[1]) // 2, (bounds[2] + bounds[3]) // 2


def park(win, area):
    region = area.axismeld_active_view_region
    point = (region.x + region.width // 4, region.y + region.height // 2)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=point[0], y=point[1])
    yield from wait(8)
    return point


def header_hover(win, area, observed, language, role):
    tag = language + '-' + role
    headers = [r for r in area.regions if r.type in {'HEADER', 'TOOL_HEADER'}]
    yield from park(win, area)
    disabled = True
    original = view.isolate

    labels = {}

    class Probe:
        def __init__(self, cell):
            self.operator = cell.operator
            self.cell = cell

        def context_string_set(self, name, value):
            labels[name] = value
            self.cell.context_string_set(name, value)

    def mark(cell, context, *, icon_only=False):
        if icon_only and context.area == area:
            cell.enabled = False
            cell = Probe(cell)
        original(cell, context, icon_only=icon_only)

    # Only legacy operator properties use a test fixture. Their former
    # dynamic Tool Box rows no longer exist on the fixed bar.
    def fixture(self, context):
        if context.area != area:
            return
        row = self.layout.row(align=True)
        row.enabled = not disabled
        if role == 'extrude':
            layout._mode_button(row, item, current, stamp)
        else:
            op = row.operator('wm.axismeld_shelf_action', text='', icon='TIME')
            op.recent = TOOL
            op.axismeld_toolbox_button = True

    header = bpy.types.VIEW3D_HT_header
    if role == 'isolate':
        view.isolate = mark
    else:
        source = layout._source(bpy.context)
        items, _, current, stamp = layout._mode_tools(source)
        item = layout._recent_item(source, remember=True, items=items)
        assert stamp and current == TOOL and item and item.idname == TOOL, current
        header.prepend(fixture)
    try:
        area.tag_redraw()
        yield from wait(8)
        before = shot(win, tag + '-disabled')
        if role == 'isolate':
            expected = '独立显示' if language == 'zh_HANS' else 'Isolate Select'
            assert labels.get('axismeld_help') == expected + ' (Ctrl+1)', labels
            assert labels.get('axismeld_isolate_tip'), labels
            print('ISOLATE', language, labels, flush=True)
        disabled = False
        view.isolate = original
        area.tag_redraw()
        yield from wait(8)
        point = locate(before, shot(win, tag + '-enabled'), tag, headers)
        yield from hover(win, observed, role, point, language)
    finally:
        view.isolate = original
        if role != 'isolate':
            header.remove(fixture)
        area.tag_redraw()


def grid_hover(win, area, observed, language):
    # Open the production compact chooser twice at the same pointer position.
    # Substitute one icon for the location probe, then restore before hovering.
    tag = language + '-grid'
    original = snap._TARGETS['GRID']
    region = area.axismeld_active_view_region
    x, y = yield from park(win, area)
    for probe in (True, False):
        try:
            if probe:
                snap._TARGETS['GRID'] = (*original[:3], 'X', original[4])
            with bpy.context.temp_override(window=win, area=area, region=region):
                assert bpy.ops.wm.call_panel(name='VIEW3D_PT_snapping', keep_open=True) == {'INTERFACE'}
            yield from wait(10)
            if probe:
                before = shot(win, tag + '-probe')
            else:
                point = locate(before, shot(win, tag + '-panel'), tag, [region])
                yield from hover(win, observed, 'grid', point, language)
        finally:
            snap._TARGETS['GRID'] = original
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type='ESC', value=value, x=x, y=y)
        yield from wait(8)


def hover(win, observed, role, point, language):
    tag = language + '-' + role
    x, y = point
    expected = {'extrude': (TOOL, '', -1), 'recent': ('', TOOL, -1), 'shelf': ('', '', 0),
                'isolate': None, 'grid': 'GRID'}[role]
    for _ in range(2):
        if role == 'grid':
            # Enter the popover gradually before dwelling on the icon.
            for offset in (64, 55, 47, 37, 28, 19, 13):
                win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x + offset, y=y)
                yield from wait(1)
        else:
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x + 50, y=y)
        yield from wait(6)
        observed.clear()
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x - 2, y=y)
        yield from wait(4)
        before = shot(win, tag + '-before')
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x + 2, y=y)
        yield from wait(45)
        after = shot(win, tag)
        print('TOOLTIP', tag, point, observed, flush=True)
        matches = [text for identity, text in observed if identity == expected]
        changed = np.max(np.abs(after - before), axis=2) > .004
        changed[max(0, y - 19):y + 20, max(0, x - 19):x + 20] = False
        # Fading gizmo highlights change hundreds of pixels even when no
        # tooltip is drawn. Require newly lit glyphs on the dark factory UI.
        glyphs = changed & (after.min(axis=2) > .23) & ((after - before).min(axis=2) > .08)
        ys, xs = np.nonzero(glyphs)
        if ((matches or role == 'isolate') and np.count_nonzero(changed) > 100 and
                len(xs) > 100 and np.ptp(xs) > 55 and np.ptp(ys) > 12):
            break
    else:
        raise AssertionError(('Missing visible tooltip', tag, expected, observed))
    zh = language == 'zh_HANS'
    if role == 'isolate':
        # Native localview has no Python description hook. Keep its real
        # on-screen tooltip for review alongside the localized title contract.
        return
    if role == 'grid':
        title = '吸附到栅格 · X' if zh else 'Snap to Grid · X'
        assert matches[-1].startswith(title + '\n'), (tag, matches)
        assert 'Viewport Snapping' not in matches[-1], matches
        return
    name = bpy.app.translations.pgettext_iface('Extrude Region')
    title = {'extrude': name, 'recent': ('最近工具 · ' if zh else 'Recent Tool · ') + name,
             'shelf': 'My Extrude\nPersonal note\n' + ('挤出' if zh else 'Extrude')}[role]
    text = matches[-1]
    assert text.startswith(title + '\n'), (tag, title, text)
    assert ('双击' if zh else 'Double-click') in text, text
    assert ('Ctrl+Shift+右键' if zh else 'Ctrl+Shift+RMB') in text, text
    assert 'Maya Shelf' not in text, text


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    ctx = bpy.context
    win, prefs = ctx.window, ctx.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = True
    prefs.view.language = 'en_US'
    assert prefs.system.ui_scale == 1
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        with ctx.temp_override(window=win):
            assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(20)
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    with ctx.temp_override(window=win, area=area, region=area.axismeld_active_view_region):
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.wm.tool_set_by_id(name=TOOL) == {'FINISHED'}
    yield from wait(12)
    assert ctx.mode == 'EDIT_MESH' and layout.is_maya(ctx)
    operator = layout.WM_OT_axismeld_shelf_action
    descriptor = vars(operator)['description']
    describe = operator.description
    observed = []

    @classmethod
    def traced(cls, context, properties):
        text = describe(context, properties)
        observed.append(((properties.toolbox_id, properties.recent, properties.axismeld_shelf_index), text))
        return text

    grid = snap.VIEW3D_OT_axismeld_status_snap
    grid_descriptor = vars(grid)['description']
    grid_describe = grid.description

    @classmethod
    def traced_grid(cls, context, properties):
        text = grid_describe(context, properties)
        observed.append((properties.target, text))
        return text

    pages, tab = shelf.pages(), shelf.active(ctx)
    original = pages[tab]
    try:
        operator.description = traced
        grid.description = traced_grid
        pages[tab] = [shelf_config.appearance('extrude_region', label='My Extrude', tip='Personal note')]
        for language in ('en_US', 'zh_HANS'):
            prefs.view.language = language
            prefs.view.use_translate_interface = prefs.view.use_translate_tooltips = True
            for bar in win.global_areas:
                bar.tag_redraw()
            yield from wait(15)
            yield from header_hover(win, area, observed, language, 'isolate')
            yield from grid_hover(win, area, observed, language)
            yield from hover(win, observed, 'shelf', (56, win.height - 96), language)
            for role in ('extrude', 'recent'):
                yield from header_hover(win, area, observed, language, role)
        assert operator.bl_label == '' and bpy.ops.wm.axismeld_shelf_action.get_rna_type().name != 'Maya Shelf'
    finally:
        grid.description = grid_descriptor
        operator.description = descriptor
        pages[tab] = original


steps = suite()


def tick():
    try:
        next(steps)
    except StopIteration:
        print('AXISMELD_TOOLTIP_EVENTS_PASS', flush=True)
        bpy.ops.wm.quit_blender()
        return None
    except Exception:
        traceback.print_exc()
        os._exit(1)
    return .025


bpy.app.timers.register(tick, first_interval=1.0)
