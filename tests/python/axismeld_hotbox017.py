# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#79 #89 #90 #91. Run only with the private, disposable event runner."""
import json
import os
from pathlib import Path
import sys
import traceback
import bpy
import numpy as np
from mathutils import Vector
from axismeld import hotbox_runtime as runtime

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_image_fixture import observed_radial_rectangles

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C = bpy.context
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.view.smooth_view = 0
HOTBOX = 'VIEW3D_OT_axismeld_hotbox'


def wait(n=5):
    for _ in range(n):
        yield


def pixels(name):
    path = ART / (name + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = image.size
        data = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(data)
        return data.reshape(height, width, 4)[:, :, :3]
    finally:
        bpy.data.images.remove(image)


def point(box):
    return (box[0] + box[2]) // 2, (box[1] + box[3]) // 2


def suite():
    win = C.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    C.preferences.view.ui_scale = float(os.environ.get('AM_HOTBOX_SCALE', 1))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a:a.width*a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    cx, cy = region.x + region.width // 2, region.y + region.height // 2
    scale = C.preferences.system.ui_scale
    theme = C.preferences.themes[0].user_interface
    for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
        colors.inner = (.8, .04, .65, 1)
        colors.inner_sel = (.04, .88, .88, 1)
    theme.wcol_menu.text = (0, 1, 0)
    report = dict(scale=scale, center=[cx, cy], geometry={}, probes=[], dispatch=[])
    print('HOTBOX017_SCALE', scale, 'center', cx, cy, flush=True)

    def override():
        return C.temp_override(window=win, area=area, region=region)

    def capture(name):
        with override():
            return pixels(name)

    def send(key, value='PRESS', xy=None, **mods):
        x, y = xy or (cx, cy)
        win.event_simulate(type=key, value=value, x=int(x), y=int(y), **mods)

    def move(xy=None, **mods):
        send('MOUSEMOVE', 'NOTHING', xy, **mods)

    def owners(visible=True):
        active = [op.bl_idname for op in win.modal_operators]
        assert active == ([HOTBOX] if visible else []), (active, visible, report['dispatch'])
        assert not area.spaces.active.region_quadviews

    def mark(name, **data):
        report['probes'].append(dict(name=name, **data))
        (ART / 'hotbox017.json').write_text(json.dumps(report, indent=2), 'utf8')
        print('HOTBOX017', name, data, flush=True)

    def geometry(name, frame, directions):
        ring = observed_radial_rectangles(frame, scale, directions)
        _, y = ring['center']
        boxes = ring['rects']
        for direction, box in boxes.items():
            expected = {'N':55, 'S':-55, 'E':0, 'W':0}.get(direction, 29 if 'N' in direction else -29)
            assert abs((box[1]+box[3])/2-y-expected*scale) <= 2.5, (direction, box, y, scale)
            # The image observer sees the interior, excluding the border.
            assert abs((box[3]-box[1])/scale-21) <= 3.5, (direction, box, scale)
        report['geometry'][name] = ring
        return boxes

    def trace(frame, x, ya, yb):
        strip = frame[min(ya,yb):max(ya,yb), x-3:x+4]
        ink = (strip[:,:,1] - np.maximum(strip[:,:,0], strip[:,:,2])) > .12
        return float(ink.any(axis=1).mean())

    with override():
        runtime.reload_settings(C, session={'schema_version':1, 'settings':{
            'transparency':0, 'appearance':{'theme_background':False, 'background':[64,64,64], 'brightness':0}}})
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        if not C.active_object:
            assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    yield from wait(10)
    original = runtime.dispatch

    def observe(context, command, **kwargs):
        result = original(context, command, **kwargs)
        report['dispatch'].append([command, sorted(result)])
        return result

    runtime.dispatch = observe
    try:
        directions = dict(N='perspective', W='top', NW='left', SW='back', S='front', E='side', SE='bottom')
        normals = dict(left=(-1,0,0), top=(0,0,1), back=(0,1,0), front=(0,-1,0),
                       side=(1,0,0), bottom=(0,0,-1))
        move()
        yield from wait()
        send('SPACE')
        yield from wait(12)
        plain = capture('space')
        send('RIGHTMOUSE')
        yield from wait(10)
        owners()
        overlay = capture('views')
        boxes = geometry('views', overlay, directions)
        # Only sample exposed primary buttons, above the uppermost direction.
        band = np.s_[cy+round(70*scale):cy+round(84*scale), cx-round(180*scale):cx+round(180*scale)]
        lighter = (overlay[band]-plain[band]).min(axis=2) > .015
        assert lighter.sum() > 300, lighter.sum()
        move((cx, cy-round(125*scale)))
        yield from wait()
        stroke = capture('trace')
        ratio = trace(stroke, cx, cy-round(120*scale), cy-round(4*scale))
        assert ratio > .96, ratio
        move()
        send('RIGHTMOUSE', 'RELEASE')
        yield from wait(8)
        restore = capture('restored')
        assert np.abs(restore[band]-plain[band])[lighter].mean() < .01
        send('SPACE', 'RELEASE')
        yield from wait()
        owners(False)
        assert not report['dispatch']
        mark('foreground', lighter=int(lighter.sum()), continuous=ratio)
        for index, slot in enumerate(('NW','W','SW','N','E','SE','S')):
            move()
            yield from wait()
            send('SPACE')
            if index:
                yield from wait(6)
            send('RIGHTMOUSE')
            yield from wait(7)
            owners()
            send('SPACE', 'RELEASE')
            yield from wait()
            owners()
            count = len(report['dispatch'])
            box = boxes[slot]
            x, y = point(box)
            # Revisit the three visible west labels in both directions.
            if not index:
                for next_slot in ('NW','W','SW','W','NW'):
                    move(point(boxes[next_slot]))
                    yield from wait(3)
                    owners()
            for label, row in (('upper',box[3]-2), ('lower',box[1]+2), ('middle',y)):
                move((x,row))
                yield from wait(4)
                if slot not in ('NW','W','SW') and label != 'middle':
                    continue
                frame = capture(slot+'-'+label)
                scores = {}
                for name, (a,b,c,d) in boxes.items():
                    delta = np.abs(frame[b+1:d-1,a+2:c-2]-overlay[b+1:d-1,a+2:c-2])
                    scores[name] = float((delta.max(axis=2) > .16).mean())
                assert max(scores, key=scores.get) == slot and scores[slot] > .25, (slot, label, scores)
                assert all(s < .2 for key,s in scores.items() if key != slot), scores
            assert len(report['dispatch']) == count
            send('RIGHTMOUSE','RELEASE',(x,y))
            yield from wait(12)
            owners(False)
            command = directions[slot]
            assert report['dispatch'][count:] == [['view.'+command, ['FINISHED']]], report['dispatch']
            rv = region.data
            axis = rv.view_rotation @ Vector((0,0,1))
            if command == 'perspective':
                assert rv.view_perspective == 'PERSP'
            else:
                assert rv.view_perspective == 'ORTHO' and axis.dot(Vector(normals[command])) > .999, (command, axis)
            mark(slot, axis=list(axis), hover=scores)

        # Key-first release at the root or in a child. Soft Select must change exactly once.
        for index, key in enumerate('QWER'):
            move()
            yield from wait()
            send(key)
            yield from wait(8)
            send('LEFTMOUSE')
            yield from wait(8)
            owners()
            if key == 'W':
                geometry('move', capture('move'), ('N','NW','NE','E','W','SW','SE','S'))
            baseline = C.tool_settings.use_proportional_edit_objects
            count = len(report['dispatch'])
            for level in range(3):
                if level == index % 3:
                    send(key, 'RELEASE', (cx, cy-round(level*50*scale)))
                    yield from wait()
                    owners()
                end = (cx, cy-round((level+1)*50*scale))
                move(end)
                yield from wait(12)
                owners()
            frame = capture(key+'-soft')
            # Exclude turn markers from the segment samples.
            fractions = [trace(frame, cx, cy-round((50*i+8)*scale), cy-round((50*i+42)*scale))
                         for i in range(3)]
            assert min(fractions) > .94, fractions
            assert baseline == C.tool_settings.use_proportional_edit_objects
            send('LEFTMOUSE', 'RELEASE', end)
            yield from wait(10)
            owners(False)
            assert baseline != C.tool_settings.use_proportional_edit_objects
            assert len(report['dispatch']) == count+1, report['dispatch']
            mark(key, release_level=index % 3, segments=fractions)

        # Escape after handoff and plain center cancellation cannot arm another action.
        for escape in (True, False):
            move()
            yield from wait()
            send('W')
            yield from wait(5)
            send('LEFTMOUSE')
            yield from wait()
            send('W','RELEASE')
            yield from wait()
            owners()
            count = len(report['dispatch'])
            move((cx-round(125*scale), cy))
            yield from wait()
            if escape:
                send('ESC')
                send('ESC','RELEASE')
            else:
                move()
                yield from wait()
            send('LEFTMOUSE','RELEASE')
            yield from wait(8)
            owners(False)
            assert len(report['dispatch']) == count
            mark('escape' if escape else 'center')

        with override():
            assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
            for obj in tuple(C.selected_objects):
                obj.select_set(False)
                obj.hide_set(True)
            C.view_layer.objects.active = None
        yield from wait()
        for create in (True,False):
            name = 'create' if create else 'model'
            move()
            yield from wait()
            send('LEFT_SHIFT', shift=True)
            send('RIGHTMOUSE', shift=True)
            yield from wait(10)
            owners()
            directions = ['N','NE','E','SE','S','SW','W'] + (['NW'] if create else [])
            boxes = geometry(name, capture(name), directions)
            before = len(C.scene.objects)
            send('LEFT_SHIFT', 'RELEASE')
            yield from wait()
            owners()
            target = point(boxes['S' if create else 'SW'])
            move(target)
            yield from wait(8)
            owners()
            capture(name+'-held')
            assert len(C.scene.objects) == before and C.mode == 'OBJECT'
            send('RIGHTMOUSE','RELEASE', target)
            yield from wait(10)
            owners(False)
            with override():
                assert len(C.scene.objects) == before+int(create)
                assert C.active_object and C.active_object.type == 'MESH'
                assert len(C.active_object.data.vertices) == 8 and len(C.active_object.data.polygons) == 6
                if create:
                    assert C.mode == 'OBJECT'
                else:
                    assert C.mode == 'EDIT_MESH'
                    assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.loop_cut'
            mark(name, mode=C.mode)
    finally:
        runtime.dispatch = original
    print('HOTBOX017_PASS', flush=True)


steps = suite()


def timer():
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


bpy.app.timers.register(timer, first_interval=1)
