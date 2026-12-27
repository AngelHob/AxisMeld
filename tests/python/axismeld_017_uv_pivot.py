# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with --enable-event-simulate on an isolated AxisMeld test desktop."""
import json
import math
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector

from axismeld.uv_editor import brush, pivot, shortcuts
from axismeld.uv_editor.geometry import maps
from axismeld.uv_editor.navigation import visible_bounds

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert '--enable-event-simulate' in sys.argv
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
DONE = {'FINISHED'}
CASES = ('drag', 'cancel', 'snap', 'bindings', 'transform', 'swap', 'layer', 'manual', 'areas')
only = [s for arg in sys.argv if arg.startswith('--cases=') for s in arg.split('=', 1)[1].split(',')]
assert len(set(only)) == len(only) and set(only).issubset(CASES)
REPORT = dict(passed=False, remaining=only or list(CASES), completed=[], details={})


def save():
    (OUT / 'result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')


def setup():
    for item in C.selected_objects:
        item.select_set(False)
    assert not C.selected_objects
    mesh = bpy.data.meshes.new('Pivot islands')
    mesh.from_pydata([(i + x, y, 0) for i in (0, 2, 4) for x, y in ((0, 0), (1, 0), (0, 1))],
                     [], [(0, 1, 2), (3, 4, 5), (6, 7, 8)])
    mesh.update()
    mesh.uv_layers.new(name='Albedo')
    mesh.uv_layers.new(name='Lightmap')
    mesh.uv_layers.active_index = 0
    ob = bpy.data.objects.new(mesh.name, mesh)
    C.scene.collection.objects.link(ob)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    settings = C.tool_settings
    settings.use_uv_select_sync = True
    settings.uv_sticky_select_mode = 'SHARED_LOCATION'
    settings.use_uv_select_island = settings.use_proportional_edit = False
    settings.mesh_select_mode = (True, False, False)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    space = C.space_data
    space.image = bpy.data.images.new('Non square', width=768, height=384)
    space.uv_editor.grid_shape_source = 'FIXED'
    space.uv_editor.custom_grid_subdivisions = (4, 8)
    space.uv_editor.show_pixel_coords = True
    assert bpy.ops.image.view_all(fit_view=True) == DONE
    assert bpy.ops.wm.tool_set_by_id(name='builtin.move', space_type='IMAGE_EDITOR') == DONE


def close(a, b, limit=4e-6):
    assert math.dist(a, b) < limit, (tuple(a), tuple(b), limit)


def snapshot():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    a, b = bm.loops.layers.uv.values()
    return [(tuple(l[a].uv), tuple(l[b].uv), l.uv_select_vert, f.hide, l[a].pin_uv)
            for f in bm.faces for l in f.loops]


def select(*indices):
    mesh, = maps(C)
    mesh.select(vertices=[mesh.loops[i] for i in indices])
    assert [i for i, p in enumerate(snapshot()) if p[2] and not p[3]] == list(indices)


def command(key, value=0):
    assert shortcuts.run(C, key, direct=True, value=value) == DONE, key


def check(slot, position=None, mode=None):
    actual, co = pivot.info(C)
    space = C.space_data
    assert actual == slot, (actual, slot, list(co), space.pivot_point)
    expected = mode or ('BOUNDING_BOX_CENTER' if slot == pivot.INACTIVE else 'CURSOR')
    assert space.pivot_point == expected, (space.pivot_point, expected)
    if position is not None:
        close(co, position)
        size = space.image.size if space.uv_editor.show_pixel_coords else (1, 1)
        close(space.cursor_location, [k * p for k, p in zip(size, position)], 1e-4)


def suite():
    main, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from range(10)
    if not main.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from range(24)
    source = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    src = source.axismeld_active_view_region or next(r for r in source.regions if r.type == 'WINDOW')
    with C.temp_override(window=main, area=source, region=src):
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from range(20)
    win = next(w for w in C.window_manager.windows if w.parent == main)
    area = next(a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def uv(xy):
        return Vector(region.view2d.region_to_view(*xy))

    with view():
        setup()
    yield from range(10)
    with view():
        assert shortcuts.enabled(C)
        left, bottom, right, top = visible_bounds(C)
        x, y = int((left + right) / 2), int((bottom + top) / 2)
        assert right - left > 260 and top - bottom > 190
        start, end, snap = (x - 90, y - 46), (x + 68, y + 39), (x + 38, y - 8)
        selected = uv((snap[0], snap[1] + 9))
        alternate = uv((snap[0] + 14, snap[1]))
        # The hidden corner sits under the mouse, the selected visible corner is second.
        coords = [selected, uv(start), uv((x - 10, y + 40)), alternate, (2, 0), (2, 1),
                  uv(snap), (3, 3), (3, 4)]
        mesh, = maps(C)
        for loop, co in zip(mesh.loops, coords):
            loop[mesh.layer].uv = co
        mesh.faces[2].hide_set(True)
        mesh.update()
        del mesh, loop
        select(0, 1)
        held = C.window_manager.axismeld_uv_fields
        assert C.space_data.uv_editor.show_pixel_coords
        old = (-1.25, 2.75)
        before = snapshot()
    yield from range(6)

    def send(key, value='PRESS', at=end, **kwargs):
        win.event_simulate(type=key, value=value, x=region.x + at[0], y=region.y + at[1], **kwargs)
        yield from range(3)

    def active():
        assert region.as_pointer() in brush._active, [op.bl_idname for op in win.modal_operators]
        return brush._active[region.as_pointer()].placement

    def begin():
        yield from send('MOUSEMOVE', 'NOTHING', start)
        yield from send('INSERT', at=start)
        yield from send('INSERT', 'RELEASE', start)
        assert active().position is not None

    def end_drag(button, point):
        yield from send(button, 'RELEASE', point)
        assert not brush._active and not any(op.bl_idname.startswith('UV_OT_') for op in win.modal_operators)

    for name in tuple(REPORT['remaining']):
        save()
        print('PIVOT017', name, flush=True)
        with view():
            C.space_data.uv_editor.show_pixel_coords = True
            C.edit_object.data.uv_layers.active_index = 0
            command('reset_pivot')
            select(0, 1)
            assert snapshot() == before
            assert C.space_data.axismeld_uv_pivot_set(pivot.CUSTOM, old)
        yield from range(6)
        with view():
            check(pivot.CUSTOM, old)
        if name == 'drag':
            yield from begin()
            yield from send('LEFTMOUSE', at=start)
            yield from send('MOUSEMOVE', 'NOTHING', end)
            with view():
                close(active().position, uv(end))
                check(pivot.CUSTOM, old)
            yield from end_drag('LEFTMOUSE', end)
            with view():
                check(pivot.CUSTOM, uv(end))
                command('get_position')
                close(held.position, uv(end))
                assert snapshot() == before
            yield from begin()
            yield from send('MIDDLEMOUSE', at=end)
            yield from send('MOUSEMOVE', 'NOTHING', start)
            yield from end_drag('MIDDLEMOUSE', start)
            with view():
                check(pivot.CUSTOM, uv(start))
                C.space_data.uv_editor.show_pixel_coords = False
                check(pivot.CUSTOM, uv(start))
                assert snapshot() == before
        elif name == 'cancel':
            for key in ('INSERT', 'ESC', 'RIGHTMOUSE'):
                yield from begin()
                yield from send('LEFTMOUSE', at=start)
                yield from send('MOUSEMOVE', 'NOTHING', end)
                yield from send(key)
                yield from send(key, 'RELEASE')
                yield from end_drag('LEFTMOUSE', end)
                with view():
                    check(pivot.CUSTOM, old)
                    assert snapshot() == before
        elif name == 'snap':
            yield from begin()
            yield from send('LEFTMOUSE', at=start)
            yield from send('X', at=snap)
            with view():
                steps = C.space_data.axismeld_grid_increment(region)
                close(steps, (.25, .125))
                expected = tuple(round(k / step) * step for k, step in zip(uv(snap), steps))
                close(active().position, expected)
            yield from send('V', at=snap)
            close(active().position, selected)
            yield from send('V', 'RELEASE', snap)
            close(active().position, expected)
            yield from send('X', 'RELEASE', snap)
            close(active().position, uv(snap))
            yield from send('V', at=snap)
            yield from end_drag('LEFTMOUSE', snap)
            yield from send('V', 'RELEASE', snap)
            with view():
                check(pivot.CUSTOM, selected)
                assert snapshot() == before
                REPORT['details']['selected_uv'] = list(selected)
        elif name == 'bindings':
            km = C.window_manager.keyconfigs.user.keymaps['UV Editor']
            km.keymap_items.new('uv.select_all', 'V', 'PRESS')
            C.window_manager.keyconfigs.update()
            yield from range(5)
            try:
                yield from begin()
                yield from send('V', at=snap)
                assert not active().snapped
                close(active().position, uv(snap))
                yield from send('V', 'RELEASE', snap)
                yield from send('X', at=snap, ctrl=True)
                assert not active().snapped
                yield from send('X', 'RELEASE', snap, ctrl=True)
                yield from send('LEFTMOUSE', at=snap)
                yield from end_drag('LEFTMOUSE', snap)
                with view():
                    check(pivot.CUSTOM, uv(snap))
                    assert snapshot() == before
            finally:
                # Updating user keymaps rebuilds both the map and item RNA wrappers.
                items = C.window_manager.keyconfigs.user.keymaps['UV Editor'].keymap_items
                override, = (i for i in items if i.idname == 'uv.select_all' and i.type == 'V'
                             and i.value == 'PRESS' and i.is_user_defined)
                items.remove(override)
                C.window_manager.keyconfigs.update()
        elif name == 'transform':
            with view():
                command('rotate_left', 45)
                changed = snapshot()
                assert changed[2:] == before[2:]
                for (co, *flags), (original, *saved) in zip(changed[:2], before[:2]):
                    delta = Vector(original) - Vector(old)
                    expected = Vector(old) + Vector((delta.x - delta.y, delta.x + delta.y)) / math.sqrt(2)
                    close(co, expected)
                    assert saved == flags
            yield from range(6)
            with view():
                check(pivot.CUSTOM, old)
                mesh, = maps(C)
                for loop, (co, *_) in zip(mesh.loops[:2], before):
                    loop[mesh.layer].uv = co
                mesh.update()
                del mesh, loop
                assert snapshot() == before
        elif name == 'swap':
            with view():
                select(2, 3)
            yield from range(8)
            with view():
                check(pivot.INACTIVE, old)
                command('get_position')
                close(held.position, (Vector(coords[2]) + Vector(coords[3])) * .5)
                command('pivot', 8)
                corner = tuple(map(max, zip(coords[2], coords[3])))
                check(8, corner)
                select(0, 1)
            yield from range(6)
            with view():
                check(pivot.INACTIVE, corner)
                assert snapshot() == before
        elif name == 'layer':
            with view():
                C.edit_object.data.uv_layers.active_index = 1
            yield from range(8)
            with view():
                assert C.edit_object.data.uv_layers.active.name == 'Lightmap'
                check(pivot.INACTIVE, old)
                C.edit_object.data.uv_layers.active_index = 0
                assert snapshot() == before
        elif name == 'manual':
            with view():
                C.space_data.cursor_location = (192, 336)
                select(2, 3)
            yield from range(8)
            with view():
                check(pivot.INACTIVE, (.25, .875), mode='CURSOR')
                command('pivot', 0)
                C.space_data.pivot_point = 'MEDIAN_POINT'
                select(0, 1)
            yield from range(6)
            with view():
                check(pivot.INACTIVE, mode='MEDIAN_POINT')
                command('reset_pivot')
                check(pivot.INACTIVE)
                assert snapshot() == before
        elif name == 'areas':
            source.ui_type = 'UV'
            source.tag_redraw()
            yield from range(10)
            other = next(r for r in source.regions if r.type == 'WINDOW')
            second = (1.625, -.875)
            with C.temp_override(window=main, area=source, region=other):
                space = C.space_data
                space.uv_editor.show_pixel_coords = False
                assert space.axismeld_uv_pivot_set(pivot.CUSTOM, second)
                # Reject applying the current area selection to another area's space.
                assert not area.spaces.active.axismeld_uv_pivot_set(4, (1, 1))
                check(pivot.CUSTOM, second)
            yield from range(6)
            with view():
                check(pivot.CUSTOM, old)
                command('reset_pivot')
                check(pivot.INACTIVE, old)
            with C.temp_override(window=main, area=source, region=other):
                check(pivot.CUSTOM, second)
                assert snapshot() == before
        else:
            raise AssertionError(name)
        REPORT['completed'].append(name)
        REPORT['remaining'].remove(name)
        save()
    REPORT['passed'] = True
    save()
    print('AXISMELD_017_UV_PIVOT_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .032
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        REPORT['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
