# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV disks with one boundary. All topology here is local to the operation."""
from collections import defaultdict
from itertools import accumulate
from math import atan2, isfinite, pi

from . import translate as t


def triangles_by_face(m):
    table = defaultdict(list)
    for tri in m.bm.calc_loop_triangles():
        table[tri[0].face].append(tri)
    return table


def _triangles(face, table):
    """Avoid a zero-area ear at an extra point on a straight polygon side."""
    tris = table[face]
    if len(tris) == 1:
        return tris

    def valid(corners):
        for a, b, c in corners:
            u, v = b.vert.co - a.vert.co, c.vert.co - a.vert.co
            if u.cross(v).dot(face.normal) <= 1e-6 * u.length * v.length:
                return False
        return True

    if not valid(tris):
        # Try the other virtual diagonal(s), keeping the actual face intact.
        loops = list(face.loops)
        for i, root in enumerate(loops):
            ring = loops[i + 1:] + loops[:i]
            fan = [(root, a, b) for a, b in zip(ring, ring[1:])]
            if valid(fan):
                return fan
    return tris


class Patch:
    def __init__(self, context, shell, triangles, *, min_border=4):
        m = shell.mesh
        self.nodes, self.xyz, self.uv, self.vertices = {}, [], [], []
        world = m.obj.matrix_world.to_3x3()
        ids = {}
        for l in shell.loops:
            key = m.key(l)
            if key not in ids:
                ids[key] = len(ids)
                self.vertices.append(l.vert)
                self.xyz.append(world @ l.vert.co)
                self.uv.append(m.co(l))
            self.nodes[l] = ids[key]

        error = t(context, 'Use a single open boundary. Cut along the tube and separate its caps',
                  '需要单一的开放边界，请沿管壁纵向切开并分离端盖')
        faces = dict.fromkeys(l.face for l in shell.loops)
        self.triangles = [tuple(self.nodes[l] for l in tri) for f in faces for tri in _triangles(f, triangles)]
        self.opposite = {}
        signed = self.area = 0.
        for a, b, c in self.triangles:
            for i, j, k in ((a, b, c), (b, c, a), (c, a, b)):
                if (i, j) in self.opposite:
                    raise ValueError(error)
                self.opposite[i, j] = k
            cross = (self.uv[b] - self.uv[a]).cross(self.uv[c] - self.uv[a])
            signed += cross
            self.area += .5 * abs(cross)
        self.winding = -1 if signed < 0 else 1

        border = {}
        for (i, j) in self.opposite:
            if (j, i) not in self.opposite:
                if i in border:
                    raise ValueError(error)
                border[i] = j
        # A disk has Euler characteristic one, and just one simple outline.
        if len(border) < min_border or 2 * len(ids) - len(self.triangles) - len(border) != 2:
            raise ValueError(error)
        self.outline = []
        start = point = next(iter(border))
        while point in border:
            self.outline.append(point)
            point = border.pop(point)
        if border or point != start:
            raise ValueError(error)
        # Do not silently turn a visibility mask into a new UV seam.
        for l in shell.loops:
            if any(o not in self.nodes and m.segment(l) == m.segment(o) for o in l.edge.link_loops):
                raise ValueError(t(context, 'Reveal the entire connected UV shell first', '请先显示整个相连的 UV 壳'))
        if not isfinite(self.area) or self.area <= 0:
            raise ValueError(t(context, 'Unwrap the shell before straightening', '请先展开 UV 壳再拉直'))
        if any((self.xyz[i] - self.xyz[j]).length_squared == 0 for i, j in self.opposite):
            raise ValueError(t(context, 'Check for zero-length edges', '请检查零长度边'))

    def sides(self, context, m, manual):
        outline = self.outline
        if manual:
            chosen = {i for l, i in self.nodes.items() if m.vertex(l)}
            if len(chosen) != 4 or not chosen.issubset(outline):
                raise ValueError(t(context, 'Select exactly four boundary UVs per shell', '每个壳请仅选 4 个边界 UV 点'))
        else:
            # Intrinsic corner angles are unaffected by how the strip is bent
            # in space or by diagonals introduced during triangulation.
            angles = dict.fromkeys(outline, 0.)
            for (i, j), k in self.opposite.items():
                if i in angles:
                    angles[i] += (self.xyz[j] - self.xyz[i]).angle(self.xyz[k] - self.xyz[i], 0.)
            scores = {}
            for i, cur in enumerate(outline):
                prev, nxt = outline[i - 1], outline[(i + 1) % len(outline)]
                a, b = self.uv[cur] - self.uv[prev], self.uv[nxt] - self.uv[cur]
                turn = atan2(self.winding * a.cross(b), a.dot(b))
                # Triangle ears need a corner here to avoid a collapsed face.
                ear = self.opposite.get((prev, cur)) == nxt
                scores[cur] = (ear, pi - angles[cur] + .35 * turn)
            chosen = set(sorted(outline, key=scores.get, reverse=True)[:4])

        cuts = [i for i, p in enumerate(outline) if p in chosen]
        ring = outline + outline[:cuts[0] + 1]
        return [ring[a:b + 1] for a, b in zip(cuts, cuts[1:] + [len(ring) - 1])]

    def grid(self, sides):
        """Recover quad cells across either diagonal without editing triangles."""
        bottom, right, top, left = sides
        w, h = len(bottom) - 1, len(right) - 1
        if (len(top) != w + 1 or len(left) != h + 1 or len(self.triangles) != 2 * w * h or
                (w + 1) * (h + 1) != len(self.xyz)):
            return None
        rows = [bottom]
        for y in range(h):
            row = [left[h - y - 1]]
            for a, b in zip(rows[-1], rows[-1][1:]):
                d = row[-1]
                c = self.opposite.get((a, b))
                if c == d:
                    c = self.opposite.get((d, b))
                elif self.opposite.get((a, c)) != d:
                    return None
                if c is None:
                    return None
                row.append(c)
            if row[-1] != right[y + 1]:
                return None
            rows.append(row)
        if rows[-1] != top[::-1] or len({p for row in rows for p in row}) != len(self.xyz):
            return None
        return rows

    def lengths(self, side):
        return [(self.xyz[b] - self.xyz[a]).length for a, b in zip(side, side[1:])]

    def layout(self, context, sides, even):
        rows = self.grid(sides)
        if rows:
            axes = []
            for lines in (rows, list(zip(*rows))):
                # Average the two edges of every cell. Each seam contributes
                # once and each interior line twice, balancing both bends.
                runs = [self.lengths(line) for line in lines]
                lengths = [(2 * sum(v) - v[0] - v[-1]) / (2 * (len(v) - 1)) for v in zip(*runs)]
                axes.append(_steps(lengths, even))
            x, y = axes
            result = {p: (x[i], y[j]) for j, row in enumerate(rows) for i, p in enumerate(row)}
            return result, x[-1], y[-1]

        # Opposite boundaries need not have equal vertex counts.
        distances = [_steps(self.lengths(side), even) for side in sides]
        width, height = ((distances[d][-1] + distances[d + 2][-1]) * .5 for d in (0, 1))
        # On a slit tube both longitudinal sides can be the same outside
        # bend. Its length alone overestimates the centerline. Use the
        # wall area divided by the mean end circumference in that case.
        rims = [[self.vertices[p] for p in side] for side in sides]
        if rims[0] == rims[2][::-1] or rims[1] == rims[3][::-1]:
            xyz = self.xyz
            area = .5 * sum((xyz[b] - xyz[a]).cross(xyz[c] - xyz[a]).length for a, b, c in self.triangles)
            if area <= 0:
                raise ValueError(t(context, 'Zero-area pipe wall', '管壁面积为零'))
            if rims[0] == rims[2][::-1]:
                width = area / height
            else:
                height = area / width
        pins = {}
        for i, (side, steps) in enumerate(zip(sides, distances)):
            for p, step in zip(side[:-1], steps):
                s = step / steps[-1]
                pins[p] = ((s, 0.), (1., s), (1. - s, 1.), (0., 1. - s))[i]
        result = _relax(context, self, pins)
        return {k: (u * width, v * height) for k, (u, v) in result.items()}, width, height


def _steps(lengths, even):
    if even:
        lengths = [sum(lengths) / len(lengths)] * len(lengths)
    return list(accumulate(lengths, initial=0.))


def _relax(context, patch, pins):
    """Solve a positive weighted graph Laplacian with fixed constraints."""
    import numpy as np

    count = len(patch.xyz)
    free = [i for i in range(count) if i not in pins]
    if not free:
        return pins
    # Sparse edge lists only. No dense n x n matrix or external solver.
    # Cotangent weights give nearly rectangular patches zero diagonal
    # bias. Keep a small positive weight for obtuse, non-Delaunay pairs.
    xyz = np.asarray(patch.xyz, dtype=np.float64)
    tri = np.asarray(patch.triangles, dtype=np.intp)
    a, b, c = tri.T
    a, b, c = np.concatenate((a, b, c)), np.concatenate((b, c, a)), np.concatenate((c, a, b))
    u, v = xyz[a] - xyz[c], xyz[b] - xyz[c]
    twice_area = np.linalg.norm(np.cross(u, v), axis=1)
    if np.any(twice_area <= 0):
        raise ValueError(t(context, 'Check for degenerate triangles', '请检查退化三角面'))
    weights = np.sum(u * v, axis=1) / twice_area
    pairs, order = np.unique(np.minimum(a, b) * count + np.maximum(a, b), return_inverse=True)
    a, b = pairs // count, pairs % count
    weight = np.maximum(np.bincount(order, weights=weights), 1e-5)
    row, col = np.concatenate((a, b)), np.concatenate((b, a))
    weight = np.tile(weight, 2)
    degree = np.bincount(row, weights=weight, minlength=count)

    def laplacian(x):
        return degree * x - np.bincount(row, weights=weight * x[col], minlength=count)

    uv = np.zeros((count, 2))
    for i, point in pins.items():
        uv[i] = point
    fixed = list(pins)
    for axis in range(2):
        x = uv[:, axis]
        r = -laplacian(x)
        r[fixed] = 0
        direction = r / degree
        old = np.sum(r * direction)
        # Jacobi-preconditioned conjugate gradients, separately for U and V.
        for _ in range(min(2048, len(free) + 8)):
            if np.max(np.abs(r / degree)) < 1e-10:
                break
            delta = laplacian(direction)
            step = old / np.sum(direction * delta)
            x += step * direction
            r -= step * delta
            r[fixed] = 0
            z = r / degree
            new = np.sum(r * z)
            direction = z + (new / old) * direction
            old = new
        if not np.all(np.isfinite(x)) or np.max(np.abs(r / degree)) > 1e-7:
            raise ValueError(t(context, 'Split this shell into simpler patches', '请把壳切成更简单的区域再试'))
    return dict(enumerate(uv))
