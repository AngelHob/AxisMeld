# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-side ownership, preflight and one-write checks. Wire validation is tested separately."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesh_patches
from axismeld_max_instances_test import Host, record, worker


class MeshEditTest(unittest.TestCase):
    def setUp(self):
        rt = self.rt = Host()
        base = object()
        self.a, self.b, self.copy = rt.node(10, base), rt.node(20, base), rt.node(30, object())
        for n in rt.nodes:
            n.objectOffsetPos = NS(x=0, y=0, z=0)
            n.objectOffsetRot = NS(x=0, y=0, z=0, w=1)
            n.objectOffsetScale = NS(x=1, y=1, z=1)
        self.b.parent = self.a
        rt.instanceMgr = NS(getInstances=Mock(return_value=(2, [self.b, self.a])))
        rt.execute = lambda text: lambda node: True
        rt.getTransformLockFlags = lambda n: NS(numberSet=0)
        rt.polyOp = NS(getNumVerts=lambda base: 3, getNumFaces=lambda base: 1,
                       getFaceVerts=lambda base, i: [1, 2, 3], getNumMaps=lambda base: 2,
                       getMapSupport=lambda base, i: True, getNumMapVerts=lambda base, i: 3)
        self.api = worker(rt)
        self.api._patch_mesh = Mock()
        self.api._position_axes = Mock()
        self.api._set_matrix = Mock()
        self.validator = self.enterContext(patch.object(mesh_patches, 'validate', wraps=mesh_patches.validate))

    def plan(self, ids=(20, 10)):
        rows = [dict(record(i), changes=['vertices', 'uvs']) for i in ids]
        for row in rows:
            if row['id'] == '10':
                row.update(name='Parent', changes=['name', 'vertices', 'uvs'])
            if row['id'] == '20':
                row.update(parent='10', changes=['matrix', 'vertices', 'uvs'])
        return dict(nodes=rows, meshEdits=[[str(i) for i in ids]])

    def reject(self, data):
        with self.assertRaises(ValueError):
            self.api._apply(data, True, set())
        self.api._patch_mesh.assert_not_called()
        self.api._set_matrix.assert_not_called()
        self.assertEqual(self.a.name, 'Same')

    def test_one_mesh_write_and_independent_node_changes(self):
        data = self.plan()
        records, _, mapping = self.api._apply(data, True, set())
        self.validator.assert_called_once_with(data, patch=True)
        self.api._patch_mesh.assert_called_once()
        self.assertIs(self.api._patch_mesh.call_args.args[0], self.b)
        self.assertEqual(self.a.name, 'Parent')
        self.api._set_matrix.assert_called_once_with(self.b, [20], .01)
        self.assertEqual(self.copy.name, 'Same')
        self.assertIsNot(self.copy.baseObject, self.a.baseObject)
        # Reopening can retain node handles and the base yet lose true instancing.
        self.a.reference = True
        with self.assertRaises(ValueError):
            self.api._check_mesh_edits(data, mapping, records, self.api._shared_nodes())

    def test_no_implicit_authority(self):
        request = self.plan()
        del request['meshEdits']
        self.reject(request)
        self.rt.instanceMgr.getInstances.return_value = (1, [self.a])
        self.reject(dict(nodes=request['nodes'][1:]))
        self.api._apply(dict(nodes=[dict(record(10), name='Renamed', changes=['name'])]), True, set())
        self.validator.assert_not_called()
        self.assertEqual(self.a.name, 'Renamed')
        self.api._patch_mesh.assert_not_called()

    def test_inconsistent_payload_rejected_before_native_access(self):
        for changes in (['uvs'], ['vertices', 'uvs', 'materials'], ['vertices', 'uvs', 'samples']):
            data = self.plan()
            data['nodes'][1]['changes'] = changes
            self.reject(data)
        data = self.plan()
        data['nodes'][1]['mesh']['vertices'][0][0] += 1
        self.reject(data)
        self.rt.instanceMgr.getInstances.assert_not_called()

    def test_all_owners_and_only_owners(self):
        self.reject(self.plan((10, 30)))
        self.reject(self.plan((10, 20, 30)))
        self.rt.instanceMgr.getInstances.return_value = (2, [self.a, self.copy])
        self.reject(self.plan())
        self.rt.instanceMgr.getInstances.return_value = (2, [self.a, self.b])
        self.rt.node(40, self.a.baseObject)
        self.reject(self.plan())

    def test_member_state_checked_before_rename(self):
        for key, value in [('reference', True), ('xref', True), ('isAnimated', True),
                           ('modifiers', ['Bend']), ('material', object())]:
            with self.subTest(key=key), patch.object(self.a, key, value):
                self.reject(self.plan())
        for attr in ('objectOffsetPos', 'objectOffsetRot', 'objectOffsetScale'):
            with self.subTest(attr=attr), patch.object(getattr(self.a, attr), 'y', .25):
                self.reject(self.plan())
        with patch.object(self.rt, 'classOf', return_value='Editable_Mesh'):
            self.reject(self.plan())
        with patch.object(self.rt.polyOp, 'getFaceVerts', return_value=[1, 3, 2]):
            self.reject(self.plan())
        with patch.object(self.rt.polyOp, 'getNumMaps', return_value=1):
            self.reject(self.plan())


if __name__ == '__main__':
    unittest.main()
