# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read object-space Editable Poly corner normals from a read-only Max TriMesh."""

import math


def _xyz(point):
    xyz = float(point.x), float(point.y), float(point.z)
    if not all(map(math.isfinite, xyz)):
        raise ValueError('Non-finite mesh data')
    return xyz


def _indices(values, count):
    # Max getFace returns Point3, so valid indices can be integral floats.
    for value in values:
        index = int(value)
        if isinstance(value, bool) or value != index or not 1 <= index <= count:
            raise ValueError('Invalid Max vertex index')
        yield index - 1


def _edges(rt, mesh, count, size):
    # Packed directed edges share one record per triangle. Reject competing
    # owners up front, including a diagonal coincident with another face edge.
    edges = {}
    for index in range(1, count + 1):
        a, b, c = _indices(rt.getFace(mesh, index), size)
        if a == b or b == c or c == a:
            raise ValueError('Repeated triangle vertex')
        record = index, (a, b, c)
        for key in (a * size + b, b * size + c, c * size + a):
            if key in edges:
                raise ValueError('Ambiguous directed triangle edge')
            edges[key] = record
    return edges


def _corners(rt, mesh, face, edges, size):
    position = {v: i for i, v in enumerate(face)}
    if len(position) != len(face):
        raise ValueError('Repeated polygon vertex')
    result = [None] * len(face)
    # The closing edge hi -> lo must border exactly one triangle inside the
    # interval. Its third vertex splits that interval into two smaller ones.
    # Iterative descent keeps large fans linear without a recursion limit.
    stack = [(0, len(face) - 1)]
    while stack:
        lo, hi = stack.pop()
        index, triangle = edges[face[hi] * size + face[lo]]
        for i, vertex in enumerate(triangle):
            del edges[vertex * size + triangle[(i + 1) % 3]]
        mid = position[triangle[(triangle.index(face[lo]) + 1) % 3]]
        if not lo < mid < hi:
            raise ValueError('Invalid triangle winding or polygon coverage')
        if lo + 1 < mid:
            stack.append((lo, mid))
        if mid + 1 < hi:
            stack.append((mid, hi))

        normals = tuple(rt.meshOp.getFaceRNormals(mesh, index))
        if len(normals) != 3:
            raise ValueError('Incomplete triangle normals')
        for vertex, normal in zip(triangle, normals):
            corner = position[vertex]
            xyz = _xyz(normal)
            if not any(xyz) or (result[corner] is not None and xyz != _xyz(result[corner])):
                raise ValueError('Invalid or conflicting corner normal')
            result[corner] = normal
    return result


def read(rt, node, faces):
    """Return raw Point3 values in polygon order or fail without a partial result."""
    try:
        poly, mesh = node.baseObject, node.mesh
        op = rt.polyOp
        size = int(op.getNumVerts(poly))
        count = int(rt.getNumFaces(mesh))
        if (size != rt.getNumVerts(mesh) or len(faces) != op.getNumFaces(poly)
                or count != sum(len(face) - 2 for face in faces) or any(len(face) < 3 for face in faces)):
            raise ValueError('Mesh counts disagree')
        for index in range(1, size + 1):
            if _xyz(op.getVert(poly, index)) != _xyz(rt.getVert(mesh, index)):
                raise ValueError('Mesh vertex positions disagree')

        edges = _edges(rt, mesh, count, size)
        values = []
        for index, face in enumerate(faces, 1):
            if tuple(face) != tuple(_indices(op.getFaceVerts(poly, index), size)):
                raise ValueError('Polygon indices changed')
            values.extend(_corners(rt, mesh, face, edges, size))
        if edges:
            raise ValueError('Unconsumed triangle edges')
        return values
    except (AttributeError, LookupError, TypeError, RuntimeError, OverflowError) as exc:
        raise ValueError('Cannot prove triangle to polygon corner mapping') from exc
