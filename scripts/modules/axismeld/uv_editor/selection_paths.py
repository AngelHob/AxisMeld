# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unambiguous rows of UV components on a single visible shell."""
from collections import defaultdict


class Rows:
    def __init__(self, faces):
        self.sides = defaultdict(list)
        self.incident = defaultdict(set)
        self.opposite = {}
        for face, cycle in faces:
            for index, edge in enumerate(cycle):
                self.sides[edge].append(face)
                for point in edge:
                    self.incident[point].add(edge)
                if len(cycle) == 4:
                    self.opposite[edge, face] = cycle[(index + 2) % 4]
        self.border = {edge for edge, faces in self.sides.items() if len(faces) == 1}

    def _next(self, edge, point):
        around = self.incident[point]
        if edge in self.border:
            options = (around & self.border) - {edge}
        elif len(around) == 4 and all(len(self.sides[side]) == 2 for side in around):
            options = {side for side in around if not set(self.sides[edge]).intersection(self.sides[side])}
        else:
            return None
        return next(iter(options)) if len(options) == 1 else None

    def _line(self, edge, point, *, vertices=False):
        visited = set()
        while edge is not None and edge not in visited:
            visited.add(edge)
            yield point if vertices else edge
            edge = self._next(edge, point)
            if edge is not None:
                point, = edge - {point}

    def _strip(self, edge, face, *, faces=False):
        visited = set()
        while edge is not None and edge not in visited and len(self.sides[edge]) <= 2:
            visited.add(edge)
            if faces:
                yield face
            edge = self.opposite.get((edge, face))
            if edge is None or len(self.sides[edge]) > 2:
                return
            if not faces:
                yield edge
            other = [f for f in self.sides[edge] if f != face]
            if len(other) != 1:
                return
            face = other[0]

    def _rows(self, mode, seed):
        if mode == 'EDGE':
            yield [list(self._strip(seed, face)) for face in self.sides[seed]]
            yield [list(self._line(seed, p))[1:] for p in seed]
        elif mode == 'VERTEX':
            for edge in self.incident[seed]:
                point, = edge - {seed}
                yield [list(self._line(edge, point, vertices=True)),
                       list(self._line(edge, seed, vertices=True))[1:]]
        else:
            for edge, faces in self.sides.items():
                if seed in faces and (edge, seed) in self.opposite:
                    yield [list(self._strip(edge, seed, faces=True))[1:],
                           *(list(self._strip(edge, f, faces=True)) for f in faces if f != seed)]

    def expand(self, mode, seed, anchor=None):
        if anchor is not None:
            for row in self._rows(mode, seed):
                paths = [line[:line.index(anchor) + 1] for line in row if anchor in line]
                if paths:
                    path = min(paths, key=len)
                    if len(path) == 1:
                        return {seed}.union(*row)
                    if len(paths) == 2 and len(paths[0]) == len(paths[1]):
                        # Opposite points on a closed loop do not define a direction.
                        return {seed, anchor}
                    return {seed, *path}
        if mode == 'EDGE':
            if seed in self.border:
                return self.border
            return {seed}.union(*(self._line(seed, p) for p in seed))
        return None
