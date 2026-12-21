# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Child for run_private with --factory-startup --enable-event-simulate at 1600 x 950.

Verify descriptions requested by actual hovers. Inspect the six tooltip screenshots
for the native heading and layout, which are outside the Python callback.
"""
import os
from pathlib import Path
import traceback

import bpy
import numpy as np
from axismeld import shelf_config
from bl_ui import space_axismeld_layout as layout, space_axismeld_shelf as shelf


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


def targets(win, tools):
    # Same 1x button and separator metrics as axismeld_toolbox_events.mode_rows.
    buttons = layout.TOOLBOX.split()
    x, top = tools.x + tools.width // 2, tools.y + tools.height
    recent = top - (22 + buttons.index('|') * 31 + 11)
    offset = 22 + (len(buttons) - buttons.count('|') + 1) * 31 + (buttons.count('|') + 1) * 11
    _, rows, current, stamp = layout._mode_tools(layout._source(bpy.context))
    assert stamp and current == TOOL, current
    for row in rows:
        if row and row[0].idname == TOOL:
            assert top - offset > tools.y
            return {'extrude': (x, top - offset), 'recent': (x, recent), 'shelf': (56, win.height - 96)}
        offset += 31 if row else 5
    raise AssertionError('Extrude Region missing from edit-mode toolbox')


def hover(win, observed, role, point, language):
    tag = language + '-' + role
    x, y = point
    expected = {'extrude': (TOOL, '', -1), 'recent': ('', TOOL, -1), 'shelf': ('', '', 0)}[role]
    for _ in range(2):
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
        if matches and np.count_nonzero(changed) > 100:
            break
    else:
        raise AssertionError(('Missing visible tooltip', tag, expected, observed))
    zh = language == 'zh_HANS'
    name = bpy.app.translations.pgettext_iface('Extrude Region')
    title = {'extrude': name, 'recent': ('最近工具 · ' if zh else 'Recent Tool · ') + name,
             'shelf': 'My Extrude\nPersonal note\n' + ('挤出' if zh else 'Extrude')}[role]
    text = matches[-1]
    assert text.startswith(title + '\n'), (tag, title, text)
    assert ('双击' if zh else 'Double-click') in text, text
    assert ('Ctrl+Shift+右键' if zh else 'Ctrl+Shift+RMB') in text, text
    assert 'Maya Shelf' not in text, text


def suite():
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
            assert bpy.ops.axismeld.maya_layout() == {'FINISHED'}
    yield from wait(20)
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    tools, = (r for a in win.global_areas if a.type == 'TOPBAR' for r in a.regions if r.type == 'TOOLS')
    with ctx.temp_override(window=win, area=area, region=area.axismeld_active_view_region):
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.wm.tool_set_by_id(name=TOOL) == {'FINISHED'}
    yield from wait(12)
    assert ctx.mode == 'EDIT_MESH' and layout.is_maya(ctx)
    operator = layout.AXISMELD_OT_shelf_action
    descriptor = vars(operator)['description']
    describe = operator.description
    observed = []

    @classmethod
    def traced(cls, context, properties):
        text = describe(context, properties)
        observed.append(((properties.toolbox_id, properties.recent, properties.axismeld_shelf_index), text))
        return text

    pages, tab = shelf.pages(), shelf.active(ctx)
    original = pages[tab]
    try:
        operator.description = traced
        pages[tab] = [shelf_config.appearance('extrude_region', label='My Extrude', tip='Personal note')]
        for language in ('en_US', 'zh_HANS'):
            prefs.view.language = language
            prefs.view.use_translate_interface = prefs.view.use_translate_tooltips = True
            for bar in win.global_areas:
                bar.tag_redraw()
            yield from wait(15)
            for role, point in targets(win, tools).items():
                yield from hover(win, observed, role, point, language)
        assert operator.bl_label == '' and bpy.ops.axismeld.shelf_action.get_rna_type().name != 'Maya Shelf'
    finally:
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
