# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the actual deletion domain and the faces lost outside a local view."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import face_isolation as scope


class Elements(list):
    def index_update(self):
        for i, face in enumerate(self):
            face.index = i


class Impact(unittest.TestCase):
    def setUp(self):
        faces = Elements(NS(select=False, index=-1) for _ in range(4))

        def element(*links):
            return NS(select=False, link_faces=[faces[i] for i in links], link_edges=[], is_wire=not links)

        self.bm = NS(faces=faces, verts=[element(0, 1, 2, 3), element(0), element()],
                     edges=Elements([element(0, 1), element(0, 2), element(0, 1, 3), element(0, 3), element()]))

    def check(self, kind, visible=(0, 2)):
        return scope._delete_impact(self.bm, kind, visible)

    def test_boundary_and_outside_union(self):
        self.bm.edges[0].select = True
        self.assertEqual(self.check('EDGE')[:2], (1, 0))
        self.bm.edges[2].select = True
        self.assertEqual(self.check('EDGE')[:2], (2, 0))
        self.bm.verts[0].select = True
        self.assertEqual(self.check('VERT')[:2], (2, 0))

    def test_equal_count_different_targets_or_scope(self):
        self.bm.edges[0].select = True
        a = self.check('EDGE')
        self.bm.edges[0].select = False
        self.bm.edges[3].select = True
        b = self.check('EDGE')
        c = self.check('EDGE', (0, 1))
        self.assertEqual(a[:2], b[:2])
        self.assertEqual(b[:2], c[:2])
        self.assertEqual(3, len({a[2], b[2], c[2]}))
        self.assertEqual(self.check('EDGE'), b)

    def test_no_dialog_for_safe_or_empty_targets(self):
        self.assertIsNone(self.check('VERT'))
        self.bm.edges[1].select = self.bm.verts[1].select = True
        self.bm.faces[0].select = True
        for kind in ('VERT', 'EDGE', 'FACE'):
            self.assertIsNone(self.check(kind))
        self.bm.verts[0].select = True
        self.assertIsNone(self.check('VERT', (0, 1, 2, 3)))

    def test_mixed_mode_uses_native_priority(self):
        self.bm.faces[3].select = True
        self.bm.verts[0].select = True
        self.assertEqual(scope.delete_kind((True, True, True)), 'FACE')
        self.assertEqual(scope.delete_kind((True, True, False)), 'EDGE')
        self.assertEqual(scope.delete_kind((True, False, False)), 'VERT')
        self.assertEqual(self.check('FACE')[:2], (1, 0))

    def test_visible_vertex_with_hidden_wire(self):
        first, second = self.bm.verts[1:]
        wire = self.bm.edges[-1]
        first.select = True
        first.link_edges = [self.bm.edges[1], wire]
        second.link_edges = [wire]
        self.assertEqual(self.check('VERT')[:2], (0, 1))
        second.select = True
        self.assertEqual(self.check('VERT')[:2], (0, 2))  # one loose vertex and one wire
        second.link_faces = [self.bm.faces[2]]
        self.assertEqual(self.check('VERT')[:2], (0, 1))

    def test_wire_target_stamp(self):
        first = self.bm.verts[1]
        first.select = True
        alternate = NS(select=False, link_faces=[], is_wire=True)
        self.bm.edges.append(alternate)
        first.link_edges = [alternate]
        before = self.check('VERT')
        first.link_edges = [self.bm.edges[-2]]
        after = self.check('VERT')
        self.assertIsNotNone(before)
        self.assertEqual(before[:2], after[:2])
        self.assertNotEqual(before[2], after[2])

    def test_loose_and_invalid_scope(self):
        for kind, seq in (('VERT', self.bm.verts), ('EDGE', self.bm.edges)):
            seq[-1].select = True
            self.assertEqual(self.check(kind)[:2], (0, 1))
        for invalid in ((-1,), (4,)):
            with self.assertRaises(ValueError):
                self.check('EDGE', invalid)


if __name__ == '__main__':
    unittest.main()
