# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#79, #90 and #91: return through two turns, object shading and UV Shell."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy
import numpy as np
from axismeld import hotbox_runtime

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import observed_radial_rectangles

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False


def wait(n=6):
    for _ in range(n):
        yield


def midpoint(rect):
    return (rect[0]+rect[2])//2, (rect[1]+rect[3])//2


def coverage(frame, points):
    """Test every straight segment, skipping only the circular pivot markers."""
    mask = frame[:,:,1] - np.maximum(frame[:,:,0], frame[:,:,2]) > .12
    values = []
    for (x,y),(xx,yy) in zip(points,points[1:],strict=False):
        n = max(abs(xx-x),abs(yy-y))
        assert n > 24
        samples = []
        for i in range(10,n-9):
            u,v = round(x+(xx-x)*i/n), round(y+(yy-y)*i/n)
            samples.append(mask[v-2:v+3,u-2:u+3].any())
        values.append(float(np.mean(samples)))
    assert min(values) > .94, (points,values)
    return values


def suite():
    win = C.window
    path = next(Path(p)/'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                if (Path(p)/'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(path))
    C.preferences.view.ui_scale = float(os.environ.get('AM_HOTBOX_SCALE', '1'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(22)
    area = max((a for a in win.screen.areas if a.type=='VIEW_3D'),key=lambda a:a.width*a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type=='WINDOW')
    center = (region.x+region.width//2,region.y+region.height//2)
    scale = C.preferences.system.ui_scale
    theme = C.preferences.themes[0].user_interface
    for colors in (theme.wcol_menu,theme.wcol_menu_item,theme.wcol_menu_back):
        colors.inner = colors.inner_sel = (.8,.04,.65,1)
    theme.wcol_menu.text = (0,1,0)
    result = {'scale':scale}

    def view():
        return C.temp_override(window=win,area=area,region=region)

    def send(key,value='PRESS',pt=center,**kwargs):
        win.event_simulate(type=key,value=value,x=pt[0],y=pt[1],**kwargs)

    def move(pt,**kwargs):
        send('MOUSEMOVE','NOTHING',pt,**kwargs)

    def offset(pt,x,y):
        return pt[0]+round(x*scale),pt[1]+round(y*scale)

    def capture(name):
        assert [op.bl_idname for op in win.modal_operators]==['VIEW3D_OT_axismeld_hotbox']
        path=ART/(name+'.png')
        with view():
            assert bpy.ops.screen.screenshot(filepath=str(path))=={'FINISHED'}
        image=bpy.data.images.load(str(path),check_existing=False)
        try:
            w,h=image.size
            data=np.empty(w*h*4,dtype=np.float32)
            image.pixels.foreach_get(data)
            return data.reshape(h,w,4)
        finally:
            bpy.data.images.remove(image)

    def ring(name,missing_nw=False):
        expected=('N','NE','E','SE','S','SW','W')+(() if missing_nw else ('NW',))
        found=observed_radial_rectangles(capture(name),scale,expected)
        result[name]=found
        return found['rects']

    def save():
        assert not win.modal_operators and not area.spaces.active.region_quadviews
        (ART/'layers.json').write_text(json.dumps(result,indent=2),'utf8')

    with view():
        hotbox_runtime.reload_settings(C,session={'schema_version':1,'settings':{'transparency':0}})
        assert bpy.ops.mesh.primitive_cube_add()=={'FINISHED'}
        obj=C.active_object
        C.scene.transform_orientation_slots[1].type='LOCAL'
    if os.environ.get('AM_RINGS012_DYNAMIC'):
        from axismeld_rings012_dynamic import replay
        yield from replay(os.environ['AM_RINGS012_DYNAMIC'], ART, view, win, move, send, wait, offset,
                          center, capture, coverage)
        return
    if os.environ.get('AM_RINGS012') in {'borders', 'extras'}:
        # Start in the source view. The final position must be inside a
        # different editor. Resolve its type from the active workspace.
        from copy import deepcopy
        from axismeld import marking_profile
        extras = os.environ['AM_RINGS012'] == 'extras'
        if extras:
            adjacent = next(a for a in win.screen.areas if a.type == 'PROPERTIES')
            adjacent.type = 'VIEW_3D'
            yield from wait(10)
            adjacent.spaces.active.shading.type = 'SOLID'
        result.update(calls=[], sides={}, areas=[(a.type, a.x, a.y, a.width, a.height) for a in win.screen.areas])
        original = hotbox_runtime.dispatch

        def observe(ctx, command, **kwargs):
            outcome = original(ctx, command, **kwargs)
            result['calls'].append([command, sorted(outcome)])
            return outcome

        with view():
            area.spaces.active.show_region_ui = False
            area.spaces.active.show_region_toolbar = False
            hotbox_runtime.apply_setting(C, 'style', 'center')
        yield from wait(12)
        hotbox_runtime.dispatch = observe
        try:
            print('RINGS012_AREAS', result['areas'], flush=True)
            directions = (('E', 1, 0), ('N', 0, 1)) if extras else (('W', -1, 0), ('E', 1, 0), ('S', 0, -1))
            for side, dx, dy in directions:
                edge = (center[0] + dx * (region.width // 2), center[1] + dy * (region.height // 2))
                origin = offset(edge, -dx * 96, -dy * 92)
                turn = offset(origin, dx * 90, dy * 55)

                def neighbor(pos):
                    return next((a for a in win.screen.areas if a != area and
                                 a.x + 3 <= pos[0] < a.x + a.width - 3 and
                                 a.y + 3 <= pos[1] < a.y + a.height - 3), None)

                candidates = [offset(edge, dx * d, dy * d) for d in range(1, 125)]
                ends = [p for p in candidates if neighbor(p)]
                if side == 'N':
                    # The shelf is a global region absent from screen.areas.
                    end = (edge[0], area.y + area.height + round(24 * scale))
                    assert end[1] < win.height
                    target = 'GLOBAL_TOP'
                else:
                    end = min(ends, key=lambda p: abs(max(abs(p[0] - edge[0]), abs(p[1] - edge[1])) - 60))
                    target = neighbor(end).type
                with view():
                    area.spaces.active.shading.type = 'SOLID'
                    base = hotbox_runtime.marking_settings()
                    candidate = deepcopy(base)
                    page, child = marking_profile.CUSTOM[:2]
                    candidate['center_buttons']['RIGHTMOUSE'] = page
                    candidate['marking_menus'][page]['actions'][side] = child
                    candidate['marking_menus'][child]['actions'][side] = 'zone.action.wireframe'
                    hotbox_runtime.apply_marking(C, base, candidate)
                path = [origin, turn, end]
                result['sides'][side] = dict(target=target, path=path)
                print('RINGS012_SIDE', side, result['sides'][side], flush=True)
                move(origin)
                yield from wait()
                send('SPACE', pt=origin)
                yield from wait(14)
                send('RIGHTMOUSE', pt=origin)
                yield from wait(12)
                move(turn)
                yield from wait(12)
                send('SPACE', 'RELEASE', turn)
                move(end)
                yield from wait(8)
                frame = capture('cross-' + side)
                assert len(result['calls']) == len(result['sides']) - 1
                send('RIGHTMOUSE', 'RELEASE', end)
                yield from wait(10)
                assert result['calls'] == [['zone.action.wireframe', ['FINISHED']]] * len(result['sides']), result
                assert area.spaces.active.shading.type == 'WIREFRAME', result
                result['sides'][side]['coverage'] = coverage(frame, path)
                save()
            assert len(result['sides']) == len(directions), result
            if extras:
                assert adjacent.spaces.active.shading.type == 'SOLID', result
            print('RINGS012_BORDERS_PASS', result, flush=True)
        finally:
            hotbox_runtime.dispatch = original
        return


    if os.environ.get('AM_RINGS012') == '1':
        # Four levels cross the N panel, using the actual session configuration
        # and a real terminal command. Keep the legacy 017 replay independent.
        from copy import deepcopy
        from axismeld import marking_profile
        with view():
            area.spaces.active.show_region_ui = True
            area.spaces.active.shading.type = 'SOLID'
            base = hotbox_runtime.marking_settings()
            candidate = deepcopy(base)
            pages = candidate['marking_menus']
            candidate['center_buttons']['RIGHTMOUSE'] = marking_profile.CUSTOM[0]
            for key, child, direction in zip(marking_profile.CUSTOM, marking_profile.CUSTOM[1:], 'ENE'):
                pages[key]['actions'][direction] = child
            pages[marking_profile.CUSTOM[-1]]['actions']['N'] = 'zone.action.wireframe'
            hotbox_runtime.apply_marking(C, base, candidate)
        yield from wait(18)
        panel = next(r for r in area.regions if r.type == 'UI' and r.width > 1)
        cx, cy = panel.x - round(50 * scale), center[1]
        origin = (cx, cy)
        result.update(panel=[panel.x, panel.y, panel.width, panel.height], origin=origin, calls=[])
        original = hotbox_runtime.dispatch

        def record(ctx, command, **kwargs):
            outcome = original(ctx, command, **kwargs)
            result['calls'].append([command, sorted(outcome)])
            return outcome

        hotbox_runtime.dispatch = record
        try:
            move(origin)
            yield from wait()
            send('SPACE', pt=origin)
            yield from wait(18)
            send('RIGHTMOUSE', pt=origin)
            yield from wait(14)
            capture('personal-1')
            path = [origin]
            for level, (dx, dy) in enumerate(((98, 0), (0, 55), (98, 0)), start=2):
                path.append(offset(path[-1], dx, dy))
                move(path[-1])
                yield from wait(14)
                capture('personal-' + str(level))
                if level == 3:
                    send('SPACE', 'RELEASE', path[-1])
                    yield from wait()
            path.append(offset(path[-1], 0, 82))
            move(path[-1])
            yield from wait()
            frame = capture('personal-final')
            result['path'] = path
            result['coverage'] = coverage(frame, path)
            assert panel.x <= path[1][0] < panel.x + panel.width
            assert not result['calls'] and area.spaces.active.shading.type == 'SOLID'
            send('RIGHTMOUSE', 'RELEASE', path[-1])
            yield from wait(12)
            assert area.spaces.active.shading.type == 'WIREFRAME', result
            assert result['calls'] == [['zone.action.wireframe', ['FINISHED']]], result
            assert area.spaces.active.show_region_ui
            save()
            print('RINGS012_PERSONAL_PASS', result, flush=True)
        finally:
            hotbox_runtime.dispatch = original
        return


    move(center)
    yield from wait()
    send('W')
    yield from wait()
    send('LEFTMOUSE')
    yield from wait()
    root=ring('move')
    axis=midpoint(root['SW'])
    move(axis)
    yield from wait(14)
    capture('axis')
    alternate=offset(axis,-85,-85)
    move(alternate)
    yield from wait(14)
    capture('custom')
    send('W','RELEASE',alternate)
    west=offset(alternate,-112,0)
    move(west)
    yield from wait()
    result['custom_path']=coverage(capture('custom-west'),[center,axis,alternate,west])
    move(alternate)
    yield from wait()
    move(offset(axis,-110,0))
    yield from wait()
    result['axis_path']=coverage(capture('axis-west'),[center,axis,offset(axis,-110,0)])
    move(axis)
    yield from wait()
    world=midpoint(root['W'])
    move(world)
    yield from wait()
    result['world_path']=coverage(capture('world'),[center,world])
    send('LEFTMOUSE','RELEASE',world)
    yield from wait(10)
    assert C.scene.transform_orientation_slots[1].type=='GLOBAL'
    save()
    with view():
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box')=={'FINISHED'}
        assert not any(e.use_edge_sharp for e in obj.data.edges)
    move(center)
    yield from wait()
    send('LEFT_SHIFT',shift=True)
    send('RIGHTMOUSE',shift=True)
    yield from wait()
    model=ring('model',True)
    turn=midpoint(model['SE'])
    move(turn,shift=True)
    yield from wait(14)
    capture('normals')
    send('LEFT_SHIFT','RELEASE',turn)
    hard=offset(turn,88,-86)
    move(hard)
    yield from wait()
    result['normals_path']=coverage(capture('harden'),[center,turn,hard])
    assert not any(e.use_edge_sharp for e in obj.data.edges)
    send('RIGHTMOUSE','RELEASE',hard)
    yield from wait(10)
    result['sharp']=sum(e.use_edge_sharp for e in obj.data.edges)
    assert result['sharp']==12, result
    save()
    with view():
        assert bpy.ops.object.mode_set(mode='EDIT')=={'FINISHED'}
        assert bpy.ops.mesh.select_mode(type='EDGE')=={'FINISHED'}
    move(center)
    yield from wait()
    send('RIGHTMOUSE')
    yield from wait()
    component=ring('component',True)
    uv=midpoint(component['E'])
    move(uv)
    yield from wait(14)
    shell=offset(uv,0,-55)
    move(shell)
    yield from wait()
    result['uv_path']=coverage(capture('shell'),[center,uv,shell])
    send('RIGHTMOUSE','RELEASE',shell)
    yield from wait(10)
    ts=C.tool_settings
    assert ts.use_uv_select_sync and ts.use_uv_select_island and tuple(ts.mesh_select_mode)==(False,False,True)
    result['uv_shell']=True
    save()
    print('HOTBOX017_LAYERS_PASS',result,flush=True)


steps=suite()


def tick():
    try:
        next(steps)
        return .015
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick,first_interval=1)
