# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Extrude one complete disk in object mode. The outer operator owns target capture and undo."""
from math import isfinite

from . import object_fill as fill


def allowed(obj):
    if not fill.allowed(obj):
        return False
    mesh = obj.data
    # Euler characteristic alone cannot certify a disk. Do the full walk only on confirmation.
    return (len(mesh.vertices) - len(mesh.edges) + len(mesh.polygons) == 1 and
            not getattr(obj, 'axismeld_component_sets', '') and
            not getattr(obj, 'axismeld_face_bookmarks', ''))


def _simple_boundary(ring, axis, eps):
    """Reject intersections, contacts and retraced segments in the perpendicular projection."""
    import numpy as np
    u = np.cross(axis, np.eye(3)[np.argmin(np.abs(axis))])
    u /= np.linalg.norm(u)
    xy = ring @ np.stack((u, np.cross(axis, u)), axis=1)
    end = np.roll(xy, -1, axis=0)
    delta = end - xy
    lengths = np.linalg.norm(delta, axis=1)
    if lengths.min() <= eps:
        return False
    unit = delta / lengths[:, None]
    if (np.einsum('ij,ij->i', unit, np.roll(unit, 1, axis=0)) < -1 + 1e-10).any():
        return False
    low, high = np.minimum(xy, end), np.maximum(xy, end)
    normals = np.stack((-unit[:, 1], unit[:, 0]), axis=1)
    for i in range(len(ring) - 2):
        rest = slice(i + 2, -1 if i == 0 else None)
        separated = ((high[i] + eps < low[rest]) | (high[rest] + eps < low[i])).any(axis=1)
        if separated.all():
            continue
        x = (xy[rest] - xy[i]) @ normals[i]
        y = (end[rest] - xy[i]) @ normals[i]
        separated |= (np.minimum(x, y) > eps) | (np.maximum(x, y) < -eps)
        x = np.einsum('ij,ij->i', xy[i] - xy[rest], normals[rest])
        y = np.einsum('ij,ij->i', end[i] - xy[rest], normals[rest])
        separated |= (np.minimum(x, y) > eps) | (np.maximum(x, y) < -eps)
        if not separated.all():
            return False
    return True


def _plan(mesh, bm, distance, divisions, direction):
    import numpy as np
    if (len(bm.verts), len(bm.edges), len(bm.faces)) != (
            len(mesh.vertices), len(mesh.edges), len(mesh.polygons)):
        raise ValueError('Invalid source topology')
    if any(v.hide or not v.is_manifold for v in bm.verts) or any(f.hide for f in bm.faces):
        raise ValueError('Reveal all components and use a manifold surface')
    bm.verts.index_update()
    rings = fill._rings(bm)
    ring, _edges = next(rings, ((), ()))
    if not 3 <= len(ring) <= 2048 or next(rings, None) is not None:
        raise ValueError('Use a single open patch with one boundary of at most 2048 edges')
    first = next(iter(bm.faces))
    seen, todo = {first}, [first]
    while todo:
        for edge in todo.pop().edges:
            for neighbor in edge.link_faces:
                if neighbor not in seen:
                    seen.add(neighbor)
                    todo.append(neighbor)
    if len(seen) != len(bm.faces):
        raise ValueError('Use one connected face region')

    wall = len(ring) * divisions
    if (2 * len(bm.faces) + wall > 160000 or
            divisions * (len(mesh.loops) + 4 * wall) > 4000000):
        raise ValueError('Reduce the number of divisions or use a smaller mesh')
    costs = {'POINT': 2 * len(bm.verts) + wall - len(ring), 'EDGE': 2 * len(bm.edges) + 2 * wall - len(ring),
             'FACE': 2 * len(bm.faces) + wall, 'CORNER': 2 * len(mesh.loops) + 4 * wall}
    if sum(costs[a.domain] * fill._FIELDS[a.data_type][1] for a in mesh.attributes
           if a.name not in fill._INDEX) > 16000000:
        raise ValueError('Extrusion exceeds the mesh attribute budget')

    xyz = fill._array(mesh.vertices, 'co', 3, 'f').reshape(-1, 3).astype(np.float64)
    if not np.isfinite(xyz).all():
        raise ValueError('Invalid mesh coordinates')
    eps = max(float(np.abs(xyz).max()), abs(distance)) * 1e-6
    if abs(distance) / divisions <= eps:
        raise ValueError('Extrusion steps are too small for the mesh coordinates')
    xyz -= xyz[0].copy()
    indices = np.array([[loop.vert.index for loop in tri] for tri in bm.calc_loop_triangles()])
    if len(indices) != len(mesh.loops) - 2 * len(mesh.polygons):
        raise ValueError('Incomplete face tessellation')
    a, b, c = xyz[indices.T]
    areas = np.cross(b - a, c - a)
    if direction == 'NORMAL':
        axis = areas.sum(axis=0)
        size = np.linalg.norm(axis)
        if not size > eps * eps:
            raise ValueError('No stable average face normal')
        axis /= size
    else:
        axis = np.eye(3)[('X', 'Y', 'Z').index(direction)]
    projected = areas @ axis
    threshold = np.maximum(np.linalg.norm(areas, axis=1) * 1e-5, eps * eps)
    if not ((projected > threshold).all() or (projected < -threshold).all()):
        raise ValueError('The patch folds, degenerates or runs parallel to this direction')
    if not _simple_boundary(xyz[ring], axis, eps):
        raise ValueError('The projected boundary overlaps or touches itself')
    volume = float(projected.sum()) * distance / 2
    return tuple(axis * (distance / divisions)), volume, costs

def _extrude(mesh, bm, step, volume, counts, divisions):
    import bmesh
    original = (len(bm.verts), len(bm.edges), len(bm.faces))
    geom = [*bm.verts, *bm.edges, *bm.faces]
    for _ in range(divisions):
        geom = bmesh.ops.extrude_face_region(bm, geom=geom, use_select_history=False)['geom']
        cap = [v for v in geom if isinstance(v, bmesh.types.BMVert)]
        if (len(cap) != original[0] or len(geom) != sum(original) or
                sum(isinstance(f, bmesh.types.BMFace) for f in geom) != original[2]):
            raise ValueError('Native extrusion did not return the complete cap')
        bmesh.ops.translate(bm, verts=cap, vec=step)
    if volume < 0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    bm.normal_update()
    if ((len(bm.verts), len(bm.edges), len(bm.faces)) != (counts['POINT'], counts['EDGE'], counts['FACE']) or
            any(not v.is_manifold or not all(map(isfinite, v.co)) for v in bm.verts) or
            any(not edge.is_contiguous or not edge.calc_length() > 0 for edge in bm.edges) or
            any(not f.calc_area() > 0 or not f.normal.length_squared > 0 for f in bm.faces)):
        raise ValueError('Native extrusion did not produce one closed manifold')
    actual = bm.calc_volume(signed=True)
    if not isfinite(actual) or abs(actual - abs(volume)) > abs(volume) * 1e-4:
        raise ValueError('Extruded volume is inconsistent with the projected patch')
    # Keep the object-mode mesh selection on the original base, never on the new cap.
    for elements, size in ((bm.faces, original[2]), (bm.edges, original[1]), (bm.verts, original[0])):
        for i, elem in enumerate(elements):
            if i >= size and elem.select:
                elem.select = False
    fill._preserve_selection(mesh, bm)


def _matches(mesh, candidate, reverse):
    """The original base stays first. When it flips, its loops follow the original vertices."""
    import numpy as np
    if (mesh.polygons.active != candidate.polygons.active or
            [(uv.name, uv.active, uv.active_render) for uv in mesh.uv_layers] !=
            [(uv.name, uv.active, uv.active_render) for uv in candidate.uv_layers]):
        return False
    if not np.array_equal(fill._array(mesh.edges, 'vertices', 2),
                          fill._array(candidate.edges, 'vertices', 2)[:2 * len(mesh.edges)]):
        return False
    old_starts = fill._array(mesh.polygons, 'loop_start')
    starts = fill._array(candidate.polygons, 'loop_start')
    if not np.array_equal(old_starts, starts[:len(old_starts)]) or starts[len(old_starts)] != len(mesh.loops):
        return False
    corners = np.arange(len(mesh.loops))
    if reverse:
        sizes = np.diff(np.append(old_starts, len(mesh.loops)))
        first = np.repeat(old_starts, sizes)
        corners = first + (first - corners) % np.repeat(sizes, sizes)
    if not np.array_equal(fill._array(mesh.loops, 'vertex_index')[corners],
                          fill._array(candidate.loops, 'vertex_index')[:len(corners)]):
        return False
    active = mesh.attributes.active
    for name in (set(mesh.attributes.keys()) | set(candidate.attributes.keys())) - fill._INDEX:
        old, new = mesh.attributes.get(name), candidate.attributes.get(name)
        if old is None or new is None:
            if name not in fill._DEFAULTS or (active and active.name == name):
                return False
            attr = old if old is not None else new
            if fill._array(attr.data, *fill._FIELDS[attr.data_type]).any():
                return False
            continue
        if old.domain != new.domain or old.data_type != new.data_type:
            return False
        field = fill._FIELDS[old.data_type]
        before = fill._array(old.data, *field).reshape(-1, field[1])
        after = fill._array(new.data, *field).reshape(-1, field[1])
        if old.domain == 'CORNER':
            before = before[corners]
        if not np.array_equal(before, after[:len(before)]):
            return False
        if name in {'.select_vert', '.select_edge', '.select_poly'} and after[len(before):].any():
            return False
    return True


def _prepare(obj, bm, distance, divisions, direction):
    import bpy
    fill._attributes(obj)
    mesh = obj.data
    bm.from_mesh(mesh)
    history, active = tuple(bm.select_history), bm.faces.active
    step, volume, counts = _plan(mesh, bm, distance, divisions, direction)
    _extrude(mesh, bm, step, volume, counts, divisions)
    bm.faces.active = active
    if tuple(bm.select_history) != history:
        raise ValueError('Extrusion would change selection history')
    candidate = bpy.data.meshes.new('AxisMeld Extrusion Preview')
    try:
        bm.to_mesh(candidate)
        if not _matches(mesh, candidate, volume > 0):
            raise ValueError('Extrusion would change existing mesh attributes or selection')
    finally:
        bpy.data.meshes.remove(candidate, do_unlink=False)


def run(context, obj, operator, distance, divisions, direction='NORMAL'):
    import bmesh
    view = context.space_data
    if (context.mode != 'OBJECT' or not allowed(obj) or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view is not None or not context.scene.is_editable or
            tuple(obj.users_scene) != (context.scene,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        operator.report({'WARNING'}, 'Use one local, unshared, visible open mesh in a single scene')
        return {'CANCELLED'}
    if (type(distance) not in (float, int) or not isfinite(distance) or not distance or
            type(divisions) is not int or not 1 <= divisions <= 32 or direction not in ('NORMAL', 'X', 'Y', 'Z')):
        operator.report({'WARNING'}, 'Use a nonzero local distance, a supported direction and 1 to 32 divisions')
        return {'CANCELLED'}
    bm = bmesh.new()
    try:
        _prepare(obj, bm, distance, divisions, direction)
        bm.to_mesh(obj.data)
    except (ValueError, RuntimeError, TypeError, ReferenceError, KeyError, IndexError, ArithmeticError, MemoryError) as error:
        operator.report({'WARNING'}, str(error) or 'Cannot extrude this mesh')
        return {'CANCELLED'}
    finally:
        bm.free()
    return {'FINISHED'}
