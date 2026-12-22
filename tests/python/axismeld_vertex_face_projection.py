# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with --background --factory-startup --python-exit-code 1 --python this_file."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import bmesh
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from importlib.util import module_from_spec, spec_from_file_location

# An installed trial may already have imported its packaged operator.
spec = spec_from_file_location('axismeld.face_corners_check', Path(sys.path[0]) / 'axismeld/face_corners.py')
fc = module_from_spec(spec)
spec.loader.exec_module(fc)


def setup():
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2)
    for seq in (bm.faces, bm.verts, bm.edges):
        seq.index_update()
        seq.ensure_lookup_table()
    camera = Matrix(((1.2, 0, 0, 0), (0, 1.6, 0, 0), (0, 0, -1.002, -.2002), (0, 0, -1, 0)))
    camera @= Matrix.Translation((0, 0, -6))
    ctx = NS(region_data=NS(perspective_matrix=camera), edit_object=NS(matrix_world=Matrix.Identity(4)),
             region=NS(width=1600, height=1200), scene=None, visible_objects=[], area=NS(tag_redraw=lambda: None),
             space_data=NS(shading=NS(type='SOLID', show_xray=False, show_backface_culling=False)),
             preferences=NS(system=NS(ui_scale=1)))
    return ctx, bm


def project(ctx, bm):
    bm.normal_update()
    marks, bvh, eps = fc._geometry(ctx, bm)
    s = NS(markers=marks, bvh=bvh, eps=eps, view=None, selected=set())
    fc._project(ctx, s)
    return s


def check(ctx, bm, session, count):
    assert len(session.visible) == count, (count, session.visible)
    for key, (x, y, _) in session.visible.items():
        # Measure the pointer from its displayed corner, not the shared source vertex.
        v = session.markers[key][2]
        co = ctx.region_data.perspective_matrix @ v.to_4d()
        px, py = (1 + co.x / co.w) * 800, (1 + co.y / co.w) * 600
        offset = Vector((px - x, py - y))
        assert offset.length <= 18.01 * ctx.preferences.system.ui_scale, offset.length
        assert fc._point(session, (x, y)) == key
        tail = Vector(session.tails[key])
        assert tail.dot(offset) > 0 and tail.length <= offset.length
    cached = session.visible
    fc._project(ctx, session)
    assert cached is session.visible


ctx, bm = setup()
original = tuple(tuple(v.co) for v in bm.verts)
s = project(ctx, bm)
# All three faces meeting at each source vertex must own distinct positions.
for v in bm.verts:
    corners = [s.markers[f.index, v.index][2] for f in v.link_faces]
    assert len({tuple(p) for p in corners}) == 3, corners
    for face, p in zip(v.link_faces, corners):
        center = face.calc_center_median()
        assert (p - center.lerp(v.co, fc.FACE_SCALE)).length < 1e-6
assert tuple(tuple(v.co) for v in bm.verts) == original
assert len(bm.edges) == 12 and len(bm.faces) == 6
check(ctx, bm, s, 4)
assert len({key[0] for key in s.visible}) == 1
ctx.edit_object.matrix_world = Matrix.Rotation(.55, 4, 'X') @ Matrix.Rotation(.65, 4, 'Y')
s = project(ctx, bm)
check(ctx, bm, s, 12)
assert max(sum(k[1] == i for k in s.visible) for i in range(8)) == 3
ctx.preferences.system.ui_scale = 2
fc._project(ctx, s)
check(ctx, bm, s, 12)
ctx.space_data.shading.show_xray = True
fc._project(ctx, s)
check(ctx, bm, s, 24)
ctx.space_data.shading.show_xray = False
fc._project(ctx, s)
key = next(iter(s.visible))
s.mods = False, False
fc._combine(s, {key})
assert s.selected == {key}
s.mods = True, False
fc._combine(s, {key})
assert not s.selected
bm.free()
# Concave notch and a nearby surface that occludes all markers.
ctx, bm = setup()
bm.clear()
bm.faces.new([bm.verts.new((x, y, 0)) for x, y in ((-1, -1), (1, -1), (1, 1), (0, 0), (-1, 1))])
for seq in (bm.faces, bm.verts, bm.edges):
    seq.index_update()
    seq.ensure_lookup_table()
s = project(ctx, bm)
check(ctx, bm, s, 5)
for key, (x, y, z) in s.visible.items():
    assert y - 600 < abs(x - 800), (x, y)
    pts, tris = fc._glyphs(s, [key], 3, False)
    assert len(pts) >= 12 and len(tris) >= 10 and max(max(face) for face in tris) < len(pts)
    assert all(((pts[j][0] - pts[i][0]) * (pts[k][1] - pts[i][1]) -
                (pts[k][0] - pts[i][0]) * (pts[j][1] - pts[i][1])) > 0 for i, j, k in tris)
ctx.visible_objects = [NS(type='MESH')]
ctx.evaluated_depsgraph_get = lambda: None
ctx.scene = NS(ray_cast=lambda *a, **kw: (True, None, None, None, ctx.visible_objects[0], None))
assert not project(ctx, bm).visible
bm.free()

# Dense mesh at the existing 16,384 corner cap. Stationary hover must not
# iterate the marker map or rebuild the projection, even on a timer.
ctx, bm = setup()
bm.clear()
bmesh.ops.create_grid(bm, x_segments=64, y_segments=64, size=2)
for seq in (bm.faces, bm.verts, bm.edges):
    seq.index_update()
    seq.ensure_lookup_table()
s = project(ctx, bm)
assert len(s.visible) == 16384, len(s.visible)
s.markers = None


class Indexed(dict):
    def items(self):
        raise AssertionError('full scan during hover')


s.visible = Indexed(s.visible)
for key in list(s.visible)[::100]:
    fc._project(ctx, s)
    assert fc._point(s, s.visible[key][:2]) == key
bm.free()
print('AXISMELD_VERTEX_FACE_PROJECTION_PASS')
