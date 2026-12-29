# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Continue the isolated 0.1.21 panel, align a detail strip, straighten its UVs and reopen the copy."""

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
STEP = os.environ['AXISMELD_022_PROJECT_STEP']
ASSET = Path(os.environ['AXISMELD_022_PROJECT']).resolve(strict=True)
OLD = '79ce4ebb0a18fa5352a2b5f28fff7e3dcc371381d3396d265fee8928a700f686'
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert STEP in {'edit', 'reopen'} and ASSET.is_relative_to(ROOT.parent) and ASSET.parent != ROOT
assert ASSET.name == ('Panel-021.blend' if STEP == 'edit' else 'Panel-022.blend')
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


# Two rows of a metal trim strip, deliberately non-monotonic vertex IDs.
ORDER = (3, 1, 4, 0, 2)
INITIAL = ((-.76, -.68), (-.52, -.56), (-.03, -.61), (.3, -.54), (.76, -.68))
V3D = 'VIEW_3D'
RAIL = 'AxisMeld Rail'
from axismeld import component_pick_order as picks, modeling_adapter, viewport_hud
from axismeld.uv_editor.geometry import maps
sys.path.insert(0, str(Path(__file__).parent))
from axismeld_022_picks import pick_vertices


def attach():
    me = bpy.data.meshes.new(RAIL)
    points = [None] * 10
    for i, (x, y) in zip(ORDER, INITIAL):
        points[i] = (x, y, 1.79)
        points[5 + i] = (x, -.43, 1.79)
    faces = [(i, j, j + 5, i + 5) for i,j in zip(ORDER, ORDER[1:])]
    me.from_pydata(points, [], faces)
    me.update()
    assert not me.validate()
    for name in ('UVMap','Lightmap'):
        me.uv_layers.new(name=name)
    me.uv_layers.active_index = 0
    for loop in me.loops:
        i = loop.vertex_index
        k = ORDER.index(i % 5)
        a = (.1 + k * .2, .8 if i >= 5 else (.2,.36,.24,.38,.2)[k])
        me.uv_layers[0].uv[loop.index].vector = a
        me.uv_layers[1].uv[loop.index].vector = (a[0] * .5, a[1] * .5)
    ob = bpy.data.objects.new(RAIL,me)
    C.collection.objects.link(ob)
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    C.view_layer.objects.active = ob
    return ob


def frame_rail():
    C.space_data.show_gizmo = False
    C.space_data.overlay.show_overlays = True
    C.space_data.overlay.show_text = True
    rv = C.region_data
    rv.view_perspective = 'ORTHO'
    rv.view_rotation = (1., 0., 0., 0.)
    rv.view_distance = 3.8
    rv.view_location = (0., -.18, 1.79)
    C.area.tag_redraw()


def selected(obj):
    bm = bmesh.from_edit_mesh(obj.data)
    ids = {v:i for i,v in enumerate(bm.verts)}
    return [ids[v] for v in bm.select_history], [ids[v] for v in picks.ordered_elements(C,obj,bm)]


def verify_strip(ob):
    me = ob.data
    assert len(me.vertices)==10 and len(me.edges)==13 and len(me.polygons)==4
    assert [layer.name for layer in me.uv_layers]==['UVMap','Lightmap']
    for j,i in enumerate(ORDER):
        assert point(me.vertices[i].co) == point((-.76 + j*.38,-.68,1.79))
        assert point(me.vertices[i+5].co) == point((INITIAL[j][0],-.43,1.79))
    for loop in me.loops:
        i = loop.vertex_index
        j = ORDER.index(i % 5)
        assert point(me.uv_layers[0].uv[loop.index].vector) == point((.1 + j * .2, .8 if i>=5 else .2))
        y = .8 if i >= 5 else (.2,.36,.24,.38,.2)[j]
        assert point(me.uv_layers[1].uv[loop.index].vector) == point((.05 + j*.1,y*.5))


def edit():
    with editor(V3D):
        assert C.mode == 'OBJECT'
        ob = attach()
        initial = snapshot(ob)
        assert bpy.ops.object.mode_set(mode='EDIT') == DONE
        C.tool_settings.mesh_select_mode = (True,False,False)
        bpy.ops.mesh.select_all(action='DESELECT')
        frame_rail()
        xy = dict(x=C.region.x+C.region.width//2,y=C.region.y+C.region.height//2)
        win = C.window
        win.event_simulate(type='MOUSEMOVE',value='NOTHING',**xy)
    yield .7
    with editor(V3D):
        pick_vertices(C,ob,ORDER)
        assert selected(ob) == (list(ORDER),list(ORDER))
        assert viewport_hud.run(C,'display.hud_pick_order')==DONE
        enabled,reason=modeling_adapter.available(C,'mesh.arrange_vertices')
        assert enabled, reason
        assert bpy.ops.ed.undo_push(message='Rail before') == DONE
    yield .5
    with editor(V3D):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT/'picked.png'))==DONE
        assert modeling_adapter.run(C,'mesh.arrange_vertices')=={'RUNNING_MODAL'}
    yield .55
    with editor(V3D):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT/'preview.png'))==DONE
        for value in ('PRESS','RELEASE'):
            win.event_simulate(type='RET',value=value,**xy)
    yield .65
    with editor(V3D):
        bm=bmesh.from_edit_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        for j,i in enumerate(ORDER):
            assert point(bm.verts[i].co) == point((-.76+j*.38,-.68,1.79)), (j,i,tuple(bm.verts[i].co))
        assert bpy.ops.mesh.select_all(action='SELECT') == DONE
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield .8
    with editor('IMAGE_EDITOR'):
        assert C.area.ui_type=='UV'
        C.tool_settings.use_uv_select_sync=False
        C.tool_settings.uv_select_mode='EDGE'
        C.tool_settings.uv_sticky_select_mode='DISABLED'
        m,=maps(C)
        side=[l for l in m.loops if l.vert.index<5 and l.link_loop_next.vert.index<5]
        assert len(side)==4
        m.select(edges=side)
        assert bpy.ops.uv.axismeld_uv_straight_chain('EXEC_DEFAULT',True,spacing='WORLD')==DONE
        C.area.tag_redraw()
    yield .45
    with editor('IMAGE_EDITOR'):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT/'uv.png'))==DONE
    with editor(V3D):
        assert bpy.ops.object.mode_set(mode='OBJECT')==DONE
        verify_strip(ob)
        assert bpy.ops.object.mode_set(mode='EDIT')==DONE
        C.tool_settings.mesh_select_mode = (True,False,False)
        bpy.ops.mesh.select_all(action='DESELECT')
        frame_rail()
    yield .55
    with editor(V3D):
        pick_vertices(C,ob,ORDER)
        assert selected(ob)==(list(ORDER),list(ORDER))
        out = ROOT/'Panel-022.blend'
        assert not out.exists()
        assert bpy.ops.wm.save_as_mainfile('EXEC_DEFAULT',filepath=str(out),check_existing=False)==DONE
    yield .4
    return out, initial


def suite():
    yield .55
    expected = None if STEP=='edit' else json.loads(ASSET.with_name('result.json').read_bytes())
    original=digest(ASSET)
    assert original==(OLD if expected is None else expected['sha256'])
    assert bpy.ops.wm.open_mainfile('EXEC_DEFAULT',filepath=str(ASSET),load_ui=False,use_scripts=False)==DONE
    yield 1.
    assert not C.preferences.view.use_axismeld_blender_ui and C.window_manager.keyconfigs.active.name=='AxisMeld_Maya_2026'
    with editor(V3D):
        assert C.workspace.get('axismeld_maya_layout')
        old_panel = snapshot(bpy.data.objects['AxisMeld Panel'])
        old_dial = snapshot(bpy.data.objects['AxisMeld Dial'])
    if STEP == 'edit':
        path, initial = yield from edit()
    else:
        path, initial = ASSET, expected['initial']
    with editor(V3D):
        obj=bpy.data.objects[RAIL]
        if C.mode=='OBJECT':
            C.view_layer.objects.active=obj
            assert bpy.ops.object.mode_set(mode='EDIT')==DONE
        assert C.edit_object==obj and C.mode=='EDIT_MESH'
        history,live = selected(obj)
        if expected:
            assert not live and C.space_data.axismeld_pick_revision(obj)==0
            assert len(history)==5 and history==list(ORDER), history
        print('AXM022_PICKS',history,live,flush=True)
        frame_rail()
    yield .5
    with editor(V3D):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT/(STEP+'.png')))==DONE
        assert bpy.ops.object.mode_set(mode='OBJECT')==DONE
        panel=snapshot(bpy.data.objects['AxisMeld Panel'])
        dial=snapshot(bpy.data.objects['AxisMeld Dial'])
        rail=snapshot(obj)
        verify_strip(obj)
        assert all(rail[key] == initial[key] for key in ('polygons', 'edges', 'seam'))
        assert rail['uv']['Lightmap'] == initial['uv']['Lightmap']
        assert sum(a != b for a, b in zip(initial['uv']['UVMap'], rail['uv']['UVMap'], strict=True)) == 6
        assert [i for i, (a, b) in enumerate(zip(initial['vertices'], rail['vertices'], strict=True))
                if a != b] == [0, 1, 4]
        assert panel==old_panel and dial==old_dial
        if expected:
            assert expected['passed'] and panel==expected['panel'] and dial==expected['dial'] and rail==expected['rail']
        assert digest(ASSET)==original
        report=dict(passed=True,step=STEP,previous=original,sha256=digest(path),panel=panel,dial=dial,rail=rail, initial=initial,
                    history=history, live=live, order=ORDER, worldUv=True, preserved=True)
        (ROOT/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        print('AXISMELD_022_PROJECT_PASS', STEP, flush=True)
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1., persistent=True)
