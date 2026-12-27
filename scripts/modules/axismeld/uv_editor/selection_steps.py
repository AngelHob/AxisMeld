# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One selection step on visible UV face cycles. No mesh or editor state."""
from collections import defaultdict

from .selection_paths import Rows


def sides(points):
    return tuple(frozenset((a, b)) for a, b in zip(points, points[1:] + points[:1]))


def layer(faces, mode, chosen, shrink):
    """Each component belongs to zero or more fully connected neighbourhoods."""
    around = defaultdict(set)
    counts = defaultdict(int)
    for face, points in faces:
        if mode == 'VERTEX':
            around[face].update(points)
        elif mode == 'FACE':
            for point in points:
                around[point].add(face)
        if shrink or mode == 'EDGE':
            for edge in sides(points):
                if shrink:
                    counts[edge] += 1
                if mode == 'EDGE':
                    for point in edge:
                        around[point].add(edge)
    result = chosen.copy()
    for neighbours in around.values():
        if shrink:
            if not neighbours <= chosen:
                result.difference_update(neighbours)
        elif not neighbours.isdisjoint(chosen):
            result.update(neighbours)
    if shrink:
        unmatched = {edge for edge, count in counts.items() if count != 2}
        if mode == 'EDGE':
            result.difference_update(unmatched)
        else:
            for edge in unmatched:
                for point in edge:
                    if mode == 'VERTEX':
                        result.discard(point)
                    else:
                        result.difference_update(around[point])
    return result


def _face_step(rows, cycles, chosen, shrink):
    result = set() if shrink else chosen.copy()
    for face in chosen:
        adjacent = {}
        for edge in cycles[face]:
            pair = rows.sides[edge]
            if len(pair) == 2:
                adjacent[edge] = pair[0] if pair[1] == face else pair[1]
        linked = [e for e, other in adjacent.items() if other in chosen]
        if shrink:
            if any(adjacent.get(rows.opposite.get((e, face))) in chosen for e in linked):
                result.add(face)
        elif not linked:
            result.update(adjacent.values())
        else:
            for edge in linked:
                other = adjacent.get(rows.opposite.get((edge, face)))
                if other is not None:
                    result.add(other)
    return result


def along(faces, mode, chosen, shrink):
    cycles = {face: sides(points) for face, points in faces}
    rows = Rows(cycles.items())
    if mode == 'FACE':
        return _face_step(rows, cycles, chosen, shrink)

    def continuation(edge, point):
        other = rows._next(edge, point)
        if other and set(rows.sides[edge]).isdisjoint(rows.sides[other]):
            return other
        return None

    result = chosen.copy()
    if mode == 'EDGE':
        for edge in chosen:
            adjacent = [continuation(edge, point) for point in edge]
            if shrink:
                if not all(other in chosen for other in adjacent):
                    result.discard(edge)
            else:
                result.update(other for other in adjacent if other is not None)
        return result

    for point in chosen:
        linked = [e for e in rows.incident[point] if e <= chosen]
        if not linked:
            continue
        following = [continuation(e, point) for e in linked]
        if shrink:
            if not any(other in linked for other in following):
                result.discard(point)
        else:
            for other in following:
                if other:
                    result.update(other)
    return result
