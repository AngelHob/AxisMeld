# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check 0.1.12 shelf bindings and launch previews from the 0.1.13 UI, in an isolated desktop."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld import hotbox_runtime, marking_profile, marking_templates, menubar_runtime
from axismeld.modeling_adapter import run
from bl_ui import space_axismeld_menubar as bar, space_axismeld_shelf as shelf

C = bpy.context
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert ART.is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False


def wait(ticks=6):
    for _ in range(ticks):
        yield


def suite():
    window = C.window
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not window.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in window.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def view():
        return C.temp_override(window=window, area=area, region=region)

    def send(key, value='PRESS', dx=0):
        window.event_simulate(type=key, value=value, x=x + dx, y=y)
        yield from wait()

    def active():
        return [op.bl_idname for op in window.modal_operators]

    def state():
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        return [len(bm.verts), len(bm.edges), len(bm.faces), sum(f.select for f in bm.faces),
                len(bpy.data.scenes), len(bpy.data.objects), len(bpy.data.meshes)]

    report = {}

    def mark(key):
        report[key] = True
        (ART / 'entries.json').write_text(json.dumps(report, indent=2), 'utf8')
        print('ENTRY', key, flush=True)

    def temporary_keys():
        # Blender rebuilds the user keymap before dispatch. Its old item handles become stale.
        km = C.window_manager.keyconfigs.user.keymaps['Mesh']
        return km, [k for k in km.keymap_items
                    if k.type == 'F13' and k.idname == 'view3d.axismeld_hotbox']

    old = 'maya.modeling.edit_mesh.smart_extrude'
    assert bar._NODES[old]['command'] == shelf._COMMANDS['#' + old]['command'] == 'mesh.extrude_manifold'
    for key in ('smart_extrude', 'smart_bevel', 'smart_bevel_sharp', 'smart_bevel_angle'):
        dest = 'menubar.command.mesh.' + key
        assert bar._NODES[dest]['command'] == shelf._COMMANDS['#' + dest]['command'] == 'mesh.' + key
    mark('shelf')
    yield from send('MOUSEMOVE', 'NOTHING')
    with view():
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        top = max(bm.faces, key=lambda f: f.normal.z)
        top.select_set(True)
        bm.faces.active = top
        bmesh.update_edit_mesh(C.edit_object.data)
        before = state()
        assert run(C, 'mesh.smart_extrude', invoke=False) == {'CANCELLED'} and state() == before
        token = menubar_runtime.source_token(C)
        assert token and menubar_runtime.available(C, 'command', 'mesh.smart_extrude', token)[0]
        assert menubar_runtime.run(C, 'command', 'mesh.smart_extrude', token) == {'RUNNING_MODAL'}
    yield from wait()
    assert 'MESH_OT_axismeld_smart_extrude' in active() and before == state(), active()
    yield from send('ESC')
    yield from send('ESC', 'RELEASE')
    assert not active() and state() == before
    mark('menu_preview')
    with view():
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='DESELECT')
        before = state()
        token = menubar_runtime.source_token(C)
        assert not menubar_runtime.available(C, 'command', 'mesh.smart_bevel', token)[0]
        assert menubar_runtime.available(C, 'command', 'mesh.smart_bevel_angle', token)[0]
        slot = marking_profile.CUSTOM[0]
        menu = marking_profile.default_menus()[slot]
        menu['actions']['E'] = 'zone.action.smart_bevel_angle'
        menu['actions']['W'] = 'zone.action.smart_extrude'
        settings = marking_templates.place(hotbox_runtime.current_settings(), menu, slot)
        hotbox_runtime.reload_settings(C, session={'schema_version': 1,
                                                   'settings': {'marking_menus': settings['marking_menus']}})
        # Use a disposable key in this test process only.
        keymap, previous = temporary_keys()
        assert not previous
        item = keymap.keymap_items.new('view3d.axismeld_hotbox', 'F13', 'PRESS', head=True)
        item.properties.tool_menu = slot
        item.properties.use_trigger_event = True
    try:
        yield from wait(10)
        yield from send('F13')
        assert 'VIEW3D_OT_axismeld_hotbox' in active(), active()
        yield from send('LEFTMOUSE')
        dx = round(130 * C.preferences.system.ui_scale)
        yield from send('MOUSEMOVE', 'NOTHING', dx)
        with view():
            bpy.ops.screen.screenshot(filepath=str(ART / 'personal-ring.png'))
        yield from send('LEFTMOUSE', 'RELEASE', dx)
        yield from send('F13', 'RELEASE', dx)
        assert 'MESH_OT_axismeld_smart_bevel' in active() and state() == before, active()
        yield from send('ESC')
        yield from send('ESC', 'RELEASE')
        assert not active() and state() == before, active()
        mark('personal_release')
    finally:
        live, added = temporary_keys()
        assert len(added) == 1 and added[0].properties.tool_menu == slot
        live.keymap_items.remove(added[0])
    yield from wait()
    assert not temporary_keys()[1]
    mark('temporary_binding_removed')
    print('AXISMELD_013_ENTRY_EVENTS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
