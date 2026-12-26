# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Background-only Quad Draw geometry probes with a real BMesh and controlled support hits."""

from math import isclose, sqrt
from random import Random
from types import SimpleNamespace as NS
import unittest

import bmesh
import bpy
from mathutils import Matrix, Vector
from axismeld import quad_soft, quad_tweak
from axismeld.quad_picking import Picker


class Support:
    identity = ('view', ('A', 'B'))
    has_live = True
    fail = False
    hidden = False
    slope = 0.

    def __init__(self):
        self.projected = []

    def hit(self, mouse):
        x, y = (mouse - Vector((500., 500.))) / 500.
        return Vector((x, y, self.slope*x))

    def project_visible(self, point):
        self.projected.append(tuple(point))
        return None if self.fail else point.copy()

    def is_visible(self, region, rv3d, world, xy):
        return not self.hidden or world.z >= 0.


class Soft(unittest.TestCase):
    def setUp(self):
        self.surface = Support()
        self.settings = NS(use_proportional_edit=True, proportional_size=.5,
                           use_proportional_connected=False, use_proportional_projected=False,
                           proportional_edit_falloff='LINEAR')
        self.mesh = NS(use_mirror_x=False, use_mirror_y=False, use_mirror_z=False)
        self.ctx = NS(tool_settings=self.settings, space_data=NS(), edit_object=NS(data=self.mesh))
        self.start = Vector((500, 500))
        self.end = Vector((525, 540))

    def make(self, points, faces=(), edges=(), mw=None):
        bm = bmesh.new()
        self.addCleanup(bm.free)
        verts = [bm.verts.new(p) for p in points]
        for indices in faces:
            bm.faces.new([verts[i] for i in indices])
        for a, b in edges:
            bm.edges.new((verts[a], verts[b]))
        for seq in (bm.verts, bm.edges, bm.faces):
            seq.index_update()
            seq.ensure_lookup_table()
        bm.normal_update()
        return Picker(NS(width=1000, height=1000), NS(perspective_matrix=Matrix.Identity(4),
                      view_matrix=Matrix.Identity(4)), mw or Matrix.Identity(4), bm, self.surface)

    def freeze(self, picker):
        result = quad_tweak.freeze(self.ctx, picker, self.start, 5.)
        self.assertTrue(result)
        # No hidden references to RNA, Vector or elements in the press snapshot.
        def plain(value):
            return all(plain(v) for v in value) if isinstance(value, tuple) else type(value) in (str, float, int, bool)
        self.assertTrue(plain(result))
        return result

    def plan(self, picker, frozen):
        return quad_tweak.plan(picker, self.start, self.end, 5., 200., soft=frozen)

    def test_vertex_freeze_no_weld_commit_and_zero(self):
        p = self.make([(0, 0, 0), (.25, 0, 0), (.5, 0, 0)])
        frozen = self.freeze(p)
        self.settings.proportional_size = 1.
        self.settings.proportional_edit_falloff = 'CONSTANT'
        p.element = lambda *args: self.fail('must not re-pick')
        a = self.plan(p, frozen)
        self.assertIsNone(a.weld_index)
        self.assertEqual(a, self.plan(p, frozen))
        self.assertEqual([i for i, old, new in a.moves], [0, 1])
        preview = quad_tweak.preview(p, a)
        self.assertTrue(quad_tweak.commit(p, a))
        self.assertEqual(preview['active'], [p.bm.verts[i].co for i in (0, 1)])
        self.assertAlmostEqual(p.bm.verts[1].co.x, .275)
        self.assertAlmostEqual(p.bm.verts[1].co.y, .04)
        self.assertEqual(tuple(p.bm.verts[2].co), (.5, 0., 0.))
        self.assertFalse(quad_tweak.commit(p, a))

    def test_edge_uses_mean_of_direct_hits(self):
        self.surface.slope = .5
        p = self.make([(-.25, 0, 0), (.25, 0, 0), (-.25, .25, 0)], edges=[(0, 1)])
        frozen = self.freeze(p)
        self.assertEqual(frozen.kind, 'EDGE')
        a = self.plan(p, frozen)
        self.assertAlmostEqual(a.moves[-1][2][2], .0125)
        self.assertEqual(len(self.surface.projected), 1)

    def test_face_preview_excludes_neighbors(self):
        p = self.make([(-.25, -.25, 0), (.25, -.25, 0), (.25, .25, 0), (-.25, .25, 0),
                       (.5, .25, 0)], faces=[(0, 1, 2, 3)])
        frozen = self.freeze(p)
        self.assertEqual(frozen.kind, 'FACE')
        a = self.plan(p, frozen)
        preview = quad_tweak.preview(p, a)
        self.assertEqual(len(preview['active']), 5)
        self.assertEqual(len(preview['faces'][0]), 4)
        self.assertEqual(len(preview['lines']), 4)

    def test_no_fallback_on_miss_occlusion_or_invalidated_source(self):
        p = self.make([(0, 0, 0), (.125, 0, 0), (.25, 0, 0)])
        frozen = self.freeze(p)
        original = [tuple(v.co) for v in p.bm.verts]
        self.surface.fail = True
        self.assertIsNone(self.plan(p, frozen))
        self.surface.fail = False
        self.surface.hidden = True
        self.surface.project_visible = lambda co: Vector((co.x, co.y, -.001))
        self.assertIsNone(self.plan(p, frozen))
        self.surface.identity = ('view', ('B', 'A'))
        self.assertIsNone(self.plan(p, frozen))
        self.assertEqual(original, [tuple(v.co) for v in p.bm.verts])
        self.assertIsNone(self.plan(p, False))

    def test_occluded_original_not_in_neighborhood(self):
        self.surface.hidden = True
        p = self.make([(0, 0, 0), (.15, 0, -.001), (.25, 0, 0)])
        self.assertEqual([e.index for e in self.freeze(p).influences], [0, 2])

    def test_distance_scopes_and_random(self):
        p = self.make([(0, 0, 0), (.125, 0, 0), (0, .1, .6)], edges=[(0, 1)],
                      mw=Matrix.Diagonal((2., 1., 1., 1.)))
        self.settings.use_proportional_connected = True
        self.assertEqual([e.weight for e in self.freeze(p).influences], [1., .5])
        self.settings.use_proportional_connected = False
        self.assertEqual([e.weight for e in self.freeze(p).influences], [1., .5])
        self.settings.use_proportional_projected = True
        self.assertAlmostEqual(self.freeze(p).influences[-1].weight, .8)
        self.settings.proportional_edit_falloff = 'RANDOM'
        f = self.freeze(p)
        self.assertEqual(self.plan(p, f), self.plan(p, f))

    def test_mirror_and_center_are_unique(self):
        self.mesh.use_mirror_x = True
        self.start = Vector((625, 500))
        self.end = Vector((650, 540))
        p = self.make([(.25, 0, 0), (-.25, 0, 0), (0, 0, 0), (.125, .125, 0), (-.125, .125, 0)])
        self.settings.proportional_size = 1.
        frozen = self.freeze(p)
        plan = self.plan(p, frozen)
        self.assertEqual(len(plan.moves), 5)
        moved = {i: v for i, _, v in plan.moves}
        self.assertEqual(len(moved), 5)
        for a, b in ((0, 1), (3, 4)):
            self.assertAlmostEqual(moved[a][0], -moved[b][0])
            self.assertAlmostEqual(moved[a][1], moved[b][1])
        self.assertEqual(moved[2][0], 0.)
        self.assertAlmostEqual(moved[2][1], .06)

    def test_world_symmetry_and_depth_without_reference(self):
        self.ctx.space_data.axismeld_world_mirror_axis = 'X'
        self.surface.has_live = False
        self.start = Vector((625, 500))
        self.end = Vector((650, 540))
        p = self.make([(0, 0, .1), (-.5, 0, .1), (-.25, 0, .1)],
                      mw=Matrix.Translation((.25, 0., 0.)))
        p0 = self.plan(p, self.freeze(p))
        self.assertTrue(quad_tweak.commit(p, p0))
        coords = [p.mw @ v.co for v in p.bm.verts]
        self.assertAlmostEqual(coords[0].x, -coords[1].x)
        self.assertAlmostEqual(coords[2].x, 0.)
        self.assertTrue(all(isclose(co.z, .1, abs_tol=1e-7) for co in coords))

    def test_disabled_keeps_original_weld(self):
        self.settings.use_proportional_edit = False
        p = self.make([(0, 0, 0), (.05, .08, 0)])
        frozen = quad_tweak.freeze(self.ctx, p, self.start, 5.)
        self.assertIsNone(frozen)
        self.assertEqual(self.plan(p, frozen).weld_index, 1)

    def test_loop_freezes_all_drivers(self):
        p = self.make([(x, y, 0.) for y in (-.25, 0., .25) for x in (-.25, 0., .25)],
                      faces=[(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 7, 6), (4, 5, 8, 7)])
        self.start = Vector((437.5, 500.))
        self.end = self.start + Vector((0., 10.))
        f = quad_tweak.freeze(self.ctx, p, self.start, 5., loop=True)
        self.assertEqual((f.kind, set(f.group)), ('LOOP', {3, 4, 5}))
        plan = self.plan(p, f)
        self.assertEqual(len(plan.moves), 9)
        for index, old, new in plan.moves:
            self.assertAlmostEqual(new[1] - old[1], .02 if index in f.group else .01)

    def test_two_axis_reflections_including_picked_pair(self):
        self.mesh.use_mirror_x = self.mesh.use_mirror_y = True
        self.start = Vector((500., 625.))
        self.end = self.start + Vector((10., 15.))
        p = self.make([(-.25, .25, 0.), (.25, .25, 0.), (-.25, -.25, 0.), (.25, -.25, 0.)],
                      edges=[(0, 1)])
        f = self.freeze(p)
        self.assertEqual(set(f.group), {0, 1})
        plan = self.plan(p, f)
        self.assertEqual(len(plan.moves), 4)
        moved = {i: co for i, _, co in plan.moves}
        self.assertEqual(len(moved), 4)
        self.assertAlmostEqual(moved[0][0], -moved[1][0])
        self.assertAlmostEqual(moved[1][1], -moved[3][1])
        self.assertAlmostEqual(moved[0][1], -moved[2][1])

    def test_reject_fold_and_moved_source(self):
        p = self.make([(0., 0., 0.), (.25, 0., 0.), (0., .25, 0.)], faces=[(0, 1, 2)])
        self.settings.proportional_size = .1
        self.end = Vector((650., 650.))
        f = self.freeze(p)
        original = [tuple(v.co) for v in p.bm.verts]
        self.assertIsNone(self.plan(p, f))
        self.assertEqual(original, [tuple(v.co) for v in p.bm.verts])
        self.end = Vector((505., 505.))
        p.bm.verts[0].co.x = .001
        self.assertIsNone(self.plan(p, f))

    def test_curve_and_presets(self):
        for mode, weight in {'LINEAR': .5, 'SHARP': .25, 'ROOT': sqrt(.5), 'SMOOTH': .5,
                             'INVERSE_SQUARE': .75, 'SPHERE': sqrt(.75), 'CONSTANT': 1.}.items():
            self.assertAlmostEqual(quad_soft._falloff(mode, .5, None, None), weight)
        self.assertLessEqual(quad_soft._falloff('RANDOM', .5, None, Random(42)), .5)
        scene = bpy.data.scenes.new('CurveProbe')
        try:
            curve = scene.view_settings.curve_mapping
            if curve is None:
                scene.view_settings.use_curve_mapping = True
                curve = scene.view_settings.curve_mapping
            curve.initialize()
            self.ctx.space_data = NS(axismeld_soft_curve_enabled=True, axismeld_soft_curve=curve)
            self.settings.proportional_edit_falloff = 'CONSTANT'
            p = self.make([(0, 0, 0), (.125, 0, 0)])
            self.assertAlmostEqual(self.freeze(p).influences[1].weight, curve.evaluate(curve.curves[0], .25))
        finally:
            bpy.data.scenes.remove(scene)


if __name__ == '__main__':
    assert bpy.app.background
    import sys
    names = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
    tests = (unittest.TestSuite(Soft(name) for name in names) if names else
             unittest.defaultTestLoader.loadTestsFromTestCase(Soft))
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    assert result.wasSuccessful()
    print('AXISMELD_014_SOFT_PASS')
