# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded, object-mode Fill Holes. The caller resolves the target and owns undo."""
from math import isfinite


def allowed(obj):
    if (not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or not obj.is_editable or obj.is_evaluated or
            obj.library or obj.override_library or obj.hide_select or obj.modifiers or obj.vertex_groups):
        return False
    mesh = obj.data
    return bool(mesh and mesh.is_editable and not mesh.library and not mesh.override_library and
                mesh.users == 1 and not mesh.is_editmode and not mesh.shape_keys and
                not mesh.animation_data and not mesh.has_custom_normals and
                3 <= len(mesh.vertices) <= 65536 and 0 < len(mesh.polygons) <= 65536 and
                len(mesh.edges) <= 131072 and len(mesh.loops) <= 262144 and len(mesh.attributes) <= 64)


_FIELDS = {
    'BOOLEAN': ('value', 1, '?'), 'INT': ('value', 1, 'i'), 'FLOAT': ('value', 1, 'f'),
    'FLOAT2': ('vector', 2, 'f'), 'FLOAT_VECTOR': ('vector', 3, 'f'),
    'FLOAT_COLOR': ('color', 4, 'f'), 'BYTE_COLOR': ('color_srgb', 4, 'f'),
}
_INDEX = {'.edge_verts', '.corner_vert', '.corner_edge'}
_FLAGS = {'.' + action + '_' + kind for action in ('hide', 'select') for kind in ('vert', 'edge', 'poly')}
_FLAGS.update({'.uv_select_vert', '.uv_select_edge', '.uv_select_face'})
_DEFAULTS = _FLAGS | {'sharp_face', 'sharp_edge', 'material_index', 'uv_seam'}


def _array(items, prop, width=1, dtype='i'):
    import numpy as np
    data = np.empty(len(items) * width, dtype=dtype)
    items.foreach_get(prop, data)
    return data


def _attributes(obj):
    mesh = obj.data
    active = mesh.attributes.active
    if ((active is None and mesh.attributes.active_index != -1) or
            (active and active.name.startswith('.')) or
            getattr(obj, 'axismeld_component_sets', '') or getattr(obj, 'axismeld_face_bookmarks', '')):
        raise ValueError('Mesh has protected attributes or component sets')
    cost = 0
    for attr in mesh.attributes:
        if attr.name in _INDEX:
            continue
        if (attr.data_type not in _FIELDS or attr.domain not in {'POINT', 'EDGE', 'FACE', 'CORNER'} or
                (attr.name.startswith('.') and attr.name not in _FLAGS)):
            raise ValueError('Unsupported mesh attributes')
        cost += len(attr.data) * _FIELDS[attr.data_type][1]
    if cost > 8_000_000:
        raise ValueError('Mesh attribute budget exceeded')


def _rings(bm):
    # Invert each adjacent half-edge so a cap must agree with existing winding.
    following = {}
    for edge in bm.edges:
        if edge.hide or not (isfinite(length := edge.calc_length()) and length > 0):
            raise ValueError('Hidden or degenerate edges')
        if edge.is_boundary:
            loop = edge.link_loops[0]
            start = loop.link_loop_next.vert.index
            if start in following:
                raise ValueError('Ambiguous boundary junction')
            following[start] = loop.vert.index, edge
        elif not edge.is_contiguous:
            raise ValueError('Expected a consistently oriented manifold surface')
    while following:
        start, (current, edge) = following.popitem()
        vertices, edges = [start], [edge]
        while current != start:
            if current not in following:
                raise ValueError('Open boundary chain')
            vertices.append(current)
            current, edge = following.pop(current)
            edges.append(edge)
        yield vertices, edges


def _supported(xyz, corners, starts, indices, boundary):
    """Certify a convex planar cap with no existing face entering its interior."""
    import numpy as np
    ring = xyz[indices]
    center = ring.mean(axis=0)
    radius = np.linalg.norm(ring - center, axis=1).max()
    eps = radius * 1e-6
    steps = np.roll(ring, -1, axis=0) - ring
    lengths = np.linalg.norm(steps, axis=1)
    normal = np.cross(ring - center, steps).sum(axis=0)
    area = np.linalg.norm(normal)
    if area <= eps * radius or lengths.min() <= eps:
        return False
    normal /= area
    height = np.einsum('ij,j->i', xyz - center, normal)
    contact = np.abs(height) <= eps
    if not contact[indices].all() or (height.min() < -eps and height.max() > eps):
        return False

    for edge in boundary:
        neighbor = edge.link_faces[0]
        if all(contact[v.index] for v in neighbor.verts) and np.dot(neighbor.normal, normal) < 0.999:
            return False

    # Supporting sides plus a unique pair of endpoints exclude crossed or retraced segments.
    directions = steps / lengths[:, None]
    inward = np.cross(normal, directions)
    local = ring - center
    offsets = np.einsum('ij,ij->i', local, inward)
    if (local @ inward.T - offsets).min() < -eps:
        return False
    if (np.einsum('ij,ij->i', np.roll(directions, 1, axis=0), directions) < -1 + 1e-8).any():
        return False
    outside = ~contact
    separated = np.zeros(len(starts), dtype=bool)
    for index, (origin, axis) in enumerate(zip(ring, inward)):
        distances = np.einsum('ij,j->i', xyz - origin, axis)
        along = (ring - origin) @ directions[index]
        overlaps = ((np.abs(distances[indices]) <= eps) &
                    (along >= -eps) & (along <= lengths[index] + eps))
        if overlaps.sum() != 2:
            return False
        outside |= distances < -eps
        # A supporting plane leaves only coplanar vertices and edges to check.
        # Every face must be wholly outside at least one side on that plane.
        distances[~contact] = -np.inf
        separated |= np.maximum.reduceat(distances[corners], starts) <= eps
    outside[indices] = True
    return bool(outside.all() and separated.all())


def _fill(mesh, bm):
    import bmesh
    import numpy as np
    if (len(bm.verts), len(bm.edges), len(bm.faces)) != (
            len(mesh.vertices), len(mesh.edges), len(mesh.polygons)):
        raise ValueError('Invalid source topology')
    xyz = _array(mesh.vertices, 'co', 3, 'f').reshape(-1, 3).astype(np.float64)
    if not np.isfinite(xyz).all() or any(v.hide or not v.is_manifold for v in bm.verts):
        raise ValueError('Reveal all components and use a manifold mesh')
    if any(f.hide or not (isfinite(area := f.calc_area()) and area > 0) for f in bm.faces):
        raise ValueError('Hidden or degenerate faces')
    bm.normal_update()
    corners = _array(mesh.loops, 'vertex_index')
    starts = _array(mesh.polygons, 'loop_start')
    budget, skipped = 8_000_000, 0
    requested, edges = set(), []
    bm.verts.index_update()
    for indices, boundary in _rings(bm):
        cost = len(indices) * (len(xyz) + len(corners))
        if cost > budget or not 3 <= len(indices) <= 64:
            skipped += 1
            continue
        budget -= cost
        if not _supported(xyz, corners, starts, indices, boundary):
            skipped += 1
            continue
        requested.add(frozenset(boundary))
        edges.extend(boundary)
    if not requested:
        raise ValueError('No safe planar openings. Boundaries skipped: %d.' % skipped)
    new = bmesh.ops.holes_fill(bm, edges=edges, sides=0)['faces']
    if (len(new) != len(requested) or len(bm.faces) != len(mesh.polygons) + len(new) or
            {frozenset(f.edges) for f in new} != requested or
            any(not edge.is_contiguous for edge in edges) or any(not f.calc_area() > 0 for f in new)):
        raise ValueError('Native fill did not produce the expected caps')
    for face in new:
        if face.select:
            face.select = False
    return len(new), skipped


def _preserve_selection(mesh, bm):
    # Native cap deselection can propagate down to the old boundary edges and vertices.
    for elements, source in ((bm.faces, mesh.polygons), (bm.edges, mesh.edges), (bm.verts, mesh.vertices)):
        flags = _array(source, 'select', 1, '?')
        for elem, flag in zip(elements, flags):
            if elem.select != flag:
                elem.select = bool(flag)


def _matches(mesh, candidate):
    import numpy as np
    if (len(mesh.vertices) != len(candidate.vertices) or len(mesh.edges) != len(candidate.edges) or
            mesh.polygons.active != candidate.polygons.active):
        return False
    for prop, name, width in (('edges', 'vertices', 2), ('polygons', 'loop_start', 1),
                              ('loops', 'vertex_index', 1), ('loops', 'edge_index', 1)):
        old = _array(getattr(mesh, prop), name, width)
        new = _array(getattr(candidate, prop), name, width)
        if not np.array_equal(old, new[:len(old)]):
            return False
    if candidate.polygons[len(mesh.polygons)].loop_start != len(mesh.loops):
        return False
    names = set(mesh.attributes.keys()) | set(candidate.attributes.keys())
    active = mesh.attributes.active
    for name in names - _INDEX:
        old = mesh.attributes.get(name)
        new = candidate.attributes.get(name)
        if old is None or new is None:
            if name not in _DEFAULTS or (active and active.name == name):
                return False
            attr = old if old is not None else new
            if _array(attr.data, *_FIELDS[attr.data_type]).any():
                return False
            continue
        if old.domain != new.domain or old.data_type != new.data_type:
            return False
        field = _FIELDS[old.data_type]
        values = _array(old.data, *field)
        result = _array(new.data, *field)
        if not np.array_equal(values, result[:len(values)]):
            return False
    return not any(candidate.polygons[i].select for i in range(len(mesh.polygons), len(candidate.polygons)))


def _prepare(mesh, bm):
    import bpy
    bm.from_mesh(mesh)
    history = tuple(bm.select_history)
    result = _fill(mesh, bm)
    _preserve_selection(mesh, bm)
    if tuple(bm.select_history) != history:
        raise ValueError('Fill would change selection history')
    # Exercise the same native conversion without replacing the original mesh ID.
    candidate = bpy.data.meshes.new('AxisMeld Fill Preview')
    try:
        bm.to_mesh(candidate)
        if (not _matches(mesh, candidate) or
                [(m.name, m.active, m.active_render) for m in mesh.uv_layers] !=
                [(m.name, m.active, m.active_render) for m in candidate.uv_layers]):
            raise ValueError('Fill would change existing mesh data or selection')
    finally:
        bpy.data.meshes.remove(candidate, do_unlink=False)
    return result


def run(context, obj, operator):
    import bmesh
    if (context.mode != 'OBJECT' or not allowed(obj) or getattr(context.space_data, 'type', None) != 'VIEW_3D' or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        operator.report({'WARNING'}, 'Choose one visible, local, unshared static mesh')
        return {'CANCELLED'}

    bm = bmesh.new()
    try:
        _attributes(obj)
        mesh = obj.data
        filled, skipped = _prepare(mesh, bm)
        bm.to_mesh(mesh)
    except (ValueError, RuntimeError, TypeError, ReferenceError, KeyError, IndexError) as error:
        operator.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    finally:
        bm.free()
    operator.report({'WARNING'} if skipped else {'INFO'},
                    'Holes filled: %d. Boundaries skipped: %d.' % (filled, skipped))
    return {'FINISHED'}
