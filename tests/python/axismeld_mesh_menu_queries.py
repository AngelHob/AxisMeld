# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with --background --factory-startup --python-exit-code 1 --python <this file>."""
from types import SimpleNamespace
from unittest.mock import patch

import bmesh
import bpy

from axismeld import edit_preselection, modeling_mesh_ops as ops


CHECKS = {'BRIDGE': ops._bridge, 'EDGE_ROTATE': ops._edge_rotate, 'CONNECT_PATH': ops._connect_path}
QUERIES = (*CHECKS, 'ANY_SELECTED')


def cage(name):
    # Adjacent quads, a loose wire path and three triangles sharing a non-manifold edge.
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0), (1, 1, 0), (2, 1, 0),
                      (3, 0, 0), (4, 0, 0), (5, 0, 0),
                      (6, 0, 0), (7, 0, 0), (6, 1, 0), (6, -1, 0), (6, 0, 1)],
                     [(6, 7), (7, 8)],
                     [(0, 1, 4, 3), (1, 2, 5, 4), (9, 10, 11), (10, 9, 12), (9, 10, 13)])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.select_set(True)
    return obj


def domains(bm):
    return bm.verts, bm.edges, bm.faces


def reset(bm):
    bm.select_history.clear()
    for elements in reversed(domains(bm)):
        elements.ensure_lookup_table()
        for i, elem in enumerate(elements):
            elem.hide = False
            elem.select = False
            elem.tag = bool(i % 2)
    bm.faces.active = bm.faces[1]


def state(bm):
    # Read iteration order without index_update, including deliberately noncanonical indices.
    return (tuple((elem, elem.index, elem.select, elem.hide, elem.tag) for seq in domains(bm) for elem in seq),
            tuple(tuple(v.co) for v in bm.verts), tuple(tuple(e.verts) for e in bm.edges),
            tuple(tuple(f.verts) for f in bm.faces), tuple(bm.select_history),
            bm.faces.active, frozenset(bm.select_mode))


def check(label, name, actual, expected):
    if type(actual) is not type(expected) or actual != expected:
        raise AssertionError(f'{label}: {name} returned {actual!r}, expected {expected!r}')


def compare(label, objects, meshes, expected):
    before = tuple(map(state, meshes))
    ctx = bpy.context
    results = []
    for obj, bm in zip(objects, meshes):
        native = {key: bm._axm_menu_query_v1(key) for key in QUERIES}
        results.append(native)
        # Run the production fallback against precisely this edit mesh, not either selected object.
        with patch.object(ops, '_edit_meshes', return_value=(bm,)), patch.object(ops, '_menu_query', return_value=None):
            for key, predicate in CHECKS.items():
                check(label, obj.name + ' ' + key, native[key], predicate(ctx))
        selected = any(elem.select for seq in domains(bm) for elem in seq)
        check(label, obj.name + ' ANY_SELECTED', native['ANY_SELECTED'], selected)

    for key, value in expected.items():
        check(label, 'fixture ' + key, results[-1][key], value)
    for key, predicate in CHECKS.items():
        aggregate = any(row[key] for row in results)
        check(label, 'multi-edit ' + key, predicate(ctx), aggregate)
        with patch.object(ops, '_menu_query', return_value=None):
            check(label, 'multi-edit fallback ' + key, predicate(ctx), aggregate)

    # The picked vertex belongs to the first object. Even a hidden selection elsewhere blocks it.
    obj = objects[0]
    args = (ctx, str(obj.session_uid), str(obj.data.session_uid), 0, 0, tuple(map(len, domains(meshes[0]))))
    target = edit_preselection.resolve_target(*args)
    fast = edit_preselection.resolve_target(*args, preview_only=True)

    def legacy(data):
        bm = bmesh.from_edit_mesh(data)
        return SimpleNamespace(verts=bm.verts, edges=bm.edges, faces=bm.faces)

    with patch.object(edit_preselection, 'bmesh', SimpleNamespace(from_edit_mesh=legacy)):
        fallback = edit_preselection.resolve_target(*args)
        reference = edit_preselection.resolve_target(*args, preview_only=True)
    check(label, 'count-only hover', fast, reference)
    check(label, 'preview vs actual', fast, edit_preselection.preview(target) if target else None)
    permitted = not any(row['ANY_SELECTED'] for row in results)
    for kind, result in (('native', target), ('fallback', fallback)):
        check(label, 'preselection ' + kind, result is not None, permitted)
        if result is not None and (result[0] != obj or result[2] != meshes[0].verts[0] or result[3] != 0):
            raise AssertionError(f'{label}: {kind} returned a different pointer target')
    if tuple(map(state, meshes)) != before:
        raise AssertionError(f'{label}: queries changed geometry, indices, tags, selection, history or active face')


def run():
    assert bpy.app.background and not bpy.data.filepath
    bpy.context.preferences.use_preferences_save = False
    bpy.ops.object.select_all(action='DESELECT')
    objects = (cage('Pointer'), cage('Selection'))
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='VERT')
    meshes = tuple(bmesh.from_edit_mesh(obj.data) for obj in objects)
    assert len(ops._edit_meshes(bpy.context)) == 2, 'Expected two editable cages'
    first, bm = meshes
    reset(first)
    reset(bm)
    for domain, elements in enumerate(domains(first)):
        for index, element in enumerate(elements):
            expected = edit_preselection.preview((objects[0], first, element, domain))['counts']
            check('hover', (domain, index), first._axm_menu_preview_v1(domain, index), expected)
        check('hover', 'end', first._axm_menu_preview_v1(domain, len(elements)), None)
        elements[0].hide = True
        check('hover', 'hidden', first._axm_menu_preview_v1(domain, 0), None)
        elements[0].hide = False
    for domain, index in ((-1, 0), (3, 0), (1, -1)):
        check('invalid hover', (domain, index), first._axm_menu_preview_v1(domain, index), None)
    for key in ('UNKNOWN', 'BRIDGE\0', 'é', None, 42):
        check('invalid action', repr(key), bm._axm_menu_query_v1(key), None)
    loose = bmesh.new()
    try:
        for key in QUERIES:
            check('unwrapped', key, loose._axm_menu_query_v1(key), None)
    finally:
        loose.free()

    def edge(a, b):
        return bm.edges.get((bm.verts[a], bm.verts[b]))

    v, f = bm.verts, bm.faces
    count = 0

    def case(label, selected=(), *, hidden=(), history=(), **expected):
        nonlocal count
        reset(bm)
        for item in selected:
            item.select = True
        for item in hidden:
            item.hide = True
        for item in history:
            bm.select_history.add(item)
        compare(label, objects, meshes, expected)
        count += 1

    # Sentinels catch traversals that borrow BMesh indices for scratch storage.
    v[2].index = 501
    edge(1, 4).index = 502
    f[1].index = 503
    case('empty selection', ANY_SELECTED=False, BRIDGE=False, EDGE_ROTATE=False, CONNECT_PATH=False)
    case('hidden selection on peer', [v[2]], hidden=[v[2]], ANY_SELECTED=True)
    case('boundary edge', [edge(0, 1)], EDGE_ROTATE=False)
    case('interior edge', [edge(1, 4)], EDGE_ROTATE=True)
    case('hidden interior edge', [edge(1, 4)], hidden=[edge(1, 4)], EDGE_ROTATE=False)
    case('three incident faces', [edge(9, 10)], EDGE_ROTATE=False)
    case('loose wire edges', [edge(6, 7), edge(7, 8)], EDGE_ROTATE=False, BRIDGE=False)
    chain = [edge(0, 1), edge(1, 4), edge(4, 5)]
    case('one chain', chain, BRIDGE=False)
    case('hidden middle splits chain', chain, hidden=[chain[1]], BRIDGE=True)
    case('disconnected edges', [chain[0], edge(6, 7)], BRIDGE=True)
    case('adjacent vertices', [v[0], v[1]], CONNECT_PATH=False)
    case('opposite corners', [v[0], v[5]], CONNECT_PATH=True)
    case('hidden separators', [v[0], v[5]], hidden=[v[1], v[4]], CONNECT_PATH=False)
    case('hidden surface edges', [v[0], v[5]], hidden=[edge(0, 1), edge(0, 3)], CONNECT_PATH=False)
    case('disconnected vertices', [v[0], v[9]], CONNECT_PATH=False)
    case('wire path only', [v[6], v[8]], CONNECT_PATH=False)
    vertices = [v[0], v[1], v[2], v[4]]
    case('missing history', vertices, CONNECT_PATH=False)
    case('one history item', vertices, history=vertices[:1], CONNECT_PATH=False)
    case('ordered vertex history', vertices, history=vertices, CONNECT_PATH=True)
    case('hidden history item', vertices, hidden=[v[1]], history=vertices[:2], CONNECT_PATH=False)
    case('ordered edge history', chain, history=chain, CONNECT_PATH=True)
    case('mixed history', chain, history=[chain[0], v[1]], CONNECT_PATH=False)
    case('face history', [f[0], f[1]], history=[f[0], f[1]], CONNECT_PATH=False)
    first.edges[0].select = True
    case('one edge per cage', [chain[0]], BRIDGE=False)
    check('one edge per cage', 'aggregate bridge', ops._bridge(bpy.context), False)
    for seq in domains(bm):
        seq.index_update()
    print(f'AXISMELD_MESH_MENU_QUERIES_PASS cases={count} queries={len(QUERIES)} cages={len(meshes)}', flush=True)


if __name__ == '__main__':
    run()
