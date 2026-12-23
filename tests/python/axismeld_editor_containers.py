# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native editor selector, tabs and optional header tear-off in a disposable Maya window.

Run with --factory-startup --window-geometry 100 100 1600 950 --enable-event-simulate.
AXISMELD_EDITOR_FLOAT=only runs the header drag alone, 1 runs it after the tab cases.
For independent tear-off cases select viewport, outliner, tool, group or timeline instead.
Use controls with an 1840 px wide window at 100% UI scale for alignment and popovers.
Use channel-edit for the floating Channel Box editor actions and source recovery.
Use persist to round-trip the workspace and reopen the native project.
Use references to round-trip a reference editor next to an ordinary Outliner.
Use tool-selector to choose Data > Tool Settings and exercise independent editor histories.
Use tool-boundaries for native area copying, maximize/restore and legacy duplicate Tool tabs.
"""

import os
from pathlib import Path
import sys
import traceback

import blf
import bpy
import imbuf
import numpy as np
from bl_ui import space_axismeld_workspaces as ws

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve()
FLOAT = os.environ.get('AXISMELD_EDITOR_FLOAT', '0')
TEAR_OFF = {'outliner', 'tool', 'group', 'timeline'}
assert FLOAT in {'0', '1', 'only', 'viewport', 'controls', 'persist', 'channel-edit',
                 'references', 'duplicate-page', 'tool-selector', 'tool-boundaries'} | TEAR_OFF
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
ART.mkdir(parents=True, exist_ok=True)
LOG = ART / 'editor-containers.log'


def log(*args):
    print(*args, flush=True)
    with LOG.open('a', encoding='utf8') as stream:
        print(*args, file=stream)


def wait(count=6):
    for _ in range(count):
        yield


def pixels(path):
    picture = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = picture.size
        data = np.empty(width * height * 4, dtype=np.float32)
        picture.pixels.foreach_get(data)
        return data.reshape(height, width, 4)
    finally:
        bpy.data.images.remove(picture)


def shot(win, tag):
    path = ART / ('containers-' + tag + '.png')
    with bpy.context.temp_override(window=win):
        assert bpy.ops.screen.screenshot('EXEC_DEFAULT', False, filepath=str(path)) == {'FINISHED'}
    return pixels(path)


def locate(before, after, title, *, heading=None):
    """Match complete BLF captions as in unified_ui_events, restricted to the newly opened menu."""
    prefs = bpy.context.preferences
    scale = prefs.system.ui_scale
    blf.size(0, prefs.ui_styles[0].widget.points * scale)
    blf.position(0, 4, 10 * scale, 0)
    blf.color(0, 1, 1, 1, 1)
    canvas = imbuf.new((int(420 * scale), int(40 * scale)))
    with blf.bind_imbuf(0, canvas):
        blf.draw_buffer(0, title)
    path = ROOT / 'editor-caption.png'
    imbuf.write(canvas, filepath=str(path))
    canvas.free()
    mask = pixels(path)[:, :, 3] > .35
    ys, xs = np.nonzero(mask)
    glyph = mask[ys.min():ys.max()+1, xs.min():xs.max()+1]
    gh, gw = glyph.shape
    diff = np.max(np.abs(after[:, :, :3] - before[:, :, :3]), axis=2) > .012
    if heading is not None:
        # Search only the rows below the actual Data caption, excluding adjacent columns.
        x, y = heading
        diff[y:] = False
        diff[:, :max(0, x - scaled(18))] = False
        diff[:, x + scaled(130):] = False
    ys, xs = np.nonzero(diff)
    assert len(xs) > 500, ('No menu opened', title, len(xs))
    left, bottom = int(xs.min()), int(ys.min())
    gray = after[bottom:ys.max()+1, left:xs.max()+1, :3].min(axis=2)
    changed = diff[bottom:ys.max()+1, left:xs.max()+1]
    h, w = gray.shape
    assert h >= gh and w >= gw, (title, gray.shape, glyph.shape)
    shape = h + gh - 1, w + gw - 1
    pattern = np.fft.rfft2(glyph[::-1, ::-1], s=shape, axes=(0, 1))
    best = (0., 0, 0)
    # Selected editors have white text on blue, requiring a higher ink threshold.
    for threshold in (.18, .12, .25, .35, .45, .55, .08, .055):
        ink = gray > threshold
        hits = np.fft.irfft2(np.fft.rfft2(ink, s=shape, axes=(0, 1)) * pattern,
                             s=shape, axes=(0, 1))[gh-1:h, gw-1:w]
        total = np.pad(ink.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        counts = total[gh:, gw:] - total[:-gh, gw:] - total[gh:, :-gw] + total[:-gh, :-gw]
        scores = 2 * hits / (counts + np.count_nonzero(glyph))
        y, x = np.unravel_index(np.argmax(scores), scores.shape)
        if changed[y:y+gh, x:x+gw].mean() > .12:
            best = max(best, (float(scores[y, x]), int(x), int(y)))
        if best[0] > .75:
            break
    score, x, y = best
    point = left + x + gw // 2, bottom + y + gh // 2
    log('CAPTION', title, score, point)
    assert score > .75, ('Missing menu item', title, score)
    return point


def event(win, point, kind='MOUSEMOVE', value='NOTHING', **modifiers):
    win.event_simulate(type=kind, value=value, x=point[0], y=point[1], **modifiers)
    yield from wait(3)


def click(win, point, button='LEFTMOUSE'):
    yield from event(win, point)
    yield from event(win, point, button, 'PRESS')
    yield from event(win, point, button, 'RELEASE')
    yield from wait(8)


def wheel(win, point, up=False, **modifiers):
    yield from event(win, point)
    yield from event(win, point, 'WHEELUPMOUSE' if up else 'WHEELDOWNMOUSE', 'PRESS', **modifiers)
    yield from wait(8)


def region(area, name):
    return next(r for r in area.regions if r.type == name and r.width > 1 and r.height > 1)


def center(r):
    return r.x + r.width // 2, r.y + r.height // 2


def scaled(value):
    return round(value * bpy.context.preferences.system.ui_scale)


def strip(area, offset=38):
    return area.x + scaled(offset), area.y + area.height - scaled(9)


def selector(area):
    kind = 'TOOL_HEADER' if area.type == 'VIEW_3D' and area.spaces.active.show_region_tool_header else 'HEADER'
    header = region(area, kind)
    if area.type == 'OUTLINER' and header.height >= scaled(35):
        return header.x + scaled(16), header.y + 3 * header.height // 4
    return header.x + scaled(16), center(header)[1]


def choose(win, area, label, tag, *, native=False, column=()):
    point = selector(area)
    log('SELECTOR', point, area.type, area.axismeld_container, label)
    yield from event(win, point)
    before = shot(win, tag + '-before')
    yield from click(win, point, 'LEFTMOUSE' if native else 'RIGHTMOUSE')
    opened = shot(win, tag + '-popup')
    if column:
        heading = locate(before, opened, column[0])
        positions = {column[0]: heading}
        positions.update((title, locate(before, opened, title, heading=heading)) for title in column[1:])
        points = list(positions.values())
        assert points[0][1] > points[1][1], positions
        assert all(scaled(17) <= a[1] - b[1] <= scaled(27) and abs(a[0] - b[0]) < scaled(32)
                   for a, b in zip(points[1:], points[2:])), positions
        log('EDITOR_COLUMN', positions)
        target = positions[label]
    else:
        target = locate(before, opened, label)
    yield from click(win, target)
    yield from wait(8)


def capture(win, area):
    with bpy.context.temp_override(window=win, area=area, region=region(area, 'WINDOW')):
        screen = ws._capture_screen(bpy.context, win)
    index = list(win.screen.areas).index(area)
    record = screen['areas'][index]
    assert len(screen['areas']) == len(win.screen.areas)
    assert len(record['spaces']) == len(area.spaces)
    order = sorted((p['rank'], p['type'], s.as_pointer()) for p, s in zip(record['spaces'], area.spaces)
                   if p.get('rank'))
    log('CAPTURE', area.type, area.axismeld_container, record.get('container'), order)
    assert [t[0] for t in order] == list(range(1, len(order) + 1))
    return record.get('container', 0), order


def tabs(win, main, outline):
    def gap():
        top = max(r.y + r.height for r in main.regions
                  if r.type in {'HEADER', 'TOOL_HEADER'} and r.height > 1)
        return main.y + main.height - top

    def active():
        return main.spaces.active.as_pointer()

    assert main.axismeld_container == 'NATIVE' and outline.axismeld_container == 'TAB'
    assert win.global_areas and all(a.axismeld_container == 'FIXED' for a in win.global_areas)
    first = active()
    main.spaces.active.lens = 61.0
    baseline = gap()
    assert abs(baseline) <= 2, baseline
    _, order = capture(win, main)
    assert not order
    # The layout lock must block creation without invalidating the underlying editor.
    win.workspace['axismeld_layout_locked'] = 1
    try:
        with bpy.context.temp_override(window=win, area=main, region=region(main, 'WINDOW')):
            op = bpy.ops.screen.axismeld_dock
            assert not op.poll() or op(action='USE_TABS') == {'CANCELLED'}
        yield from wait()
        assert main.axismeld_container == 'NATIVE' and active() == first
    finally:
        win.workspace['axismeld_layout_locked'] = 0
    yield from wait()
    yield from choose(win, main, 'Use Tab Container', '01-tabs')
    assert main.axismeld_container == 'TAB' and active() == first
    assert gap() >= scaled(10), gap()
    assert capture(win, main) == (2, [])
    shot(win, '02-single-tab')
    yield from choose(win, main, 'New Editor Tab', '03-add')
    assert main.type == 'VIEW_3D' and main.axismeld_container == 'TAB' and active() != first
    _, pair = capture(win, main)
    assert len(pair) == 2 and {p[2] for p in pair} == {first, active()}
    yield from choose(win, main, 'Text Editor', '04-editor', native=True)
    assert main.type == 'TEXT_EDITOR' and main.axismeld_container == 'TAB'
    text = active()
    main.spaces.active.show_line_numbers = False
    _, original = capture(win, main)
    assert [(t[1], t[2]) for t in original] == [('VIEW_3D', first), ('TEXT_EDITOR', text)]
    shot(win, '05-text')
    yield from click(win, strip(main))
    assert active() == first and main.spaces.active.lens == 61.0
    yield from click(win, strip(main, 127))
    assert active() == text and not main.spaces.active.show_line_numbers
    yield from wheel(win, strip(main), up=True)
    assert active() == first
    yield from wheel(win, strip(main), shift=True)
    assert active() == first
    yield from wheel(win, center(region(main, 'WINDOW')))
    assert active() == first and capture(win, main)[1] == original
    yield from wheel(win, strip(main), up=True)
    assert active() == text
    yield from wheel(win, strip(main))
    assert active() == first
    yield from choose(win, main, 'Use Single Editor', '06-single')
    assert main.axismeld_container == 'NATIVE' and active() == first and gap() == baseline
    assert capture(win, main) == (1, original)
    shot(win, '07-native-history')
    yield from choose(win, main, 'Use Tab Container', '08-restore')
    assert gap() >= scaled(10) and active() == first and capture(win, main) == (2, original)
    yield from wheel(win, strip(main))
    assert active() == text and not main.spaces.active.show_line_numbers
    yield from wheel(win, strip(main), up=True)
    assert active() == first and main.spaces.active.lens == 61.0
    shot(win, '09-restored')
    # A two-tab cycle cannot reveal a reversed wheel mapping. Insert a third editor
    # after the first and check the complete forward and backward sequences, including wrap.
    yield from choose(win, main, 'New Editor Tab', '09b-third')
    third = active()
    assert main.type == 'VIEW_3D' and third not in {first, text}
    main.spaces.active.lens = 78.0
    _, triple = capture(win, main)
    assert [p[2] for p in triple] == [first, third, text], triple
    for up, sequence in ((False, (text, first, third)), (True, (first, text, third))):
        for expected in sequence:
            yield from wheel(win, strip(main), up=up)
            assert active() == expected, (up, expected, active())
            assert main.axismeld_container == 'TAB'
    assert main.spaces.active.lens == 78.0 and capture(win, main)[1] == triple
    yield from click(win, strip(main))
    assert active() == first and main.spaces.active.lens == 61.0
    shot(win, '09c-three-tabs')
    # Outliner and Tool Settings retain their owner, filter and source viewport.
    outline.spaces.active.filter_text = 'Cube'
    saved = outline.spaces.active.as_pointer()
    yield from wait()
    yield from wheel(win, strip(outline))
    assert outline.type == 'VIEW_3D' and not outline.axismeld_active_view_region
    panel = region(outline, 'UI')
    with bpy.context.temp_override(window=win, area=outline, region=panel):
        assert outline.axismeld_tool_source() == main
    shot(win, '10-tool')
    yield from wheel(win, center(panel))
    assert outline.type == 'VIEW_3D' and outline.axismeld_container == 'TAB'
    yield from wheel(win, strip(outline), up=True)
    assert outline.type == 'OUTLINER' and outline.spaces.active.as_pointer() == saved
    assert outline.spaces.active.filter_text == 'Cube' and active() == first
    shot(win, '11-outliner')


def duplicate_page(win):
    ctx = bpy.context

    def inspect(stage):
        screen = ws._capture_screen(ctx, win)
        pages, = (a['spaces'] for a in screen['areas'] if any(p['type'] == 'OUTLINER' for p in a['spaces']))
        tool, = (p for p in pages if p['type'] == 'VIEW_3D' and p['rank'] == 2)
        log('DUPLICATE_PAGE', stage, tool.get('sidebar'), tool.get('detached'))
        assert tool.get('sidebar') == 'Tool' and tool.get('detached')

    inspect('original')
    origin = win.workspace
    with ctx.temp_override(window=win):
        assert bpy.ops.workspace.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from wait(20)
    assert win.workspace != origin
    inspect('copy')
    outline, = (a for a in win.screen.areas if a.type == 'OUTLINER')
    with ctx.temp_override(window=win, area=outline, region=region(outline, 'WINDOW')):
        assert bpy.ops.screen.axismeld_dock(action='SELECT', index=2) == {'FINISHED'}
    yield from wait()
    assert outline.type == 'VIEW_3D' and not outline.axismeld_active_view_region
    inspect('active')


def references(win, main):
    from axismeld import workspace_exchange as exchange
    from axismeld.menubar_actions import focus_outliner
    ctx = bpy.context
    extra, = (a for a in win.screen.areas if a.ui_type == 'TIMELINE')
    extra.type = 'OUTLINER'
    yield from wait()
    space = extra.spaces.active
    space.display_mode = 'LIBRARIES'
    space.filter_id_type = 'LIBRARY'
    space.use_filter_id_type = True
    # Mix all three optional fields in one document. Neither the reference
    # editor nor the Common visibility setting may inherit object filtering.
    filters = dict(use_filter_object=True, use_filter_children=False, use_filter_collection=True,
                   use_filter_object_content=True)
    assert set(filters) == exchange.OUTLINER_FILTERS
    outliner, = (a.spaces.active for a in win.screen.areas if a.type == 'OUTLINER' and a != extra)
    for key, value in filters.items():
        setattr(outliner, key, value)
    props, = (a.spaces.active for a in win.screen.areas if a.type == 'PROPERTIES')
    props.show_properties_common = False
    yield from wait()

    def verify(stage):
        spaces = [a.spaces.active for a in win.screen.areas if a.type == 'OUTLINER']
        log('REFERENCES', stage, [(s.display_mode, s.use_filter_id_type, s.filter_id_type) for s in spaces])
        assert sorted(s.display_mode for s in spaces) == ['LIBRARIES', 'VIEW_LAYER']
        ref, = (s for s in spaces if s.display_mode == 'LIBRARIES')
        assert ref.use_filter_id_type and ref.filter_id_type == 'LIBRARY'
        regular, = (s for s in spaces if s.display_mode == 'VIEW_LAYER')
        assert {k: getattr(regular, k) for k in filters} == filters
        properties, = (a.spaces.active for a in win.screen.areas if a.type == 'PROPERTIES')
        assert not properties.show_properties_common
        captured = ws._capture_screen(ctx, win)
        exchange._screen(captured)
        pages = [p for area in captured['areas'] for p in area['spaces']]
        ref_page, = (p for p in pages if p.get('reference_editor'))
        ordinary, = (p for p in pages if p['type'] == 'OUTLINER' and p is not ref_page)
        assert not exchange.OUTLINER_FILTERS.intersection(ref_page)
        assert {k: ordinary[k] for k in filters} == filters
        prop_page, = (p for p in pages if p['type'] == 'PROPERTIES')
        assert prop_page['common_visible'] is False
        log('PAGES', stage, filters, ref_page['reference_editor'], prop_page['common_visible'])
        view, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
        with ctx.temp_override(window=win, area=view, region=region(view, 'WINDOW')):
            for libraries in (False, True):
                assert focus_outliner(libraries=libraries) == {'FINISHED'}

    verify('original')
    with ctx.temp_override(window=win, area=main, region=region(main, 'WINDOW')):
        saved = ws._capture(ctx, win)
        exchange._screen(saved['main'])
        layout = ws._restore(ctx, saved, 'Reference QA')
    yield from wait(35)
    assert win.workspace == layout
    verify('workspace')


def persist(win, main, outline):
    """Capture and rebuild the layout, then save and reopen with native window UI."""
    from bl_ui import space_axismeld_channel_host as host
    from axismeld import workspace_exchange as exchange
    ctx = bpy.context
    props, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
    timeline, = (a for a in win.screen.areas if a.ui_type == 'TIMELINE')
    with ctx.temp_override(window=win, area=timeline):
        assert bpy.ops.screen.axismeld_dock(action='USE_TABS') == {'FINISHED'}
    with ctx.temp_override(window=win, area=outline):
        assert bpy.ops.screen.axismeld_dock(action='USE_NATIVE') == {'FINISHED'}
    yield from wait()
    yield from choose(win, props, 'Float Editor', 'save-float')
    yield from wait(12)

    def verify(owner, stage):
        control, = (a for a in owner.screen.areas if a.ui_type == 'TIMELINE')
        tree, = (a for a in owner.screen.areas if a.type == 'OUTLINER')
        view, = (a for a in owner.screen.areas if a.type == 'VIEW_3D')
        log('PERSIST', stage, [(a.type, a.axismeld_container, len(a.spaces)) for a in owner.screen.areas])
        assert control.axismeld_container == 'TAB' and len(control.spaces) == 1
        assert tree.axismeld_container == 'NATIVE' and len(tree.spaces) >= 2
        assert view.axismeld_container == 'NATIVE'
        child, = [w for w in ctx.window_manager.windows if w.parent == owner]
        editor, = child.screen.areas
        assert editor.type == 'PROPERTIES'
        with ctx.temp_override(window=child, area=editor, region=region(editor, 'WINDOW')):
            log('COMMON_SOURCE', stage, editor.spaces.active.context, host.source_area(ctx) == view)
            assert host.is_common(editor) and host.source_area(ctx) == view, stage
        if stage != 'original':
            record = ws._capture_screen(ctx, child)['areas'][0]['spaces'][0]
            sizes = record.get('common_layer_split'), record.get('common_modifier_split')
            log('COMMON_SPLITS', stage, sizes)
            assert sizes == (2385, 6200), stage
        shot(child, 'save-' + stage)
        return child

    verify(win, 'original')
    with ctx.temp_override(window=win, area=main, region=region(main, 'WINDOW')):
        saved = ws._capture(ctx, win)
        page = saved['windows'][0]['screen']['areas'][0]['spaces'][0]
        assert page['common_page'] and page['properties_visible_tabs'] > 32767
        page.update(common_layer_split=2385, common_modifier_split=6200)
        exchange._screen(saved['main'])
        exchange._screen(saved['windows'][0]['screen'])
        layout = ws._restore(ctx, saved, 'Container QA')
    yield from wait(35)
    assert win.workspace == layout
    verify(win, 'workspace')
    path = ROOT / 'container.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    yield from wait(4)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from wait(30)
    parent, = (w for w in ctx.window_manager.windows if not w.parent)
    verify(parent, 'reopened')


def viewport_controls(win, area):
    """Wide window: check native alignment and operate the buttons at their drawn positions."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_menu_palette_events import find, escape
    header = region(area, 'HEADER')
    menus = region(area, 'TOOL_HEADER')
    assert header.width >= scaled(1200), header.width
    space = area.spaces.active
    right, y = header.x + header.width, center(header)[1]
    middle = header.x + header.width // 2
    frame = shot(win, 'layout-wide')[:, :, :3].min(axis=2)

    def title(reg, text, left=None):
        left = reg.x if left is None else left
        crop = frame[reg.y:reg.y+reg.height, left:reg.x+reg.width]
        return find(crop, text, left, reg.y)[0]

    order = []
    for text in ('Object Mode', 'View', 'Select', 'Add', 'Object', 'Shading'):
        # "Object" is also part of the selector label. Match each title in reading order.
        order.append(title(menus, text, order[-1] if order else None))
    assert order == sorted(set(order)), order
    label = title(header, 'Global')
    # Two native spacers center transforms until the right group needs that space.
    # The preview stays after transforms with its full text, before visibility.
    preview = title(header, 'Viewport Default')
    # Grid, curve and vertex now sit next to the native magnet in this group.
    snap_targets_width = 3 * 20
    half_extra = snap_targets_width // 2
    available_center = min(middle, preview - scaled(350 + half_extra))
    log('ALIGN', header.width, middle, label, preview, right, order)
    assert abs(label + scaled(73 + half_extra) - available_center) < scaled(20)
    assert label + scaled(395 + snap_targets_width) < preview < right - scaled(305)
    for name, dx, owner, prop in (
            ('gizmo', 234, space, 'show_gizmo'),
            ('overlay', 190, space.overlay, 'show_overlays'),
            ('xray', 145, space.shading, 'show_xray'),
            ('wire overlay', 120, space.overlay, 'show_wireframes')):
        initial = getattr(owner, prop)
        point = right - scaled(dx), y
        yield from click(win, point)
        assert getattr(owner, prop) != initial, (name, point)
        assert space.shading.type == 'SOLID', (name, 'changed shading')
        yield from click(win, point)
        assert getattr(owner, prop) == initial
        log('TOGGLE', name, point)
    for mode, dx in (('WIREFRAME', 95), ('SOLID', 77)):
        yield from click(win, (right - scaled(dx), y))
        assert space.shading.type == mode
    for name, dx in (('visibility', 263), ('gizmos', 214), ('overlays', 170), ('shading', 18)):
        point = right - scaled(dx), y
        yield from click(win, point)
        popup = shot(win, 'controls-' + name)[:, :, :3].min(axis=2)
        changed = int((np.abs(popup[y-370:y-20, right-430:right] -
                              frame[y-370:y-20, right-430:right]) > .06).sum())
        log('POPOVER', name, point, changed)
        assert changed > 1800
        yield from escape(win)


def viewport(win, main):
    """Mode dropdown, unadorned header, float, move in place and dock beside Outliner."""
    ctx = bpy.context
    windows = ctx.window_manager.windows
    space = main.spaces.active
    identity = space.as_pointer()
    space.lens = 63.0
    obj = win.view_layer.objects.active
    assert obj.mode == 'OBJECT'

    def verify(area, kind='TOOL_HEADER'):
        head = region(area, kind)
        assert area.axismeld_container == 'NATIVE'
        assert abs(head.x - area.x) <= 2 and abs(head.y + head.height - area.y - area.height) <= 2
        assert head.width >= area.width - 2
        assert area.spaces.active.as_pointer() == identity and space.lens == 63.0
        return head

    def drag(owner, area, end):
        head = verify(area)
        start = head.x + head.width - scaled(60), center(head)[1]
        log('VIEW_DRAG', start, end, owner.x, owner.y, head.width)
        yield from event(owner, start)
        yield from event(owner, start, 'LEFTMOUSE', 'PRESS')
        yield from event(owner, ((start[0]+end[0])//2, (start[1]+end[1])//2))
        assert any(op.bl_idname == 'SCREEN_OT_axismeld_dock' for op in owner.modal_operators)
        yield from event(owner, end)
        yield from event(owner, end, 'LEFTMOUSE', 'RELEASE')
        yield from wait(20)

    yield from wait()
    for text, mode in (('Edit Mode', 'EDIT'), ('Object Mode', 'OBJECT')):
        head = verify(main)
        position = head.x + scaled(96), center(head)[1]
        yield from event(win, position)
        base = shot(win, 'view-' + obj.mode)
        yield from click(win, position)
        popup = shot(win, 'view-select-' + mode)
        yield from click(win, locate(base, popup, text))
        yield from wait(8)
        assert obj.mode == mode, (text, obj.mode)
    space.show_region_tool_header = False
    yield from wait(10)
    verify(main, 'HEADER')
    shot(win, 'view-one-row')
    space.show_region_tool_header = True
    yield from wait(10)
    yield from drag(win, main, (win.width + 150, win.height // 2))
    child, = (w for w in windows if w != win)
    area, = child.screen.areas
    verify(area)
    shot(child, 'view-floating')
    before = (child.as_pointer(), area.as_pointer(), child.x, child.y)
    yield from drag(child, area, center(region(area, 'WINDOW')))
    after = (child.as_pointer(), area.as_pointer(), child.x, child.y)
    log('VIEW_MOVE', before, after)
    assert len(windows) == 2 and before[:2] == after[:2] and before[2:] != after[2:]
    verify(area)
    # Position the child away from the drop target if the OS clipped the move.
    tree, = (a for a in win.screen.areas if a.type == 'OUTLINER')
    target = tree.x + tree.width - scaled(9), tree.y + tree.height // 2
    yield from drag(child, area, (target[0] + win.x - child.x, target[1] + win.y - child.y))
    assert len(windows) == 1
    restored, = (a for a in win.screen.areas if a.spaces.active.as_pointer() == identity)
    verify(restored)
    shot(win, 'view-return')
    log('VIEW_RETURN', restored.x, restored.width, restored.height, space.lens)


def channel_edit(win, main):
    """Draw real Edit buttons and replay their captured properties, including stale ones."""
    from bl_ui import space_axismeld_channel_host as host
    from bl_ui import space_axismeld_dock as dock
    from types import SimpleNamespace

    ctx = bpy.context
    windows = ctx.window_manager.windows
    props, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
    assert win.view_layer.objects.active.type == 'MESH'
    assert sum(o.select_get() for o in win.scene.objects) == 1
    fields = ('key', 'source', 'token', 'display', 'subject', 'page', 'reason')
    expected = {'editor.graph', 'window.drivers', 'window.channel_control', 'window.connection_editor',
                'properties.attribute', 'window.shading_group'}
    snapshots = []

    class AXISMELD_MT_channel_edit_probe(bpy.types.Menu):
        bl_label = 'Edit'

        def draw(self, context):
            layout = self.layout
            rows = []

            def row():
                native = layout.row()

                def operator(*args, **kwargs):
                    native.enabled = proxy.enabled
                    native.operator_context = proxy.operator_context
                    op = native.operator(*args, **kwargs)
                    rows.append((native.enabled, op))
                    return op

                proxy = SimpleNamespace(operator=operator)
                return proxy

            token = dock._channel_token(context)
            if token:
                dock.channel_editors.draw(SimpleNamespace(separator=layout.separator, row=row), context,
                                          token, dock._channel_view(context, token))
            snapshots.append({op.key: (enabled, {k: getattr(op, k) for k in fields}) for enabled, op in rows})
            if not rows:
                layout.label(text='Source unavailable')

    def inspect(owner, area, stage):
        panel = region(area, 'WINDOW')
        yield from event(owner, center(panel))
        snapshots.clear()
        with ctx.temp_override(window=owner, area=area, region=panel):
            assert host.is_common(area)
            assert host.source_area(ctx) == (None if stage == 'lost' else main), stage
            bpy.ops.wm.call_menu('INVOKE_DEFAULT', name=AXISMELD_MT_channel_edit_probe.__name__)
        yield from wait()
        assert snapshots, stage
        buttons = snapshots[-1]
        log('CHANNEL_EDIT', stage, {k: v[0] for k, v in buttons.items()})
        shot(owner, 'channel-edit-' + stage)
        yield from event(owner, center(panel), 'ESC', 'PRESS')
        yield from event(owner, center(panel), 'ESC', 'RELEASE')
        yield from wait()
        if stage == 'lost':
            assert not buttons
        else:
            assert set(buttons) == expected, stage
            assert {k for k, v in buttons.items() if not v[0]} == {'window.connection_editor'}, stage
            assert buttons['properties.attribute'][1]['page'] == 'OBJECT'
            assert buttons['window.shading_group'][1]['page'] == 'MATERIAL'
        return buttons

    bpy.utils.register_class(AXISMELD_MT_channel_edit_probe)
    props.spaces.active.context = host.COMMON
    yield from wait()
    yield from inspect(win, props, 'main')
    yield from choose(win, props, 'Float Editor', 'channel-edit-float')
    yield from wait(12)
    child, = (w for w in windows if w.parent == win)
    floating, = child.screen.areas
    stale = yield from inspect(child, floating, 'floating')

    def execute(buttons, key):
        with ctx.temp_override(window=child, area=floating, region=region(floating, 'WINDOW')):
            return bpy.ops.ui.axismeld_channel_editor('EXEC_DEFAULT', False, **buttons[key][1])

    original = main.spaces.active.as_pointer()
    main.type = 'TEXT_EDITOR'
    yield from wait(12)
    yield from inspect(child, floating, 'lost')
    for key in stale:
        assert execute(stale, key) == {'CANCELLED'}, key
    assert host.is_common(floating) and len(windows) == 2
    main.type = 'VIEW_3D'
    yield from wait(12)
    assert main.spaces.active.as_pointer() == original
    for key, page in (('properties.attribute', 'OBJECT'), ('window.shading_group', 'MATERIAL')):
        buttons = yield from inspect(child, floating, 'restored-' + page)
        assert execute(buttons, key) == {'FINISHED'}
        yield from wait(8)
        assert floating.spaces.active.context == page and len(windows) == 2
        floating.spaces.active.context = host.COMMON
        yield from wait(8)
    buttons = yield from inspect(child, floating, 'restored-graph')
    bpy.utils.unregister_class(AXISMELD_MT_channel_edit_probe)
    assert execute(buttons, 'editor.graph') == {'FINISHED'}
    yield from wait(18)
    graph, = (w for w in windows if w not in (win, child))
    assert any(a.type == 'GRAPH_EDITOR' for a in graph.screen.areas)
    assert host.is_common(floating) and main.type == 'VIEW_3D'
    log('CHANNEL_EDIT_GRAPH', graph.width, graph.height)


def float_properties(win, main):
    """Drag a singleton from free header space and return the same SpaceProperties to a tab."""
    windows = bpy.context.window_manager.windows
    assert len(windows) == 1
    area, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
    assert area.axismeld_container == 'NATIVE' and len(area.spaces) == 1
    slot = area.spaces.active
    identity = slot.as_pointer()
    slot.context = 'OBJECT'
    yield from wait(10)

    def copies():
        return [(w.as_pointer(), a.as_pointer(), s.as_pointer())
                for w in windows for a in w.screen.areas for s in a.spaces if s.type == 'PROPERTIES']

    def free_header(owner, area, tag):
        head = region(area, 'HEADER')
        # Ignore both the editor selector and the options button. Find the longest flat
        # background run so neither the search field nor an adjacent icon receives a drag.
        screen = shot(owner, tag)
        y = center(head)[1]
        x0 = head.x + scaled(44)
        x1 = head.x + head.width - scaled(34)
        base = screen[y, head.x + 2, :3]
        span = screen[y-3:y+4, x0:x1, :3]
        free = np.max(np.abs(span - base), axis=(0, 2)) < .005
        edges = np.flatnonzero(np.diff(np.pad(free.astype(np.int8), (1, 1))))
        gaps = [(b - a, x0 + (a + b) // 2) for a, b in edges.reshape(-1, 2)]
        length, x = max(gaps, default=(0, 0))
        log('HEADER', tag, head.width, gaps)
        assert length >= scaled(6), gaps
        return int(x), y

    def drag(owner, start, end):
        log('HEADER_DRAG', start, end)
        yield from event(owner, start)
        yield from event(owner, start, 'LEFTMOUSE', 'PRESS')
        yield from event(owner, ((start[0] + end[0]) // 2, (start[1] + end[1]) // 2))
        assert any(op.bl_idname == 'SCREEN_OT_axismeld_dock' for op in owner.modal_operators)
        yield from event(owner, end)
        yield from event(owner, end, 'LEFTMOUSE', 'RELEASE')
        yield from wait(18)

    assert copies() == [(win.as_pointer(), area.as_pointer(), identity)]
    start = free_header(win, area, 'float-start')
    yield from drag(win, start, (win.width + 180, win.height // 2))
    log('DETACHED', len(windows), copies())
    child, = (w for w in windows if w != win)
    floating, = child.screen.areas
    assert floating.type == 'PROPERTIES' and floating.spaces.active.context == 'OBJECT'
    assert copies() == [(child.as_pointer(), floating.as_pointer(), identity)]
    shot(win, 'float-main')
    # This is the same Properties editor, including its live Common source.
    from bl_ui import space_axismeld_channel_host as host
    floating.spaces.active.context = host.COMMON
    yield from wait(10)
    assert floating.spaces.active.context == host.COMMON
    with bpy.context.temp_override(window=child, area=floating, region=region(floating, 'WINDOW')):
        assert host.is_common(floating) and host.source_area(bpy.context) == main
        with host.source_view(bpy.context) as view:
            assert view == main and bpy.context.window == win and bpy.context.area == main
        assert bpy.context.window == child and bpy.context.area == floating
    shot(child, 'float-common')
    floating.spaces.active.context = 'OBJECT'
    yield from wait(8)
    start = free_header(child, floating, 'float-child')
    x, y = center(region(main, 'WINDOW'))
    yield from drag(child, start, (x + win.x - child.x, y + win.y - child.y))
    log('REJOINED', len(windows), copies())
    assert len(windows) == 1 and main.type == 'PROPERTIES' and main.axismeld_container == 'TAB'
    assert copies() == [(win.as_pointer(), main.as_pointer(), identity)]
    assert main.spaces.active.context == 'OBJECT'
    shot(win, 'float-rejoined')


def tear_off(win, main, outline):
    """One fresh layout per scenario. Track all live SpaceLinks, including inactive history."""
    ctx = bpy.context
    windows = ctx.window_manager.windows
    assert len(windows) == 1
    view_id = main.spaces.active.as_pointer()
    outline_id = outline.spaces.active.as_pointer()
    tool_id, = [s.as_pointer() for s in outline.spaces if s.type == 'VIEW_3D']
    timeline, = [a for a in win.screen.areas if a.ui_type == 'TIMELINE']
    timeline_id = timeline.spaces.active.as_pointer()
    outline.spaces.active.filter_text = 'Cube'
    seconds = not timeline.spaces.active.show_seconds
    timeline.spaces.active.show_seconds = seconds
    frames = win.scene.frame_current, win.scene.frame_start, win.scene.frame_end
    yield from wait()

    def verify_tool(owner, group, view, stage):
        panel = region(group, 'UI')
        with ctx.temp_override(window=owner, area=group, region=panel):
            assert group.axismeld_tool_source() == view, (stage, 'wrong source')
        image = shot(owner, FLOAT + '-tool-' + stage)[:, :, :3].min(axis=2)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from axismeld_menu_palette_events import find
        crop = image[panel.y:panel.y + panel.height, panel.x:panel.x + panel.width]
        label = find(crop, 'Step Snap', panel.x, panel.y)
        button = label[0] + scaled(85), label[1]
        state = view.spaces.active.axismeld_move_step_enabled
        for value in (not state, state):
            yield from click(owner, button, 'MIDDLEMOUSE')
            actual = view.spaces.active.axismeld_move_step_enabled
            log('STEP', stage, button, actual)
            assert actual == value, (stage, button, actual, value)

    def inventory():
        return sorted((s.type, s.as_pointer()) for w in windows for a in w.screen.areas for s in a.spaces)

    def active_area(owner, identity):
        found, = [a for a in owner.screen.areas if a.spaces.active.as_pointer() == identity]
        return found

    original = inventory()
    assert sum(t == 'OUTLINER' for t, _ in original) == 1
    assert len({ptr for _, ptr in original}) == len(original)

    def check(stage):
        current = inventory()
        log('SPACES', FLOAT, stage, [(w.as_pointer(), [(a.type, a.axismeld_container,
            [s.as_pointer() for s in a.spaces]) for a in w.screen.areas]) for w in windows])
        assert current == original, (stage, original, current)
        spaces = {s.as_pointer(): s for w in windows for a in w.screen.areas for s in a.spaces}
        assert spaces[outline_id].filter_text == 'Cube'
        assert spaces[timeline_id].show_seconds == seconds
        assert frames == (win.scene.frame_current, win.scene.frame_start, win.scene.frame_end)
        assert active_area(win, view_id).axismeld_active_view_region

    def single_handle(owner, area):
        # Give header-only editors a visible, unambiguous tab hit target. The drag and
        # drop itself always uses pointer events, never the FLOAT/MERGE operator action.
        if area.axismeld_container != 'TAB':
            with ctx.temp_override(window=owner, area=area):
                assert bpy.ops.screen.axismeld_dock(action='USE_TABS') == {'FINISHED'}
            yield from wait(10)
        assert area.axismeld_container == 'TAB' and len(area.spaces) == 1

    def drag(owner, point, target):
        log('TEAR_DRAG', FLOAT, point, target)
        yield from event(owner, point)
        yield from event(owner, point, 'LEFTMOUSE', 'PRESS')
        yield from event(owner, ((point[0] + target[0]) // 2, (point[1] + target[1]) // 2))
        assert any(op.bl_idname == 'SCREEN_OT_axismeld_dock' for op in owner.modal_operators)
        yield from event(owner, target)
        yield from event(owner, target, 'LEFTMOUSE', 'RELEASE')
        yield from wait(20)

    assert outline.axismeld_container == 'TAB'
    assert [item[2] for item in capture(win, outline)[1]] == [outline_id, tool_id]
    check('before')
    if FLOAT in {'group', 'tool'}:
        with ctx.temp_override(window=win, area=main, region=region(main, 'WINDOW')):
            assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == {'FINISHED'}
        yield from wait()
    if FLOAT == 'timeline':
        assert timeline.axismeld_container == 'NATIVE' and len(timeline.spaces) == 1
        yield from single_handle(win, timeline)
        start = strip(timeline)
    else:
        # The first 20 scaled pixels are the whole-group handle. English Outliner and
        # Tool Settings occupy the next two spans. Tear Tool off while it is inactive.
        start = strip(outline, {'outliner': 38, 'tool': 113, 'group': 10}[FLOAT])
    shot(win, FLOAT + '-before')
    yield from drag(win, start, (win.width + 180, win.height // 2))
    child, = (w for w in windows if w != win)
    floating, = child.screen.areas
    check('detached')
    expected = {'outliner': [outline_id], 'tool': [tool_id], 'group': [outline_id, tool_id],
                'timeline': [timeline_id]}[FLOAT]
    assert floating.spaces.active.as_pointer() == expected[0]
    assert sorted(s.as_pointer() for s in floating.spaces) == sorted(expected)
    main = active_area(win, view_id)
    if FLOAT == 'timeline':
        assert floating.ui_type == 'TIMELINE'
        yield from single_handle(child, floating)
        # Bottom edge split restores a standalone timeline, not another tab on the viewport.
        target = main.x + main.width // 2, main.y + scaled(12)
    elif FLOAT == 'group':
        assert floating.axismeld_container == 'TAB'
        yield from wheel(child, strip(floating))
        assert floating.spaces.active.as_pointer() == tool_id and not floating.axismeld_active_view_region
        yield from verify_tool(child, floating, main, 'floating-group')
        yield from wheel(child, strip(floating), up=True)
        assert floating.spaces.active.as_pointer() == outline_id
        target = main.x + scaled(12), main.y + main.height // 2
    elif FLOAT == 'tool':
        assert not floating.axismeld_active_view_region and region(floating, 'UI')
        yield from verify_tool(child, floating, main, 'floating-tool')
        # A detached category keeps a fallback strip even without an editor header.
        target = center(active_area(win, outline_id))
    else:
        # The remaining Tool-only pane exposes a fallback strip. Drop before its first
        # label rather than after it to restore the original order.
        tool = active_area(win, tool_id)
        assert not tool.axismeld_active_view_region and region(tool, 'UI')
        yield from single_handle(child, floating)
        target = strip(tool, 30)
    shot(win, FLOAT + '-owner')
    shot(child, FLOAT + '-floating')
    point = strip(floating, 10 if FLOAT == 'group' else 38)
    yield from drag(child, point, (target[0] + win.x - child.x, target[1] + win.y - child.y))
    assert len(windows) == 1
    check('rejoined')
    main = active_area(win, view_id)
    if FLOAT == 'timeline':
        timeline = active_area(win, timeline_id)
        assert timeline.ui_type == 'TIMELINE' and timeline.y < main.y
        with ctx.temp_override(window=win, area=timeline):
            assert bpy.ops.screen.axismeld_dock(action='USE_NATIVE') == {'FINISHED'}
        yield from wait()
        assert timeline.axismeld_container == 'NATIVE'
    if FLOAT == 'tool':
        group = active_area(win, tool_id)
        assert group.axismeld_container == 'TAB'
        yield from verify_tool(win, group, main, 'restored')
        yield from wheel(win, strip(group), up=True)
    outline = active_area(win, outline_id)
    assert outline.axismeld_container == 'TAB' and main.axismeld_outliner_tool
    assert [item[2] for item in capture(win, outline)[1]] == [outline_id, tool_id]
    if FLOAT == 'group':
        assert outline.x < main.x
    check('restored')
    shot(win, FLOAT + '-restored')


def tool_selector(win, main, outline):
    ctx = bpy.context
    windows = ctx.window_manager.windows
    tool = 'AXISMELD_TOOL_SETTINGS'
    props, = [a for a in win.screen.areas if a.type == 'PROPERTIES']

    def active(area):
        return area.spaces.active.as_pointer()

    def spaces(area):
        return sorted(s.as_pointer() for s in area.spaces)

    def inspect(owner, area, identity, source):
        assert area.ui_type == tool and area.type == 'VIEW_3D' and active(area) == identity
        assert not area.axismeld_active_view_region
        with ctx.temp_override(window=owner, area=area, region=region(area, 'UI')):
            assert area.axismeld_tool_source() == source
        pages = ws._capture_screen(ctx, owner)['areas'][list(owner.screen.areas).index(area)]['spaces']
        assert pages[0]['type'] == 'VIEW_3D' and pages[0]['detached'] and pages[0]['sidebar'] == 'Tool'
        log('TOOL_PAGE', owner.as_pointer(), identity, [(p['type'], p.get('rank')) for p in pages])

    def select(owner, area, index):
        with ctx.temp_override(window=owner, area=area):
            assert bpy.ops.screen.axismeld_dock('EXEC_DEFAULT', False, action='SELECT', index=index) == {'FINISHED'}
        yield from wait(10)

    view_id, outline_id, props_id = map(active, (main, outline, props))
    pair = spaces(outline)
    paired_id, = [s.as_pointer() for s in outline.spaces if s.type == 'VIEW_3D']
    assert len(pair) == 2 and main.axismeld_outliner_tool
    outline.spaces.active.filter_text = 'Cube'
    props.spaces.active.context = 'OBJECT'
    main.spaces.active.lens = 61.0
    main.spaces.active.overlay.show_floor = False
    main.spaces.active.region_3d.view_distance = 9.75
    yield from wait(10)

    def check_view():
        assert main.ui_type == 'VIEW_3D' and main.axismeld_active_view_region and active(main) == view_id
        view = main.spaces.active
        assert view.lens == 61.0 and view.region_3d.view_distance == 9.75 and not view.overlay.show_floor

    def check_pair():
        assert spaces(outline) == pair and active(outline) == outline_id
        assert outline.spaces.active.filter_text == 'Cube' and main.axismeld_outliner_tool
        assert [item[2] for item in capture(win, outline)[1]] == [outline_id, paired_id]

    check_pair()
    yield from choose(win, outline, 'Tool Settings', 'selector-data', native=True,
                      column=('Data', 'Outliner', 'Properties', 'Tool Settings', 'File Browser'))
    assert spaces(outline) == pair
    inspect(win, outline, paired_id, main)
    shot(win, 'selector-paired')
    yield from select(win, outline, 1)
    check_pair()

    # A real viewport and a category share Area.type but never their SpaceView3D.
    view_history = spaces(main)
    main.ui_type = tool
    yield from wait(10)
    view_tool = active(main)
    assert view_tool not in view_history + pair and spaces(main) == sorted(view_history + [view_tool])
    inspect(win, main, view_tool, None)
    shot(win, 'selector-viewport-tool')
    for kind in ('VIEW_3D', tool, 'VIEW_3D'):
        main.ui_type = kind
        yield from wait(10)
        assert spaces(main) == sorted(view_history + [view_tool])
        if kind == tool:
            inspect(win, main, view_tool, None)
        else:
            check_view()

    props_history = spaces(props)
    yield from choose(win, props, 'Tool Settings', 'selector-properties', native=True,
                      column=('Data', 'Outliner', 'Properties', 'Tool Settings', 'File Browser'))
    prop_tool = active(props)
    assert prop_tool not in props_history + pair + [view_tool]
    inspect(win, props, prop_tool, main)
    props.ui_type = 'PROPERTIES'
    yield from wait(10)
    assert active(props) == props_id and props.spaces.active.context == 'OBJECT'
    props.ui_type = tool
    yield from wait(10)
    inspect(win, props, prop_tool, main)
    moved = sorted(props_history + [prop_tool])
    assert spaces(props) == moved
    with ctx.temp_override(window=win, area=props, region=region(props, 'UI')):
        assert bpy.ops.screen.axismeld_dock(action='DUPLICATE') == {'CANCELLED'}
        assert bpy.ops.screen.axismeld_dock(action='FLOAT', x=win.width + 160, y=win.height // 2) == {'FINISHED'}
    yield from wait(22)
    child, = [w for w in windows if w.parent == win]
    floating, = child.screen.areas
    assert spaces(floating) == moved
    inspect(child, floating, prop_tool, main)
    shot(child, 'selector-floating')
    with ctx.temp_override(window=child, area=floating, region=region(floating, 'UI')):
        outline.ui_type = tool
        assert ctx.window == child and ctx.area == floating
    yield from wait(10)
    inspect(win, outline, paired_id, main)
    yield from select(win, outline, 1)
    check_pair()

    def merge(target, expected):
        x, y = center(target)
        with ctx.temp_override(window=child, area=floating, region=region(floating, 'UI')):
            result = bpy.ops.screen.axismeld_dock('EXEC_DEFAULT', False, action='MERGE',
                                                  x=x + win.x - child.x, y=y + win.y - child.y)
            assert result == {expected}, (x, y, result)
        yield from wait(20)

    yield from merge(outline, 'CANCELLED')
    assert len(windows) == 2 and spaces(floating) == moved
    check_pair()
    check_view()
    yield from merge(main, 'FINISHED')
    assert len(windows) == 1
    assert spaces(main) == sorted(view_history + [view_tool] + moved)
    inspect(win, main, prop_tool, None)
    main.ui_type = 'PROPERTIES'
    yield from wait(10)
    assert active(main) == props_id and main.spaces.active.context == 'OBJECT'
    yield from select(win, main, 1)
    check_view()
    check_pair()
    shot(win, 'selector-restored')
    log('TOOL_SELECTOR_OK', paired_id, view_tool, prop_tool)


def tool_boundaries(win, main, outline):
    from axismeld import workspace_exchange as exchange

    ctx = bpy.context
    tool = 'AXISMELD_TOOL_SETTINGS'
    props, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
    with ctx.temp_override(window=win, area=main, region=region(main, 'WINDOW')):
        saved = ws._capture(ctx, win)
    # Recreate a valid pre-guard group with two explicitly ranked Tool pages.
    pages = saved['main']['areas'][list(win.screen.areas).index(outline)]['spaces']
    paired, = (p for p in pages if p.get('detached') and p.get('sidebar') == 'Tool')
    assert len(pages) == 2 and paired['rank'] == 2
    pages.append(dict(paired, rank=3))
    exchange._screen(saved['main'])

    def check_tool(area):
        assert area.ui_type == tool and not area.axismeld_active_view_region
        assert region(area, 'UI').width >= area.width - scaled(5)
        snapshot = ws._capture_screen(ctx, win)
        exchange._screen(snapshot)
        first = snapshot['areas'][list(win.screen.areas).index(area)]['spaces'][0]
        assert first.get('detached') and first.get('sidebar') == 'Tool', first

    props.ui_type = tool
    yield from wait(10)
    check_tool(props)
    original = props.spaces.active.as_pointer()
    for fullscreen in (False, True):
        with ctx.temp_override(area=props, region=region(props, 'UI')):
            assert bpy.ops.screen.screen_full_area(use_hide_panels=fullscreen) == {'FINISHED'}
        yield from wait(16)
        enlarged, = win.screen.areas
        assert win.screen.show_fullscreen and enlarged.spaces.active.as_pointer() == original
        assert not enlarged.axismeld_active_view_region
        assert region(enlarged, 'UI').width >= enlarged.width - scaled(5)
        with ctx.temp_override(area=enlarged, region=region(enlarged, 'UI')):
            assert bpy.ops.screen.screen_full_area(use_hide_panels=fullscreen) == {'FINISHED'}
        yield from wait(16)
        assert not win.screen.show_fullscreen and props.spaces.active.as_pointer() == original
        check_tool(props)
        log('TOOL_ENLARGED_OK', fullscreen)

    # The native swap copies both areas via a temporary area. Do not keep a
    # context override on either copied region beyond the swap.
    edge = ((main.x + main.width + props.x) // 2, main.y + main.height // 2)
    with ctx.temp_override(window=win, area=outline, region=region(outline, 'WINDOW')):
        assert bpy.ops.screen.area_swap(cursor=edge) == {'FINISHED'}
    yield from wait(15)
    check_tool(main)
    assert props.ui_type == 'VIEW_3D' and props.axismeld_active_view_region
    # Split with Tool in history. Both copies must recover their own old
    # Tool space on selection instead of allocating yet another VIEW_3D.
    main.ui_type = 'PROPERTIES'
    yield from wait(10)
    with ctx.temp_override(window=win, area=main, region=region(main, 'WINDOW')):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from wait(15)
    copies = [a for a in win.screen.areas if a.type == 'PROPERTIES']
    assert len(copies) == 2
    for area in copies:
        history, = (s.as_pointer() for s in area.spaces if s.type == 'VIEW_3D')
        area.ui_type = tool
        yield from wait(10)
        check_tool(area)
        assert area.spaces.active.as_pointer() == history
    log('TOOL_COPY_OK', edge)

    with ctx.temp_override(window=win, area=props, region=region(props, 'WINDOW')):
        layout = ws._restore(ctx, saved, 'Legacy Tool QA')
    yield from wait(35)
    assert win.workspace == layout
    group, = (a for a in win.screen.areas if a.type == 'OUTLINER')
    view, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    assert not view.axismeld_outliner_tool
    order = capture(win, group)[1]
    assert len(order) == 3 and order[0][2] == group.spaces.active.as_pointer()
    group.ui_type = tool
    yield from wait(10)
    assert group.type == 'OUTLINER' and capture(win, group)[1] == order
    for index in (3, 2):
        with ctx.temp_override(window=win, area=group):
            assert bpy.ops.screen.axismeld_dock(action='SELECT', index=index) == {'FINISHED'}
        yield from wait(10)
        check_tool(group)
        assert group.spaces.active.as_pointer() == order[index - 1][2] and len(group.spaces) == 3
    log('TOOL_BOUNDARIES_OK')


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    ctx = bpy.context
    win = ctx.window
    prefs = ctx.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = prefs.view.show_tooltips = False
    prefs.view.language = 'en_US'
    if FLOAT == 'tool-selector' and not win.workspace.get('axismeld_maya_layout'):
        native = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        try:
            native.ui_type = 'AXISMELD_TOOL_SETTINGS'
        except TypeError:
            pass
        else:
            raise AssertionError('Native layout offered the Maya editor subtype')
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert ctx.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(22)
    assert win.workspace.get('axismeld_maya_layout')
    win.workspace['axismeld_layout_locked'] = 0
    yield from wait()
    main, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    outline, = (a for a in win.screen.areas if a.type == 'OUTLINER')
    log('LAYOUT', FLOAT, win.width, win.height, prefs.system.ui_scale,
        [(a.type, a.axismeld_container, a.width, a.height) for a in win.screen.areas])

    def scene_state():
        return (win.scene.session_uid, win.view_layer.objects.active.session_uid,
                [(obj.session_uid, obj.matrix_world.copy(), obj.select_get()) for obj in win.scene.objects])

    original = scene_state()
    if FLOAT == 'tool-boundaries':
        yield from tool_boundaries(win, main, outline)
        assert scene_state() == original
        log('COMPLETE', FLOAT)
        return
    if FLOAT == 'tool-selector':
        yield from tool_selector(win, main, outline)
        assert scene_state() == original
        log('COMPLETE', FLOAT)
        return
    if FLOAT == 'channel-edit':
        yield from channel_edit(win, main)
        assert scene_state() == original
        log('COMPLETE', FLOAT)
        return
    if FLOAT == 'duplicate-page':
        yield from duplicate_page(win)
        assert scene_state() == original
        log('COMPLETE', FLOAT)
        return
    if FLOAT == 'references':
        yield from references(win, main)
        assert scene_state() == original
        log('COMPLETE', FLOAT)
        return
    if FLOAT == 'persist':
        yield from persist(win, main, outline)
        log('COMPLETE', FLOAT)
        return
    if FLOAT == 'controls':
        yield from viewport_controls(win, main)
        assert scene_state() == original
        log('COMPLETE', FLOAT)
        return
    if FLOAT in TEAR_OFF or FLOAT == 'viewport':
        if FLOAT == 'viewport':
            yield from viewport(win, main)
        else:
            yield from tear_off(win, main, outline)
        assert scene_state() == original and len(ctx.window_manager.windows) == 1
        log('COMPLETE', FLOAT)
        return
    if FLOAT != 'only':
        yield from tabs(win, main, outline)
        assert scene_state() == original
    if FLOAT != '0':
        yield from float_properties(win, main)
        assert scene_state() == original
    assert len(ctx.window_manager.windows) == 1
    log('COMPLETE', FLOAT)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        print('AXISMELD_EDITOR_CONTAINERS_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        with LOG.open('a', encoding='utf8') as stream:
            traceback.print_exc(file=stream)
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1, persistent=FLOAT == 'persist')
