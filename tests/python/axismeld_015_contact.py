# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Small, offline Smart Extrude contact regression. No scene input or writes."""

from contextlib import contextmanager
from itertools import permutations

import bmesh
import bpy
from mathutils.bvhtree import BVHTree

from axismeld import smart_extrude_geometry as geom


# Two adjacent walls from the controller lamp, in the Boolean frame.
LOW = -0.012000083923339844
RIM = ((-0.02749684453010559, -0.14848878979682922),
       (-0.018912874162197113, -0.14848878979682922),
       (-0.01098232064396143, -0.14520381391048431))
POINTS = tuple((x, y, z) for z in (LOW, 0.) for x, y in RIM)
WALLS = ((0, 1, 4, 3), (1, 2, 5, 4))


@contextmanager
def surfaces(coordinates, polygons=WALLS):
    bm = bmesh.new()
    try:
        vertices = [bm.verts.new(v) for v in coordinates]
        for polygon in polygons:
            bm.faces.new([vertices[i] for i in polygon])
        bm.normal_update()
        bm.faces.index_update()
        bm.faces.ensure_lookup_table()
        yield bm
    finally:
        bm.free()


def verify():
    assert __debug__ and bpy.app.background
    count = 0
    for axes in permutations(range(3)):
        for scale in (1., -1., 1. / 4096, 4096.):
            points = [tuple(p[i] * scale for i in axes) for p in POINTS]
            with surfaces(points) as bm:
                if count == 0:
                    tree = BVHTree.FromBMesh(bm)
                    print("LAMP_BVH", tree.overlap(tree), flush=True)
                assert not geom._has_intersection(bm)
                left, right = bm.faces
                assert geom._separated_at_edge(left, right)
                assert geom._separated_at_edge(right, left)
                count += 1

    # A folded-back wall, a further point on the dividing line, a shared
    # vertex only, and two independent faces that really pierce one another.
    for outside in ((-.25, 0., 0.), (0., 0., .5)):
        points = [(-1, 0, 0), (0, 0, 0), outside, (-1, 0, 1), (0, 0, 1), (1, 0, 1)]
        with surfaces(points) as bm:
            assert not geom._separated_at_edge(*bm.faces)
    with surfaces(POINTS, ((0, 1, 4), (1, 2, 5))) as bm:
        assert not geom._separated_at_edge(*bm.faces)
    with surfaces(((-1, -1, 0), (1, -1, 0), (0, 1, 0),
                   (0, -.5, -1), (0, -.5, 1), (0, 1, 1)), ((0, 1, 2), (3, 4, 5))) as bm:
        assert not geom._separated_at_edge(*bm.faces)
        assert geom._has_intersection(bm)
    # A valid manifold per component, invalid as a whole.
    with surfaces((), ()) as bm:
        for x in (0., .75):
            cube = bmesh.ops.create_cube(bm, size=2.)
            bmesh.ops.translate(bm, verts=cube['verts'], vec=(x, x, 0.5 * x))
        bm.normal_update()
        try:
            geom._closed(bm)
        except ValueError as exc:
            assert "Intersecting faces" in str(exc) or "相交" in str(exc), exc
        else:
            raise AssertionError("Intersecting shells were accepted")
    print("AXISMELD_015_CONTACT_PASS", count, flush=True)


if __name__ == "__main__":
    verify()
