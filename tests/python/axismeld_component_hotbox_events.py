# SPDX-License-Identifier: GPL-2.0-or-later
"""Actual RMB ownership, component state, cancellation and native fallback."""
import os
import json
import numpy as np
from pathlib import Path
import sys
import traceback
import bpy
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False


def check(value, message):
    if not value:
        raise AssertionError(message)


def settle():
    for _ in range(6):
        yield


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    from axismeld import adapter
    win = bpy.context.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    cx, cy = region.x + region.width // 2, region.y + region.height // 2
    pos = [cx, cy]
    scale = bpy.context.preferences.system.ui_scale
    def event(kind, value='PRESS', delta=None, **kwargs):
        if delta is not None:
            pos[:] = (int(cx + delta[0]*scale), int(cy + delta[1]*scale))
        win.event_simulate(type=kind, value=value, x=pos[0], y=pos[1], **kwargs)
    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)
    def modals():
        return [op.bl_idname for op in win.modal_operators]
    from axismeld_hotbox_image_fixture import (observed_radial_rectangles,
        observed_menu_rectangles, menu_background_mask)
    from axismeld import hotbox_runtime
    for colors in (bpy.context.preferences.themes[0].user_interface.wcol_menu,
                   bpy.context.preferences.themes[0].user_interface.wcol_menu_back,
                   bpy.context.preferences.themes[0].user_interface.wcol_menu_item):
        colors.inner = colors.inner_sel = (.8, .04, .65, 1)
    with override():
        hotbox_runtime.reload_settings(bpy.context, session={'schema_version': 1, 'settings': {
            'transparency': 0, 'appearance': {'theme_background': True, 'brightness': 0}}})
    def observe(empty=False):
        name = 'empty-rmb-' + bpy.app.translations.locale if empty else 'component-input'
        path = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', root)) / (name + '.png')
        with override():
            bpy.ops.screen.screenshot(filepath=str(path))
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            width, height = image.size
            pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
            directions = ('N', 'S') if empty else ('N','NE','E','SE','S','SW','W')
            ring = observed_radial_rectangles(pixels, scale, directions)
            boxes = observed_menu_rectangles(menu_background_mask(pixels), 35*scale, 13*scale)
            if empty:
                # Header and sidebar buttons may also use the diagnostic menu color.
                nearby = {r for r in boxes if abs((r[0]+r[2])/2-cx) <= 400*scale
                          and r[1] <= cy+100*scale and r[3] >= cy-200*scale}
                check(nearby == set(ring['rects'].values()), 'Unexpected empty RMB list or button: ' + str(nearby))
            # A wrapped final column can contain just one normal 18px row.
            # The companion check also requires its top to align below South.
            columns = [r for r in boxes if r[2]-r[0] > 80*scale]
            return ring, columns
        finally:
            bpy.data.images.remove(image)
    captured = False
    def gesture(delta, cancel=False, trigger='RIGHTMOUSE', during=None, companion_row=None,
                via_uv=False, release_only=False, uv_stroke=None):
        nonlocal captured
        event('MOUSEMOVE', 'NOTHING', (0, 0))
        yield from settle()  # Scene setup must reach the GPU before the PRESS pick.
        event(trigger)
        yield from settle()
        check(modals().count('VIEW3D_OT_axismeld_hotbox') == 1, 'RMB must immediately open one component session: ' + str((bpy.context.mode, [(o.name,o.mode,o.select_get()) for o in bpy.context.scene.objects], modals())))
        if not captured:
            with override():
                bpy.ops.screen.screenshot(filepath=str(Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', root)) / 'component-ring.png'))
            captured = True
        ring, columns = observe()
        if during is not None:
            during()
        if via_uv:
            left, bottom, right, top = ring['rects']['E']
            if uv_stroke:
                pos[:] = (cx + round(uv_stroke[0]*scale), cy)
            else:
                pos[:] = (round((left + right) / 2), round((bottom + top) / 2))
            event('MOUSEMOVE', 'NOTHING')
            yield from settle()
            artifacts = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', root))
            yield from settle()  # Pass the 140 ms stationary dwell and a second draw.
            check(modals().count('VIEW3D_OT_axismeld_hotbox') == 1, 'UV must retain the same RMB session')
            if delta in ('UV', 'Shell'):
                with override():
                    path = artifacts / 'component-uv-ring.png'
                    bpy.ops.screen.screenshot(filepath=str(path))
                image = bpy.data.images.load(str(path), check_existing=False)
                try:
                    width, height = image.size
                    pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
                    boxes = observed_menu_rectangles(menu_background_mask(pixels), 35*scale, 13*scale)
                    near = [r for r in boxes if abs((r[0]+r[2])/2-pos[0]) < 245*scale and
                            abs((r[1]+r[3])/2-pos[1]) < 95*scale and r[3]-r[1] <= 27*scale]
                    check(len(near) == 2, 'Expected just UV and UV Shell, found ' + repr(near))
                    check(not any(r[2]-r[0] > 80*scale and r[3]-r[1] > 100*scale and
                                  abs((r[0]+r[2])/2-pos[0]) <= 350*scale for r in boxes),
                          'Parent companion list is visible in UV ring')
                    x0,y0,x1,y1 = sorted(near, key=lambda r: r[1])[int(delta == 'UV')]
                    if uv_stroke:
                        check(abs((x0+x1)/2-pos[0]) <= 2*scale, 'UV Shell must align with the turn')
                        pos[1] -= round(uv_stroke[1]*scale)
                    else:
                        pos[:] = (round((x0+x1)/2), round((y0+y1)/2))
                finally:
                    bpy.data.images.remove(image)
                event('MOUSEMOVE', 'NOTHING')
                yield from settle()
                with override():
                    bpy.ops.screen.screenshot(filepath=str(artifacts / ('component-uv-' + delta + '.png')))
                event(trigger, 'RELEASE')
                yield from settle()
                check(not modals(), 'UV release left handlers: ' + str(modals()))
                return
            # The parent's center can now belong to UV Shell. Arm a return by
            # leaving the child center, then revisit this turn to expose siblings.
            turn = tuple(pos)
            pos[1] -= round(55 * scale)
            event('MOUSEMOVE', 'NOTHING')
            yield from settle()
            pos[:] = turn
            event('MOUSEMOVE', 'NOTHING')
            yield from settle()
        # PRESS/GPU pick and physical-origin cancellation stay at (cx, cy).
        # Only visible target coordinates follow the actually rendered composition.
        if companion_row is not None:
            with override():
                pending = list(json.loads(hotbox_runtime.snapshot(bpy.context))['menus'])
            while pending:
                node = pending.pop()
                if node['id'] == 'context.component_menu':
                    rows = node['children']; break
                pending.extend(node['children'])
            # On a short window the complete menu wraps below the fixed center.
            top = ring['rects']['S'][1] - 12*scale
            columns = sorted(r for r in columns if abs(r[3]-top) <= 4*scale)
            check(columns, 'No visible companion columns')
            column = columns[0]
            heights = [4.5 if item['kind'] == 'separator' and not item['label'] else 18 for item in rows]
            check(abs(sum((r[3]-r[1])/scale for r in columns)-sum(heights)) <= 6*len(columns),
                  'Expected complete 18px component menu: ' + repr((column, scale, sum(heights))))
            used = 0
            for item, height in zip(rows, heights):
                if item['id'] == 'context.component_menu.' + companion_row:
                    # Stay away from the physical press cancel disk and Options column.
                    check(used + height <= (column[3]-column[1])/scale + 3, 'Selection group wrapped')
                    pos[:] = (int(column[0]+55*scale), round(column[3]-(used+height/2)*scale))
                    break
                used += height
            else:
                raise AssertionError('Missing companion row ' + companion_row)
        elif isinstance(delta, str):
            direction = delta.removesuffix('-outer')
            # Test real visible buttons as well as long rays and absent slots.
            left, bottom, right, top = ring['rects']['NE' if direction == 'NW' else direction]
            target_x, target_y = (left + right) / 2, (bottom + top) / 2
            if delta.endswith('-outer'):
                if direction == 'N':
                    target_y = min(win.height - 2, ring['center'][1] + 260 * scale)
                else:
                    target_x = cx + (280 if 'E' in direction else -280) * scale
                    if len(direction) == 2:
                        target_y = cy + (150 if 'N' in direction else -150) * scale
            pos[:] = (round(target_x), round(target_y))
        else:
            check(delta == (0, 0), 'Expected a visible direction or the physical press origin')
            pos[:] = (cx, cy)
        if not release_only:
            event('MOUSEMOVE', 'NOTHING')
            yield from settle()
        if cancel:
            event('ESC')
            yield from settle()
            event('ESC', 'RELEASE')
        event(trigger, 'RELEASE')
        yield from settle()
        if delta in {'SW', 'SW-outer'} and not cancel:
            from axismeld import face_corners
            check(modals() == ['MESH_OT_axismeld_face_corners'] and face_corners._session is not None,
                  'Vertex Face should take exclusive ownership after RMB: ' + str(modals()))
            check(bpy.context.mode == 'EDIT_MESH', 'Vertex Face should enter Edit Mode')
            event('ESC')
            yield from settle()
            event('ESC', 'RELEASE')
            yield from settle()
            check(face_corners._session is None and bpy.context.mode == 'OBJECT',
                  'Esc should close Vertex Face and restore Object Mode')
            print('PASS Vertex Face entry and Esc restoration', delta, flush=True)
        check(not modals(), 'component release left handlers: ' + str(modals()))
    with override():
        check(adapter.available(bpy.context, 'mode.object')[0], 'idempotent Object Mode must be available')
        check(adapter.run(bpy.context, 'mode.object', invoke=False) == {'FINISHED'}, 'Object Mode failed')
        check(adapter.run(bpy.context, 'mode.object', invoke=False) == {'FINISHED'}, 'Object Mode second call failed')
    event('MOUSEMOVE', 'NOTHING', (0, 0))
    yield from settle()
    for delta, mask in [('N', (False,True,False)), ('W', (True,False,False)),
                        ('S', (False,False,True)), ('N', (False,True,False))]:
        yield from gesture(delta)
        check(bpy.context.mode == 'EDIT_MESH' and tuple(bpy.context.tool_settings.mesh_select_mode) == mask,
              'RMB direction must select the specified component mode')
    for samples in ((36,), (50,), (80,), (36, 50, 80)):
        event('MOUSEMOVE', 'NOTHING', (0, 0))
        yield from settle()
        event('RIGHTMOUSE')
        yield from settle()
        visible, _ = observe()
        check(np.allclose(visible['center'], (cx, cy), atol=2*scale), 'RMB ring displaced from press')
        for d in samples[:-1]:
            event('MOUSEMOVE', 'NOTHING', (d, d))
            yield from settle()
        event('RIGHTMOUSE', 'RELEASE', (samples[-1], samples[-1]))
        yield from settle()
        check(not modals() and bpy.context.mode == 'OBJECT', 'NE release selected Edge: ' + repr(samples))
        yield from gesture('N')
        check(bpy.context.mode == 'EDIT_MESH' and tuple(bpy.context.tool_settings.mesh_select_mode) == (False, True, False),
              'N must restore Edge after each NE trial')
    print('PASS NE Object Mode direct and continuous 36/50/80, fixed center', flush=True)
    for stroke in ((80, 36), (180, 100)):
        yield from gesture('Shell', via_uv=True, uv_stroke=stroke)
        settings = bpy.context.tool_settings
        check(settings.use_uv_select_sync and settings.use_uv_select_island and
              tuple(settings.mesh_select_mode) == (False, False, True), 'UV Shell turn ' + str(stroke))
        yield from gesture('UV', via_uv=True)
        check(not settings.use_uv_select_island, 'UV must clear the previous island state')
    yield from gesture('Shell', via_uv=True)
    ts = bpy.context.tool_settings
    check(ts.use_uv_select_sync and ts.use_uv_select_island and tuple(ts.mesh_select_mode) == (False, False, True),
          'RMB E then S should activate the UV Shell mask')
    yield from gesture('UV', via_uv=True)
    check(not ts.use_uv_select_island and tuple(ts.mesh_select_mode) == (True, False, False)
          and ts.uv_sticky_select_mode == 'SHARED_LOCATION', 'RMB E then E should activate UV points')
    print('PASS UV Shell and UV point masks from the two-button ring', flush=True)
    yield from gesture('NE', via_uv=True)
    check(bpy.context.mode == 'OBJECT', 'RMB via UV must still enter Object Mode on visible NE')
    yield from gesture('W', via_uv=True)
    check(bpy.context.mode == 'EDIT_MESH' and tuple(bpy.context.tool_settings.mesh_select_mode) == (True, False, False),
          'RMB via UV must still select vertices on W')
    def check_multi(origin):
        check(bpy.context.mode == 'EDIT_MESH' and all(bpy.context.tool_settings.mesh_select_mode),
              f'{origin} should enter Multi, got {bpy.context.mode}, '
              f'{tuple(bpy.context.tool_settings.mesh_select_mode)}')
    yield from gesture('SE', via_uv=True)
    check_multi('SE after UV')
    yield from gesture('W')
    for delta, cancel in [('NW-outer', False), ((0, 0), False), ('NE', True)]:
        yield from gesture(delta, via_uv=True, cancel=cancel)
        check(bpy.context.mode == 'EDIT_MESH' and tuple(bpy.context.tool_settings.mesh_select_mode) == (True, False, False),
              'NW toward Vertex, origin or Esc after UV must keep Vertex mode')
    yield from gesture('NE-outer', via_uv=True, release_only=True)
    check(bpy.context.mode == 'OBJECT', 'RMB via UV to outer NE on release must enter Object Mode')
    print('PASS UV ring return to visible and outer sibling, final release, origin, Multi, missing NW and Esc', flush=True)
    yield from gesture('N')
    check(bpy.context.mode == 'EDIT_MESH', 'N must restore mesh edit mode')
    yield from gesture('NE')
    check(bpy.context.mode == 'OBJECT', 'NE must enter Object Mode')
    yield from gesture('NE')
    check(bpy.context.mode == 'OBJECT', 'NE must remain Object Mode on repeated gesture')
    for delta, cancel in [((0,0),False), ('N',True), ('E',False), ('SW',False)]:
        yield from gesture(delta,cancel)
        check(bpy.context.mode == 'OBJECT', 'Center, Esc, unselected UV branch or cancelled Vertex Face must preserve Object Mode')
    print('PASS RMB component directions, consecutive gestures, Object Mode idempotence, center/Esc/placeholders', flush=True)
    for delta, mask in [('W-outer', (True,False,False)), ('N-outer', (False,True,False)),
                        ('S', (False,False,True))]:
        def capture_outer():
            with override():bpy.ops.screen.screenshot(filepath=str(Path(os.environ.get('AXISMELD_TEST_ARTIFACTS',root))/('component-outer-'+str(delta)+'.png')))
        yield from gesture(delta,during=capture_outer)
        check(bpy.context.mode == 'EDIT_MESH' and tuple(bpy.context.tool_settings.mesh_select_mode) == mask,
              'RMB outer stroke must retain its component direction: '+repr((delta,bpy.context.mode,tuple(bpy.context.tool_settings.mesh_select_mode))))
    # Full companion owns these observed rows; fixed old S offsets no longer
    # identify them after the complete composition is bottom-aligned.
    import bmesh
    def occluded_state():
        bm=bmesh.from_edit_mesh(bpy.context.active_object.data)
        return (bpy.context.mode,tuple(bpy.context.tool_settings.mesh_select_mode),
                tuple(tuple(e.select for e in getattr(bm,key)) for key in ('verts','edges','faces')))
    before_occluded=occluded_state()
    yield from gesture(None, companion_row='invert_selection')
    after_occluded=occluded_state()
    print('COMPANION_OCCLUDED_S',repr(before_occluded),repr(after_occluded),flush=True)
    check(after_occluded[:2]==before_occluded[:2] and
          after_occluded[2]==tuple(tuple(not flag for flag in flags) for flags in before_occluded[2]),
          'covered S extension must execute actual Invert Selection instead of Face')
    before_occluded=occluded_state()
    yield from gesture(None, companion_row='separator_selection')
    check(occluded_state()==before_occluded,
          'companion separator must cancel instead of falling through to S')
    yield from gesture('NE-outer')
    check(bpy.context.mode == 'OBJECT', 'RMB outer NE stroke must enter Object Mode')
    yield from gesture('NW-outer')
    check(bpy.context.mode == 'EDIT_MESH' and tuple(bpy.context.tool_settings.mesh_select_mode) == (True, False, False),
          'Sparse NW toward the left must extend Vertex')
    yield from gesture('NE')
    for delta in ['E-outer', 'SW-outer']:
        yield from gesture(delta)
        check(bpy.context.mode == 'OBJECT', 'RMB missing or cancelled outer direction must not select neighbour')
    print('PASS RMB unobstructed extended directions, S main-row release, companion separator cancellation and NW toward Vertex', flush=True)
    yield from gesture('SE-outer')
    check_multi('SE outer from object')
    yield from gesture('N')
    check(tuple(bpy.context.tool_settings.mesh_select_mode) == (False, True, False), 'Expected edges')
    event('MOUSEMOVE', 'NOTHING', (0, 0))
    event('F7')
    event('F7', 'RELEASE')
    yield from settle()
    check_multi('F7')
    yield from gesture('NE')
    check(bpy.context.mode == 'OBJECT' and not modals(), 'Object mode after Multi')
    print('PASS Multi via UV, object mode and F7', flush=True)
    cube = bpy.context.active_object
    # M2b: the factory cube is under the pointer, while another mesh is active.
    with override():
        bpy.ops.mesh.primitive_cube_add(location=(20, 0, 0))
        other = bpy.context.active_object
    def capture_pointer():
        with override():
            bpy.ops.screen.screenshot(filepath=str(Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', root)) / 'pointer-before-commit.png'))
    yield from gesture((0,0), during=capture_pointer)
    before = (tuple(o.name for o in bpy.context.selected_objects), other.name)
    from axismeld import hotbox_runtime
    recent_before = hotbox_runtime.recent.items()
    for delta, cancel in [((0,0),False), ('N',True), ('E',False)]:
        yield from gesture(delta, cancel)
        check((tuple(o.name for o in bpy.context.selected_objects), bpy.context.active_object.name) == before,
              'pointer cancellation must preserve selection and active object')
        check(hotbox_runtime.recent.items() == recent_before, 'pointer cancellation polluted Recent')
    yield from gesture('N')
    check(bpy.context.active_object == cube and bpy.context.mode == 'EDIT_MESH',
          'pointer commit must target the unselected mesh under RMB, not the active mesh')
    check(not other.select_get(), 'unselected pointer target must replace previous selection')
    with override():
        adapter.run(bpy.context, 'mode.object', invoke=False)
        other.select_set(True)
        bpy.context.view_layer.objects.active = other
    yield from settle()
    yield from gesture('NE', cancel=True)
    check(bpy.context.active_object == other and other.select_get() and cube.select_get(),
          'cancelled pointer target must not activate a selected peer')
    # With a native curve among the selected objects, keep the active mesh
    # even though the pointer is over another selected mesh.
    with override():
        bpy.ops.curve.primitive_bezier_curve_add(location=(40, 0, 0))
        curve_peer = bpy.context.active_object
        cube.select_set(True)
        other.select_set(True)
        bpy.context.view_layer.objects.active = other
    yield from gesture('NE')
    check(bpy.context.active_object == other and all(o.select_get() for o in (cube, other, curve_peer)),
          'mixed selection must preserve the active target and its peers')
    with override():
        bpy.data.objects.remove(curve_peer, do_unlink=True)
        bpy.context.view_layer.update()
    yield from gesture('NE')
    check(bpy.context.active_object == cube and other.select_get() and cube.select_get(),
          'selected pointer target must activate while preserving native selection set')
    with override():
        other.select_set(False)
        bpy.data.objects.remove(other, do_unlink=True)
    # No active object still permits a pointer target, but ordinary commands stay unavailable.
    with override():
        cube.select_set(False)
        bpy.context.view_layer.objects.active = None
        check(not adapter.available(bpy.context, 'selection.edge_mode')[0], 'global capability weakened')
    yield from gesture('N')
    check(bpy.context.mode == 'EDIT_MESH' and bpy.context.active_object == cube,
          'pointer target must work without an active object')
    with override():
        adapter.run(bpy.context, 'mode.object', invoke=False)
    # A captured target becoming unavailable must cancel, never execute on a replacement active mesh.
    with override():
        bpy.ops.mesh.primitive_cube_add(location=(20, 0, 0))
        other = bpy.context.active_object
    def invalidate_target():
        cube.hide_select = True
    recent_before = hotbox_runtime.recent.items()
    yield from gesture('N', during=invalidate_target)
    check(bpy.context.mode == 'OBJECT' and bpy.context.active_object == other and not cube.select_get(),
          'invalid target fell back to another mesh or changed selection')
    check(hotbox_runtime.recent.items() == recent_before, 'invalid target polluted Recent')
    with override():
        cube.hide_select = False
        bpy.data.objects.remove(other, do_unlink=True)
        cube.select_set(True)
        bpy.context.view_layer.objects.active = cube
    with override():
        bpy.ops.mesh.primitive_cube_add(location=(20, 0, 0))
        other = bpy.context.active_object
    def delete_target():
        bpy.data.objects.remove(cube, do_unlink=True)
    recent_before = hotbox_runtime.recent.items()
    yield from gesture('N', during=delete_target)
    check(bpy.context.mode == 'OBJECT' and bpy.context.active_object == other and other.select_get(),
          'deleted target fell back to the active mesh')
    check(hotbox_runtime.recent.items() == recent_before, 'deleted target polluted Recent')
    with override():
        bpy.ops.mesh.primitive_cube_add()
        cube = bpy.context.active_object
        bpy.data.objects.remove(other, do_unlink=True)
    # Edit-mode pointer remains bound to the current native editing set.
    with override():
        bpy.ops.mesh.primitive_cube_add(location=(20, 0, 0))
        other = bpy.context.active_object
        bpy.ops.object.mode_set(mode='EDIT')
    yield from gesture('N')
    check(bpy.context.mode == 'EDIT_MESH' and bpy.context.active_object == other and cube.mode == 'OBJECT',
          'Edit Mesh pointer crossed to another object')
    with override():
        adapter.run(bpy.context, 'mode.object', invoke=False)
        bpy.data.objects.remove(other, do_unlink=True)
        cube.select_set(True)
        bpy.context.view_layer.objects.active = cube
    native_draws = []
    def native_menu_probe(self, context):
        native_draws.append(context.mode)
    bpy.types.VIEW3D_MT_object_context_menu.prepend(native_menu_probe)
    def native_rmb():
        before = len(native_draws)
        event('MOUSEMOVE', 'NOTHING', (0,0))
        event('RIGHTMOUSE')
        yield from settle()
        event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        check('VIEW3D_OT_axismeld_hotbox' not in modals(), 'unsupported context armed component menu')
        check(len(native_draws) > before, 'native object context menu must actually draw on RMB')
        event('ESC')
        event('ESC', 'RELEASE')
        yield from settle()
    # Real foreground non-mesh geometry must pass to Blender, not edit the mesh behind it.
    from mathutils import Quaternion, Vector
    rv3d = region.data
    saved_view = (rv3d.view_rotation.copy(), rv3d.view_location.copy(), rv3d.view_distance, rv3d.view_perspective)
    rv3d.view_rotation = Quaternion((1, 0, 0, 0))
    rv3d.view_location = Vector((0, 0, 0))
    rv3d.view_distance = 10
    rv3d.view_perspective = 'ORTHO'
    with override():
        bpy.ops.curve.primitive_bezier_circle_add(radius=3, location=(0, 0, 3))
        foreground = bpy.context.active_object
        foreground.data.dimensions = '2D'
        foreground.data.fill_mode = 'BOTH'
        foreground.select_set(False)
        cube.select_set(True)
        bpy.context.view_layer.objects.active = cube
    yield from settle()
    yield from native_rmb()
    check(bpy.context.mode == 'OBJECT' and bpy.context.active_object == cube,
          'foreground non-mesh changed mesh context')
    with override():
        bpy.data.objects.remove(foreground, do_unlink=True)
    rv3d.view_rotation, rv3d.view_location, rv3d.view_distance, rv3d.view_perspective = saved_view
    yield from settle()
    with override():
        cube.select_set(False)
        cube.hide_set(True)
        bpy.context.view_layer.objects.active = cube
        check(not adapter.available(bpy.context, 'context.component_hotbox')[0], 'unselected mesh available')

    def selected():
        return {obj.name for obj in bpy.context.view_layer.objects if obj.select_get()}

    empty_targets = {}

    def empty_rmb(action, *, capture=False, expect_all=None):
        before = len(native_draws)
        recent = hotbox_runtime.recent.items()
        active = bpy.context.active_object
        tool = bpy.context.workspace.tools.from_space_view3d_mode('OBJECT').idname
        check(not selected() and bpy.context.mode == 'OBJECT', 'Empty RMB needs an unselected scene')
        event('MOUSEMOVE', 'NOTHING', (0, 0))
        yield from settle()
        event('RIGHTMOUSE')
        yield from settle()
        if capture and len(native_draws) > before:
            with override():
                path = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', root)) / 'empty-rmb-fallback.png'
                bpy.ops.screen.screenshot(filepath=str(path))
        check(modals() == ['VIEW3D_OT_axismeld_hotbox'] and len(native_draws) == before,
              'Blank RMB must open one empty ring, got ' + str((modals(), len(native_draws)-before)))
        check(not selected() and bpy.context.active_object == active, 'Opening the empty ring changed selection')
        if capture:
            ring, _ = observe(empty=True)
            check(np.allclose(ring['center'], (cx, cy), atol=2*scale), 'Empty ring moved away from the press')
            for direction, dy in (('N', 56), ('S', -56)):
                x0, y0, x1, y1 = ring['rects'][direction]
                check(np.allclose(((x0+x1)/2, (y0+y1)/2), (cx, cy+dy*scale), atol=2*scale),
                      'Unexpected empty ring geometry: ' + str(ring))
                empty_targets[direction] = (((x0+x1)/2-cx)/scale, ((y0+y1)/2-cy)/scale)
            print('EMPTY_RMB', bpy.app.translations.locale, ring, flush=True)
        point = {'center': (0, 0), 'north': empty_targets['N'], 'east': (110, 0),
                 'southwest': (-260, empty_targets['S'][1]/2), 'extended': (0, -180)}.get(action, empty_targets['S'])
        event('MOUSEMOVE', 'NOTHING', point)
        yield from settle()
        check(not selected(), 'Movement executed an empty-ring command before release')
        if action == 'return':
            event('MOUSEMOVE', 'NOTHING', (0, 0))
        elif action == 'escape':
            event('ESC')
            event('ESC', 'RELEASE')
        elif action == 'focus':
            event('WINDOW_DEACTIVATE', 'NOTHING')
        elif action == 'changed':
            bpy.data.objects['Camera'].select_set(True)
        yield from settle()
        if action == 'focus':
            check(not modals(), 'Empty RMB retained ownership after focus loss')
        event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        check(not modals() and len(native_draws) == before, 'Empty RMB leaked ownership: ' + action)
        check(bpy.context.mode == 'OBJECT' and bpy.context.workspace.tools.from_space_view3d_mode(
              'OBJECT').idname == tool, 'Empty RMB changed mode or tool')
        if expect_all is not None:
            check(selected() == expect_all,
                  'Select All must skip hidden or locked objects: ' + repr((selected(), expect_all)))
        else:
            expected = {'Camera'} if action == 'changed' else set()
            check(selected() == expected and bpy.context.active_object == active,
                  'Empty RMB cancellation changed selection or active object: ' + action)
            check(hotbox_runtime.recent.items() == recent, 'Empty RMB cancellation polluted Recent')

    cube_name = cube.name
    check(bpy.context.active_object == cube and not selected(), 'Expected a residual active mesh')
    for action in ('center', 'north', 'east', 'southwest', 'return', 'escape', 'focus', 'changed'):
        yield from empty_rmb(action, capture=action == 'center')
    bpy.data.objects['Camera'].select_set(False)
    print('PASS blank RMB with residual active mesh, center, north, missing directions, return, Esc, focus loss, '
          'selection change', flush=True)
    with override():
        bpy.ops.ed.undo_push(message='Before empty RMB Select All')
    yield from empty_rmb('south', expect_all={'Camera', 'Light'})
    with override():
        check(bpy.ops.ed.undo() == {'FINISHED'}, 'Select All did not register native Undo')
    yield from settle()
    cube = bpy.data.objects[cube_name]
    check(not selected() and cube.hide_get() and bpy.context.active_object == cube,
          'One Undo must restore the empty selection and hidden mesh')
    print('PASS blank RMB Select All and native Undo', flush=True)

    # The same visible directions must remain operable without any active object.
    bpy.context.view_layer.objects.active = None
    view = bpy.context.preferences.view
    saved_language = view.language, view.use_translate_interface
    view.language = 'zh_HANS'
    view.use_translate_interface = True
    bpy.data.objects['Light'].hide_select = True
    yield from settle()
    check(bpy.app.translations.locale == 'zh_HANS', 'Chinese UI unavailable')
    yield from empty_rmb('extended', capture=True, expect_all={'Camera'})
    bpy.data.objects['Light'].hide_select = False
    view.language, view.use_translate_interface = saved_language
    with override():
        bpy.ops.object.select_all(action='DESELECT')
    yield from settle()
    print('PASS blank RMB Chinese UI and extended south with no active object, locked light skipped', flush=True)

    # Separate an unselected GPU hit from an unsupported selection on blank space.
    for name in ('Camera', 'Light'):
        obj = bpy.data.objects[name]
        location = obj.location.copy()
        obj.location = (0, 0, 0)
        yield from settle()
        yield from native_rmb()
        check(not selected() and bpy.context.active_object is None, name + ' hit changed selection')
        obj.location = location
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        with override():
            check(not adapter.available(bpy.context, 'context.component_hotbox')[0], name + ' available')
        yield from settle()
        yield from native_rmb()
        check(selected() == {name} and bpy.context.active_object == obj, name + ' selection changed')
        obj.select_set(False)
        bpy.context.view_layer.objects.active = None
    print('PASS camera and light hits and non-mesh selections retained native RMB', flush=True)
    with override():
        cube.hide_set(False)
        bpy.context.view_layer.objects.active = cube
        cube.select_set(True)
        cube.location.x = 20
    yield from gesture((0, 0))
    check(selected() == {cube.name} and bpy.context.active_object == cube,
          'Blank RMB with a selected mesh must preserve the component session')
    cube.location.x = 0
    # Real keymap edits preserve native RMB, and the new trigger owns its own release.
    def binding():
        return next(kmi for km in bpy.context.window_manager.keyconfigs.user.keymaps
                    if km.name == 'Object Mode' for kmi in km.keymap_items
                    if kmi.idname == 'wm.axismeld_command' and kmi.properties.command == 'context.component_hotbox')
    binding().map_type = 'KEYBOARD'
    binding().type = 'F13'
    bpy.context.window_manager.keyconfigs.update()
    yield from settle()
    yield from native_rmb()
    cube.hide_set(True)
    cube.select_set(False)
    yield from settle()
    yield from native_rmb()
    event('F13')
    yield from settle()
    check(not modals(), 'Remapped keyboard trigger opened empty RMB')
    event('F13', 'RELEASE')
    cube.hide_set(False)
    yield from settle()
    with override():
        bpy.ops.mesh.primitive_cube_add(location=(20, 0, 0))
        keyboard_target = bpy.context.active_object
    yield from gesture('N', trigger='F13')
    check(bpy.context.mode == 'EDIT_MESH' and bpy.context.active_object == keyboard_target,
          'remapped keyboard trigger must keep the active target rather than pick the pointer cube')
    with override():
        adapter.run(bpy.context, 'mode.object', invoke=False)
    with override():
        bpy.data.objects.remove(keyboard_target, do_unlink=True)
        cube.select_set(True)
        bpy.context.view_layer.objects.active = cube
    binding().active = False
    bpy.context.window_manager.keyconfigs.update()
    yield from settle()
    event('F13')
    yield from settle()
    check(not modals(), 'disabled remapped binding opened component menu')
    event('F13', 'RELEASE')
    yield from native_rmb()
    binding().active = True
    binding().map_type = 'MOUSE'
    binding().type = 'RIGHTMOUSE'
    bpy.context.window_manager.keyconfigs.update()
    yield from settle()
    bpy.types.VIEW3D_MT_object_context_menu.remove(native_menu_probe)
    event('RIGHTMOUSE')
    yield from settle()
    event('RIGHTMOUSE', 'RELEASE', ctrl=True)
    yield from settle()
    check(not modals(), 'modified owned release left a stale component guard')
    # Focus loss clears both owners immediately, even if the old release never arrives.
    event('RIGHTMOUSE')
    yield from settle()
    event('WINDOW_DEACTIVATE', 'NOTHING')
    yield from settle()
    check(not modals(), 'focus loss left an owner waiting for an impossible release')
    yield from gesture((0,0))
    previous_tool = bpy.context.workspace.tools.from_space_view3d_mode('OBJECT').idname
    with override():
        bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
    def modified_state():
        return (bpy.context.mode, bpy.context.active_object.name,
                tuple(sorted(o.name for o in bpy.context.selected_objects)),
                tuple(bpy.context.tool_settings.mesh_select_mode),
                bpy.context.workspace.tools.from_space_view3d_mode('OBJECT').idname,
                tuple((o.name, tuple(tuple(row) for row in o.matrix_world),
                       tuple(tuple(v.co) for v in o.data.vertices) if o.type == 'MESH' else ())
                      for o in bpy.context.scene.objects))
    for label, modifiers, context_entry in (
            ('Alt', {'alt': True}, False), ('OSKey', {'oskey': True}, False),
            ('Shift', {'shift': True}, True), ('Ctrl', {'ctrl': True}, True),
            ('Ctrl+Shift', {'ctrl': True, 'shift': True}, True)):
        before_modified = modified_state()
        event('RIGHTMOUSE', **modifiers)
        yield from settle()
        if context_entry:
            # Separate modeling/conversion/current-tool entries own their declared
            # modifiers. Alt and OSKey still retain the native fallback boundary.
            check(modals().count('VIEW3D_OT_axismeld_hotbox') == 1,
                  label + '+RMB must open exactly one declared context session')
            check(modified_state() == before_modified, label + '+RMB opening changed scene or tool')
        else:
            check('VIEW3D_OT_axismeld_hotbox' not in modals(),
                  label + '+RMB must retain native handling')
        event('RIGHTMOUSE', 'RELEASE', **modifiers)
        event('ESC')
        event('ESC', 'RELEASE')
        yield from settle()
        if context_entry:
            check(not modals() and before_modified == modified_state(),
                  label + '+RMB center cancellation changed scene/tool or left ownership')
            # Esc while the trigger is still held must also preserve the scene,
            # and its later physical release must clear the owned guard.
            event('RIGHTMOUSE', **modifiers)
            yield from settle()
            check(modals().count('VIEW3D_OT_axismeld_hotbox') == 1,
                  label + '+RMB failed to reopen for Esc cancellation')
            event('ESC', **modifiers)
            event('ESC', 'RELEASE', **modifiers)
            yield from settle()
            event('RIGHTMOUSE', 'RELEASE', **modifiers)
            yield from settle()
            check(not modals() and before_modified == modified_state(),
                  label + '+RMB Esc changed scene/tool or left ownership')
    with override():
        bpy.ops.wm.tool_set_by_id(name=previous_tool)
    with override():
        bpy.ops.object.select_all(action='DESELECT')
    event('LEFTMOUSE', delta=(0,0))
    event('LEFTMOUSE', 'RELEASE')
    yield from settle()
    check(cube.select_get(), 'normal LMB selection after component sessions must work')
    check(not modals(), 'normal selection left handlers')
    print('PASS unsupported contexts, modifiers and normal selection after release', flush=True)
    print('AXISMELD_COMPONENT_HOTBOX_EVENTS_PASS', flush=True)

steps = suite()
def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None
bpy.app.timers.register(tick, first_interval=1)
