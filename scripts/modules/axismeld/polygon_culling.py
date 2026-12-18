# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded object-space classification for the optional back-face guides."""

from .polygon_display_geometry import _attribute, _read


def enabled(context):
    space = context.space_data
    return (context.mode == 'OBJECT' and space.shading.type == 'SOLID' and
            space.shading.show_backface_culling and not space.shading.show_xray and
            context.region_data and not context.region_data.use_clip_planes)


def scope(objects, depsgraph, includes):
    """Give up the whole culling pass rather than showing an arbitrary prefix."""
    result = set()
    cost = 0
    for ob in objects:
        if (ob.type != 'MESH' or ob.display_type not in {'SOLID', 'TEXTURED'} or
                (ob.show_in_front or not includes(ob.session_uid))):
            continue
        mesh = ob.evaluated_get(depsgraph).data
        if not mesh or not mesh.polygons:
            continue
        cost += len(mesh.vertices) + len(mesh.edges) + len(mesh.loops)
        result.add(ob.session_uid)
        if cost > 300000 or len(result) > 64:
            raise ValueError('Back-face guides support up to 64 meshes and 300,000 vertices, edges and corners combined.')
    return result


def viewpoint(region, obj):
    # Use the inverse affine transform, including the sign of mirrored axes.
    inverse = (region.view_matrix @ obj.matrix_world).inverted()
    if region.is_perspective:
        return True, tuple(inverse.translation)
    return False, tuple(inverse.col[2].xyz.normalized())


def prepare(mesh, flags):
    import numpy as np
    co = _read(mesh.vertices, 'co', 3, np.float32)
    hidden = _attribute(mesh, '.hide_vert', 'POINT', len(co))
    tris = mesh.loop_triangles
    poly = _read(tris, 'polygon_index', 1, np.int32)
    shown = ~_attribute(mesh, '.hide_poly', 'FACE', len(mesh.polygons))[poly]
    corners = _read(tris, 'loops', 3, np.int32)[shown]
    vertices = _read(mesh.loops, 'vertex_index', 1, np.int32)[corners]
    a, b, c = (co[vertices[:, k]].astype(np.float64) for k in range(3))
    normal = np.cross(b - a, c - a)
    norm = np.linalg.norm(normal, axis=1)
    if not np.isfinite(co).all():
        raise ValueError('Invalid coordinates')
    edge_data = None
    if flags & {'keep_wire', 'keep_hard_edges'}:
        edges = _read(mesh.edges, 'vertices', 2, np.int32)
        allowed = ~(_attribute(mesh, '.hide_edge', 'EDGE', len(edges)) | hidden[edges].any(axis=1))
        if 'keep_hard_edges' in flags:
            allowed &= _attribute(mesh, 'sharp_edge', 'EDGE', len(edges))
        # The outgoing loop edge belongs to this triangle only if the next corner
        # really is the next polygon loop. Ignore tessellation diagonals.
        starts = _read(mesh.polygons, 'loop_start', 1, np.int32)
        ends = np.append(starts[1:], np.int32(len(mesh.loops)))
        faces = poly[shown, None]
        following = np.where(corners + 1 == ends[faces], starts[faces], corners + 1)
        tri, side = np.nonzero(following == corners[:, (1, 2, 0)])
        edge_index = _read(mesh.loops, 'edge_index', 1, np.int32)[corners[tri, side]]
        edge_data = edges, allowed, tri, edge_index
    return co, hidden, vertices, a, normal, norm, edge_data


def parts(data, flags, view):
    import numpy as np
    co, hidden, vertices, origin, normal, norm, edge_data = data
    perspective, eye = view
    direction = np.asarray(eye)
    if perspective:
        direction = direction - origin
    dot = np.einsum('ij,ij->i', normal, direction) if perspective else np.einsum('ij,j->i', normal, direction)
    back = dot < -1e-7 * norm * np.linalg.norm(direction, axis=-1)
    if 'keep_vertices' in flags and 'vertex_dots' not in flags:
        mask = np.zeros(len(co), dtype=bool)
        mask[vertices[back]] = True
        mask[vertices[~back]] = False
        yield 'vertex_dots', co[mask & ~hidden], None
    if edge_data is not None:
        edges, allowed, tri, index = edge_data
        mask = np.zeros(len(edges), dtype=bool)
        mask[index[back[tri]]] = True
        mask[index[~back[tri]]] = False
        kind = 'hard_edges' if 'keep_hard_edges' in flags else 'soft_edges'
        yield kind, co, edges[mask & allowed]
