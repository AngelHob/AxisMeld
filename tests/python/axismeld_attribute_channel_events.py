# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Send Ctrl+A and Ctrl+Shift+A to the real viewport in an isolated factory scene."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT))
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.show_tooltips = False


def settle(count=8):
    for _ in range(count):
        yield


def suite():
    from axismeld import hotbox_runtime
    win = bpy.context.window
    wm = bpy.context.window_manager
    view = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    props = next(a for a in win.screen.areas if a.type == 'PROPERTIES')
    scale = bpy.context.preferences.system.ui_scale

    def preset(name):
        path = next(Path(p) / (name + '.py') for p in bpy.utils.preset_paths('keyconfig')
                    if (Path(p) / (name + '.py')).exists())
        assert bpy.utils.keyconfig_set(str(path))
        yield from settle(12)
        assert wm.keyconfigs.active.name == name

    def region(area, kind='WINDOW'):
        return next(r for r in area.regions if r.type == kind)

    def override(area=view):
        return bpy.context.temp_override(window=win, area=area, region=region(area))

    def shot(name):
        path = ART / (name + '.png')
        with override():
            bpy.ops.screen.screenshot(filepath=str(path))
        return path

    def event(kind, value='PRESS', *, point=None, **mods):
        r = region(view)
        x, y = point or (r.x + r.width * .4, r.y + r.height * .6)
        win.event_simulate(type=kind, value=value, x=round(x), y=round(y), **mods)

    def chord(*, shift=False, key='A'):
        event('MOUSEMOVE', 'NOTHING')
        yield from settle(3)
        event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=True, shift=True)
        event(key, ctrl=True, shift=shift)
        yield from settle(2)
        event(key, 'RELEASE', ctrl=True, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=True)
        event('LEFT_CTRL', 'RELEASE')
        yield from settle(16)

    def sidebar():
        if not view.spaces.active.show_region_ui:
            return None
        ui = region(view, 'UI')
        assert ui.width > 100 * scale, ('Collapsed sidebar', ui.width)
        return ui.active_panel_category

    def prepare(tab='RENDER', search=''):
        with override():
            view.spaces.active.show_region_ui = False
        with override(props):
            props.spaces.active.context = tab
            props.spaces.active.search_filter = search
        yield from settle(14)
        assert sidebar() is None and props.spaces.active.context == tab

    def selection():
        obj = win.view_layer.objects.active
        if bpy.context.mode == 'EDIT_MESH':
            return tuple(v.select for v in bmesh.from_edit_mesh(obj.data).verts)
        if bpy.context.mode == 'EDIT_ARMATURE':
            return tuple(s for b in obj.data.edit_bones for s in (b.select, b.select_head, b.select_tail))
        if bpy.context.mode == 'POSE':
            return tuple(b.select for b in obj.pose.bones)
        if bpy.context.mode == 'EDIT_CURVE':
            return tuple(p.select_control_point for s in obj.data.splines for p in s.bezier_points)
        return tuple(o.select_get() for o in win.view_layer.objects)

    def state():
        obj = win.view_layer.objects.active
        mode = bpy.context.mode
        tool = win.workspace.tools.from_space_view3d_mode(mode, create=False)
        bone = (obj.data.edit_bones.active if mode == 'EDIT_ARMATURE' else
                obj.data.bones.active if mode == 'POSE' else None)
        return (win.workspace.as_pointer(), win.screen.as_pointer(), view.as_pointer(),
                tuple((a.as_pointer(), a.type) for a in win.screen.areas),
                mode, tool.idname if tool else None, wm.keyconfigs.active.name,
                tuple(map(tuple, view.spaces.active.region_3d.view_matrix)),
                obj.name if obj else None, bone.name if bone else None, selection(),
                tuple((o.name, o.select_get(), tuple(map(tuple, o.matrix_world))) for o in win.scene.objects),
                hotbox_runtime.recent.items())

    def swap(name, tab, side, search='', **kwargs):
        before = state()
        yield from chord(**kwargs)
        shot(name)
        actual = (props.spaces.active.context, sidebar(), props.spaces.active.search_filter)
        print('ATTRIBUTE_CHANNEL', name, actual, selection(), flush=True)
        changes = [(a, b) for a, b in zip(before, state()) if a != b]
        assert not changes, (name, 'Navigation changed scene, tool, mode or selection', changes)
        assert actual == (tab, side, search), (name, 'Expected', tab, side, search, 'got', actual)
        assert not win.modal_operators

    def roundtrip(mode, target):
        yield from settle(10)
        assert bpy.context.mode == mode and any(selection()) and not all(selection()), (mode, selection())
        yield from prepare(search='filter to restore')
        yield from swap(mode + '-attributes', target, None)
        with override(props):
            assert bpy.context.object == win.view_layer.objects.active
        yield from swap(mode + '-channels', 'RENDER', 'Item', 'filter to restore')
        yield from swap(mode + '-return', target, None)
        yield from chord(shift=True)
        assert bpy.context.mode == mode and all(selection()), (mode, 'Select All', selection())
        assert sidebar() is None and props.spaces.active.context == target
        print('PASS Ctrl+Shift+A', mode, selection(), flush=True)

    def move_options(expected):
        # Release W's last 18 px companion row in its observed native column.
        theme = bpy.context.preferences.themes[0].user_interface
        palette = (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item)
        saved = [(tuple(c.inner), tuple(c.inner_sel)) for c in palette]
        for colors in palette:
            colors.inner = colors.inner_sel = (.8, .04, .65, 1)
        event('MOUSEMOVE', 'NOTHING')
        yield from settle()
        event('W')
        yield from settle(10)
        event('LEFTMOUSE')
        yield from settle()
        image = bpy.data.images.load(str(shot('move-options-' + expected)), check_existing=False)
        try:
            width, height = image.size
            pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
        finally:
            bpy.data.images.remove(image)
        columns = observed_menu_rectangles(menu_background_mask(pixels), 60 * scale, 100 * scale)
        assert len(columns) == 1, columns
        x0, y0, x1, y1 = columns[0]
        assert abs((y1 - y0) / scale - (9 * 18 + 3 * 4.5)) <= 4
        point = ((x0 + x1) / 2, y0 + 9 * scale)
        event('MOUSEMOVE', 'NOTHING', point=point)
        yield from settle()
        event('LEFTMOUSE', 'RELEASE', point=point)
        yield from settle(14)
        event('W', 'RELEASE', point=point)
        yield from settle()
        for colors, values in zip(palette, saved):
            colors.inner, colors.inner_sel = values
        assert sidebar() == expected and not win.modal_operators, (expected, sidebar())
        print('PASS Move Options', expected, flush=True)

    yield from preset('AxisMeld_Maya_2026')
    yield from roundtrip('OBJECT', 'OBJECT')
    with override():
        bpy.ops.object.select_all(action='DESELECT')
        cube = bpy.data.objects['Cube']
        cube.select_set(True)
        win.view_layer.objects.active = cube
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(cube.data)
        bm.verts.ensure_lookup_table()
        bm.verts[0].select = True
        bmesh.update_edit_mesh(cube.data)
    yield from roundtrip('EDIT_MESH', 'OBJECT')
    with override():
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.armature_add(enter_editmode=True)
        rig = win.view_layer.objects.active
        bones = rig.data.edit_bones
        other = bones.new('Second')
        other.head, other.tail = (2, 0, 0), (2, 0, 1)
        bpy.ops.armature.select_all(action='DESELECT')
        bones.active = bones[0]
        bones[0].select = bones[0].select_head = bones[0].select_tail = True
    yield from roundtrip('EDIT_ARMATURE', 'BONE')
    with override():
        bpy.ops.object.mode_set(mode='POSE')
        bpy.ops.pose.select_all(action='DESELECT')
        rig.data.bones.active = rig.data.bones[0]
        rig.pose.bones[0].select = True
    prefs = bpy.context.preferences.view
    prefs.language = 'zh_HANS'
    prefs.use_translate_interface = True
    yield from roundtrip('POSE', 'BONE')
    assert bpy.app.translations.locale == 'zh_HANS'
    prefs.language = 'en_US'
    rig.data.bones.active = None
    yield from prepare()
    yield from swap('pose-no-active-bone', 'OBJECT', None)

    # Weight Paint borrows Pose bindings with a selected deforming armature.
    # Its native Ctrl+A selects the rig's bones, without navigating Properties.
    with override():
        bpy.ops.pose.select_all(action='DESELECT')
        bpy.ops.object.mode_set(mode='OBJECT')
        cube.modifiers.new('Deform', 'ARMATURE').object = rig
        rig.select_set(True)
        cube.select_set(True)
        win.view_layer.objects.active = cube
        bpy.ops.paint.weight_paint_toggle()
    yield from prepare()
    assert bpy.context.mode == 'PAINT_WEIGHT' and rig.mode == 'POSE'
    assert not any(b.select for b in rig.pose.bones)
    yield from chord()
    assert all(b.select for b in rig.pose.bones)
    yield from chord(shift=True)
    assert not any(b.select for b in rig.pose.bones)
    assert props.spaces.active.context == 'RENDER' and sidebar() is None
    print('PASS native Weight Paint Pose selection', flush=True)

    with override():
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.curve.primitive_bezier_curve_add(enter_editmode=True)
        bpy.ops.curve.select_all(action='DESELECT')
    yield from prepare()
    assert bpy.context.mode == 'EDIT_CURVE' and not any(selection())
    yield from chord()
    assert all(selection()) and props.spaces.active.context == 'RENDER' and sidebar() is None
    yield from chord(shift=True)
    assert not any(selection()) and props.spaces.active.context == 'RENDER' and sidebar() is None
    print('PASS native curve select and deselect', flush=True)

    with override():
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        cube.select_set(True)
        win.view_layer.objects.active = cube
    yield from settle()
    yield from prepare('OBJECT')
    yield from swap('already-object', 'OBJECT', 'Item')
    yield from move_options('Tool')
    yield from move_options('Item')
    yield from swap('hide-item', 'OBJECT', None)

    space = props.spaces.active
    space.pin_id = bpy.data.objects['Camera']
    space.use_pin_id = True
    yield from settle()
    yield from swap('pinned-camera', 'OBJECT', 'Item')
    assert space.pin_id == bpy.data.objects['Camera'] and space.use_pin_id
    space.use_pin_id = False
    space.pin_id = None
    # Its native enum still reflects the pinned object's available tabs until redraw.
    yield from settle()
    yield from prepare()
    props.type = 'OUTLINER'
    yield from settle()
    before = state()
    yield from chord()
    assert before == state() and sidebar() == 'Item'
    assert not any(a.type == 'PROPERTIES' for a in win.screen.areas)
    shot('no-properties')
    print('PASS foreign pin and no Properties editor', flush=True)
    props.type = 'PROPERTIES'
    yield from settle()
    yield from prepare()

    with override():
        bpy.ops.object.select_all(action='DESELECT')
        win.view_layer.objects.active = None
    yield from settle()
    yield from swap('no-active-object', 'RENDER', None)
    with override():
        cube.select_set(True)
        win.view_layer.objects.active = cube
    yield from settle()
    yield from swap('before-manual-tab', 'OBJECT', None)
    yield from prepare('SCENE', 'user filter')
    yield from swap('after-manual-tab', 'OBJECT', None)
    yield from swap('restore-manual-tab', 'SCENE', 'Item', 'user filter')

    def binding():
        km = wm.keyconfigs.user.keymaps['Object Mode']
        items = [i for i in km.keymap_items if i.idname == 'ui.axismeld_swap_attribute_channel']
        assert len(items) == 1
        return items[0]

    yield from prepare()
    binding().type = 'F20'
    yield from settle()
    yield from swap('old-chord', 'RENDER', None)
    yield from swap('rebound', 'OBJECT', None, key='F20')
    binding().active = False
    yield from settle()
    yield from swap('disabled', 'OBJECT', None, key='F20')
    wm.keyconfigs.user.keymaps['Object Mode'].restore_to_default()
    yield from settle()
    yield from prepare()

    yield from preset('Blender')
    draws = []

    def native_apply(self, context):
        draws.append(context.area.type)

    bpy.types.VIEW3D_MT_object_apply.append(native_apply)
    try:
        before = state()
        yield from chord()
        shot('blender-apply')
        assert 'VIEW_3D' in draws and sidebar() is None and props.spaces.active.context == 'RENDER'
        event('ESC')
        event('ESC', 'RELEASE')
        yield from settle()
        assert state() == before
    finally:
        bpy.types.VIEW3D_MT_object_apply.remove(native_apply)
    print('PASS Blender native Apply', flush=True)
    print('AXISMELD_ATTRIBUTE_CHANNEL_EVENTS_PASS', flush=True)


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
