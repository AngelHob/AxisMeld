# SPDX-License-Identifier: GPL-2.0-or-later
"""Recover a single closed contraction losing one or two incident triangles."""
from itertools import combinations

from . import component_extrusion as extrusion
from . import component_merge as merge
from .component_merge import _require


def _splits(fan, missing, lost):
    # Each interface between the two pre-merge fans is either a spoke
    # (a lost triangle) or a surviving polygon (one edge shorter).
    size = len(fan)
    for cuts in combinations(range(size), lost):
        for polygon in range(size) if lost == 1 else (None,):
            for initial in (0, 1):
                side = initial
                arcs = []
                for i in range(size):
                    side ^= int(i in cuts)
                    first = missing[side]
                    side ^= int(i == polygon)
                    arcs.append((first, missing[side]))
                # Each original endpoint must also have two non-collapsed
                # incident edges. A shared spoke counts for both endpoints.
                if all(sum(i in cuts or arc[0] == x for i, arc in enumerate(arcs)) >= 2 for x in missing):
                    yield cuts, arcs


def prove(bm, ids, center, missing, marker, record):
    total_faces = record['witness']
    lost = total_faces - len(bm.faces)
    _require(lost in (1, 2) and record.get('shape') == [len(bm.edges) + lost + 1, total_faces, True])
    _require(all(e.is_contiguous and e.is_manifold for e in bm.edges))
    bm.verts.index_update()
    fan = merge._fan(center, ids, marker, total_faces)
    fixed = [missing]
    for edge in bm.edges:
        a, b = edge.verts
        if a != center and b != center:
            fixed.append(tuple(sorted((ids[a.index], ids[b.index]))))

    ranks = set(range(total_faces))
    rings = [None] * total_faces
    for face in bm.faces:
        rank = face[marker] - 1
        _require(rank in ranks)
        ranks.remove(rank)
        if center not in face.verts:
            rings[rank] = extrusion._ring([ids[v.index] for v in face.verts])
    _require(all(a < b for a, b in zip(rings, rings[1:]) if a and b))
    checks = [i for i in range(total_faces - 1) if not rings[i] or not rings[i + 1]]
    solution = None
    for cuts, arcs in _splits(fan, missing, lost):
        shared = {fan[i][0][0] for i in cuts}
        triangles = sorted(extrusion._ring([*missing, d]) for d in shared)
        for rank, triangle in zip(sorted(ranks), triangles):
            rings[rank] = triangle
        for (path, rank), (first, last) in zip(fan, arcs):
            rings[rank] = extrusion._ring(path + ([last] if first == last else [last, first]))
        if not all(rings[i] < rings[i + 1] for i in checks):
            continue
        edges = list(fixed)
        spokes = {}
        for (path, _), (first, _) in zip(fan, arcs):
            other = path[0]
            if other in shared:
                edges.extend(tuple(sorted((x, other))) for x in missing)
            else:
                edges.append(tuple(sorted((first, other))))
                spokes[other] = first
        if extrusion._digest(record['total'], edges, rings) == record['topology']:
            _require(solution is None)
            solution = tuple(rings), spokes, shared
    _require(solution is not None)
    return solution
