# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify planar options on a 4:1 strip with real UV and viewport operators."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld import context_face_mapping as mapping
from axismeld.uv_editor import options, shortcuts, viewport
from axismeld.uv_editor.geometry import maps

C = bpy.context
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS'])
DONE = {'FINISHED'}
GROUPS = ('object', 'dialog', 'toolkit', 'mapping', 'degenerate', 'undo')
WANTED = os.environ.get('AXISMELD_018_PLANAR_CASES', ','.join(GROUPS)).split(',')
assert WANTED and set(WANTED) <= set(GROUPS)
OBS = dict(completed=[], boxes={})


def save():
    (OUT / 'result.json').write_text(json.dumps(OBS, indent=2), encoding='utf8')


def strip():
    bpy.ops.object.select_all(action='DESELECT')
    mesh = bpy.data.meshes.new('Plate')
    mesh.from_pydata([(1, 3, 0), (5, 3, 0), (5, 4, 0), (1, 4, 0)], [], [(0, 1, 2, 3)])
    mesh.uv_layers.new(name='Paint')
    mesh.uv_layers.new(name='Light')
    mesh.uv_layers.active_index = 0
    for i in range(4):
        mesh.uv_layers[0].uv[i].vector = (2, 3)
        mesh.uv_layers[1].uv[i].vector = (5, -6)
    mesh.update()
    obj = bpy.data.objects.new('Plate', mesh)
    C.scene.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    C.view_layer.update()
    C.tool_settings.use_uv_select_sync = True
    C.tool_settings.mesh_select_mode = (False, False, True)


def inspect_values():
    obj = C.active_object
    assert obj.name == 'Plate' and obj.data.uv_layers.active.name == 'Paint'
    if C.mode == 'OBJECT':
        a, b = (tuple(tuple(p.vector) for p in layer.uv) for layer in obj.data.uv_layers)
    else:
        m, = maps(C)
        assert len(m.faces) == 1 and m.faces[0].select
        assert m.loops[0][m.layer].pin_uv
        a, b = (tuple(tuple(l[layer].uv) for l in m.loops) for layer in m.bm.loops.layers.uv.values())
        assert all(tuple(l[m.layer].uv) == (-9, -8) for f in m.bm.faces if f.hide for l in f.loops)
    assert set(b) == {(5, -6)}
    return a


def check(name, rect):
    coords = inspect_values()
    box = tuple(min(d) for d in zip(*coords)) + tuple(max(d) for d in zip(*coords))
    assert all(abs(a-b) < 1.e-5 for a, b in zip(rect, box)), (name, coords)
    assert len(set(coords)) == 4
    OBS['boxes'][name] = box
    print('PROJECT', name, box, flush=True)
    return coords


def edit():
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    m, = maps(C)
    bm = m.bm
    hidden = bm.faces.new([bm.verts.new((x, y, 0)) for x, y in ((9, 2), (11, 2), (10, 4))])
    for l in hidden.loops:
        l[m.layer].uv = (-9, -8)
        l[bm.loops.layers.uv['Light']].uv = (5, -6)
    hidden.hide_set(True)
    bm.faces.index_update()
    bm.normal_update()
    bm.uv_select_sync_valid = False
    m.faces[0].loops[0][m.layer].pin_uv = True
    bmesh.update_edit_mesh(m.obj.data)


def main():
    root, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from range(10)
    if not root.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from range(20)
    area = max((a for a in root.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    reg = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        return C.temp_override(window=root, area=area, region=reg)

    def fields():
        return C.window_manager.axismeld_uv_fields

    def begin(group):
        OBS['running'] = group
        save()

    def finish(group):
        OBS['completed'].append(group)
        print('PLANAR_PASS', group, flush=True)
        save()

    assert options.SPECS['planar'] == viewport._OPTIONS['planar']
    assert 'planar_keep_ratio' in options.SPECS['planar']
    wide = (0, .375, 1, .625)
    tall = (.375, 0, .625, 1)
    with view():
        strip()
        assert not fields().planar_keep_ratio and fields().project_keep_ratio
        if 'object' in WANTED:
            begin('object')
            counts = (len(bpy.data.objects), len(bpy.data.meshes))
            fields().planar_keep_ratio = True
            assert mapping.run(C, 'mapping.object.planar') == DONE, mapping.available(C, 'mapping.object.planar')
            assert C.mode == 'OBJECT' and counts == (len(bpy.data.objects), len(bpy.data.meshes))
            check('object', wide)
            fields().planar_keep_ratio = False
            finish('object')
        edit()
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from range(20)
    win = next(w for w in C.window_manager.windows if w.parent == root)
    uv = next(a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    r = next(r for r in uv.regions if r.type == 'WINDOW')

    def editor():
        return C.temp_override(window=win, area=uv, region=r)

    if 'dialog' in WANTED:
        begin('dialog')
        with editor():
            old = inspect_values()
            assert bpy.ops.uv.axismeld_uv_options('INVOKE_REGION_WIN', action='planar') == {'RUNNING_MODAL'}
        yield from range(10)
        for v in ('PRESS', 'RELEASE'):
            win.event_simulate(type='ESC', value=v, x=r.x+r.width//2, y=r.y+r.height//2)
            yield from range(4)
        with editor():
            assert old == inspect_values() and not fields().planar_keep_ratio
        finish('dialog')
    if 'toolkit' in WANTED:
        begin('toolkit')
        with editor():
            fields().mapping_axis = 'Z'
            fields().project_keep_ratio = True
            fields().planar_keep_ratio = False
            assert shortcuts.run(C, 'planar', direct=True) == DONE
            check('square', (0, 0, 1, 1))
            fields().project_keep_ratio = False
            fields().planar_keep_ratio = True
            assert shortcuts.run(C, 'planar', direct=True) == DONE
            check('fit', wide)
            fields().project_turn = True
            fields().project_clip = True
            assert shortcuts.run(C, 'planar', direct=True) == DONE
            check('turned', tall)
            assert shortcuts.run(C, 'normal', direct=True) == DONE
            check('independent_normal', (0, 0, 1, 1))
            fields().project_turn = False
            assert shortcuts.run(C, 'best_plane', direct=True) == DONE
            check('best_plane', wide)
        finish('toolkit')
    if 'mapping' in WANTED:
        begin('mapping')
        with view():
            fields().planar_keep_ratio = True
            fields().mapping_axis = 'Z'
            fields().project_turn = True
            assert mapping.run(C, 'mapping.face.planar') == DONE, mapping.available(C, 'mapping.face.planar')
            check('viewport', tall)
            fields().project_turn = False
            fields().mapping_axis = 'X'
            assert mapping.run(C, 'mapping.face.planar_z') == DONE
            check('fixed_z', wide)
        finish('mapping')
    if 'degenerate' in WANTED:
        begin('degenerate')
        with editor():
            old = inspect_values()
            fields().planar_keep_ratio = True
            fields().mapping_axis = 'Y'
            assert shortcuts.run(C, 'planar', direct=True) == {'CANCELLED'}
            assert old == inspect_values()
        finish('degenerate')
    if 'undo' in WANTED:
        begin('undo')
        with editor():
            old = inspect_values()
            fields().mapping_axis = 'Z'
            fields().planar_keep_ratio = True
            fields().project_turn = True
            assert bpy.ops.ed.undo_push(message='Planar fixture') == DONE
            assert shortcuts.run(C, 'planar', direct=True) == DONE
            assert check('before_undo', tall) != old
        yield from range(6)
        with editor():
            assert bpy.ops.ed.undo() == DONE
        yield from range(8)
        with editor():
            assert old == inspect_values()
        finish('undo')
    OBS.pop('running')
    OBS['passed'] = True
    save()
    print('AXISMELD_018_PLANAR_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        OBS['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        bpy.ops.wm.quit_blender()
    return None


steps = main()
bpy.app.timers.register(tick, first_interval=1.)
