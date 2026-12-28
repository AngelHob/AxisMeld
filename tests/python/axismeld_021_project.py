# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Continue the isolated 0.1.20 panel, machine a slot, map its dial and reopen the copy."""

from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

C = bpy.context
DONE = {'FINISHED'}
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
STEP = os.environ['AXISMELD_021_PROJECT_STEP']
ASSET = Path(os.environ['AXISMELD_021_PROJECT']).resolve(strict=True)
OLD = '7a26e0b01e5ee1243c048cf9327bbab2dc4657de0624d270cf9f2afd1a93d857'
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert STEP in {'edit', 'reopen'} and ASSET.is_relative_to(ROOT.parent) and ASSET.parent != ROOT
assert ASSET.name == ('Panel-020.blend' if STEP == 'edit' else 'Panel-021.blend')
C.preferences.view.show_splash = C.preferences.use_preferences_save = False


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def editor(kind):
    window, area = next((w, area) for w in C.window_manager.windows for area in w.screen.areas
                        if area.type == kind)
    region = area.axismeld_active_view_region if kind == 'VIEW_3D' else None
    region = region or next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=window, area=area, region=region)


def uv(layer):
    return [[round(v, 6) for v in item.vector] for item in layer.uv]


def snapshot(obj):
    mesh = obj.data
    return dict(vertices=[[round(v, 6) for v in vertex.co] for vertex in mesh.vertices],
                edges=[list(e.vertices) for e in mesh.edges],
                polygons=[list(f.vertices) for f in mesh.polygons],
                uv={layer.name: uv(layer) for layer in mesh.uv_layers},
                seam=[e.index for e in mesh.edges if e.use_seam])


def point(v):
    return tuple(round(x, 5) for x in v)


def machine():
    obj = bpy.data.objects['AxisMeld Panel']
    assert len(obj.data.vertices) == 12 and len(obj.data.uv_layers) == 2
    assert bpy.ops.object.select_all(action='DESELECT') == DONE
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_mode(type='EDGE') == DONE
    assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
    bm = bmesh.from_edit_mesh(obj.data)
    cap = max(bm.faces, key=lambda face: face.calc_center_median().z)
    cap.edges[0].select_set(True)
    cap.edges[2].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    before = (len(bm.verts), len(bm.edges), len(bm.faces))
    raw = C.space_data.axismeld_connect_preview(2, .4375, .5)
    assert len(raw) == 12 and before == (12, 20, 10)
    expected = {frozenset((point(raw[i:i+3]), point(raw[i+3:i+6]))) for i in (0, 6)}
    assert len(expected) == 2
    assert bpy.ops.mesh.axismeld_connect_components(cuts=2, slide=.4375, pinch=.5) == DONE
    bm = bmesh.from_edit_mesh(obj.data)
    actual = {frozenset(point(v.co) for v in e.verts) for e in bm.edges}
    assert expected <= actual, (expected, actual)
    assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (16, 26, 12)
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    assert [layer.name for layer in obj.data.uv_layers] == ['UVMap', 'Lightmap']


def edit():
    with editor('VIEW_3D'):
        machine()
        assert bpy.ops.mesh.primitive_cylinder_add(vertices=7, radius=.3, depth=.24, location=(.1, 0, 1.86)) == DONE
        obj = C.active_object
        obj.name = 'AxisMeld Dial'
        obj.data.uv_layers.new(name='Lightmap')
        obj.data.uv_layers.active_index = 0
        old = uv(obj.data.uv_layers['Lightmap'])
        original = uv(obj.data.uv_layers.active)
        C.tool_settings.use_uv_select_sync = True
        assert bpy.ops.object.mode_set(mode='EDIT') == DONE
        assert bpy.ops.mesh.select_mode(type='FACE') == DONE
        assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
        bm = bmesh.from_edit_mesh(obj.data)
        cap = next(f for f in bm.faces if f.normal.z > .99)
        assert len(cap.verts) == 7
        cap.select_set(True)
        bm.faces.active = cap
        bm.uv_select_sync_valid = False
        bmesh.update_edit_mesh(obj.data)
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield .9
    with editor('IMAGE_EDITOR'):
        assert C.area.ui_type == 'UV'
        fields = C.window_manager.axismeld_uv_fields
        fields.unitize_square = True
        fields.project_turn = True
        fields.project_clip = True
        assert bpy.ops.uv.axismeld_uv_command(action='unitize') == DONE
    yield .3
    with editor('VIEW_3D'):
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        assert uv(obj.data.uv_layers['Lightmap']) == old
        active = uv(obj.data.uv_layers.active)
        cap = next(f for f in obj.data.polygons if f.normal.z > .99)
        outline = tuple(tuple(active[i]) for i in cap.loop_indices)
        # Check the first corner and winding too. An unordered square can hide a missed rotation.
        assert outline == ((1., 0.), (1., .5), (1., 1.), (.5, 1.), (0., 1.), (0., .5), (0., 0.)), outline
        assert all(original[i] == p for i, p in enumerate(active) if i not in cap.loop_indices)
        assert bpy.ops.object.select_all(action='DESELECT') == DONE
        obj.select_set(True)
        bpy.data.objects['AxisMeld Panel'].select_set(True)
        assert bpy.ops.view3d.view_selected(use_all_regions=False) == DONE
    yield .55
    with editor('VIEW_3D'):
        out = ROOT / 'Panel-021.blend'
        assert not out.exists()
        assert bpy.ops.wm.save_as_mainfile('EXEC_DEFAULT', filepath=str(out), check_existing=False) == DONE
    yield .4
    return out


def suite():
    yield .5
    expected = None if STEP == 'edit' else json.loads(ASSET.with_name('result.json').read_bytes())
    original = digest(ASSET)
    assert original == (OLD if expected is None else expected['sha256'])
    assert bpy.ops.wm.open_mainfile('EXEC_DEFAULT', filepath=str(ASSET), load_ui=False, use_scripts=False) == DONE
    yield .9
    assert not C.preferences.view.use_axismeld_blender_ui
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    with editor('VIEW_3D'):
        assert C.workspace.get('axismeld_maya_layout') and C.mode == 'OBJECT'
    path = (yield from edit()) if STEP == 'edit' else ASSET
    panel = snapshot(bpy.data.objects['AxisMeld Panel'])
    dial = snapshot(bpy.data.objects['AxisMeld Dial'])
    if expected:
        assert expected['passed'] and panel == expected['panel'] and dial == expected['dial']
    assert digest(ASSET) == original
    with editor('VIEW_3D'):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (STEP + '.png'))) == DONE
    report = dict(passed=True, step=STEP, previous=original, sha256=digest(path), panel=panel, dial=dial)
    (ROOT / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        print('AXISMELD_021_PROJECT_PASS', STEP, flush=True)
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1., persistent=True)
