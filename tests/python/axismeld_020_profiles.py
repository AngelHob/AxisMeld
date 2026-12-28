# SPDX-FileCopyrightText: 2026 AxisMeld contributors
# SPDX-License-Identifier: GPL-2.0-or-later
"""0.1.20 private desktop test. Require a separate, disposable user directory."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback

import bpy
import bmesh

from axismeld import interface_switch, runtime, shelf_config
from axismeld.commands import PRESET_NAME
from axismeld.uv_editor import checker, display, material_filter, overlay, planar_preview, shortcuts
from bl_ui import space_axismeld_layout as layout, space_axismeld_workspaces as workspaces

ctx = bpy.context
root = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
legacy = Path(os.environ['BLENDER_USER_CONFIG']).resolve(strict=True)
axis = Path(bpy.app.axismeld_config).resolve()
native_config = axis / 'blender'
step = os.environ['AXISMELD_020_STEP']
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP']
assert not (bpy.app.background or bpy.app.factory_startup or bpy.app.online_access)
assert bpy.app.axismeld_version == '0.1.20'
assert axis.is_relative_to(root.parent) and legacy.is_relative_to(root.parent)
assert axis == Path(os.environ.get('AXISMELD_USER_CONFIG', legacy)).resolve()
observed = []


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(path):
    return {str(f.relative_to(path)): digest(f) for f in path.rglob('*') if f.is_file()}


def trace(name, **data):
    observed.append(dict(name=name, **data))
    print('PROFILE_STEP', name, data, flush=True)


def capture(window, name):
    with ctx.temp_override(window=window):
        assert bpy.ops.screen.screenshot(filepath=str(root / (name + '.png'))) == {'FINISHED'}


def viewport(window):
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return ctx.temp_override(window=window, area=area, region=region)


def user_keys():
    km = ctx.window_manager.keyconfigs.user.keymaps['3D View']
    return sorted(k.type for k in km.keymap_items if k.active and k.idname == 'wm.search_menu'
                  and k.type in {'F18', 'F19'} and k.shift and k.alt)


def add_key(key):
    km = ctx.window_manager.keyconfigs.user.keymaps['3D View']
    km.keymap_items.new('wm.search_menu', key, 'PRESS', shift=True, alt=True)
    ctx.window_manager.keyconfigs.update()
    assert key in user_keys(), user_keys()


def assert_mode(window, native, *, preset=None):
    active = ctx.window_manager.keyconfigs.active.name
    assert ctx.preferences.view.use_axismeld_blender_ui == native
    assert layout._tagged(window.workspace) != native, window.workspace.name
    assert active == (preset or ('Blender' if native else PRESET_NAME)), active
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == (native_config if native else axis)
    assert runtime.profile_directory().resolve() == axis / 'axismeld'
    assert workspaces._root().resolve() == axis / 'axismeld'
    assert (axis / '.axismeld-profile').read_bytes() == (b'B' if native else b'A')
    with viewport(window):
        assert layout.is_maya(ctx) != native
        assert not bpy.ops.wm.axismeld_interface_mode.poll()
        if native:
            assert not bpy.ops.wm.axismeld_command.poll()
            assert not bpy.ops.view3d.axismeld_hotbox.poll()
            assert not bpy.ops.mesh.axismeld_target_weld.poll()
            assert not bpy.ops.mesh.axismeld_merge_border_edges.poll()


def switch(window, native, *, click=False, preset=None, failure=False):
    start = time.monotonic()
    if click:
        # Actual controls at factory UI scale in a 1600x950 en_US window.
        x = window.width - (335 if native else 380)
        for event, value in [('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')]:
            window.event_simulate(type=event, value=value, x=x, y=window.height - 13)
            yield .07
    else:
        prefs, area = next((w, a) for w in ctx.window_manager.windows
                           for a in w.screen.areas if a.type == 'PREFERENCES')
        with ctx.temp_override(window=prefs, area=area):
            assert bpy.ops.wm.axismeld_interface_mode('EXEC_DEFAULT', False, native=native) == {'FINISHED'}
    for _ in range(160):
        yield .08
        if (not interface_switch._request and not layout._interface_pending and not workspaces.switch_pending()
                and (interface_switch.last_error or ctx.preferences.view.use_axismeld_blender_ui == native)):
            break
    trace('transition', native=native, click=click, elapsed=round(time.monotonic() - start, 3),
          workspace=window.workspace.name, active=ctx.window_manager.keyconfigs.active.name)
    if failure:
        assert interface_switch.last_error
        assert_mode(window, not native)
        return
    assert not interface_switch.last_error, interface_switch.last_error
    assert interface_switch._request is None
    assert_mode(window, native, preset=preset)
    yield .18


def open_preferences(window):
    with ctx.temp_override(window=window):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield .4


def buttons(w):
    assert_mode(w, False)
    assert not bpy.data.filepath and not user_keys()
    ctx.preferences.view.show_splash = False
    ctx.preferences.use_preferences_save = False
    ctx.preferences.filepaths.save_version = 13
    add_key('F19')
    ctx.window_manager.axismeld_shelf = 'Animation'
    ctx.window_manager.axismeld_viewport_menus = 'ANIMATION'
    shelf = runtime.profile_directory() / 'shelves.json'
    shelf_config.save_view(shelf, 'BOTH', expected='missing')
    shortcut_count = len(shortcuts._items)
    assert shortcut_count > 0
    with viewport(w):
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        obj = ctx.active_object
        obj.name = 'Unsaved Object'
        obj.location = (3, 2, 1)
        uid = obj.session_uid
        obj.data.edges[0].use_seam = True
        ctx.tool_settings.use_edge_path_live_unwrap = True
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        overlay._sync()
        assert not ctx.tool_settings.use_edge_path_live_unwrap
        assert bpy.ops.ed.undo_push(message='Before profile switch') == {'FINISHED'}
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.verts[0].co.x = 5.5
        bmesh.update_edit_mesh(obj.data)
        assert bpy.ops.ed.undo_push(message='Mesh edit to retain') == {'FINISHED'}
    w.workspace.name = 'Custom Axis Layout'
    original = (w.workspace.session_uid, w.screen.session_uid)
    yield .3
    capture(w, 'axis')
    trace('axis-ready', key=user_keys(), shortcut_count=shortcut_count)
    yield from switch(w, True, click=True)
    assert not user_keys(), user_keys()
    assert ctx.preferences.filepaths.save_version != 13
    assert ctx.tool_settings.use_edge_path_live_unwrap
    assert not bpy.app.timers.is_registered(overlay._sync)
    assert not any((display._states, checker._views, planar_preview._open,
                    shortcuts._paint_timers, material_filter._active))
    assert len(shortcuts._items) == shortcut_count
    assert not (native_config / 'axismeld').exists()
    assert not (axis / 'userpref.blend').exists()  # Auto-save is off.
    assert shelf_config.load_view(shelf)[0] == 'BOTH'
    assert bpy.data.is_dirty and not bpy.data.filepath
    with viewport(w):
        assert ctx.mode == 'EDIT_MESH' and ctx.active_object.session_uid == uid
        bm = bmesh.from_edit_mesh(ctx.active_object.data)
        assert any(e.seam for e in bm.edges) and max(v.co.x for v in bm.verts) == 5.5
        assert bpy.ops.wm.save_as_mainfile('EXEC_DEFAULT', filepath=str(root / 'copy.blend'),
                                          copy=True, check_existing=False) == {'FINISHED'}
        assert any(e.seam for e in bmesh.from_edit_mesh(ctx.active_object.data).edges)
    ctx.preferences.view.show_splash = False
    ctx.preferences.filepaths.save_version = 6
    ctx.preferences.use_preferences_save = True
    add_key('F18')
    capture(w, 'blender')
    native_screen = w.workspace.session_uid, w.screen.session_uid
    trace('native-edits', key=user_keys())
    yield from switch(w, False, click=True)
    assert (w.workspace.session_uid, w.screen.session_uid) == original
    assert ctx.preferences.filepaths.save_version == 13 and not ctx.preferences.use_preferences_save
    assert user_keys() == ['F19'], user_keys()
    assert ctx.window_manager.axismeld_shelf == 'Animation'
    assert ctx.window_manager.axismeld_viewport_menus == 'ANIMATION'
    assert len(shortcuts._items) == shortcut_count
    assert (native_config / 'userpref.blend').is_file()
    assert not (axis / 'userpref.blend').exists()
    with viewport(w):
        assert ctx.mode == 'EDIT_MESH' and ctx.active_object.session_uid == uid
        assert not ctx.tool_settings.use_edge_path_live_unwrap
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield .2
    with viewport(w):
        assert ctx.mode == 'EDIT_MESH'
        assert max(v.co.x for v in bmesh.from_edit_mesh(ctx.active_object.data).verts) == 1.0
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert bpy.ops.wm.save_userpref('EXEC_DEFAULT') == {'FINISHED'}
    trace('axis-undo', key=user_keys())
    yield from switch(w, True, click=True)
    assert (w.workspace.session_uid, w.screen.session_uid) == native_screen
    assert user_keys() == ['F18'] and ctx.preferences.filepaths.save_version == 6
    assert digest(axis / 'userpref.blend') != digest(native_config / 'userpref.blend')
    assert not bpy.data.filepath
    trace('return-native', key=user_keys())


def restart(w):
    assert_mode(w, True)
    assert user_keys() == ['F18'] and ctx.preferences.filepaths.save_version == 6
    assert {obj.type for obj in w.scene.objects} == {'CAMERA', 'MESH', 'LIGHT'}
    previous = [(ob.session_uid, ob.name) for ob in w.scene.objects]
    assert not (native_config / 'axismeld').exists()
    yield from switch(w, False, click=True)
    assert user_keys() == ['F19'] and ctx.preferences.filepaths.save_version == 13
    assert ctx.window_manager.axismeld_shelf == 'Animation'
    assert ctx.window_manager.axismeld_viewport_menus == 'ANIMATION'
    assert shelf_config.load_view(runtime.profile_directory() / 'shelves.json')[0] == 'BOTH'
    assert previous == [(ob.session_uid, ob.name) for ob in w.scene.objects]
    trace('restart-restored', key=user_keys())


def migration(w):
    native = step == 'old_blender'
    assert axis != legacy and axis.is_relative_to(root / '文档' / 'AxisMeld')
    assert_mode(w, native, preset='Industry_Compatible' if native else None)
    assert ctx.preferences.view.language == 'zh_HANS'
    assert ctx.preferences.filepaths.save_version == 17
    assert w.scene.get('previous_axis_settings') == 19
    assert user_keys() == ['F19'], user_keys()
    folder = axis / 'axismeld'
    assert not (folder / 'unexpected.py').exists() and not (folder / 'shelves.json.lock').exists()
    assert shelf_config.load_view(folder / 'shelves.json')[0] == 'ICONS'
    original = files(legacy)
    active_root = native_config if native else axis
    for filename in ('startup.blend', 'userpref.blend'):
        assert digest(active_root / filename) == original[filename]
    capture(w, step)
    trace('read-previous', native=native, key=user_keys(), files=len(original))
    yield from open_preferences(w)
    yield from switch(w, not native)
    assert ctx.preferences.filepaths.save_version != 17 and not user_keys(), user_keys()
    add_key('F18')
    ctx.preferences.filepaths.save_version = 8
    assert bpy.ops.wm.save_userpref('EXEC_DEFAULT') == {'FINISHED'}
    assert w.scene.get('previous_axis_settings') == 19
    yield from switch(w, native, preset='Industry_Compatible' if native else None)
    assert ctx.preferences.filepaths.save_version == 17 and user_keys() == ['F19']
    assert files(legacy) == original
    trace('legacy-intact', native=native, key=user_keys())


def bad_target(w):
    assert_mode(w, False)
    yield from open_preferences(w)
    ctx.preferences.use_preferences_save = False
    ctx.preferences.filepaths.save_version = 15
    ctx.scene['unsaved'] = 23
    active = (w.scene.session_uid, w.workspace.session_uid, w.screen.session_uid)
    native_config.mkdir(exist_ok=True)
    bad = native_config / 'userpref.blend'
    bad.write_bytes(b'invalid test preferences')
    previous = digest(bad)
    yield from switch(w, True, failure=True)
    assert (w.scene.session_uid, w.workspace.session_uid, w.screen.session_uid) == active
    assert w.scene['unsaved'] == 23 and ctx.preferences.filepaths.save_version == 15
    assert not (axis / 'userpref.blend').exists() and digest(bad) == previous
    trace('bad-profile-refused')


def multi(w):
    assert_mode(w, False)
    ctx.preferences.view.show_splash = False
    ctx.preferences.use_preferences_save = False
    with ctx.temp_override(window=w):
        assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .6
    other, = (v for v in ctx.window_manager.windows if not v.parent and v != w)
    with ctx.temp_override(window=other):
        assert bpy.ops.workspace.axismeld_workspace_profile(
            'EXEC_DEFAULT', False, action='PRESET', target='MODELING') == {'FINISHED'}
    yield .65
    assert w.workspace != other.workspace
    yield from open_preferences(w)

    def ids():
        return [(v.workspace.session_uid, v.screen.session_uid) for v in (w, other)]

    original = ids()
    with viewport(w):
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        assert bpy.ops.transform.translate('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
    yield .2
    assert interface_switch.busy(ctx)
    assert not interface_switch.request(ctx, True)
    assert ids() == original
    w.event_simulate(type='ESC', value='PRESS', x=505, y=350)
    w.event_simulate(type='ESC', value='RELEASE', x=505, y=350)
    yield .35
    trace('busy-refused')
    yield from switch(w, True)
    assert_mode(other, True)
    other.workspace = bpy.data.workspaces['Rigging']
    yield .4
    from bl_ui import space_axismeld_menubar as menus
    with viewport(other):
        assert not menus.rigging_workspace(ctx)
        assert not menus.enabled(ctx)
    native_views = ids()
    assert native_views[0][0] != native_views[1][0]
    other.workspace.name = 'Renamed native rigging'
    yield from switch(w, False)
    assert_mode(other, False)
    assert ids() == original, (original, ids())
    yield from switch(w, True)
    assert_mode(other, True)
    assert ids() == native_views, (native_views, ids())
    with ctx.temp_override(window=w):
        assert bpy.ops.screen.workspace_cycle('INVOKE_DEFAULT', direction='NEXT') == {'FINISHED'}
    yield .4
    assert_mode(w, True)
    assert w.workspace.session_uid != native_views[0][0]
    assert interface_switch.request(ctx, False) and interface_switch.request(ctx, True)
    yield .3
    assert_mode(w, True)
    trace('multi-return', windows=2)


def previous_layout(w):
    assert legacy != axis and axis.is_relative_to(root)
    assert_mode(w, False)
    untouched = files(legacy)
    for item in ('userpref.blend', 'startup.blend', 'axismeld/shelves.json', 'axismeld/workspaces.json'):
        assert digest(axis / item) == digest(legacy / item), item
    from bl_ui import space_axismeld_shelf as shelf
    assert shelf.path() == axis / 'axismeld/shelves.json'
    assert not workspaces._load_error
    trace('layout-retained')
    capture(w, 'upgraded')
    yield from open_preferences(w)
    yield from switch(w, True)
    yield from switch(w, False)
    assert files(legacy) == untouched
    assert digest(shelf.path()) == digest(legacy / 'axismeld/shelves.json')
    trace('layout-copy-intact')


def suite():
    yield .7
    windows = [w for w in ctx.window_manager.windows if not w.parent]
    assert len(windows) == 1
    phases = {'buttons': buttons, 'restart': restart, 'old_axis': migration, 'old_blender': migration,
              'bad_target': bad_target, 'multi': multi, 'previous_layout': previous_layout}
    yield from phases[step](windows[0])
    (root / 'profiles.json').write_text(json.dumps(observed, ensure_ascii=False, indent=2), encoding='utf8')


def tick():
    try:
        return next(steps)
    except StopIteration:
        print('AXISMELD_020_PROFILES_PASS', step, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    steps = suite()
    bpy.app.timers.register(tick, first_interval=.8, persistent=True)
