# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise real maximize/focus shortcuts and the original Space handlers."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT))
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.show_tooltips = False


class VIEW3D_AST_panel_display(bpy.types.AssetShelf):
    """Keep Shift+Space's native fallback available even in mesh Edit Mode."""
    bl_space_type = 'VIEW_3D'

    @classmethod
    def poll(cls, context):
        return context.mode in {'OBJECT', 'EDIT_MESH'}

    @classmethod
    def asset_poll(cls, asset):
        return False


def settle(count=8):
    for _ in range(count):
        yield


def suite():
    from axismeld import hotbox_runtime
    win = bpy.context.window
    wm = bpy.context.window_manager
    pointer = [0, 0]
    playback = []

    def started_playback(scene, *_args):
        playback.append(scene.frame_current)

    def preset(name):
        path = next(Path(p) / (name + '.py') for p in bpy.utils.preset_paths('keyconfig')
                    if (Path(p) / (name + '.py')).exists())
        assert bpy.utils.keyconfig_set(str(path))
        yield from settle(12)
        assert wm.keyconfigs.active.name == name

    def views():
        return sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)

    def regions(area, kind='WINDOW'):
        return [r for r in area.regions if r.type == kind]

    def override(area):
        return bpy.context.temp_override(window=win, area=area, region=regions(area)[0])

    def shot(name):
        with bpy.context.temp_override(window=win):
            bpy.ops.screen.screenshot(filepath=str(ART / (name + '.png')))

    def event(kind, value='PRESS', **mods):
        win.event_simulate(type=kind, value=value, x=pointer[0], y=pointer[1], **mods)

    def move(region):
        pointer[:] = [region.x + region.width // 2, region.y + region.height // 2]
        event('MOUSEMOVE', 'NOTHING')

    def chord(mod, *, trigger='SPACE', reverse=False, fast=False):
        key = 'LEFT_' + mod.upper()
        event(key, **{mod: True})
        event(trigger, **{mod: True})
        if not fast:
            yield from settle(5)
        if reverse:
            event(key, 'RELEASE')
            yield from settle(2)
            event(trigger, 'RELEASE')
        else:
            event(trigger, 'RELEASE', **{mod: True})
            event(key, 'RELEASE')
        yield from settle(3 if fast else 10)
        assert not playback and not win.screen.is_animation_playing and not win.modal_operators, (mod, 'Leaked input')

    def layout():
        return (win.screen.as_pointer(), tuple((a.as_pointer(), a.type, a.x, a.y, a.width, a.height)
                                               for a in win.screen.areas))

    def scene():
        obj = win.view_layer.objects.active
        mode = bpy.context.mode
        tool = win.workspace.tools.from_space_view3d_mode(mode, create=False)
        vertices = bmesh.from_edit_mesh(obj.data).verts if mode == 'EDIT_MESH' else obj.data.vertices
        return (win.workspace.as_pointer(), wm.keyconfigs.active.name, mode, obj.name,
                tool.idname if tool else None, tuple((tuple(v.co), v.select) for v in vertices),
                tuple((o.name, o.select_get(), tuple(map(tuple, o.matrix_world))) for o in win.scene.objects),
                hotbox_runtime.recent.items())

    def viewpoint(area):
        space = area.spaces.active
        poses = []
        for r in regions(area):
            with bpy.context.temp_override(window=win, area=area, region=r):
                rv = bpy.context.region_data
                poses.append((rv.view_perspective, tuple(rv.view_rotation), tuple(rv.view_location),
                              rv.view_distance, rv.lock_rotation))
        return space.as_pointer(), space.lens, space.shading.type, tuple(poses)

    def panels(area):
        space = area.spaces.active
        ui = regions(area, 'UI')[0]
        # show_region_tool_header tracks the saved preference (HIDDEN_BY_USER),
        # not the temporary HIDDEN flag set by Blender's Focus Mode.
        return (space.show_region_header, space.show_region_toolbar, regions(area, 'TOOL_HEADER')[0].height > 1,
                space.show_region_ui, space.show_region_asset_shelf, space.show_gizmo_navigate,
                space.overlay.show_text, space.overlay.show_stats,
                (ui.active_panel_category, ui.width) if space.show_region_ui else None)

    def normal_state():
        assert not win.screen.show_fullscreen
        return layout(), scene(), tuple((viewpoint(a), panels(a)) for a in views())

    def cycle(tag, mod, focus, *, index=0, pane=0, reverse=False, fast=False, opposite=False, trigger='SPACE'):
        original = normal_state()
        target = original[2][index]
        move(regions(views()[index])[pane])
        yield from settle(2)
        yield from chord(mod, trigger=trigger, reverse=reverse, fast=fast)
        if not fast:
            shot(tag + '-entered')
        assert win.screen.show_fullscreen and len(views()) == 1, (tag, 'Did not enter', layout())
        # Native full-area mode swaps the SpaceView3D into a temporary area.
        # Reacquire areas/regions after every chord, including the return.
        assert scene() == original[1] and viewpoint(views()[0]) == target[0], (tag, 'Wrong view')
        visible = panels(views()[0])
        if focus:
            assert not any(visible), (tag, 'Focus still shows panels', visible)
        else:
            assert visible == target[1], (tag, 'Maximize changed panels', visible, target[1])
        if opposite:
            expanded = layout()
            move(regions(views()[0])[pane])
            yield from settle(2)
            yield from chord('shift' if mod == 'ctrl' else 'ctrl')
            assert win.screen.show_fullscreen and layout() == expanded
            assert panels(views()[0]) == visible and viewpoint(views()[0]) == target[0]
        move(regions(views()[0])[pane])
        yield from settle(2)
        yield from chord(mod, trigger=trigger, reverse=not reverse and not fast, fast=fast)
        if not fast:
            shot(tag + '-restored')
        assert normal_state() == original, (tag, 'Failed to restore original screen, tool, panels or views')
        print('PASS panel display', tag, mod, 'focus', focus, 'regions', len(target[0][-1]), flush=True)

    def queued_taps(trigger, *, trailing_key=False):
        before = normal_state()
        for start, expected in ((1, 4), (4, 1)):
            panes = regions(views()[0])
            assert len(panes) == start
            move(panes[-1])  # The top-right user view preserves the original perspective.
            yield from settle(3)
            # No timer tick between events. The current PRESS must own the
            # session even if the latest window event is RELEASE or another key.
            event(trigger)
            event(trigger, 'RELEASE')
            if trailing_key:
                event('F19')
            yield from settle(10)
            actual = len(regions(views()[0]))
            print('QUEUED_TAP', bpy.context.mode, trigger, 'tail', trailing_key,
                  start, '->', actual, 'playback', playback, flush=True)
            assert not playback and not win.screen.is_animation_playing, 'Tap leaked into animation playback'
            assert not win.modal_operators and not win.screen.show_fullscreen and actual == expected
            if trailing_key:
                event('F19', 'RELEASE')
                yield from settle()
            assert layout() == before[0] and scene()[:-1] == before[1][:-1]
            assert hotbox_runtime.recent.items() == ('view.toggle_quad',)
        assert normal_state()[2] == before[2], 'Tap did not return to the originating view and panels'

    yield from preset('AxisMeld_Maya_2026')
    bpy.utils.register_class(VIEW3D_AST_panel_display)
    bpy.app.handlers.animation_playback_pre.append(started_playback)
    yield from settle(12)
    with override(views()[0]):
        space = bpy.context.space_data
        assert not space.is_property_readonly('show_region_asset_shelf')
        space.show_region_asset_shelf = False
        space.show_region_ui = True
        space.overlay.show_stats = True
        assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == {'FINISHED'}
    yield from settle(14)
    regions(views()[0], 'UI')[0].active_panel_category = 'Tool'
    views()[0].tag_redraw()
    yield from settle()
    assert panels(views()[0])[-1][0] == 'Tool'
    shot('initial-layout')
    for mode in ('OBJECT', 'EDIT_MESH'):
        if mode == 'EDIT_MESH':
            with override(views()[0]):
                bpy.ops.object.mode_set(mode='EDIT')
                bpy.ops.mesh.select_all(action='DESELECT')
                mesh = bpy.context.object.data
                bm = bmesh.from_edit_mesh(mesh)
                bm.verts.ensure_lookup_table()
                bm.verts[0].select = True
                bmesh.update_edit_mesh(mesh)
            yield from settle(12)
        assert bpy.context.mode == mode
        for mod, focus in (('shift', False), ('ctrl', True)):
            yield from cycle(mode + '-' + mod, mod, focus, reverse=focus, opposite=True)
            for i in range(3):
                yield from cycle(f'{mode}-{mod}-fast-{i}', mod, focus, fast=True)
        yield from queued_taps('SPACE')
        yield from queued_taps('SPACE', trailing_key=True)

    km = wm.keyconfigs.user.keymaps['AxisMeld Hotbox']
    binding = next(i for i in km.keymap_items if i.idname == 'wm.axismeld_command'
                   and i.properties.command == 'hotbox.open')
    binding.type = 'F20'
    yield from settle()
    yield from queued_taps('F20', trailing_key=True)
    wm.keyconfigs.user.keymaps['AxisMeld Hotbox'].restore_to_default()
    yield from settle()

    # Plain Space remains independent of both modified shortcuts.
    before = normal_state()
    move(regions(views()[0])[0])
    yield from settle(3)
    event('SPACE')
    yield from settle(22)
    assert any(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in win.modal_operators)
    shot('held-hotbox')
    event('SPACE', 'RELEASE')
    yield from settle()
    assert not win.modal_operators and normal_state() == before
    event('SPACE')
    yield from settle(22)
    assert any(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in win.modal_operators)
    event('ESC')
    event('ESC', 'RELEASE')
    yield from settle(3)
    event('SPACE', 'RELEASE')
    yield from settle()
    assert not win.modal_operators and normal_state() == before and not playback
    event('SPACE')
    yield
    event('SPACE', 'RELEASE')
    yield from settle(12)
    assert not win.screen.show_fullscreen and len(regions(views()[0])) == 4, (
        'Expected four panes', layout(), len(regions(views()[0])), list(win.modal_operators))
    yield from cycle('quad-maximize', 'shift', False, pane=1)
    yield from cycle('quad-focus', 'ctrl', True, pane=2)
    move(regions(views()[0])[-1])
    yield from settle(3)
    event('SPACE')
    yield
    event('SPACE', 'RELEASE')
    yield from settle(12)
    assert len(regions(views()[0])) == 1 and not win.screen.is_animation_playing
    # The existing Space tap deliberately records its replayable quad command.
    assert layout() == before[0] and scene()[:-1] == before[1][:-1]
    assert hotbox_runtime.recent.items() == ('view.toggle_quad',), hotbox_runtime.recent.items()
    print('PASS plain Space hold, tap and quad views', flush=True)

    before = normal_state()
    move(regions(next(a for a in win.screen.areas if a.type == 'OUTLINER'))[0])
    yield from settle(3)
    for mod in ('shift', 'ctrl'):
        yield from chord(mod)
        assert normal_state() == before, (mod, 'Outliner affected viewport')
    for visibility in (True, False):
        move(regions(views()[0], 'HEADER')[0])
        yield from settle(3)
        yield from chord('shift')
        assert views()[0].spaces.active.show_region_asset_shelf == visibility
        assert not win.screen.show_fullscreen
    assert normal_state() == before
    print('PASS Outliner and native header shelf fallback', flush=True)

    def maximize_binding():
        km = wm.keyconfigs.user.keymaps['3D View Generic']
        return next(i for i in km.keymap_items if i.idname == 'view3d.axismeld_panel_display'
                    and i.properties.command == 'view.maximize_panel')

    maximize_binding().type = 'F20'
    yield from settle()
    yield from cycle('rebound-maximize', 'shift', False, trigger='F20')
    for visible in (True, False):
        if not visible:
            maximize_binding().active = False
            yield from settle()
        move(regions(views()[0])[0])
        yield from settle(3)
        yield from chord('shift')
        assert not win.screen.show_fullscreen and views()[0].spaces.active.show_region_asset_shelf == visible
    yield from chord('shift', trigger='F20')
    assert normal_state() == before
    wm.keyconfigs.user.keymaps['3D View Generic'].restore_to_default()
    yield from settle()
    print('PASS rebound and disabled shortcuts preserve the native shelf', flush=True)

    with override(views()[0]):
        bpy.ops.object.mode_set(mode='OBJECT')
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from settle(12)
    assert len(views()) == 2
    views()[1].spaces.active.region_3d.view_distance = 7
    yield from settle()
    yield from cycle('left-maximize', 'shift', False, index=0)
    yield from cycle('right-focus', 'ctrl', True, index=1)
    yield from preset('Blender')
    yield from cycle('blender-ctrl-maximize', 'ctrl', False, index=1)
    assert not playback
    bpy.app.handlers.animation_playback_pre.remove(started_playback)
    bpy.utils.unregister_class(VIEW3D_AST_panel_display)
    print('AXISMELD_PANEL_DISPLAY_EVENTS_PASS', flush=True)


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
