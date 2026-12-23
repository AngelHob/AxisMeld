# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in a private desktop. start(enable) takes a test-only extension loader.

The caller installs the verified archive in an empty, temporary user repository
on demand. No extension discovery, downloads or preference writes here.
"""
import os
from pathlib import Path
import runpy
import sys
import traceback
from types import SimpleNamespace

import bpy

from axismeld import menubar_runtime
from bl_ui import space_axismeld_cad as cad
from bl_ui import space_axismeld_dock as dock
from bl_ui import space_axismeld_menubar as bar


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)


def _panel_entry(*, active):
    # Windows owns this row even before the CAD runtime loads. Its enabled
    # state depends on the source view, not just on the registered panels.
    for root in ('modeling.curves', 'modeling.surfaces'):
        assert not any(n['kind'] == 'nurbs_panel' for n in bar._menu_nodes(C, root))
    editors = 'maya.common.windows.modeling_editors'
    assert any(n['id'] == editors for n in bar._menu_nodes(C, 'common.windows'))
    item, = (n for n in bar._menu_nodes(C, editors) if n['kind'] == 'nurbs_panel')
    calls = []

    def operator(identifier, **props):
        op = SimpleNamespace(identifier=identifier, **props)
        calls.append(op)
        return op

    row = SimpleNamespace(operator=operator)
    bar._draw_item(SimpleNamespace(row=lambda: row), C, item)
    entry, = calls
    assert row.enabled == active and entry.text == 'NURBS Proto'
    if active:
        assert entry.identifier == 'screen.axismeld_dock_page' and entry.page == entry.text
        assert entry.token and entry.token == menubar_runtime.source_token(C)
    else:
        assert entry.kind == 'disabled' and entry.reason
    return entry


def _wait(ticks=9):
    yield from range(ticks)


def _event(kind, value='PRESS'):
    region = C.region
    C.window.event_simulate(type=kind, value=value, x=region.x + region.width // 3, y=region.y + region.height // 2)


def _tap(kind):
    _event('MOUSEMOVE', 'NOTHING')
    yield from _wait(2)
    _event(kind)
    yield from _wait(2)
    _event(kind, 'RELEASE')
    yield from _wait(14)


def _grab(label):
    file = ROOT / (label + '.png')
    assert not file.exists()
    assert bpy.ops.screen.screenshot(filepath=str(file)) == {'FINISHED'}


def _suite(enable):
    yield from _wait(12)
    preset = 'AxisMeld_Maya_2026'
    if C.window_manager.keyconfigs.active.name != preset:
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
        yield from _wait(10)
    if not C.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from _wait(24)
    assert bar.enabled(C) and dock.is_maya(C)
    assert not dock.nurbs_available()
    _panel_entry(active=False)
    tests = runpy.run_path(str(Path(__file__).with_name('axismeld_nurbs_proto.py')))
    assert not C.scene.objects and bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    cube = tests['_cube'](bpy)
    original = C.window_manager.keyconfigs.active.name
    addons = tuple(a.module for a in C.preferences.addons)
    mod = enable() if enable else 'axismeld_nurbs'
    if not enable:
        assert mod not in sys.modules
    assert bpy.ops.curve.axismeld_cad_mode(enable=True, source=cad._source(C)) == {'FINISHED'}
    assert cad.active(C)
    yield from _wait(18)
    pkg = tests['_package'](bpy, mod)
    assert tests['_inputs'](bpy, pkg)['addon_available']
    assert dock.nurbs_available()
    entry = _panel_entry(active=True)
    page, token = entry.page, entry.token
    assert hasattr(bpy.types, 'VIEW3D_MT_nproto_tools')
    assert ('axismeld_nurbs' not in sys.modules) == bool(enable)
    for name, label in (('VIEW3D_MT_axismeld_cad', 'cad'), ('VIEW3D_MT_nproto_tools', 'proto')):
        _event('MOUSEMOVE', 'NOTHING')
        yield from _wait(3)
        assert bpy.ops.wm.call_menu(name=name) in ({'FINISHED'}, {'INTERFACE'})
        yield from _wait()
        _grab(label)
        yield from _tap('ESC')
    assert bpy.ops.screen.axismeld_dock_page(page=page, token=token) == {'FINISHED'}
    yield from _wait(20)
    assert dock._current(C.area) == page, dock._current(C.area)
    _grab('surfaces')
    assert cad.active(C)
    assert bpy.ops.curve.axismeld_cad_mode(enable=False, source=cad._source(C)) == {'FINISHED'}
    assert not cad.active(C)
    _panel_entry(active=False)

    rv = C.space_data.region_3d
    rv.view_location = (30, 15, 5)
    rv.view_distance = 90
    yield from _tap('F')
    assert rv.view_location.length < .01 and rv.view_distance < 80, (rv.view_location, rv.view_distance)
    yield from _tap('R')
    tool = C.workspace.tools.from_space_view3d_mode('OBJECT')
    assert tool and tool.idname == 'builtin.scale', tool.idname if tool else ''
    yield from _tap('Q')
    assert tests['_cube'](bpy) == cube

    # Ordinary edit curves must use Blender selection until the artist opts in.
    bpy.ops.object.select_all(action='DESELECT')
    guide = tests['_profile'](bpy, 'Editable guide', 0)
    guide.select_set(True)
    C.view_layer.objects.active = guide
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from _wait(15)
    view = C.window_manager.nproto_view
    assert C.mode == 'EDIT_CURVE' and view.curve_sel_mode == 'NATIVE'
    # A separately enabled upstream extension owns its panels. Only the bundled
    # runtime scopes its NURBS tab to the originating viewport's CAD mode.
    assert dock._current(C.area) == (page if enable else dock._MODELING)
    tests['_inputs'](bpy, pkg)
    _grab('native')
    view.curve_sel_mode = 'HULL'
    yield from _wait()
    assert pkg.curvesel.RUN['on']
    _grab('hull')
    view.curve_sel_mode = 'NATIVE'
    _event('MOUSEMOVE', 'NOTHING')
    yield from _wait()
    tests['_inputs'](bpy, pkg)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from _wait()
    if enable:
        assert bpy.ops.preferences.addon_disable(module=mod) == {'FINISHED'}
        yield from _wait()
        assert not dock.nurbs_available()
        _panel_entry(active=False)
        assert not hasattr(bpy.types, 'VIEW3D_MT_nproto_tools')
        assert bpy.ops.screen.axismeld_dock_page(page=page, token=token) == {'CANCELLED'}
    else:
        assert dock.nurbs_available() and not cad.active(C)
        assert tuple(a.module for a in C.preferences.addons) == addons
    assert C.window_manager.keyconfigs.active.name == original
    assert tests['_cube'](bpy) == cube
    _grab('disabled' if enable else 'after-exit')


def start(enable):
    assert __debug__ and not bpy.app.background and not bpy.app.online_access
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    assert not bpy.data.filepath
    C.preferences.use_preferences_save = C.preferences.view.show_splash = False
    steps = _suite(enable)

    def tick():
        try:
            win = next(w for w in C.window_manager.windows if not w.parent)
            area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
            region = next(r for r in area.regions if r.type == 'WINDOW')
            with C.temp_override(window=win, area=area, region=region):
                next(steps)
            return .04
        except StopIteration:
            print('AXISMELD_NURBS_EVENTS_PASS', flush=True)
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(tick, first_interval=1.0)
