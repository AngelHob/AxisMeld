# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-space sampling, face trims and event cache limits, without a GPU or kernel."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import surface_isoparms as iso


class Body(dict):
    type = 'MESH'
    data = NS(session_uid=10)
    session_uid = 9

    def __init__(self, count=1):
        super().__init__(nproto_brep='body', nproto_rev=3)
        self.count = count

    def face_count(self):
        return self.count

    def faces(self):
        return [NS(surface=lambda: 'surface', uv_domain=lambda: ((-4, 10), (4, 14)))] * self.count


class SurfaceTest(unittest.TestCase):
    def setUp(self):
        self.requests = []

        def runs(face, surf, fixed, low, high, along_u, samples):
            self.requests.append((fixed, low, high, along_u, samples))
            return [[(0, 0, 0), (1, 0, 0)], [(3, 0, 0), (4, 0, 0)]]

        self.pkg = NS(store=NS(get_brep=lambda obj: obj), draw=NS(_iso_runs=runs))
        self.addCleanup(iso._warned.clear)
        self.addCleanup(iso._bodies.clear)
        self.addCleanup(iso._settle_until.clear)

    @patch.object(iso.cad_hotbox, 'valid_body', return_value=True)
    def test_sparse_sampling_respects_trimmed_runs(self, valid):
        lines = iso._segments(self.pkg, Body())
        self.assertEqual(self.requests[::2], [(u, 10, 14, False, 48) for u in (-2, 0, 2)])
        self.assertEqual(self.requests[1::2], [(v, -4, 4, True, 48) for v in (11, 12, 13)])
        self.assertEqual(len(lines), 24)
        self.assertEqual([(a[0], b[0]) for a, b in zip(lines[::2], lines[1::2])], [(0, 1), (3, 4)] * 6)

    @patch.object(iso.cad_hotbox, 'valid_body', return_value=False)
    def test_plain_mesh_and_converted_objects_have_no_lines(self, valid):
        obj = Body()
        self.assertFalse(iso._segments(self.pkg, obj))
        self.assertFalse(self.requests)
        iso._track(obj)
        obj.pop('nproto_brep')
        iso._track(obj)
        self.assertFalse(iso._bodies)

    @patch.object(iso.cad_hotbox, 'valid_body', return_value=True)
    def test_budgets(self, valid):
        self.assertFalse(iso._segments(self.pkg, Body(iso._MAX_FACES + 1)))
        self.assertFalse(self.requests)
        with patch.object(iso, '_MAX_VERTS', 10):
            self.assertEqual(len(iso._segments(self.pkg, Body(8))), 10)
        with patch.object(iso, '_MAX_BODIES', 3):
            for uid in range(200):
                obj = Body()
                obj.session_uid = uid
                iso._track(obj)
            self.assertEqual(len(iso._bodies), 3)

    def test_failed_batch_warns_once_across_revisions_and_can_recover(self):
        obj = Body()
        obj.users, obj.mode, obj.display_type, obj.modifiers = 1, 'OBJECT', 'SOLID', ()
        obj.visible_get = lambda **kw: True
        self.pkg.store.waits = lambda obj: False
        ctx = NS(space_data=NS(), view_layer=NS(), region=NS(width=100, height=100))
        modules = {'gpu': Mock(), 'gpu_extras.batch': NS(batch_for_shader=Mock())}
        with patch.dict(sys.modules, modules), patch.object(iso, '_segments') as sample:
            sample.side_effect = [RuntimeError('invalid trim'), RuntimeError('invalid trim'), []]
            with self.assertLogs(iso.__name__, level='WARNING') as logs:
                for _ in range(3):
                    obj['nproto_rev'] += 1
                    iso._track(obj)
                    iso._settle_until.clear()
                    for _ in range(2):
                        iso._draw(ctx, self.pkg, Mock())
                        self.assertIs(iso._bodies[obj.session_uid][2], False)
            self.assertEqual(sample.call_count, 3)
            self.assertEqual(len(logs.output), 1)
            self.assertIn('sampling failed on object UID 9 (RuntimeError): invalid trim', logs.output[0])

    def test_native_layout_skips_cached_cad_batches(self):
        iso._track(Body())
        cached = iso._bodies.copy()
        ui = NS(is_maya_panel=Mock(return_value=False))
        ctx = NS()
        modules = {'bl_ui.space_axismeld_layout': ui}
        with patch.dict(sys.modules, modules), patch.object(iso.cad_hotbox, 'kernel') as pkg:
            iso.draw(ctx)
            ui.is_maya_panel.assert_called_once_with(ctx)
            pkg.assert_not_called()
        self.assertEqual(iso._bodies, cached)

    def test_transform_reuses_cache_but_geometry_and_revision_invalidate(self):
        obj = Body()
        iso._track(obj)
        entry = iso._bodies[obj.session_uid]
        iso._bodies[obj.session_uid] = (*entry[:2], 'batch')
        iso._track(obj)
        self.assertEqual(iso._bodies[obj.session_uid][2], 'batch')
        iso._track(obj, geometry=True)
        self.assertIsNone(iso._bodies[obj.session_uid][2])
        iso._bodies[obj.session_uid] = (*entry[:2], 'batch')
        obj['nproto_rev'] += 1
        iso._track(obj)
        self.assertIsNone(iso._bodies[obj.session_uid][2])


if __name__ == '__main__':
    unittest.main()
