# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV A/F via real keymaps. Start a private factory instance with --enable-event-simulate."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld.uv_editor import buttons, display, navigation, shortcuts
from axismeld.uv_editor.geometry import maps

C = bpy.context
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS'])
DONE = {'FINISHED'}
REPORT = {'completed': [], 'measured': {}}
GROUPS = ('objects', 'selected', 'history', 'empty', 'point', 'independent', 'reserved')
WANTED = os.environ.get('AXISMELD_018_FRAME_CASES', ','.join(GROUPS)).split(',')
assert WANTED and set(WANTED) <= set(GROUPS)


def checkpoint():
    (OUT / 'result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    for name, rect in (('Left', (2, -1, 3, 0)), ('Right', (6, 2, 8, 3))):
        mesh = bpy.data.meshes.new(name)
        corners = []
        for a, b, c, d in (rect, (-20, -9, -19, -8)):
            corners.extend(((a, b), (c, b), (c, d), (a, d)))
        mesh.from_pydata([(x, y, 0) for x, y in corners], [], [(0, 1, 2, 3), (4, 5, 6, 7)])
        mesh.uv_layers.new(name='map1', do_init=False)
        mesh.uv_layers.new(name='Light', do_init=False)
        mesh.uv_layers.active_index = 0
        for i, co in enumerate(corners):
            mesh.uv_layers[0].uv[i].vector = co
            mesh.uv_layers[1].uv[i].vector = (12, 18)
        mesh.polygons[1].hide = True
        mesh.update()
        ob = bpy.data.objects.new(name, mesh)
        C.scene.collection.objects.link(ob)
        ob.select_set(True)
        C.view_layer.objects.active = ob
    linked = ob.copy()
    C.scene.collection.objects.link(linked)
    linked.select_set(True)
    C.view_layer.update()


def edit_selection(mask):
    ts = C.scene.tool_settings
    ts.use_uv_select_sync = mask != 'independent'
    ts.mesh_select_mode = (mask == 'point', False, mask != 'point')
    ts.uv_select_mode = 'VERTEX' if mask == 'point' else 'FACE'
    for m in maps(C):
        bm = m.bm
        bm.select_mode = {'VERT' if mask == 'point' else 'FACE'}
        for f in bm.faces:
            f.select_set(False)
            if f.index:
                f.hide_set(True)
        face = next(f for f in bm.faces if f.index == 0)
        if mask == 'point' and m.obj.name == 'Left':
            face.loops[0].vert.select_set(True)
        if mask == 'selected' and m.obj.name == 'Left':
            face.select_set(True)
        if mask == 'independent':
            face.select_set(True)
            selected = m.obj.name != 'Left'
            for loop in face.loops:
                loop.uv_select_vert = loop.uv_select_edge = selected
            face.uv_select = selected
        bm.select_flush_mode()
        bm.uv_select_sync_valid = False
        bmesh.update_edit_mesh(m.obj.data, loop_triangles=False, destructive=False)


def invariant():
    return [(m.obj.name, f.index, f.hide, f.select, f.uv_select, l.vert.select,
             l.uv_select_vert, l.uv_select_edge, l[m.layer].pin_uv, tuple(l[m.layer].uv),
             tuple(l[m.bm.loops.layers.uv['Light']].uv))
            for m in maps(C) for f in m.bm.faces for l in f.loops]


def main():
    root, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from range(9)
    if not root.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from range(20)
    area = max((a for a in root.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(window=root, area=area, region=region):
        fixture()
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from range(21)
    win = next(w for w in C.window_manager.windows if w.parent == root)
    area = next(a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    reg = next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        return C.temp_override(window=win, area=area, region=reg)

    def metrics():
        x0, y0, x1, y1 = navigation.visible_bounds(C)
        mid = (round((x0 + x1) / 2), round((y0 + y1) / 2))
        v = reg.view2d
        return mid, v.region_to_view(*mid), [*v.region_to_view(int(x0), int(y0)), *v.region_to_view(int(x1), int(y1))]

    def assert_frame(name, box):
        _, center, bounds = metrics()
        REPORT['measured'][name] = dict(center=list(center), bounds=bounds, target=box)
        checkpoint()
        print('FRAME', name, center[:], bounds, flush=True)
        for i in range(2):
            expected = (box[i] + box[i + 2]) / 2
            tolerance = max(.0001, (bounds[i + 2] - bounds[i]) * .012)
            assert abs(center[i] - expected) <= tolerance, (name, i, expected, center[:])
            assert bounds[i] <= box[i] and bounds[i + 2] >= box[i + 2], (name, bounds, box)
        if box[:2] != box[2:]:
            fill = max((box[i + 2] - box[i]) / (bounds[i + 2] - bounds[i]) for i in (0, 1))
            assert .85 < fill < .95, (fill, name)

    def key(k, name=None, box=None, reset=True):
        with view():
            if reset:
                assert bpy.ops.image.view_all('EXEC_REGION_WIN', False, fit_view=True) == DONE
            mid = metrics()[0]
        yield from range(7)
        pos = dict(x=reg.x + mid[0], y=reg.y + mid[1])
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **pos)
        yield from range(3)
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=k, value=value, **pos)
            yield from range(5)
        if name:
            with view():
                assert_frame(name, box)
                if name in {'objF', 'editF'}:
                    assert bpy.ops.screen.screenshot(filepath=str(OUT / (name+'.png'))) == DONE

    full = (2, -1, 8, 3)
    left = (2, -1, 3, 0)
    with view():
        for name in ('view_all', 'view_selected'):
            assert buttons.route(name) == ('uv.axismeld_uv_view', {'action': name, 'value': 0})
        assert C.mode == 'OBJECT' and len(C.selected_objects) == 3
        assert tuple(tuple(p) for p in navigation.frame_bounds(C, True)) == (full[:2], full[2:])
    for group in GROUPS:
        if group not in WANTED:
            continue
        REPORT['running'] = group
        checkpoint()
        if group == 'objects':
            yield from key('F', 'objF', full)
            yield from key('A', 'objA', full)
            with view():
                assert C.mode == 'OBJECT' and len(C.selected_objects) == 3
        else:
            with view():
                if C.mode == 'OBJECT':
                    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
                edit_selection('selected' if group in {'history', 'reserved'} else group)
            yield from range(8)
            with view():
                assert shortcuts.enabled(C)
                before = invariant()
            if group == 'selected':
                yield from key('F', 'editF', left)
                yield from key('A', 'editA', full)
            if group == 'history':
                with view():
                    assert shortcuts.run(C, 'view_selected') == DONE
                yield from range(12)
                with view():
                    assert_frame('menu', left)
                    assert shortcuts.run(C, 'view_all') == DONE
                yield from range(12)
                with view():
                    assert display.state(C)['history'].available('view_back')
                    assert shortcuts.run(C, 'view_back') == DONE
                yield from range(8)
                with view():
                    assert_frame('back', left)
                    assert shortcuts.run(C, 'view_forward') == DONE
                yield from range(8)
                with view():
                    assert_frame('forward', full)
            if group == 'empty':
                yield from key('F', 'noneF', full)
            if group == 'point':
                with view():
                    zoom = C.space_data.zoom_percentage
                yield from key('F', 'oneF', (2, -1, 2, -1), reset=False)
                with view():
                    assert abs(C.space_data.zoom_percentage - zoom) < .001
            if group == 'independent':
                with view():
                    C.space_data.image = bpy.data.images.new('Wide', width=512, height=128)
                yield from range(10)
                yield from key('F', 'independentF', (6, 2, 8, 3))
            if group == 'reserved':
                with view():
                    km = C.window_manager.keyconfigs.addon.keymaps['Image']
                    item = km.keymap_items.new('image.view_all', 'F', 'PRESS', head=False)
                yield from range(8)
                try:
                    with view():
                        from types import SimpleNamespace
                        event = SimpleNamespace(type='F', ctrl=False, shift=False, alt=False, oskey=False)
                        assert shortcuts.reserved(C, event)
                        C.window_manager.axismeld_uv_fields.use_shortcuts = False
                        assert not bpy.ops.uv.axismeld_uv_shortcut.poll()
                        C.window_manager.axismeld_uv_fields.use_shortcuts = True
                finally:
                    km.keymap_items.remove(item)
            with view():
                assert before == invariant()
        REPORT['completed'].append(group)
        checkpoint()
        print('FRAME_PASS', group, flush=True)
    REPORT.pop('running')
    REPORT['passed'] = True
    checkpoint()
    print('AXISMELD_018_FRAME_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        REPORT['failure'] = traceback.format_exc()
        checkpoint()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = main()
bpy.app.timers.register(tick, first_interval=1.)
