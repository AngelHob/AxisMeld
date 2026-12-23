# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory-window checks for workspace/menu translations and native editor access."""
import json
import os
from pathlib import Path
import sys
import traceback

import blf
import bpy
import imbuf
import numpy as np

from axismeld import menubar_actions, menubar_runtime, translations_maya
from axismeld.translations import iface, tip
from bl_ui import space_axismeld_menubar as ui

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.show_tooltips = False
REPORT = {'workspaces': {}, 'editors': {}, 'nativeMenus': [], 'manualResultsChanged': False}
PHASE = os.environ.get('AXISMELD_UI_PHASE', 'all')
START = os.environ.get('AXISMELD_UI_START', '')
assert PHASE in {'all', 'editors', 'headers', 'hooks'}
assert not START or PHASE == 'editors'
REPORT.update(phase=PHASE, start=START, headers={})


def settle(count=8):
    for _ in range(count):
        yield


def pixels(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = image.size
        return np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
    finally:
        bpy.data.images.remove(image)


def screenshot(win, name):
    path = ART / (name + '.png')
    with bpy.context.temp_override(window=win):
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    return pixels(path)


def locate(rgb, label, x0=0, y0=0):
    """Match a complete independently rendered caption, never a saved coordinate."""
    style = bpy.context.preferences
    scale = style.system.ui_scale
    blf.size(0, style.ui_styles[0].widget.points * scale)
    blf.position(0, 4, 10 * scale, 0)
    blf.color(0, 1, 1, 1, 1)
    canvas = imbuf.new((int(480 * scale), int(40 * scale)))
    with blf.bind_imbuf(0, canvas):
        blf.draw_buffer(0, label)
    path = ROOT / 'caption.png'
    imbuf.write(canvas, filepath=str(path))
    canvas.free()
    alpha = pixels(path)[:, :, 3] > .35
    ys, xs = np.nonzero(alpha)
    glyph = alpha[ys.min():ys.max()+1, xs.min():xs.max()+1]
    gh, gw = glyph.shape
    best = (0., 0, 0)
    for level in (.18, .12, .3):
        ink = np.min(rgb[:, :, :3], axis=2) > level
        h, w = ink.shape
        shape = (h + gh - 1, w + gw - 1)
        correlation = np.fft.rfft2(ink, shape) * np.fft.rfft2(glyph[::-1, ::-1], shape)
        hits = np.fft.irfft2(correlation, shape)[gh-1:h, gw-1:w]
        total = np.pad(ink.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        counts = total[gh:, gw:] - total[:-gh, gw:] - total[gh:, :-gw] + total[:-gh, :-gw]
        scores = 2 * hits / (counts + np.count_nonzero(glyph))
        y, x = np.unravel_index(np.argmax(scores), scores.shape)
        best = max(best, (float(scores[y, x]), int(x), int(y)))
        if best[0] > .75:
            break
    score, x, y = best
    assert score > .75, ('Missing or clipped label', label, score)
    return x0 + x + gw // 2, y0 + y + gh // 2


def layout(win):
    return [(a.type, a.ui_type, a.show_menus,
             getattr(a.spaces.active, 'show_region_toolbar', None),
             getattr(a.spaces.active, 'show_region_tool_header', None),
             getattr(a.spaces.active, 'show_region_ui', None),
             getattr(a.spaces.active, 'context', None),
             [r.type for r in a.regions]) for a in win.screen.areas]


def compare_workspaces(win):
    original = win.workspace
    workspaces = tuple(bpy.data.workspaces)
    for keyconfig in ('Blender', 'AxisMeld_Maya_2026'):
        preset = next(Path(p) / (keyconfig + '.py') for p in bpy.utils.preset_paths('keyconfig')
                      if (Path(p) / (keyconfig + '.py')).exists())
        assert bpy.utils.keyconfig_set(str(preset))
        yield from settle()
        assert bpy.context.window_manager.keyconfigs.active.name == keyconfig
        editors = [item.identifier for item in bpy.types.Area.bl_rna.properties['type'].enum_items]
        if keyconfig == 'Blender':
            REPORT['editorTypes'] = editors
        else:
            assert editors == REPORT['editorTypes']
        assert set(bpy.data.workspaces) == set(workspaces)
        for workspace in workspaces:
            win.workspace = workspace
            yield from settle(6)
            assert win.workspace == workspace
            tool = workspace.tools.from_space_view3d_mode('OBJECT', create=False)
            current = {'areas': layout(win), 'objectTool': tool.idname if tool else None}
            if keyconfig == 'Blender':
                REPORT['workspaces'][workspace.name] = current
            else:
                before = REPORT['workspaces'][workspace.name]
                assert current == before, (workspace.name, before, current)
        win.workspace = original
        yield from settle()
    print('WORKSPACE_LAYOUTS', list(REPORT['workspaces']), 'EDITOR_TYPES', REPORT['editorTypes'], flush=True)


def editor_windows(win, area, region, press):
    from axismeld import window_node_choice, window_node_groups
    wm = bpy.context.window_manager
    targets = {k for k in menubar_actions.ACTIONS if k.startswith(('editor.', 'properties.'))}
    hints = {}
    for node in ui._NODES.values():
        key = node.get('action_key')
        if node.get('kind') != 'action' or key not in targets:
            continue
        hint = ui._ACTION_HINTS.get(key) or node.get('reason')
        if key not in ui._ACTION_HINTS:
            assert hint == menubar_actions.ACTIONS[key]['reason'], (key, hint)
        assert hint and tip(hint, 'Operator') != hint, key
        hints[key] = tip(hint, 'Operator')
    assert targets == hints.keys(), targets - hints.keys()
    REPORT['actionHints'] = hints
    expected = {'editor.' + key: (kind, subtype) for key, (_, kind, subtype, _) in menubar_actions._EDITORS.items()}
    expected.update({
        'editor.assets': ('FILE_BROWSER', 'ASSETS'), 'editor.trax': ('NLA_EDITOR', None),
        'editor.sequencer': ('SEQUENCE_EDITOR', None), 'editor.viewport': ('VIEW_3D', None),
        'editor.shape': ('DOPESHEET_EDITOR', 'SHAPEKEY'), 'editor.nodes': expected['editor.compositor'],
        **{key: ('NODE_EDITOR', kind) for key, (kind, _) in window_node_groups.GROUPS.items()},
    })
    assert set(expected) == {k for k in targets if k.startswith('editor.')}
    keys = sorted(expected, key=lambda k: (k in window_node_groups.GROUPS, k == 'editor.nodes', k))
    if START:
        keys = keys[keys.index(START):]
    for key in keys:
        before = layout(win)
        previous = {w.as_pointer() for w in wm.windows}
        group = None
        with bpy.context.temp_override(window=win, area=area, region=region):
            token = menubar_runtime.source_token(bpy.context)
            if key == 'editor.shape':
                assert not menubar_runtime.available(bpy.context, 'action', key, token)[0]
                bpy.context.active_object.shape_key_add(name='Basis')
            elif key in window_node_groups.GROUPS:
                group = bpy.data.node_groups.new('TestGroup', expected[key][1])
                if group.bl_idname == 'GeometryNodeTree':
                    group.is_modifier = True
            allowed, reason = menubar_runtime.available(bpy.context, 'action', key, token)
            assert allowed, (key, reason)
            result = menubar_runtime.run(bpy.context, 'action', key, token)
            assert result == ({'INTERFACE'} if group else {'FINISHED'}), (key, result)
        yield from settle()
        if key == 'editor.nodes':
            yield from press('ESC')
            assert {w.as_pointer() for w in wm.windows} == previous
            with bpy.context.temp_override(window=win, area=area, region=region):
                origin = window_node_choice._origin(bpy.context)
                assert origin and bpy.ops.screen.axismeld_window_node_choice(
                    'EXEC_DEFAULT', False, origin=origin, target='editor.compositor') == {'FINISHED'}
            yield from settle()
        elif group:
            # A search pop-up can open without an active row. Navigate to its
            # only result without a pointer move clearing the keyboard highlight.
            for button in ('DOWN_ARROW', 'RET'):
                for value in ('PRESS', 'RELEASE'):
                    win.event_simulate(type=button, value=value, x=region.x + region.width // 2,
                                       y=region.y + region.height // 2)
                    yield from settle(3)
                screenshot(win, key + '-' + button)
            yield from settle()
        child, = (w for w in wm.windows if w.as_pointer() not in previous)
        editor, = child.screen.areas
        kind, subtype = expected[key]
        actual = editor.spaces.active.mode if key == 'editor.shape' else editor.ui_type
        assert editor.type == kind and (not subtype or actual == subtype), (key, editor.type, actual)
        if group:
            assert editor.spaces.active.pin and editor.spaces.active.node_tree == group, key
        record = [editor.type, actual, hints[key]]
        with bpy.context.temp_override(window=child):
            assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from settle()
        assert {w.as_pointer() for w in wm.windows} == previous
        assert before == layout(win), key
        REPORT['editors'][key] = record
        print('EDITOR_WINDOW', key, record, flush=True)


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    wm = bpy.context.window_manager
    win, = wm.windows
    prefs = bpy.context.preferences.view
    prefs.language = 'en_US'
    yield from settle()
    if PHASE == 'all':
        yield from compare_workspaces(win)
    else:
        preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                      if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
        assert bpy.utils.keyconfig_set(str(preset))
        yield from settle()
        assert wm.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    header = next(r for r in area.regions if r.type == 'HEADER')
    center = (region.x + region.width // 2, region.y + region.height // 2)

    def event(kind, value, point):
        win.event_simulate(type=kind, value=value, x=point[0], y=point[1])

    def press(key, point=center):
        event('MOUSEMOVE', 'NOTHING', point)
        yield from settle(2)
        event(key, 'PRESS', point)
        yield from settle(2)
        event(key, 'RELEASE', point)
        yield from settle()

    if PHASE == 'all':
        for lang, interface, hints in (('zh_HANS', False, True), ('zh_HANS', True, False),
                                       ('en_US', True, True), ('zh_HANS', True, True)):
            prefs.language = lang
            prefs.use_translate_interface = interface
            prefs.use_translate_tooltips = hints
            yield from settle()
            for source, text in translations_maya.WORKSPACE_LABELS.items():
                expected = text if interface and lang == 'zh_HANS' else source
                assert iface(source, translations_maya.WORKSPACE_CONTEXT) == expected, (source, lang)
            for source in (*ui._SET_HINTS.values(), *ui._ACTION_HINTS.values()):
                assert (tip(source, 'Operator') != source) == (hints and lang == 'zh_HANS'), source
        REPORT['workspaceTerms'] = len(translations_maya.WORKSPACE_LABELS)
        REPORT['hints'] = len(ui._SET_HINTS) + len(ui._ACTION_HINTS)
        assert iface('Replace Action...', 'Operator') == '替换动作…'
    else:
        prefs.language = 'zh_HANS'
        prefs.use_translate_interface = prefs.use_translate_tooltips = True
        yield from settle()
    if PHASE in {'all', 'editors'}:
        yield from editor_windows(win, area, region, press)
        if PHASE == 'editors':
            return
    if PHASE in {'all', 'headers'}:
        data = layout(win)
        for key, role, caption in [('F2', 'MODELING', '曲面'), ('F3', 'RIGGING', '控制'),
                                   ('F6', 'RENDERING', '立体'), ('F4', 'ANIMATION', '关键帧')]:
            yield from press(key)
            assert wm.axismeld_viewport_menus == role and layout(win) == data
            screen = screenshot(win, key)
            strip = screen[header.y:header.y+header.height, header.x:header.x+header.width]
            locate(strip, caption)
            REPORT['headers'][key] = [role, caption]
            print('HEADER', key, caption, flush=True)
        if PHASE == 'headers':
            return
    else:
        yield from press('F4')
        assert wm.axismeld_viewport_menus == 'ANIMATION'

    for mode, title, label, host in (
            ('OBJECT', '关键帧', '动画（Blender）', 'VIEW3D_MT_object_animation'),
            ('POSE', '关键帧', '动画（Blender）', 'VIEW3D_MT_object_animation'),
            ('POSE', '可视化', '运动路径（Blender）', 'VIEW3D_MT_pose_motion')):
        if mode == 'POSE' and win.view_layer.objects.active.mode != 'POSE':
            with bpy.context.temp_override(window=win, area=area, region=region):
                assert bpy.ops.object.armature_add() == {'FINISHED'}
                assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
            yield from settle()
        observed = []

        def appended(self, context):
            observed.append((context.area.type, context.mode))
            self.layout.label(text='Native menu extension')

        menu = getattr(bpy.types, host)
        menu.append(appended)
        try:
            tag = mode + '-' + host
            screen = screenshot(win, tag + '-before')
            strip = screen[header.y:header.y+header.height, header.x:header.x+header.width]
            point = locate(strip, title, header.x, header.y)
            yield from press('LEFTMOUSE', point)
            popup = screenshot(win, tag + '-menu')
            changed = np.max(np.abs(screen[:, :, :3] - popup[:, :, :3]), axis=2) > .004
            ys, xs = np.nonzero(changed)
            left, bottom = int(xs.min()), int(ys.min())
            point = locate(popup[bottom:ys.max()+1, left:xs.max()+1], label, left, bottom)
            event('MOUSEMOVE', 'NOTHING', point)
            yield from settle(22)
            screenshot(win, tag + '-native')
            assert ('VIEW_3D', mode) in observed, (host, observed)
            REPORT['nativeMenus'].append([mode, host])
            print('NATIVE_SUBMENU', host, mode, flush=True)
        finally:
            menu.remove(appended)
        for _ in range(3):
            event('ESC', 'PRESS', point)
            event('ESC', 'RELEASE', point)
            yield from settle(3)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        REPORT['passed'] = True
        marker = '' if PHASE == 'all' else '_' + PHASE.upper()
        print('AXISMELD_UNIFIED_UI' + marker + '_PASS', flush=True)
    except BaseException:
        REPORT['passed'] = False
        traceback.print_exc()
    (ART / 'unified-ui.json').write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding='utf-8')
    if not REPORT['passed']:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=1)
