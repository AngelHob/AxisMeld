# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise both new Shift-RMB companion targets on a real window and dismiss without editing."""

import json
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

import bmesh
import bpy
import numpy as np

from axismeld import component_options_preview as preview, component_pick_order as picks, hotbox_runtime

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_015_keys import ART, view, wait
from axismeld_022_picks import pick_vertices
from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles


C = bpy.context
ROOT = 'context.modeling_vertex'
TARGETS = {'arrange': 'arrange_vertices', 'match_pairs': 'match_vertex_pairs'}
REPORT = dict(completed=[], events=[])
POINTS = ((-.95, .1, 0.), (-.45, .45, 0.), (.35, .25, 0.), (1., .1, 0.))


def save():
    (ART / 'menu022.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')


def locate(name, menu):
    path = ART / (name + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    img = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = img.size
        values = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(values)
        mask = menu_background_mask(values.reshape(h, w, 4))
    finally:
        bpy.data.images.remove(img)
    scale = C.preferences.system.ui_scale
    boxes = observed_menu_rectangles(mask, 85 * scale, 100 * scale)
    assert len(boxes) == 1, boxes
    x1, y1, x2, y2 = boxes[0]
    rows = menu['children']
    row, = [i for i, item in enumerate(rows) if item['id'] == ROOT + '_menu.' + name]
    assert rows[row]['command'] == 'mesh.' + TARGETS[name] and rows[row]['enabled'], rows[row]
    weights = [0.25 if r['kind'] == 'separator' else 1 for r in rows]
    offset = (sum(weights[:row]) + .5) / sum(weights)
    return (x1 + x2) // 2, round(y2 - (y2 - y1) * offset)


def suite():
    names = os.environ.get('AXISMELD_022_MENU_CASES', ','.join(TARGETS)).split(',')
    assert names and set(names) <= TARGETS.keys() and '--enable-event-simulate' in sys.argv
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not C.window_manager.windows[0].workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    with view():
        win = C.window
        theme = C.preferences.themes[0].user_interface
        for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
            colors.inner = colors.inner_sel = (.8, .04, .65, 1)
        for other in list(C.visible_objects):
            other.hide_set(True)
        me = bpy.data.meshes.new('PickMenu')
        me.from_pydata(POINTS, [], [])
        me.update()
        ob = bpy.data.objects.new('PickMenu', me)
        C.collection.objects.link(ob)
        C.view_layer.objects.active = ob
        ob.select_set(True)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = (True, False, False)
        bpy.ops.mesh.select_all(action='DESELECT')
        C.region_data.view_perspective = 'ORTHO'
        C.region_data.view_rotation = (1., 0., 0., 0.)
        C.region_data.view_distance = 6.
        C.region_data.view_location = (0., 0., 0.)
        C.space_data.show_gizmo = False
        origin = C.region.x + C.region.width // 2, C.region.y + 2 * C.region.height // 3
        C.area.tag_redraw()
    yield from wait(12)
    with view():
        pick_vertices(C, ob, (0, 1, 2, 3))
        bm = bmesh.from_edit_mesh(ob.data)
        token = picks.token(C, ob, bm)
        assert token
        before = [tuple(v.co) for v in bm.verts]

    def send(key, xy, action='PRESS', shift=True):
        win.event_simulate(type=key, x=xy[0], y=xy[1], value=action, shift=shift)

    show = preview.Dialog.open_preview

    def record_open(operator, context, **kwargs):
        result = show(operator, context, **kwargs)
        REPORT['events'].append(dict(dialog=operator.bl_rna.identifier, result=sorted(result)))
        return result

    with patch.object(preview.Dialog, 'open_preview', record_open):
        for name in names:
            REPORT['current'] = name
            with view():
                menus = json.loads(hotbox_runtime.snapshot(C, include_workflows=False, direct_root=ROOT))['menus']
                menu, = [item for item in menus if item['id'] == ROOT + '_menu']
            send('MOUSEMOVE', origin, 'NOTHING', False)
            yield from wait(4)
            send('LEFT_SHIFT', origin)
            send('RIGHTMOUSE', origin)
            yield from wait(11)
            with view():
                assert any(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in win.modal_operators)
                xy = locate(name, menu)
                REPORT['xy'] = xy
            send('MOUSEMOVE', xy, 'NOTHING')
            yield from wait(5)
            send('RIGHTMOUSE', xy, 'RELEASE')
            send('LEFT_SHIFT', xy, 'RELEASE', False)
            yield from wait(10)
            assert len(REPORT['events']) == len(REPORT['completed']) + 1, REPORT
            event = REPORT['events'][-1]
            assert event['dialog'] == 'MESH_OT_axismeld_' + TARGETS[name] and event['result'] == ['RUNNING_MODAL'], event
            for action in ('PRESS', 'RELEASE'):
                send('ESC', xy, action, False)
            yield from wait(8)
            with view():
                bm = bmesh.from_edit_mesh(ob.data)
                assert [tuple(v.co) for v in bm.verts] == before and picks.token(C, ob, bm) == token
                assert not list(win.modal_operators)
            REPORT['completed'].append(name)
            save()
            print('MENU022_CASE_PASS', name, flush=True)
    print('AXISMELD_022_MENU_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        REPORT['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.)
