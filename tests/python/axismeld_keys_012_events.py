# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#93 isolated event replay for 0.1.12 deltas, with an optional AM_KEYS012 group."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.anim_utils import action_get_channelbag_for_slot
from axismeld.uv_editor.buttons import active_mask

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and ART.is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
GROUP = os.environ.get('AM_KEYS012', 'ALL')
assert GROUP in {'ALL', 'UV', 'SCULPT', 'GRAPH', 'SURFACE'}
cases = []


def wait(n=6):
    for _ in range(n):
        yield


def check(label, actual, expected):
    cases.append((label, actual, expected))
    (ART / 'keys012.json').write_text(json.dumps(cases, indent=2), encoding='utf8')
    print('KEYS012', cases[-1], flush=True)
    assert actual == expected, cases[-1]


def suite():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
    C.preferences.view.smooth_view = 0
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(12)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)

    def region():
        return ((area.axismeld_active_view_region if area.type == 'VIEW_3D' else None)
                or next(r for r in area.regions if r.type == 'WINDOW'))

    def override():
        return C.temp_override(window=win, area=area, region=region())

    def tap(key, **mods):
        r = region()
        pos = dict(x=r.x + r.width // 2, y=r.y + r.height // 2)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **pos)
        yield from wait(2)
        win.event_simulate(type=key, value='PRESS', **mods, **pos)
        yield from wait(3)
        win.event_simulate(type=key, value='RELEASE', **mods, **pos)
        yield from wait()

    with override():
        assert bpy.ops.mesh.primitive_cube_add(calc_uvs=True) == {'FINISHED'}
        obj = C.active_object
    yield from wait()
    ts = C.tool_settings
    if GROUP == 'SURFACE':
        from axismeld import menubar_runtime
        from axismeld.uv_editor import surface, viewport
        from axismeld.uv_editor.geometry import maps
        with override():
            bpy.ops.object.mode_set(mode='EDIT')
            ts.mesh_select_mode = (False, True, False)
            bpy.ops.mesh.select_all(action='DESELECT')
            m, = maps(C)
            edge = next(loops[0].edge for loops in m.edges.values() if len(loops) == 2)
            edge.select_set(True)
            bmesh.update_edit_mesh(obj.data, destructive=False)
        yield from wait(12)
        r = region()
        pos = dict(x=r.x + r.width // 5, y=r.y + r.height // 3)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **pos)
        yield from wait()
        for key in ('X', 'S'):
            with override():
                assert bpy.ops.uv.axismeld_uv_surface(
                    'INVOKE_DEFAULT', action='surface_cut', source=menubar_runtime.source_token(C),
                    stamp=viewport._stamp(C)) == {'RUNNING_MODAL'}
            yield from wait()
            assert surface._handles
            for phase in ('PRESS', 'RELEASE'):
                win.event_simulate(type=key, value=phase, **pos)
                yield from wait()
            assert not surface._handles
            with override():
                m, = maps(C)
                check('3D UV ' + key, len({m.segment(l) for l in m.loops if l.edge.select}),
                      2 if key == 'X' else 1)
            assert not win.modal_operators
    if GROUP in {'ALL', 'UV'}:
        ts.mesh_select_mode = (False, True, False)
        for alt in (False, True):
            yield from tap('F12', alt=alt)
            check('object F12 ' + str(alt), (C.mode, active_mask(ts)),
                  ('EDIT_MESH', 'island' if alt else 'uv'))
            if not alt:
                with override():
                    bpy.ops.object.mode_set(mode='OBJECT')
                yield from wait()
        for alt in (False, True):
            yield from tap('F12', alt=alt)
            check('mesh F12 ' + str(alt), active_mask(ts), 'island' if alt else 'uv')
        for editor in ('3D', 'UV'):
            with override():
                ts.use_uv_select_island = False
                ts.mesh_select_mode = (False, False, True)
                bpy.ops.mesh.select_all(action='SELECT')
            if editor == 'UV':
                area.ui_type = 'UV'
                yield from wait(18)
                assert area.type == 'IMAGE_EDITOR' and area.spaces.active.mode == 'UV'
            yield from tap('F12', ctrl=True)
            check(editor + ' Ctrl+F12', (active_mask(ts), obj.data.total_vert_sel), ('uv', 8))
        yield from tap('D', alt=True)
        check('UV Alt+D', obj.data.total_vert_sel, 0)
        area.type = 'VIEW_3D'
        yield from wait(18)
        with override():
            bpy.ops.object.mode_set(mode='OBJECT')
        yield from wait()
    if GROUP in {'ALL', 'SCULPT'}:
        with override():
            assert bpy.ops.object.mode_set(mode='SCULPT') == {'FINISHED'}
        yield from wait(15)
        for key, name in zip(('ZERO', 'ONE', 'TWO', 'THREE', 'FOUR', 'FIVE', 'SIX'),
                             ('Mask', 'Draw', 'Smooth', 'Relax Slide', 'Grab', 'Pinch/Magnify',
                              'Flatten/Contrast'), strict=True):
            yield from tap(key, ctrl=True)
            ref = ts.sculpt.brush_asset_reference
            check('Ctrl+' + key, ref and ref.relative_asset_identifier.replace('\\', '/'),
                  'brushes/essentials_brushes-mesh_sculpt.blend/Brush/' + name)
        with override():
            bpy.ops.paint.mask_flood_fill(mode='VALUE', value=0.25)
        for key, mods, value in (('I', dict(ctrl=True, shift=True), .75), ('U', dict(shift=True), 0.)):
            yield from tap(key, **mods)
            mask = obj.data.attributes.get('.sculpt_mask')
            values = [p.value for p in mask.data] if mask else [0.] * 8
            check('mask ' + key, values, [value] * 8)
        with override():
            bpy.ops.object.mode_set(mode='OBJECT')
        yield from wait()
    if GROUP in {'ALL', 'GRAPH'}:
        paths = ('location', 'rotation_euler', 'scale')
        for path in paths:
            for frame, v in ((1, 1.), (40, 2.), (79, 1.)):
                getattr(obj, path)[0] = v
                assert obj.keyframe_insert(data_path=path, index=0, frame=frame)
        ad = obj.animation_data
        bag = action_get_channelbag_for_slot(ad.action, ad.action_slot)
        curves = [bag.fcurves.find(p, index=0) for p in paths]
        area.type = 'GRAPH_EDITOR'
        yield from wait(20)
        with override():
            bpy.ops.anim.channels_select_all(action='DESELECT')
        for fc in curves:
            fc.select = True
        samples = [[fc.evaluate(t) for t in range(1, 80)] for fc in curves]
        for index, key in enumerate(('W', 'E', 'R', 'I')):
            frame = 8 + index * 6
            win.scene.frame_set(frame)
            yield from wait()
            yield from tap(key, **(dict(alt=True) if key == 'I' else dict(ctrl=True, shift=True)))
            check('insert ' + key, [any(p.co.x == frame for p in fc.keyframe_points) for fc in curves],
                  [i == index or index == 3 for i in range(3)])
            assert all(fc.select for fc in curves)
            assert max(abs(fc.evaluate(t) - vs[t-1]) for fc, vs in zip(curves, samples)
                       for t in range(1, 80)) < 1e-4
        for fc in curves:
            for p in fc.keyframe_points:
                p.select_control_point = p.select_left_handle = p.select_right_handle = p.co.x == 40
        for key, frame in (('ZERO', 41.), ('NINE', 40.)):
            yield from tap(key, shift=True)
            check('shift+' + key, [p.co.x for fc in curves for p in fc.keyframe_points
                                  if p.select_control_point], [frame] * 3)
    print('KEYS012_PASS', GROUP, len(cases), flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .02
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
