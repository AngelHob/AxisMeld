# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop, --factory-startup --offline-mode --enable-event-simulate."""
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

import bmesh
import bpy
from mathutils import Vector

from axismeld.uv_editor import precision, shortcuts
from axismeld.uv_editor.navigation import visible_bounds


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
DONE = {'FINISHED'}
CASES = ('stack', 'pixel', 'dynamic', 'rotate', 'scale', 'external', 'rebind', 'disable')
requested = os.environ.get('AXISMELD_016_PRECISION_CASES', 'all')
RUN = set(CASES if requested == 'all' else requested.split(','))
assert RUN and RUN <= set(CASES), RUN


def wait(n=4):
    for _ in range(n):
        yield


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    data = bpy.data.meshes.new('Precision')
    data.from_pydata([(3 * i + x, y, 0) for i in range(3) for x, y in ((0, 0), (1, 0), (0, 1))],
                     [], [(0, 1, 2), (3, 4, 5), (6, 7, 8)])
    data.update()
    data.uv_layers.new(name='Game')
    data.uv_layers.new(name='Untouched')
    data.uv_layers.active_index = 0
    obj = bpy.data.objects.new('Precision', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    ts = C.tool_settings
    ts.use_uv_select_sync = True
    ts.use_uv_select_island = ts.use_proportional_edit = False
    ts.uv_sticky_select_mode = 'SHARED_LOCATION'
    ts.mesh_select_mode = (True, False, False)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    assert bpy.ops.uv.select_all(action='DESELECT') == DONE
    C.space_data.image = bpy.data.images.new('Wide', width=512, height=256)
    C.space_data.show_gizmo = False
    assert bpy.ops.image.view_all(fit_view=True) == DONE


def snapshot():
    assert not any(op.bl_idname.startswith('TRANSFORM_OT_') for win in C.window_manager.windows
                   for op in win.modal_operators)
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    a, b = bm.loops.layers.uv.values()
    return [(tuple(l[a].uv), tuple(l[b].uv), l.uv_select_vert, l.face.hide)
            for f in bm.faces for l in f.loops]


def close(a, b):
    assert (Vector(a) - Vector(b)).length < 3e-6, (tuple(a), tuple(b))


def suite():
    main, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not main.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from wait(24)
    area = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(window=main, area=area, region=region):
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from wait(20)
    win = next(w for w in C.window_manager.windows if w.parent == main)
    area = next(a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def uv(x, y):
        return Vector(region.view2d.region_to_view(x, y))

    with view():
        fixture()
    yield from wait(10)
    with view():
        assert shortcuts.enabled(C)
        left, bottom, right, top = visible_bounds(C)
        x, y = int((left + right) / 2), int((bottom + top) / 2)
        start, end = (x - 84, y - 48), (x, y)
        # A coincident corner on another shell wins at 11 px. The 16 px
        # horizontal alternative would win in uncorrected UV distance.
        target = uv(x, y + 11)
        source = Vector((-1.75, 2.125))
        coords = (source, target, (3, 3), target, uv(x + 16, y), (4, 4),
                  uv(x, y), (5, 5), (6, 5))
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        if not bm.uv_select_sync_valid:
            bm.uv_select_sync_from_mesh(sticky_select_mode=C.tool_settings.uv_sticky_select_mode)
        for face in bm.faces:
            face.uv_select = False
        for i, loop in enumerate(l for face in bm.faces for l in face.loops):
            loop[bm.loops.layers.uv.active].uv = coords[i]
            loop.uv_select_vert = i < 2
            loop.uv_select_edge = False
        bm.faces.ensure_lookup_table()
        bm.faces[2].hide_set(True)
        bm.uv_select_sync_to_mesh()
        bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
        del bm, loop
        fields = C.window_manager.axismeld_uv_fields
        fields.axis, fields.move_snap, fields.move_increment = 'OFF', 'ABS', .125
        fields.keep_spacing = False
        grid = C.space_data.uv_editor
        grid.grid_shape_source = 'FIXED'
        grid.custom_grid_subdivisions = (4, 8)
        assert bpy.ops.ed.undo_push(message='Before UV precision') == DONE
        before = snapshot()
        assert sum(p[2] for p in before) == 2
        from axismeld.uv_editor.geometry import maps
        assert sum(len(m.selected) for m in maps(C)) == 2
        center = (source + target) * .5
        move = uv(*end) - uv(*start)
        assert center.x < 0 and center.y > 1

    def send(key, value='PRESS', xy=end, **kwargs):
        win.event_simulate(type=key, value=value, x=region.x + xy[0], y=region.y + xy[1], **kwargs)
        yield from wait()

    preview = {}
    cls = precision.UV_OT_axismeld_uv_precision
    original = cls._update

    def observe(op, context, *args):
        original(op, context, *args)
        preview.update(mode=op.mode, coords=[p.copy() for _, _, p in op.changes])

    def drag(tool='move', pre=False):
        with view():
            assert bpy.ops.wm.tool_set_by_id(name='builtin.' + tool, space_type='IMAGE_EDITOR') == DONE
        yield from wait()
        preview.clear()
        yield from send('MOUSEMOVE', 'NOTHING', start)
        if pre:
            yield from send('J', xy=start)
        mods = dict(key_modifier='J') if pre else {}
        yield from send('LEFTMOUSE', 'PRESS', start, **mods)
        yield from send('MOUSEMOVE', 'NOTHING', end, **mods)
        assert precision._active and preview, (tool, [op.bl_idname for op in win.modal_operators])

    def check(mode, delta=None):
        assert preview['mode'] == mode, (mode, preview)
        if delta is not None:
            a, b = preview['coords']
            close(a, source + delta)
            close(b, target + delta)

    def cancel(lost=False):
        if lost:
            yield from send('WINDOW_DEACTIVATE', 'NOTHING')
        else:
            yield from send('ESC')
            yield from send('ESC', 'RELEASE')
        yield from send('LEFTMOUSE', 'RELEASE')
        assert not precision._active and not precision._held
        with view():
            assert snapshot() == before

    def snapped(p, size):
        return Vector(round(v * n) / n for v, n in zip(p, size))

    with patch.object(cls, '_update', observe):
        if 'stack' in RUN:
            print('PRECISION016', 'stack', flush=True)
            yield from drag()
            check('ABS')
            initial = preview['coords']
            yield from send('X')
            offset = snapped(center + move, (4, 8)) - center
            check('GRID', offset)
            yield from send('V')
            check('POINT', target - center)
            yield from send('X', repeat=True)
            check('POINT', target - center)
            yield from send('J')
            check('STEP', snapped(move, (8, 8)))
            yield from send('J', 'RELEASE')
            check('POINT', target - center)
            yield from send('V', 'RELEASE')
            check('GRID', offset)
            yield from send('X', 'RELEASE')
            check('ABS')
            assert preview['coords'] == initial
            yield from send('V')
            yield from send('MOUSEMOVE', 'NOTHING', start)
            check('POINT', Vector((0, 0)))
            yield from send('MOUSEMOVE', 'NOTHING', end)
            check('POINT', target - center)
            yield from send('LEFTMOUSE', 'RELEASE')
            yield from send('V', 'RELEASE')
            with view():
                assert not precision._active
                after = snapshot()
                for i in (0, 1):
                    close(after[i][0], coords[i] + target - center)
                    assert after[i][1:] == before[i][1:]
                assert after[2:] == before[2:]
                assert fields.move_snap == 'ABS' and not fields.keep_spacing
                assert bpy.ops.ed.undo() == DONE
            yield from wait(8)
            with view():
                assert snapshot() == before
                fields = C.window_manager.axismeld_uv_fields
            print('PASS_PRECISION016 stack', flush=True)

        fields.axis = 'V'
        print('PRECISION016', 'grid', flush=True)
        for kind in ('PIXEL', 'DYNAMIC'):
            if kind.lower() not in RUN:
                continue
            with view():
                C.space_data.uv_editor.grid_shape_source = kind
                steps = C.space_data.axismeld_grid_increment(region)
                if kind == 'PIXEL':
                    close(steps, (1 / 512, 1 / 256))
                else:
                    assert steps[0] == steps[1] and steps[0] in [8. ** i for i in range(-8, 0)]
            yield from drag(pre=kind == 'PIXEL')
            if kind == 'PIXEL':
                check('OFF', Vector((0, move.y)))
                yield from send('J', 'RELEASE')
                check('ABS')
            yield from send('X')
            check('GRID', Vector((0, round((center.y + move.y) / steps[1]) * steps[1] - center.y)))
            yield from send('V')
            check('POINT', Vector((0, target.y - center.y)))
            yield from send('X', 'RELEASE')
            check('POINT', Vector((0, target.y - center.y)))
            yield from send('V', 'RELEASE')
            yield from cancel()
            print('PASS_PRECISION016', kind.lower(), flush=True)

        print('PRECISION016', 'step', flush=True)
        fields.angle_snap = fields.scale_snap = 'ABS'
        fields.angle_increment, fields.scale_increment = 17., .31
        fields.axis = 'OFF'
        for tool in ('rotate', 'scale'):
            if tool not in RUN:
                continue
            yield from drag(tool)
            initial = preview['coords']
            yield from send('J')
            check('STEP')
            assert preview['coords'] != initial
            yield from send('J', 'RELEASE')
            check('ABS')
            assert preview['coords'] == initial
            yield from cancel()
            print('PASS_PRECISION016', tool, flush=True)

        if 'external' in RUN:
            yield from drag()
            # An external operator edited one corner. Never partially overwrite its work.
            with view():
                mesh = C.edit_object.data
                edit = bmesh.from_edit_mesh(mesh)
                edit.faces.ensure_lookup_table()
                loop = edit.faces[0].loops[0]
                layer = edit.loops.layers.uv.active
                loop[layer].uv.x += .25
                bmesh.update_edit_mesh(mesh, destructive=False)
                changed = snapshot()
            yield from send('LEFTMOUSE', 'RELEASE')
            with view():
                assert not precision._active and snapshot() == changed
                loop[layer].uv = before[0][0]
                bmesh.update_edit_mesh(mesh, destructive=False)
                assert snapshot() == before
            print('PASS_PRECISION016 external', flush=True)

        print('PRECISION016', 'custom', flush=True)
        configs = C.window_manager.keyconfigs

        def binding():
            return next(item for item in configs.user.keymaps['UV Editor'].keymap_items
                        if item.idname == 'uv.axismeld_uv_hold_step')

        for key in ('F8', None):
            group = 'rebind' if key else 'disable'
            if group not in RUN:
                continue
            if key:
                binding().type = key
            else:
                binding().active = False
            configs.update()
            yield from wait()
            yield from drag()
            yield from send('J')
            check('ABS')
            yield from send('J', 'RELEASE')
            yield from send('F8')
            check('STEP' if key else 'ABS')
            yield from send('F8', 'RELEASE')
            yield from cancel(lost=not key)
            print('PASS_PRECISION016', group, flush=True)
    print('AXISMELD_016_PRECISION_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
