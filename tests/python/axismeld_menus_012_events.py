# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#40: test the new application menu rows in a private desktop factory session."""
import os
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace

import bpy
from axismeld import application_shortcuts as short, application_menu, menubar_runtime
from bl_ui import space_axismeld_menubar as bar, space_axismeld_application as app
from axismeld.uv_editor.buttons import active_mask
from bpy_extras.anim_utils import action_get_channelbag_for_slot

C = bpy.context
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_') and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)


def wait(n=10):
    for _ in range(n):
        yield


class Capture:
    def row(self):
        return self

    def operator(self, name, **kwargs):
        assert name == 'wm.axismeld_application_shortcut'
        self.props = SimpleNamespace()
        return self.props


def inspect(key, expected):
    layout = Capture()
    node, = [n for n in bar._NODES.values() if n['kind'] == 'application_shortcut' and n['command'] == key]
    bar._draw_item(layout, C, node)
    assert layout.enabled == expected and layout.props.hint and layout.props.key == key, vars(layout)
    print('MENU012', key, expected, layout.props.hint, flush=True)
    return vars(layout.props)


def suite():
    win = C.window
    C.preferences.use_preferences_save = C.preferences.view.show_splash = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait()
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    call = bpy.ops.wm.axismeld_application_shortcut
    def override():
        region = next(r for r in area.regions if r.type == 'WINDOW')
        return C.temp_override(window=win, area=area, region=region)

    entries = {n['command'] for n in bar._NODES.values() if n['kind'] == 'application_shortcut'}
    assert entries == short.ENTRIES.keys()
    for key, entry in short.ENTRIES.items():
        props = app._operator(entry.operator).get_rna_type().properties
        assert all(name in props for name, _ in entry.properties), key
    with override():
        assert bpy.ops.mesh.primitive_cube_add(calc_uvs=True) == {'FINISHED'}
        ob = C.active_object
        assert menubar_runtime._backend('command', 'view.walk')
        assert menubar_runtime.available(C, 'command', 'view.walk')[0]
        inspect('viewport.context.convert.uv.uv', False)
        inspect('sculpt.ZERO', False)
        props = inspect('viewport.context.components.uv.shell', True)
        assert call(**props) == {'FINISHED'} and active_mask(C.tool_settings) == 'island'
        bpy.ops.mesh.select_all(action='SELECT')
        assert call(**inspect('viewport.context.convert.uv.uv', True)) == {'FINISHED'}
        assert active_mask(C.tool_settings) == 'uv'
        bpy.ops.object.mode_set(mode='SCULPT')
    yield from wait()
    with override():
        assert call(**inspect('sculpt.FOUR', True)) == {'FINISHED'}
        assert C.tool_settings.sculpt.brush_asset_reference.relative_asset_identifier.endswith('Grab')
        bpy.ops.object.mode_set(mode='OBJECT')
        for frame in (1, 40):
            assert ob.keyframe_insert(data_path='location', index=0, frame=frame)
        ad = ob.animation_data
        fc = action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves[0]
        win.scene.frame_set(20)
        fc.select = True
    area.type = 'GRAPH_EDITOR'
    yield from wait(16)
    with override():
        inspect('graph.ROTATE', False)
        captured = inspect('graph.TRANSLATE', True)
        assert call(**captured) == {'FINISHED'} and len(fc.keyframe_points) == 3
        inspect('graph.TRANSLATE', False)
        assert call(**captured) == {'CANCELLED'}
        assert call(key='unknown', stamp=captured['stamp']) == {'CANCELLED'}
    area.ui_type = 'ShaderNodeTree'
    mat = bpy.data.materials.new('New menu test')
    if not mat.node_tree:
        mat.use_nodes = True
    ob.data.materials.append(mat)
    yield from wait(18)
    with override():
        assert call(**captured) == {'CANCELLED'}
        node = next(iter(mat.node_tree.nodes))
        node.select = True
        node.hide = False
        assert call(**inspect('shader.COLLAPSE', True)) == {'FINISHED'} and node.hide
    print('MENUS012_PASS', len(entries), flush=True)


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
