# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read Blender's mesh and BMesh topology without changing it. Return local-space guide geometry."""
from array import array


def _read(items, field, width, dtype):
    import numpy as np
    out = np.empty(len(items) * width, dtype=dtype)
    items.foreach_get(field, out)
    return out.reshape((-1, width)) if width > 1 else out


def _attribute(mesh, name, domain, count):
    import numpy as np
    attr = mesh.attributes.get(name)
    if attr and attr.domain == domain and attr.data_type == 'BOOLEAN' and len(attr.data) == count:
        return _read(attr.data, 'value', 1, np.bool_)
    return np.zeros(count, dtype=np.bool_)


def _pairs(points, normals, length, matrix):
    import numpy as np
    result = np.empty((len(points) * 2, 3), dtype=np.float32)
    result[::2] = points
    # Normalize in world space, then take the offset back to the batch's local coordinates.
    inverse = np.asarray(matrix.inverted_safe(), dtype=np.float32)
    world = normals @ inverse
    lengths = np.linalg.norm(world, axis=1, keepdims=True)
    unit = np.divide(world, lengths, out=np.zeros_like(world), where=lengths > 0)
    result[1::2] = points + (unit * length) @ inverse.T
    return result


def _diagonals(mesh, hidden):
    """Loop adjacency is per polygon; an unrelated edge may connect the same two vertices."""
    import numpy as np
    tris = mesh.loop_triangles
    loops = _read(tris, 'loops', 3, np.int32)
    polygon = _read(tris, 'polygon_index', 1, np.int32)
    starts = _read(mesh.polygons, 'loop_start', 1, np.int32)
    lengths = np.diff(np.append(starts, np.int32(len(mesh.loops))))
    # Only take the increasing directed half of each internal edge.
    other = loops[:, (1, 2, 0)]
    delta = other - loops
    keep = (delta > 1) & (delta < (lengths[polygon, None] - 1)) & ~hidden[polygon, None]
    verts = _read(mesh.loops, 'vertex_index', 1, np.int32)
    return verts[np.column_stack((loops[keep], other[keep]))]


def object_guides(mesh, flags, length, matrix):
    import numpy as np
    if not mesh.vertices:
        return
    co = _read(mesh.vertices, 'co', 3, np.float32)
    if not np.isfinite(co).all():
        return
    if flags & {'vertex_dots', 'vertex_normals'}:
        keep = ~_attribute(mesh, '.hide_vert', 'POINT', len(mesh.vertices))
        points = co[keep]
        if 'vertex_dots' in flags:
            yield 'vertex_dots', points, None
        if 'vertex_normals' in flags:
            normals = _read(mesh.vertices, 'normal', 3, np.float32)
            yield 'vertex_normals', _pairs(points, normals[keep], length, matrix), None
    if not mesh.polygons:
        return
    hidden = _attribute(mesh, '.hide_poly', 'FACE', len(mesh.polygons))
    if flags & {'face_centers', 'face_normals'}:
        centers = _read(mesh.polygons, 'center', 3, np.float32)[~hidden]
        if 'face_centers' in flags:
            yield 'face_centers', centers, None
        if 'face_normals' in flags:
            normals = _read(mesh.polygons, 'normal', 3, np.float32)
            yield 'face_normals', _pairs(centers, normals[~hidden], length, matrix), None
    if 'face_triangles' in flags:
        yield 'face_triangles', co, _diagonals(mesh, hidden)
    if not flags & {'border_edges', 'hard_edges', 'soft_hard_edges'}:
        return
    edges = _read(mesh.edges, 'vertices', 2, np.int32)
    shown = ~_attribute(mesh, '.hide_edge', 'EDGE', len(edges))
    if 'border_edges' in flags:
        loops = _read(mesh.loops, 'edge_index', 1, np.int32)
        border = np.bincount(loops, minlength=len(edges)) == 1
        yield 'border_edges', co, edges[shown & border]
    if flags & {'hard_edges', 'soft_hard_edges'}:
        sharp = _attribute(mesh, 'sharp_edge', 'EDGE', len(edges))
        if 'soft_hard_edges' in flags:
            yield 'soft_edges', co, edges[shown & ~sharp]
        yield 'hard_edges', co, edges[shown & sharp]


def edit_guides(mesh, flags):
    import bmesh
    import numpy as np
    bm = bmesh.from_edit_mesh(mesh)
    lines = {name: array('f') for name in ('border_edges', 'hard_edges', 'soft_edges', 'face_triangles')}

    def line(name, a, b):
        lines[name].extend(a.co)
        lines[name].extend(b.co)

    if flags & {'border_edges', 'hard_edges', 'soft_hard_edges'}:
        for edge in bm.edges:
            if edge.hide:
                continue
            if 'border_edges' in flags and edge.is_boundary:
                line('border_edges', *edge.verts)
            if 'soft_hard_edges' in flags:
                line('soft_edges' if edge.smooth else 'hard_edges', *edge.verts)
            elif 'hard_edges' in flags and not edge.smooth:
                line('hard_edges', *edge.verts)
    if 'face_triangles' in flags:
        # One copy per polygon diagonal. Do not look up or reindex mesh elements.
        visited = set()
        for tri in bm.calc_loop_triangles():
            if tri[0].face.hide:
                continue
            for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
                if (a.link_loop_next == b or b.link_loop_next == a or (b, a) in visited):
                    continue
                visited.add((a, b))
                line('face_triangles', a.vert, b.vert)
    for name, data in lines.items():
        if data:
            yield name, np.frombuffer(data, dtype=np.float32).reshape((-1, 3)), None
