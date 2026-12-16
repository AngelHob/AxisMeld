# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise F2 and Node Wrangler together, without loading personal preferences."""
from pathlib import Path
import json
import os
import sys
import traceback
import addon_utils
import bmesh
import bpy
import gpu
C = bpy.context
out = Path(os.environ['TIDE_DIR'])
test = Path(os.environ['AXISMELD_TEST_ROOT'])
assert not bpy.app.background and not bpy.app.online_access and os.environ['AXISMELD_TEST_DESKTOP']
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(test.resolve())
assert not C.preferences.filepaths.use_scripts_auto_execute
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
win = C.window
wm = C.window_manager
NW = 'node_wrangler'
F2 = 'bl_ext.user_default.f2'
MAYA = 'AxisMeld_Maya_2026'
results = {'backend': gpu.platform.backend_type_get(), 'f2': '1.8.5', 'presets': []}
trace = []


def preset(name):
    path = next(Path(p) / (name + '.py')
                for p in bpy.utils.preset_paths('keyconfig') if (Path(p) / (name + '.py')).exists())
    assert bpy.utils.keyconfig_set(str(path))
    yield .4
    assert wm.keyconfigs.active.name == name
    results['presets'].append(name)


def keys():
    return sorted((km.name, k.idname, k.type, k.value) for km in wm.keyconfigs.addon.keymaps
                  for k in km.keymap_items if k.idname == 'mesh.f2' or k.idname.startswith('node.nw_'))


def press_f(area, native=False):
    mesh = bpy.data.meshes.new('EdgeTest')
    mesh.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 1), (1, 2), (2, 3)], [])
    ob = bpy.data.objects.new('NativeFace' if native else 'F2Face', mesh)
    C.scene.collection.objects.link(ob)
    for other in C.selected_objects:
        other.select_set(False)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    reg = next(r for r in area.regions if r.type == 'WINDOW')
    def ctx(): return C.temp_override(window=win, area=area, region=reg)
    with ctx():
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='SELECT' if native else 'DESELECT')
        if not native:
            bm = bmesh.from_edit_mesh(mesh)
            edge = next(e for e in bm.edges if {v.index for v in e.verts} == {1, 2})
            edge.select_set(True)
            bmesh.update_edit_mesh(mesh)
    yield .45

    def counts():
        bm = bmesh.from_edit_mesh(C.active_object.data)
        return [len(bm.verts), len(bm.edges), len(bm.faces), sum(e.select for e in bm.edges)]
    before = counts()
    assert before == [4, 3, 0, 3 if native else 1], before
    x = reg.x + reg.width // 2
    y = reg.y + reg.height // 2
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield .24

    def profile(frame, event, arg):
        if event == 'call' and frame.f_globals.get('__name__') == F2 and frame.f_code.co_name == 'invoke':
            trace.append('F2.invoke')
    trace.clear()
    old = sys.getprofile()
    sys.setprofile(profile)
    try:
        for e in ('PRESS', 'RELEASE'):
            win.event_simulate(type='F', value=e, x=x, y=y)
        yield .58
    finally:
        sys.setprofile(old)
    after = counts()
    print('F_KEY', native, before, after, trace, flush=True)
    assert trace == ([] if native else ['F2.invoke']), trace
    assert after[:3] == [4, 4, 1] and not win.modal_operators, after
    assert len(bmesh.from_edit_mesh(C.active_object.data).faces[:][0].verts) == 4
    with ctx():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    results['native' if native else 'addon'] = {'before': before, 'after': after, 'trace': list(trace)}
    yield .25


def session():
    yield .45
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    yield from preset(MAYA)
    assert not keys() and not addon_utils.check(NW)[1]
    f2 = addon_utils.enable(F2, default_set=True)
    assert f2 and Path(f2.__file__).resolve().parent == Path(
        os.environ['BLENDER_USER_EXTENSIONS']) / 'user_default' / 'f2'
    nw = addon_utils.enable(NW, default_set=True)
    assert nw and addon_utils.check(NW)[1]
    results['nodeWrangler'] = list(nw.bl_info['version'])
    registered = keys()
    assert [k for k in registered if k[1] == 'mesh.f2'] == [('Mesh', 'mesh.f2', 'F', 'PRESS')] and len(registered) > 1
    results['nodeWranglerKeyCount'] = len(registered) - 1
    for keymap in ('Blender', MAYA):
        yield from preset(keymap)
        assert keys() == registered and addon_utils.check(F2)[1] and addon_utils.check(NW)[1]
    yield from press_f(area)
    ob = C.active_object
    mat = bpy.data.materials.new('Tide_NodeTest')
    if not mat.node_tree:
        mat.use_nodes = True
    ob.data.materials.append(mat)
    nodes = mat.node_tree.nodes
    for n in nodes:
        n.select = n.type == 'BSDF_PRINCIPLED'
    nodes.active = next(n for n in nodes if n.select)
    area.type = 'NODE_EDITOR'
    area.ui_type = 'ShaderNodeTree'
    yield .85
    reg = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(window=win, area=area, region=reg):
        assert C.space_data.edit_tree == mat.node_tree
        assert bpy.ops.node.nw_add_texture() == {'FINISHED'}
    yield .4
    links = sorted((link.from_node.type, link.to_node.type) for link in mat.node_tree.links)
    assert set(links) >= {('TEX_COORD', 'MAPPING'), ('MAPPING', 'TEX_IMAGE'), ('TEX_IMAGE', 'BSDF_PRINCIPLED')}
    results['links'] = links
    assert keys() == registered
    area.type = 'VIEW_3D'
    yield .4
    for name in (F2, NW):
        addon_utils.disable(name, default_set=True)
        yield .36
        assert not addon_utils.check(name)[1]
    assert not keys() and not hasattr(bpy.types.Scene, 'NWBusyDrawing')
    assert wm.keyconfigs.active.name == MAYA
    yield from preset('Blender')
    yield from press_f(area, native=True)
    yield from preset(MAYA)
    assert not keys()
    results['residualKeys'] = len(keys())
    assert bpy.ops.wm.save_as_mainfile(filepath=str(out / 'nodes.blend'), check_existing=False) == {'FINISHED'}
    (out / 'tools.json').write_text(json.dumps(results, indent=2), 'utf8')
    print('TIDE_STAGE_OK tools', results, flush=True)


it = session()


def tick():
    try:
        return next(it)
    except StopIteration:
        pass
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=1.0)
