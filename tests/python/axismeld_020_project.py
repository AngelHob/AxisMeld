# SPDX-FileCopyrightText: 2026 AxisMeld contributors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open a modeled UV fixture in a second process with the opposite profile active."""
import json
import os
from pathlib import Path
import sys

import addon_utils
import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import axismeld_020_profiles as profiles
from axismeld_020_profiles import assert_mode, capture, ctx, digest, root, step, switch, trace, viewport
from axismeld_profile_upgrade import ADDON, PLUGIN

DONE = {'FINISHED'}
ASSET = 'Panel-020.blend'


def plugin_enabled(expected):
    assert (PLUGIN in ctx.preferences.addons) == expected
    assert addon_utils.check(PLUGIN) == (expected, expected), addon_utils.check(PLUGIN)
    keyboard = ctx.window_manager.keyconfigs.addon.keymaps.get('3D View')
    items = keyboard.keymap_items if keyboard else ()
    assert sum(k.idname == 'wm.axm_upgrade_probe' for k in items) == int(expected)
    if expected:
        module = sys.modules[PLUGIN]
        count = module.hits
        assert bpy.ops.wm.axm_upgrade_probe() == DONE
        assert module.hits == count + 1


def payload(obj):
    mesh = obj.data
    values = [[[round(x, 6) for x in uv.vector] for uv in layer.uv] for layer in mesh.uv_layers]
    return dict(size=[len(mesh.vertices), len(mesh.edges), len(mesh.polygons)],
                heights=sorted(round(v.co.z, 5) for v in mesh.vertices),
                seams=[edge.index for edge in mesh.edges if edge.use_seam],
                layers=[layer.name for layer in mesh.uv_layers], uv=values)


def make_panel(window):
    with viewport(window):
        assert bpy.ops.mesh.primitive_cube_add() == DONE
        obj = ctx.active_object
        obj.name = 'AxisMeld Panel'
        obj.data.uv_layers.new(name='Lightmap')
        obj.data.uv_layers.active_index = 0
        ctx.tool_settings.use_uv_select_sync = True
        assert bpy.ops.object.mode_set(mode='EDIT') == DONE
        assert bpy.ops.mesh.select_mode(type='FACE') == DONE
        assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
        bm = bmesh.from_edit_mesh(obj.data)
        cap = next(face for face in bm.faces if face.normal.z > .99)
        cap.select_set(True)
        bm.faces.active = cap
        bmesh.update_edit_mesh(obj.data)
        assert bpy.ops.mesh.axismeld_history_extrude(height=.375) == DONE
        assert bpy.ops.mesh.axismeld_history_edit(height=.75) == DONE
        assert bpy.ops.mesh.axismeld_history_clear() == DONE
        assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
        bm = bmesh.from_edit_mesh(obj.data)
        cap = max(bm.faces, key=lambda f: f.calc_center_median().z)
        cap.select_set(True)
        bm.faces.active = cap
        layer = bm.loops.layers.uv.active
        for loop in cap.loops:
            loop[layer].uv = (0.12, 0.24)
        bm.uv_select_sync_valid = False
        bmesh.update_edit_mesh(obj.data)
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield .65
    uv_window = next(w for w in ctx.window_manager.windows if w.parent == window)
    editor = next(a for a in uv_window.screen.areas if a.type == 'IMAGE_EDITOR')
    region = next(r for r in editor.regions if r.type == 'WINDOW')
    with ctx.temp_override(window=uv_window, area=editor, region=region):
        bm = bmesh.from_edit_mesh(obj.data)
        lightmap = bm.loops.layers.uv['Lightmap']
        original = [tuple(loop[lightmap].uv) for face in bm.faces for loop in face.loops]
        ctx.window_manager.axismeld_uv_fields.mapping_axis = 'Z'
        assert bpy.ops.uv.axismeld_uv_command(action='planar') == DONE
        bm = bmesh.from_edit_mesh(obj.data)
        layer = bm.loops.layers.uv.active
        lightmap = bm.loops.layers.uv['Lightmap']
        assert [tuple(loop[lightmap].uv) for face in bm.faces for loop in face.loops] == original
        cap = max(bm.faces, key=lambda f: f.calc_center_median().z)
        assert len({tuple(loop[layer].uv) for loop in cap.loops}) == 4
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == DONE
    yield .35
    with viewport(window):
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        obj.data.edges[0].use_seam = True
    data = payload(obj)
    assert data['size'] == [12, 20, 10] and data['heights'][-1] == 1.75 and data['seams'] == [0], data['size']
    trace('history-edit-and-uv', counts=data['size'])


def assert_properties(window, expected):
    pages = [a.spaces.active.context for a in window.screen.areas if a.type == 'PROPERTIES']
    assert pages == [expected], (window.workspace.name, pages, expected)
    trace('properties-page', page=expected)


def project(w):
    assert_mode(w, False)
    ctx.preferences.view.show_splash = False
    ctx.preferences.use_preferences_save = True
    folder = Path(os.environ['BLENDER_USER_SCRIPTS']).resolve()
    assert folder.is_relative_to(root)
    path = folder / 'addons' / (PLUGIN + '.py')
    path.parent.mkdir(exist_ok=True)
    assert not path.exists()
    path.write_text(ADDON, encoding='utf8')
    bpy.utils.refresh_script_paths()
    assert addon_utils.enable(PLUGIN, default_set=True) is not None
    plugin_enabled(True)
    assert bpy.ops.wm.save_userpref('EXEC_DEFAULT') == DONE
    yield from make_panel(w)
    yield .35
    assert_properties(w, 'AXISMELD_CHANNEL')
    capture(w, 'project-axis')
    yield from switch(w, True, click=True)
    plugin_enabled(False)
    ctx.preferences.view.show_splash = False
    ctx.preferences.use_preferences_save = False
    assert bpy.ops.wm.save_userpref('EXEC_DEFAULT') == DONE
    with viewport(w):
        assert bpy.ops.wm.save_as_mainfile('EXEC_DEFAULT', filepath=str(root / ASSET), check_existing=False) == DONE
    yield .3
    data = payload(w.scene.objects['AxisMeld Panel'])
    assert data['seams'] == [0]
    assert_properties(w, 'OBJECT')
    capture(w, 'project-blender')
    return data, digest(root / ASSET)


def reopen(w):
    assert_mode(w, True)
    plugin_enabled(False)
    path = Path(os.environ['AXISMELD_020_PROJECT']).resolve(strict=True)
    assert path.is_relative_to(root.parent) and path.name == ASSET
    saved = json.loads(path.with_name('result.json').read_bytes())
    assert digest(path) == saved['sha256']
    assert bpy.ops.wm.open_mainfile('EXEC_DEFAULT', filepath=str(path)) == DONE
    yield .7
    w = next(w for w in ctx.window_manager.windows if not w.parent)
    assert_mode(w, True)
    assert_properties(w, 'OBJECT')
    assert payload(w.scene.objects['AxisMeld Panel']) == saved['geometry']
    uid = w.scene.session_uid
    yield from switch(w, False, click=True)
    assert w.scene.session_uid == uid and Path(bpy.data.filepath).resolve() == path
    plugin_enabled(True)
    data = payload(w.scene.objects['AxisMeld Panel'])
    assert data == saved['geometry'] and digest(path) == saved['sha256']
    assert_properties(w, 'AXISMELD_CHANNEL')
    capture(w, 'project-reopened')
    trace('reopened-plugin-key', plugin=True, preserved=True)
    return data, saved['sha256']


def suite():
    yield .6
    w, = [window for window in ctx.window_manager.windows if not window.parent]
    data, sha = yield from {'project': project, 'reopen': reopen}[step](w)
    result = dict(passed=True, geometry=data, sha256=sha, observations=profiles.observed)
    (root / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')


profiles.steps = suite()
bpy.app.timers.register(profiles.tick, first_interval=.8, persistent=True)
