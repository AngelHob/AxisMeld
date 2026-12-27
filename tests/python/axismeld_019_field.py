# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two-piece faceplate. Run on the extracted preview, then reopen in a clean process."""

import hashlib
import json
import os
from pathlib import Path
import sys

import bmesh
import bpy

from axismeld import connect_options, extrude_options, hotbox_runtime, menubar_runtime, merge_options

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_019_window import ART, C, mouse_in_view, run_cases, send_key, view, wait

DONE = {'FINISHED'}
PANEL = 'Dual Finish Panel'
FILE = 'Faceplate-019.blend'
EXTRUDE = dict(method='COMBINED', thickness=.375, offset=0., divisions=2, keep_faces_together=True)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def mesh_state():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    return len(bm.verts), len(bm.edges), len(bm.faces), sorted(tuple(v.co) for v in bm.verts)


def fixture():
    if C.selected_objects:
        bpy.ops.object.select_all(action='DESELECT')
    mesh = bpy.data.meshes.new('Seamed Frame')
    mesh.from_pydata([(x, y, 0) for left in (-2, 0) for x, y in
                      ((left, -1), (left+2, -1), (left+2, 1), (left, 1))], [],
                     [(0, 1, 2, 3), (4, 5, 6, 7)])
    mesh.update()
    obj = bpy.data.objects.new(PANEL, mesh)
    C.collection.objects.link(obj)
    obj.select_set(True)
    C.view_layer.objects.active = obj
    for name in ('Enamel', 'Steel'):
        mesh.materials.append(bpy.data.materials.new(name))
    mesh.polygons[1].material_index = 1
    for offset, name in ((0, 'Panel'), (2, 'Lightmap')):
        layer = mesh.uv_layers.new(name=name)
        for index, corner in enumerate(mesh.loops):
            x, y, _ = mesh.vertices[corner.vertex_index].co
            layer.uv[index].vector = (offset+(x+2)/4, (y+1)/2)
    mesh.uv_layers.active_index = 0
    obj.vertex_groups.new(name='Housing').add(list(range(8)), 1., 'REPLACE')
    obj.shape_key_add(name='Basis', from_mix=False)
    raised = obj.shape_key_add(name='Raised', from_mix=False)
    for point in raised.data:
        point.co.z += .125
    obj.active_shape_key_index = 0
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    C.tool_settings.mesh_select_mode = (True, False, False)
    bpy.ops.mesh.select_all(action='SELECT')
    assert bpy.ops.ed.undo_push(message='Separate panel halves') == DONE


def choose(operator, **values):
    yield from mouse_in_view()
    with view():
        previous = mesh_state()
        assert operator('INVOKE_DEFAULT', True, operation='SAVE', **values) == {'RUNNING_MODAL'}
    yield from wait(7)
    send_key('RET')
    yield from wait(10)
    with view():
        assert mesh_state() == previous


def fingerprint():
    obj = bpy.data.objects[PANEL]
    mesh = obj.data
    shape = mesh.shape_keys.key_blocks
    assert [key.name for key in shape] == ['Basis', 'Raised']
    assert [layer.name for layer in mesh.uv_layers] == ['Panel', 'Lightmap']
    assert [m.name for m in mesh.materials] == ['Enamel', 'Steel']
    assert set(f.material_index for f in mesh.polygons) == {0, 1}
    assert all(abs(obj.vertex_groups['Housing'].weight(v.index) - 1.) < 1e-6 for v in mesh.vertices)
    assert len(shape[0].data) == len(shape[1].data) == len(mesh.vertices)
    for a, b in zip(shape[0].data, shape[1].data):
        assert abs(b.co.z - a.co.z - .125) < 1e-6, (tuple(a.co), tuple(b.co))
    data = ([tuple(v.co) for v in mesh.vertices], [tuple(e.vertices) for e in mesh.edges],
            [(tuple(f.vertices), f.material_index) for f in mesh.polygons],
            [[tuple(p.co) for p in block.data] for block in shape],
            [[tuple(p.vector) for p in layer.uv] for layer in mesh.uv_layers])
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()


def layout_sides():
    # Separate top, bottom and side UVs without touching the second lightmap.
    mesh = C.object.data
    layer = mesh.uv_layers.active
    for face in mesh.polygons:
        if all(mesh.vertices[i].co.z == .375 for i in face.vertices):
            continue
        for j, index in enumerate(face.loop_indices):
            layer.uv[index].vector = (2*face.index+5+(j in {1, 2}), int(j > 1))


def create(report):
    with view():
        fixture()
        history = [mesh_state()]
    yield from choose(bpy.ops.mesh.axismeld_merge_options, threshold=.03125, use_centroid=True)
    with view():
        assert merge_options._settings.values == dict(threshold=.03125, use_centroid=True)
        assert menubar_runtime.run(C, 'command', merge_options.COMMAND, menubar_runtime.source_token(C)) == DONE
        history.append(mesh_state())
        assert history[-1][:3] == (6, 7, 2), history[-1][:3]
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        for v in bm.verts:
            if tuple(v.co) in {(-2, -1, 0), (0, 1, 0)}:
                v.select_set(True)
                bm.select_history.add(v)
        bmesh.update_edit_mesh(C.edit_object.data, destructive=False)
        del bm
    yield from choose(bpy.ops.mesh.axismeld_connect_options, method='PAIRS')
    with view():
        assert connect_options._vertex.values == {'method': 'PAIRS'}
        assert hotbox_runtime.dispatch(C, 'mesh.connect_path') == DONE
        history.append(mesh_state())
        assert history[-1][:3] == (6, 8, 3), history[-1][:3]
        C.tool_settings.mesh_select_mode = (False, False, True)
        bpy.ops.mesh.select_all(action='SELECT')
    yield from choose(bpy.ops.mesh.axismeld_extrude_options, **EXTRUDE)
    with view():
        assert extrude_options._settings(C).values == EXTRUDE
    yield from mouse_in_view()
    send_key('E', ctrl=True)
    yield from wait(13)
    with view():
        history.append(mesh_state())
        report['steps'] = [state[:3] for state in history]
        report['ctrlE'] = C.window_manager.operators[-1].bl_idname
        assert report['ctrlE'] == 'MESH_OT_axismeld_extrude_faces', report
        assert history[-1][0] == 18 and history[-1][2] == 15, report
        assert max(co[2] for co in history[-1][-1]) == .375
    for action, snapshots in (('undo', history[-2::-1]), ('redo', history[1:])):
        report[action] = []
        for expected in snapshots:
            with view():
                assert getattr(bpy.ops.ed, action)() == DONE
            yield from wait(9)
            with view():
                actual = mesh_state()
                report[action].append(actual[:3])
                assert actual == expected, (actual, expected)
    with view():
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        layout_sides()
        report['mesh'] = fingerprint()
        path = ART / FILE
        assert not path.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False) == DONE
        assert report['mesh'] == fingerprint()
        report['scene'] = digest(path)


def reopen(report):
    from axismeld.uv_editor import shortcuts
    from axismeld.uv_editor.geometry import maps

    path = Path(os.environ['AXISMELD_FACEPLATE']).resolve(strict=True)
    seed = json.loads(path.with_name('result.json').read_bytes())
    assert path.parent.parent == ART.parent and path.name == FILE
    assert seed['passed'] and seed['scene'] == digest(path) == os.environ['FACEPLATE_DIGEST']
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False) == DONE
    yield from wait(16)
    with view():
        assert C.mode == 'OBJECT' and C.object.name == PANEL
        assert fingerprint() == seed['mesh']
        sessions = (merge_options._settings, connect_options._vertex, connect_options._strip,
                    *extrude_options._SETTINGS.values())
        assert all(s.values is None for s in sessions)
        report['emptySessions'] = len(sessions)
        main = C.window
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from wait(22)
    child, = [w for w in C.window_manager.windows if w.parent == main]
    area = next(a for a in child.screen.areas if a.type == 'IMAGE_EDITOR')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def editor():
        return C.temp_override(window=child, area=area, region=region)

    with editor():
        assert bpy.ops.object.mode_set(mode='EDIT') == DONE
        ts = C.tool_settings
        ts.use_uv_select_sync = True
        ts.mesh_select_mode = (False, False, True)
        bpy.ops.mesh.select_all(action='DESELECT')
        m, = maps(C)
        m.bm.select_mode = {'FACE'}
        top = {f for f in m.faces if all(v.co.z == .375 for v in f.verts)}
        assert len(top) == 3
        next(f for f in top if len(f.verts) == 3).select_set(True)
        m.bm.select_flush_mode()
        m.bm.uv_select_sync_valid = False
        m.update()
        del m, top
    yield from wait(8)
    with editor():
        m, = maps(C)
        assert m.mode == 'FACE' and sum(m.face(f) for f in m.faces) == 1
        assert shortcuts.run(C, 'shell', direct=True) == DONE
        m, = maps(C)
        selected = [f for f in m.faces if m.face(f)]
        assert len(selected) == 3 and all(v.co.z == .375 for f in selected for v in f.verts)
        report['capFaces'] = len(selected)
        del m, selected
        assert shortcuts.run(C, 'shell_border_uv', direct=True) == DONE
    yield from wait(6)
    with editor():
        m, = maps(C)
        rim = {tuple(m.co(loop)) for loop in m.selected}
        report['rim'] = sorted(rim)
        assert m.mode == 'VERTEX' and rim == {(x, y) for x in (0., .5, 1.) for y in (0., 1.)}
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    yield from wait(6)
    with editor():
        report.update(mesh=fingerprint(), scene=digest(path))
        assert seed['mesh'] == report['mesh'] and seed['scene'] == report['scene']


again = '--enable-event-simulate' not in sys.argv
run_cases('field', {'reopen': reopen} if again else {'create': create}, reopen=again)
