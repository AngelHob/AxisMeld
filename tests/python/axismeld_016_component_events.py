# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private GUI. Exact registered dispatch and one-step mesh Undo, without simulating menu clicks."""
import json
import os
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace

import bmesh
import bpy

from axismeld import hotbox_runtime, menubar_runtime, workspace_native_groups
from bl_ui import space_axismeld_menubar as bar, space_axismeld_native_modeling as native

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
GROUP = os.environ['AM_POLY_016']
REPORT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']) / ('polygon-' + GROUP + '.json')

QUAD = ((0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0))
GRID = tuple((x, y, int(x == y == 1)) for y in range(3) for x in range(3))
LOOP = ((0, 1), (1, 2), (2, 3), (3, 0))
# Fixture data and explicit selection. Edge identities use endpoints, independent of BMesh enumeration.
SHAPES = {
    'quad': (QUAD, (), ((0, 1, 2, 3),)),
    'quad_with_wire': (QUAD, ((0, 2),), ((0, 1, 2, 3),)),
    'split': (QUAD, (), ((0, 1, 2), (0, 2, 3))),
    'wire': (QUAD, LOOP, ()),
    'dots': (QUAD[:2], (), ()),
    'overlap': ((QUAD[0], QUAD[0], QUAD[1]), (), ()),
    'loose': ((*QUAD, (3, 4, 0)), (), ((0, 1, 2, 3),)),
    'grid': (GRID, (), ((0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 7, 6), (4, 5, 8, 7))),
    'loops': (QUAD + tuple((x, y, 2) for x, y, _ in QUAD),
              LOOP + tuple((i + 4, j + 4) for i, j in LOOP), ()),
    'open': (QUAD + tuple((x, y, 2) for x, y, _ in QUAD), (),
             ((0, 3, 2, 1), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))),
}
DIAGONAL = ((0, 2),)
OPPOSITE = ((0, 1), (2, 3))
BOUNDARY = tuple((i + 4, j + 4) for i, j in LOOP)

# Command, domain, mesh, selection (None means all), expected result, direct hotbox item if present.
VERTICES = (
    ('mesh.merge_center', 'VERT', 'dots', None, 'center', 'vertex.merge.center'),
    ('mesh.merge_first', 'VERT', 'dots', None, 'first', ''),
    ('mesh.merge_last', 'VERT', 'dots', None, 'last', ''),
    ('mesh.merge_distance', 'VERT', 'overlap', None, (2, 0, 0), 'vertex.merge.distance'),
    ('mesh.make_edge_face', 'VERT', 'dots', None, (2, 1, 0), ''),
    ('mesh.connect_path', 'VERT', 'quad', (0, 2), (4, 5, 2), 'vertex_menu.connect_components'),
    ('mesh.connect_pairs', 'VERT', 'quad', (0, 2), (4, 5, 2), ''),
    ('mesh.average_vertices', 'VERT', 'grid', (4,), 'smooth', 'vertex.average'),
    ('mesh.dissolve_vertices', 'VERT', 'grid', (4,), (8, 8, 1), ''),
    ('mesh.delete_edge_vertex', 'VERT', 'grid', (4,), (8, 8, 1), 'vertex.delete'),
    ('mesh.cleanup_loose', 'VERT', 'loose', None, (4, 4, 1), ''),
)
EDGES = (
    ('mesh.edge_rotate_cw', 'EDGE', 'split', DIAGONAL, 'diagonal', 'edge.spin.cw'),
    ('mesh.edge_rotate_ccw', 'EDGE', 'split', DIAGONAL, 'diagonal', 'edge.spin.ccw'),
    ('mesh.flip_triangle_edge', 'EDGE', 'split', DIAGONAL, 'diagonal', 'edge.spin.flip'),
    ('mesh.dissolve_edges', 'EDGE', 'split', DIAGONAL, (4, 4, 1), 'edge.dissolve'),
    ('mesh.edge_split', 'EDGE', 'split', DIAGONAL, (6, 6, 2), 'edge_menu.detach'),
    ('mesh.subdivide', 'EDGE', 'quad', ((0, 1),), (5, 5, 1), 'edge_menu.subdivide'),
    ('mesh.connect_components', 'EDGE', 'quad', OPPOSITE, (6, 7, 2), 'edge_menu.connect_components'),
    ('mesh.collapse', 'EDGE', 'quad', ((0, 1),), (3, 3, 1), 'edge.merge.collapse'),
    ('mesh.bridge', 'EDGE', 'loops', None, (8, 12, 4), 'edge_menu.bridge'),
    ('mesh.fill_holes', 'EDGE', 'open', BOUNDARY, (8, 12, 6), 'edge_menu.fill_hole'),
    ('mesh.fill', 'EDGE', 'wire', None, (4, 5, 2), ''),
)
FACES = (
    ('mesh.poke_faces', 'FACE', 'quad', None, (5, 8, 4), 'face.poke'),
    ('mesh.triangulate', 'FACE', 'quad', None, (4, 5, 2), 'face_menu.triangulate'),
    ('mesh.quadrangulate', 'FACE', 'split', None, (4, 4, 1), 'face_menu.quadrangulate'),
    ('mesh.subdivide', 'FACE', 'quad', None, (9, 12, 4), 'face_menu.subdivide'),
    ('mesh.smooth_subdivide', 'FACE', 'quad', None, (9, 12, 4), 'face_menu.smooth'),
    ('mesh.duplicate_faces', 'FACE', 'quad', None, (8, 8, 2), 'face_menu.duplicate'),
    ('mesh.duplicate_components', 'FACE', 'quad', None, (8, 8, 2), ''),
    ('mesh.detach_selection', 'FACE', 'split', (0,), (6, 6, 2), 'face_menu.detach'),
    ('mesh.detach_components', 'FACE', 'split', (0,), (6, 6, 2), ''),
    ('mesh.dissolve_faces', 'FACE', 'split', None, (4, 4, 1), ''),
    ('normals.reverse', 'FACE', 'quad', None, 'negative_z', 'face.normals.reverse'),
    ('normals.shade_smooth', 'FACE', 'quad', None, 'smooth_face', ''),
)
NATIVE = {
    'mesh.make_edge_face': 'vertex.connect.mesh_edge_face_add',
    'mesh.connect_path': 'vertex.connect.mesh_vert_connect_path',
    'mesh.connect_pairs': 'vertex.connect.mesh_vert_connect',
    'mesh.subdivide': 'edge.subdivide.mesh_subdivide',
    'mesh.edge_rotate_cw': 'edge.rotate.mesh_edge_rotate',
    'mesh.edge_rotate_ccw': 'edge.rotate.mesh_edge_rotate_2',
    'mesh.bridge': 'edge.construct.mesh_bridge_edge_loops',
    'mesh.fill': 'face.fill.mesh_fill',
    'mesh.poke_faces': 'face.construct.mesh_poke',
    'mesh.triangulate': 'face.construct.mesh_quads_convert_to_tris',
    'mesh.quadrangulate': 'face.construct.mesh_tris_convert_to_quads',
    'normals.shade_smooth': 'face.shading.mesh_faces_shade_smooth',
}


def wait(count=4):
    for _ in range(count):
        yield


def walk(nodes):
    for item in nodes:
        yield item
        yield from walk(item.get('children', ()))


def seed(domain, shape, selection):
    if C.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for obj in tuple(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    mesh = bpy.data.meshes.new('ComponentFixture')
    mesh.from_pydata(*SHAPES[shape])
    mesh.update()
    obj = bpy.data.objects.new('ComponentFixture', mesh)
    C.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_mode(type=domain)
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    elements = {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[domain]
    if selection is None:
        selected = tuple(elements)
    elif domain == 'EDGE':
        selected = tuple(bm.edges.get((bm.verts[a], bm.verts[b])) for a, b in selection)
    else:
        selected = tuple(elements[i] for i in selection)
    for item in selected:
        item.select_set(True)
        bm.select_history.add(item)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=False)


def state():
    assert C.mode == 'EDIT_MESH' and C.edit_object == C.active_object and len(C.scene.objects) == 1
    return mesh_state(C.edit_object)


def mesh_state(obj):
    bm = bmesh.from_edit_mesh(obj.data)
    bm.normal_update()

    def co(v):
        return tuple(round(x, 6) for x in v.co)

    def coords(element):
        return tuple(sorted(co(v) for v in element.verts))

    return (tuple(C.tool_settings.mesh_select_mode), obj.name, obj.select_get(),
            sorted((co(v), v.select, v.hide) for v in bm.verts),
            sorted((coords(e), e.select, e.hide) for e in bm.edges),
            sorted((coords(f), f.select, f.hide, f.smooth, round(f.normal.z, 6)) for f in bm.faces))


def verify(expected, result):
    vertices, edges, faces = result[3:]
    counts = tuple(map(len, result[3:]))
    if isinstance(expected, tuple):
        assert counts == expected, (counts, expected)
    elif expected in {'first', 'last', 'center'}:
        assert counts == (1, 0, 0)
        assert vertices[0][0] == {'first': QUAD[0], 'last': QUAD[1], 'center': (1, 0, 0)}[expected]
    elif expected == 'diagonal':
        assert counts == (4, 5, 2) and (QUAD[3], QUAD[1]) in [coords for coords, *_ in edges]
    elif expected == 'smooth':
        assert counts == (9, 12, 4) and 0 < max(v[0][2] for v in vertices) < 1
    elif expected == 'negative_z':
        assert counts == (4, 4, 1) and faces[0][-1] == -1
    elif expected == 'smooth_face':
        assert counts == (4, 4, 1) and faces[0][-2]
    else:
        raise AssertionError(expected)
    return counts


class NativeButton:
    """Read the registered group's actual properties for one known, nonmodal item."""
    def column(self):
        return self

    def operator(self, op, **_kwargs):
        assert not hasattr(self, 'op')
        self.op = op
        self.props = SimpleNamespace()
        return self.props


def native_call(roots, identifier):
    candidates = []
    for node in walk(roots):
        if node['kind'] != 'native_group':
            continue
        group = node['group_key']
        if identifier not in native._selected_items(group, node.get('include')):
            continue
        item = next(row for row in workspace_native_groups.GROUPS[group]['items'] if row['id'] == identifier)
        candidates.append((group, item))
    (group, row), = candidates
    cell = NativeButton()
    native._draw_group_content(cell, C, group, (identifier,))
    assert cell.enabled and cell.op == row['operator'] and vars(cell.props) == row['properties'], identifier
    assert cell.op.startswith('mesh.') and row['api'] == 'operator'
    op = getattr(bpy.ops.mesh, cell.op.split('.')[1])
    assert op.poll(), identifier
    return cell.op, op('EXEC_DEFAULT', True, **vars(cell.props))


def menu_row(roots, command):
    candidates = [row for row in walk(roots) if row.get('command') == command and row['kind'] == 'command']
    assert candidates, command
    return candidates[0]['id']


def hotbox_row(item, domain, command):
    root = 'context.modeling_' + ('vertex' if domain == 'VERT' else domain.lower())
    snapshot = json.loads(hotbox_runtime.snapshot(C, include_workflows=False, direct_root=root))
    identifier = 'context.modeling_' + item
    row, = [row for row in walk(snapshot['menus']) if row['id'] == identifier]
    assert row['command'] == command and row['enabled'], row
    return identifier


def wire_cases(view, roots, record):
    command = 'mesh.split_by_edges'
    row = menu_row(roots, command)

    def snapshot():
        assert C.mode == 'EDIT_MESH'
        return {o.name: mesh_state(o) for o in C.objects_in_mode_unique_data}

    def select(obj, face, wire):
        bm = bmesh.from_edit_mesh(obj.data)
        for f in bm.faces:
            f.select_set(face)
        for e in bm.edges:
            if e.is_wire:
                e.select_set(wire)
        bm.select_flush_mode()
        assert any(f.select for f in bm.faces) == face
        assert any(e.select and e.is_wire for e in bm.edges) == wire
        bmesh.update_edit_mesh(obj.data, destructive=False)

    def rejected(label, token):
        before = snapshot()
        enabled, reason = menubar_runtime.available(C, 'command', command, token)
        assert not enabled and 'loose edge on the same mesh' in reason, (label, enabled, reason)
        assert menubar_runtime.run(C, 'command', command, token) == {'CANCELLED'}
        assert snapshot() == before
        record(source='menu', row=row, command=command, scene=label, enabled=False, result=reason, undo=None)

    for multi in (False, True):
        with view():
            seed('EDGE', 'quad_with_wire', DIAGONAL)
            target = C.edit_object
            name = target.name
            if multi:
                assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
                mesh = bpy.data.meshes.new('FaceOnly')
                mesh.from_pydata(*SHAPES['quad'])
                mesh.update()
                active = bpy.data.objects.new('FaceOnly', mesh)
                C.collection.objects.link(active)
                active.select_set(True)
                C.view_layer.objects.active = active
                assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
                C.tool_settings.mesh_select_mode = (False, True, True)
                assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
                select(active, True, False)
                select(target, False, True)
                assert len(snapshot()) == 2
                del active, mesh
            token = menubar_runtime.source_token(C)
            rejected('different meshes' if multi else 'diagonal only', token)
            select(target, True, True)
            assert menubar_runtime.available(C, 'command', command, token)[0]
            select(target, True, False)
            rejected('face without selected wire', token)
            select(target, True, True)
            del target
            assert bpy.ops.ed.undo_push(message=command) == {'FINISHED'}
            before = snapshot()
            token = menubar_runtime.source_token(C)
            assert menubar_runtime.available(C, 'command', command, token)[0]
            assert menubar_runtime.run(C, 'command', command, token) == {'FINISHED'}
        yield from wait()
        with view():
            after = snapshot()
            assert verify((4, 5, 2), after[name]) == (4, 5, 2)
            assert {frozenset(f[0]) for f in after[name][5]} == {
                frozenset(QUAD[i] for i in tri) for tri in ((0, 1, 2), (0, 2, 3))}
            assert all(after[key] == before[key] for key in before if key != name)
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait(6)
        with view():
            assert snapshot() == before
            record(source='menu', row=row, command=command, scene='multi' if multi else 'single',
                   enabled=True, result='Two triangles on the selected diagonal', undo=True)


def run():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False
    C.preferences.edit.use_global_undo = True
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    roots = [node for node in bar._CATALOG['menus']
             if node['id'] in {'modeling.mesh', 'modeling.edit_mesh', 'modeling.mesh_tools', 'modeling.mesh_display'}]
    assert len(roots) == 4
    records = []

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def record(**data):
        records.append(data)
        print('COMPONENT_CHECK', data, flush=True)
        REPORT.write_text(json.dumps(records, indent=2), encoding='utf8')

    if GROUP == 'wire':
        yield from wire_cases(view, roots, record)
    elif GROUP == 'conditions':
        # Test disabled states without invoking a mutating command on invalid input.
        for command, domain, selection, hint in (
                ('mesh.merge_center', 'VERT', (0,), 'two visible vertices'),
                ('mesh.merge_first', 'VERT', (0,), 'in order'),
                ('mesh.connect_path', 'VERT', (0, 1), 'nonadjacent'),
                ('mesh.connect_pairs', 'VERT', (0, 1), 'nonadjacent'),
                ('mesh.edge_rotate_cw', 'EDGE', ((0, 1),), 'interior edge'),
                ('mesh.edge_rotate_ccw', 'EDGE', ((1, 2),), 'interior edge'),
                ('mesh.bridge', 'EDGE', ((0, 1), (1, 2)), 'disconnected'),
                ('mesh.subdivide', 'EDGE', (), 'visible edges'),
                ('mesh.poke_faces', 'FACE', (), 'visible faces'),
                ('mesh.quadrangulate', 'FACE', (), 'visible faces'),
                ('mesh.triangulate', 'FACE', (), 'visible faces')):
            with view():
                seed(domain, 'quad', selection)
                before = state()
                row = menu_row(roots, command)
                enabled, reason = menubar_runtime.available(C, 'command', command, menubar_runtime.source_token(C))
                assert not enabled and hint in reason, (command, enabled, reason)
                assert state() == before
                record(source='menu', row=row, command=command, scene=domain + ' ' + str(selection),
                       enabled=False, result=reason, undo=None)
            yield from wait(2)
    else:
        cases = {'vertices': VERTICES, 'edges': EDGES, 'faces': FACES,
                 'native': [case for case in (*VERTICES, *EDGES, *FACES) if case[0] in NATIVE]}[GROUP]
        for command, domain, shape, selection, expected, item in cases:
            if GROUP == 'native':
                sources = ('native',)
            else:
                sources = ('menu', 'hotbox') if item else ('menu',)
            for source in sources:
                print('COMPONENT_START', source, command, domain, flush=True)
                with view():
                    seed(domain, shape, selection)
                yield from wait()
                with view():
                    assert bpy.ops.ed.undo_push(message=command) == {'FINISHED'}
                    before = state()
                    actual = command
                    if source == 'hotbox':
                        row = hotbox_row(item, domain, command)
                        result = hotbox_runtime.dispatch(C, command)
                    elif source == 'native':
                        row = NATIVE[command]
                        actual, result = native_call(roots, row)
                    else:
                        row = menu_row(roots, command)
                        token = menubar_runtime.source_token(C)
                        enabled, reason = menubar_runtime.available(C, 'command', command, token)
                        assert enabled, (row, reason)
                        result = menubar_runtime.run(C, 'command', command, token)
                    assert result == {'FINISHED'}, (command, source, result)
                yield from wait()
                with view():
                    assert not win.modal_operators
                    after = state()
                    counts = verify(expected, after)
                    assert before != after
                    assert bpy.ops.ed.undo() == {'FINISHED'}
                yield from wait(6)
                with view():
                    restored = state()
                    assert restored == before, (command, before, restored)
                record(source=source, row=row, command=actual, scene=domain + ' ' + shape, enabled=True,
                       result='V/E/F %d/%d/%d' % counts + (' ' + expected if isinstance(expected, str) else ''),
                       undo=True)
    assert records
    print('AXISMELD_POLYGON_016_PASS', GROUP, flush=True)


steps = run()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
