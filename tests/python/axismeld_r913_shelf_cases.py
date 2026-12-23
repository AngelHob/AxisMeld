# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use the actual hotbox list and detached menu. Run each on a fresh desktop."""

import json

import bpy


_TRANSFORM = 'maya.common.modify.transformation_tools'
_MOVE_OPTIONS = '#axismeld.option:' + _TRANSFORM + '.move_tool:command:transform.move.options'


def _open_transform(api, *, detached):
    """Click the title to post it, then traverse the submenu without dragging a held click."""
    import blf
    from axismeld import hotbox_runtime
    from axismeld_hotbox_geometry_fixture import native_fixture_surface, native_page, primary_titles

    ctx, win = bpy.context, api['win']
    put, wait = api['put'], api['wait']
    assert ctx.preferences.system.ui_scale == 1
    _, region = api['loc']()
    center = api['mid']()
    with api['view']():
        menus = json.loads(hotbox_runtime.snapshot(ctx))['menus']
    root = next(n for group in menus for n in group['children'] if n['id'] == 'common.modify')
    parent = next(n for n in root['children'] if n['id'] == _TRANSFORM)
    row = next(n for n in parent['children'] if n['id'] == parent['id'] + '.move_tool')
    child, = row['children']
    assert child['enabled'] and child['command'] == 'transform.move.options'
    native_fixture_surface((0, 0, win.width, win.height))
    blf.size(0, ctx.preferences.ui_styles[0].widget.points)
    title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0] + 20)[root['label']]

    def page(anchor, entries, target):
        indicator = any(n.get('indicator') for n in entries)
        widths = {}
        for n in entries:
            extra = 0 if n['kind'] == 'separator' else 20 + 20 * indicator
            if n['kind'] != 'menu' and n['children']:
                extra += 24
            label = n['label']
            widths[label] = max(widths.get(label, 0), blf.dimensions(0, label)[0] + extra)
        rows = native_page(anchor, [n['label'] for n in entries], widths.__getitem__,
                           (region.x, region.y, region.width, region.height),
                           submenu_indices=[i for i, n in enumerate(entries) if n['kind'] == 'menu'])
        return rows['items'][entries.index(target)]

    def middle(rect):
        x, y, w, h = rect
        return x + w / 2, y + h / 2

    sub = page(title, root['children'], parent)
    item = page(sub, parent['children'], row)
    option = (item[0] + item[2] - 10, item[1] + item[3] / 2)
    put('MOUSEMOVE', 'NOTHING', center)
    yield from wait(4)
    put('SPACE', 'PRESS', center)
    yield from wait(10)
    yield from api['tap']('LEFTMOUSE', middle(title))
    for point in (middle(sub), option):
        put('MOUSEMOVE', 'NOTHING', point)
        yield from wait(14)
    api['log']('GEAR_PATH', title, sub, item, option)
    if detached:
        assert parent['tear_off']
        grip = middle(item)[0], item[1] + item[3] + 4
        yield from api['tap']('LEFTMOUSE', grip)
        put('SPACE', 'RELEASE', grip)
        yield from wait(12)
    return middle(item), option


def _shelf_options(api, *, detached):
    """Cancel across the split and add only the gear. Running it must open Tool."""
    from bl_ui import space_axismeld_dock as dock, space_axismeld_shelf as shelf

    ctx, win = bpy.context, api['win']
    put, wait = api['put'], api['wait']
    tab = 'Gear from palette' if detached else 'Gear from hotbox'
    key = _MOVE_OPTIONS
    assert key in shelf._ALLOWED, key
    assert tab not in shelf.pages() and ctx.preferences.system.ui_scale == 1
    assert bpy.ops.wm.axismeld_shelf_edit(action='new', name=tab) == {'FINISHED'}
    yield from wait(8)
    assert shelf.active(ctx) == tab and not shelf.pages()[tab]
    original = shelf.path().read_bytes()
    area, _ = api['loc']()

    def state():
        return (win.workspace.tools.from_space_view3d_mode('OBJECT').idname, dock._current(area),
                ctx.active_object.session_uid, tuple(o.session_uid for o in ctx.selected_objects))

    initial = state()
    assert initial[0] != 'builtin.move' and initial[1] == 'Channel Box', initial
    for cancel in ((False,) if detached else (True, False)):
        body, option = yield from _open_transform(api, detached=detached)
        if detached:
            assert state() == initial, state()
            yield from _palette(api, _TRANSFORM, state, key, tab)
            return
        api['grab']('gear-cancel' if cancel else 'gear-add')
        put('LEFTMOUSE', 'PRESS', option, ctrl=True, shift=True)
        yield from wait(4)
        end = body if cancel else option
        if cancel:
            put('MOUSEMOVE', 'NOTHING', end, ctrl=True, shift=True)
            yield from wait(4)
        put('LEFTMOUSE', 'RELEASE', end, ctrl=True, shift=True)
        yield from wait(5)
        put('SPACE', 'RELEASE', end)
        yield from wait(9)
        assert not win.modal_operators and state() == initial, state()
        if cancel:
            assert shelf.path().read_bytes() == original
        else:
            assert json.loads(shelf.path().read_bytes())['shelves'][tab] == [key], shelf.pages()[tab]
    api['grab']('shelf-ready')
    yield from api['tap']('LEFTMOUSE', (56, win.height - 96), count=12)
    assert state() == ('builtin.move', 'Tool', *initial[2:]), state()
    api['log']('SHELF_GEAR', key, state()[:2])
    api['grab']('shelf-open-tool')


def _child(api):
    from bl_ui import space_axismeld_menu_palette as palette

    win = api['win']
    child, = [w for w in bpy.context.window_manager.windows if w != win]
    assert child.parent == win and child.screen.is_temporary
    token = palette._token(child)
    assert token and palette._windows[token].root == _TRANSFORM
    area, = child.screen.areas
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return child, area, region


def _click(api, child, x, y, *, add=False):
    for event, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
        child.event_simulate(type=event, value=value, x=x, y=y, ctrl=add, shift=add)
        yield from api['wait'](4)
    yield from api['wait'](6)


def _close(api, child, area, region):
    with bpy.context.temp_override(window=child, area=area, region=region):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield from api['wait'](10)
    assert list(bpy.context.window_manager.windows) == [api['win']] and not api['win'].modal_operators


def _palette(api, owner, state, key, tab):
    from bl_ui import space_axismeld_shelf as shelf

    ctx = bpy.context
    child, area, region = _child(api)
    initial = state()
    with ctx.temp_override(window=child, area=area, region=region):
        assert bpy.ops.screen.screenshot(filepath=str(api['root'] / 'palette.png')) == {'FINISHED'}
    x, y = region.x + region.width - 28, region.y + region.height - 19
    api['log']('PALETTE', owner, child.width, child.height, x, y)

    yield from _click(api, child, x, y, add=True)
    assert state() == initial, state()
    assert shelf.active(ctx) == tab
    assert json.loads(shelf.path().read_bytes())['shelves'][tab] == [key], shelf.pages()[tab]
    yield from _click(api, child, x, y)
    assert state() == ('builtin.move', 'Tool', *initial[2:]), state()
    assert shelf.pages()[tab] == [key]
    api['log']('PALETTE_GEAR', key, state()[:2])
    yield from _close(api, child, area, region)


def _pixel_menu(api):
    """Verify the first available click after releasing Space, with native undo on both routes."""
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from axismeld import menubar_runtime as runtime

    ctx = bpy.context
    assert len(ctx.selected_objects) == 1 and ctx.mode == 'OBJECT'

    def measure():
        with api['view']():
            return location_3d_to_region_2d(ctx.region, ctx.region_data, ctx.active_object.matrix_world.translation)

    def check_and_undo(label, before):
        delta = measure() - before
        api['log']('PIXEL_DELTA', label, tuple(delta))
        assert abs(delta.x) < .01 and abs(delta.y - 1) < .01, tuple(delta)
        yield from api['tap']('Z', ctrl=True, count=12)
        assert (measure() - before).length < .01, tuple(measure())

    before = measure()
    yield from api['tap']('UP_ARROW', alt=True, count=10)
    yield from check_and_undo('alt-up', before)
    yield from _open_transform(api, detached=True)
    child, area, region = _child(api)
    assert not api['win'].modal_operators
    with ctx.temp_override(window=child, area=area, region=region):
        assert bpy.ops.screen.screenshot(filepath=str(api['root'] / 'pixel.png')) == {'FINISHED'}
    with api['view']():
        assert runtime.available(ctx, 'command', 'transform.pixel_up')[0]
    before = measure()
    yield from _click(api, child, region.x + 82, region.y + region.height - 261)
    yield from _close(api, child, area, region)
    yield from check_and_undo('detached', before)
    with api['view']():
        assert not ctx.tool_settings.use_keyframe_insert_auto
        ctx.tool_settings.use_keyframe_insert_auto = True
        try:
            assert not runtime.available(ctx, 'command', 'transform.pixel_up')[0]
        finally:
            ctx.tool_settings.use_keyframe_insert_auto = False


def _pixel_edit(api):
    """Keep the palette open while stepping through two actual edit-mesh operations."""
    import bmesh
    from bpy_extras.view3d_utils import location_3d_to_region_2d

    ctx, wait = bpy.context, api['wait']
    with api['view']():
        assert ctx.mode == 'OBJECT' and len(ctx.selected_objects) == 1
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        ctx.tool_settings.mesh_select_mode = (True, False, False)
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        bm = bmesh.from_edit_mesh(ctx.edit_object.data)
        bm.verts.ensure_lookup_table()
        bm.verts[0].select_set(True)
        bmesh.update_edit_mesh(ctx.edit_object.data, loop_triangles=False, destructive=False)
        del bm
        assert bpy.ops.ed.undo_push(message='Before detached mesh nudge') == {'FINISHED'}
    yield from wait(9)

    def snapshot():
        with api['view']():
            assert ctx.mode == 'EDIT_MESH'
            obj = ctx.edit_object
            mesh = bmesh.from_edit_mesh(obj.data)
            mesh.verts.ensure_lookup_table()
            assert len(mesh.verts) == 8 and [v.index for v in mesh.verts if v.select] == [0]
            world = obj.matrix_world @ mesh.verts[0].co
            pt = location_3d_to_region_2d(ctx.region, ctx.region_data, world)
            return pt, tuple(tuple(v.co) for v in mesh.verts)

    original, base = snapshot()
    yield from _open_transform(api, detached=True)
    child, area, region = _child(api)
    history = [base]
    for step in (1, 2):
        yield from _click(api, child, region.x + 82, region.y + region.height - 261)
        pt, points = snapshot()
        delta = pt - original
        api['log']('EDIT_DELTA', step, tuple(delta))
        assert points[1:] == base[1:] and abs(delta.x) < .01 and abs(delta.y - step) < .01
        history.append(points)
    for step, redo in ((1, False), (0, False), (1, True), (0, False)):
        yield from api['tap']('Y' if redo else 'Z', ctrl=True, count=12)
        assert snapshot()[1] == history[step], (step, redo)
        assert _child(api)[0] == child
        api['log']('EDIT_HISTORY', step, 'redo' if redo else 'undo')
    yield from _close(api, child, area, region)


def cases():
    return [('hotbox_shelf_options', lambda api: _shelf_options(api, detached=False)),
            ('palette_shelf_options', lambda api: _shelf_options(api, detached=True)),
            ('pixel_menu', _pixel_menu), ('pixel_edit', _pixel_edit)]
