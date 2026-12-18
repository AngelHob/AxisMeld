# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-mode polygon conversions. Target identity and undo belong to the caller."""

from math import isfinite, pi, radians

from . import object_fill as fill


def allowed(obj):
    return bool(fill.allowed(obj) and not getattr(obj, 'axismeld_component_sets', '') and
                not getattr(obj, 'axismeld_face_bookmarks', '') and
                not getattr(obj.data, 'axismeld_dyntopo_pending', False) and
                not getattr(obj.data, 'skin_vertices', ()))


def _values(attr):
    field = fill._FIELDS[attr.data_type]
    return fill._array(attr.data, *field).reshape(-1, field[1])


def _surface(bm):
    if (any(v.hide or not v.is_manifold for v in bm.verts) or
            any(e.hide or not (e.is_boundary or e.is_contiguous) or
                not (0 < e.calc_length() < float('inf')) for e in bm.edges) or
            any(f.hide or not (0 < f.calc_area() < float('inf')) for f in bm.faces)):
        raise ValueError('Expected a visible, consistently oriented manifold surface')


def _join(bm, mesh, marker, face_threshold, shape_threshold):
    import bmesh
    import numpy as np

    # Only the private BMesh gets extra seams. Native UV/color tests may tolerate
    # small differences and do not cover arbitrary face or corner attributes.
    edges = [e for e in bm.edges if e.is_contiguous and e.smooth and not e.seam and
             all(len(f.verts) == 3 for f in e.link_faces)]
    if not edges:
        return
    rows = []
    for edge in edges:
        a, b = edge.link_loops
        rows.append((edge.index, a.face.index, b.face.index, a[marker], a.link_loop_next[marker],
                     b.link_loop_next[marker], b[marker]))
    indices, left, right, a0, a1, b0, b1 = np.asarray(rows, dtype=np.int32).T
    blocked = np.zeros(len(edges), dtype=bool)
    for attr in mesh.attributes:
        if attr.name in fill._INDEX or attr.name == '.select_edge' or attr.domain == 'POINT':
            continue
        data = _values(attr)
        if attr.domain == 'EDGE':
            blocked |= data[indices].any(axis=1)
        elif attr.domain == 'FACE':
            blocked |= (data[left] != data[right]).any(axis=1)
        else:
            blocked |= (data[a0 - 1] != data[b0 - 1]).any(axis=1)
            blocked |= (data[a1 - 1] != data[b1 - 1]).any(axis=1)
    protected = [e for e, skip in zip(edges, blocked) if skip]
    for edge in protected:
        edge.seam = True
    bm.normal_update()
    bmesh.ops.join_triangles(
        bm, faces=[f for f in bm.faces if len(f.verts) == 3],
        cmp_seam=True, cmp_sharp=True, cmp_uvs=True, cmp_vcols=True, cmp_materials=True,
        angle_face_threshold=face_threshold, angle_shape_threshold=shape_threshold,
        topology_influence=0.0, deselect_joined=False)
    for edge in protected:
        if not edge.is_valid:
            raise ValueError('Cannot remove a protected edge')
        edge.seam = False


def _edge_key(edge):
    return tuple(sorted(v.index for v in edge.verts))


def _convert(bm, mesh, triangulate, face_threshold, shape_threshold):
    import bmesh
    import numpy as np

    bm.from_mesh(mesh)
    _surface(bm)
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.index_update()
    verts = list(bm.verts)
    original_selection = [v.select for v in verts], [e.select for e in bm.edges]
    edges = {_edge_key(e): e.index for e in bm.edges}
    counts = [len(f.verts) for f in bm.faces]
    if (len(verts), len(edges), len(counts), sum(counts)) != (
            len(mesh.vertices), len(mesh.edges), len(mesh.polygons), len(mesh.loops)):
        raise ValueError('Cannot match source mesh')
    history = [(isinstance(item, bmesh.types.BMFace), item.index, item) for item in bm.select_history]
    bm.select_history.clear()
    active = bm.faces.active.index if bm.faces.active else None
    selected = [f.select for f in bm.faces]
    owners = np.repeat(np.arange(len(counts)), counts)
    marker = bm.loops.layers.int.new('.axm_polygon_source')
    for i, loop in enumerate((l for f in bm.faces for l in f.loops), 1):
        loop[marker] = i

    if triangulate:
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3],
                              quad_method='BEAUTY', ngon_method='BEAUTY')
    else:
        _join(bm, mesh, marker, face_threshold, shape_threshold)
    delta = len(bm.faces) - len(counts)
    if not delta or (delta > 0) != triangulate:
        raise ValueError('No eligible polygons to convert')
    _surface(bm)
    edge_ids = [edges.get(_edge_key(e), -1) for e in bm.edges]
    if (list(bm.verts) != verts or len(edge_ids) != len(edges) + delta or
            edge_ids.count(-1) != max(delta, 0)):
        raise ValueError('Unexpected vertex or edge changes')

    faces, corners, representative = [], [], {}
    remaining = [size - 2 if triangulate else 1 for size in counts]
    for face in bm.faces:
        ids = [l[marker] - 1 for l in face.loops]
        if min(ids) < 0 or max(ids) >= len(owners):
            raise ValueError('Missing corner provenance')
        sources = sorted({int(owners[i]) for i in ids})
        first = sources[0]
        if triangulate:
            valid = len(sources) == 1 and len(ids) == 3
        else:
            valid = ((len(sources) == 1 and len(ids) == counts[first]) or
                     (len(sources) == 2 and len(ids) == 4 and all(counts[i] == 3 for i in sources)))
        if not valid:
            raise ValueError('Cannot trace polygon origins')
        for source in sources:
            remaining[source] -= 1
            representative.setdefault(source, face)
        if face.select != selected[first]:
            face.select = selected[first]
        faces.append(first)
        corners.extend(ids)
    if any(remaining):
        raise ValueError('Incomplete polygon conversion')
    bm.loops.layers.int.remove(marker)
    for edge, index in zip(bm.edges, edge_ids):
        if index >= 0 and edge.select != original_selection[1][index]:
            edge.select = original_selection[1][index]
    for vert, flag in zip(verts, original_selection[0]):
        if vert.select != flag:
            vert.select = flag
    bm.faces.active = representative.get(active)
    seen = set()
    for is_face, index, item in history:
        target = representative[index] if is_face else item
        if not target.is_valid or not target.select or target in seen:
            raise ValueError('Conversion would lose selection history')
        seen.add(target)
        bm.select_history.add(target)
    return {'POINT': np.arange(len(verts)), 'EDGE': np.asarray(edge_ids),
            'FACE': np.asarray(faces), 'CORNER': np.asarray(corners)}


def _matches(mesh, candidate, mapping):
    import numpy as np

    if ([(uv.name, uv.active, uv.active_render) for uv in mesh.uv_layers] !=
            [(uv.name, uv.active, uv.active_render) for uv in candidate.uv_layers] or
            not np.array_equal(fill._array(mesh.loops, 'vertex_index')[mapping['CORNER']],
                               fill._array(candidate.loops, 'vertex_index'))):
        return False
    active = mesh.attributes.active
    for name in (set(mesh.attributes.keys()) | set(candidate.attributes.keys())) - fill._INDEX:
        old, new = mesh.attributes.get(name), candidate.attributes.get(name)
        if old is None or new is None:
            if name not in fill._DEFAULTS or (active and active.name == name):
                return False
            if old is not None:
                if _values(old).any():
                    return False
            elif _values(new)[mapping[new.domain] >= 0].any():
                return False
            continue
        if old.domain != new.domain or old.data_type != new.data_type:
            return False
        ids = mapping[old.domain]
        kept = ids >= 0
        if not np.array_equal(_values(old)[ids[kept]], _values(new)[kept]):
            return False
    return True


def run(context, obj, operator, *, triangulate=True, face_threshold=radians(40), shape_threshold=radians(40)):
    import bmesh
    import bpy

    view = context.space_data
    if (context.mode != 'OBJECT' or not allowed(obj) or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view is not None or not context.scene.is_editable or
            tuple(obj.users_scene) != (context.scene,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        operator.report({'WARNING'}, 'Use one visible, local, unshared mesh without protected data')
        return {'CANCELLED'}
    if type(triangulate) is not bool or not all(
            type(t) in (int, float) and isfinite(t) and 0 <= t <= pi + 1e-7
            for t in (face_threshold, shape_threshold)):
        operator.report({'WARNING'}, 'Use angles between 0 and 180 degrees')
        return {'CANCELLED'}
    bm = bmesh.new()
    try:
        mesh = obj.data
        fill._attributes(obj)
        mapping = _convert(bm, mesh, triangulate, min(face_threshold, pi), min(shape_threshold, pi))
        preview = bpy.data.meshes.new('AxisMeld Polygon Preview')
        try:
            bm.to_mesh(preview)
            if not _matches(mesh, preview, mapping):
                raise ValueError('Conversion would change protected attributes or component selection')
        finally:
            bpy.data.meshes.remove(preview, do_unlink=False)
        bm.to_mesh(mesh)
    except (ValueError, RuntimeError, TypeError, ReferenceError, KeyError, IndexError, ArithmeticError, MemoryError) as error:
        operator.report({'WARNING'}, str(error) or 'Cannot convert polygons on this mesh')
        return {'CANCELLED'}
    finally:
        bm.free()
    return {'FINISHED'}
