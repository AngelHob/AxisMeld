# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check Max instance decisions without importing Autodesk or starting a host."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_max_read_test import Runtime, worker


def record(uid):
    mesh = dict(vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], faces=[[0, 1, 2]],
                normals=[[0, 0, 1]] * 3, uvs=[dict(name='UVMap1', data=[[0, 0], [1, 0], [0, 1]])],
                materials=['red'], material_indices=[0])
    return dict(id=str(uid), name='Same', type='MESH', parent=None, matrix=[uid], mesh=mesh)


class Host(Runtime):
    def __init__(self):
        super().__init__('none')
        self.nodes = []
        self.material = object()
        self.XRefObject = object()

    def node(self, handle, base):
        node = NS(handle=handle, name='Same', modifiers=[], baseObject=base, material=self.material,
                  isAnimated=False, xref=False, parent=None, reference=False)
        self.nodes.append(node)
        return node

    @property
    def objects(self):
        return self.nodes

    def superClassOf(self, node):
        return 'GeometryClass'

    def classOf(self, value):
        return 'Editable_Poly'

    def getHandleByAnim(self, value):
        return id(value)

    def isSceneXrefNode(self, node):
        return node.xref

    def isKindOf(self, node, cls):
        return False

    def areNodesInstances(self, a, b):
        # Deliberately asymmetric negative: the reversed query can disprove a group.
        return a.baseObject is b.baseObject and not a.reference

    def instance(self, node):
        return self.node(len(self.nodes) + 1, node.baseObject)


class MaxMeshInstances(unittest.TestCase):
    def setUp(self):
        self.rt = Host()
        self.api = worker(self.rt)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def read(self, records, case='transfer'):
        shared = self.api._shared_nodes()
        warnings = set()
        output = self.folder / (case + '.json')
        with patch.object(self.api, '_read_node', side_effect=lambda n, *_: records[n.handle]):
            subobjects = NS(read=Mock(return_value=[]))
            with patch.dict(sys.modules, max_subobject_sets=subobjects):
                self.api._read(list(reversed(self.rt.nodes)), output, warnings, shared=shared)
            subobjects.read.assert_called_once()
        self.assertNotIn('maxComponentSets', json.loads(output.read_text(encoding='utf8')))
        data = json.loads(output.read_text(encoding='utf8'))
        self.assertEqual(data['nodes'], list(reversed(list(records.values()))))
        return data, warnings

    def test_instance_and_unrelated_copy(self):
        base = object()
        self.rt.node(2, base)
        self.rt.node(10, base)
        self.rt.node(20, object())
        data, warnings = self.read({i: record(i) for i in (2, 10, 20)})
        self.assertEqual(len(data['meshInstances']), 1)
        self.assertEqual(sorted(data['meshInstances'][0]), ['10', '2'])
        self.assertFalse(warnings)

    def test_expand_entire_base_group(self):
        base = object()
        self.rt.node(1, base)
        self.rt.node(2, base)
        last = self.rt.node(3, base)
        for issue in ('material', 'xref', 'stack', 'reference', 'uvs', 'normals', 'materials', 'faces'):
            with self.subTest(issue=issue):
                rows = {i: record(i) for i in (1, 2, 3)}
                last.material = object() if issue == 'material' else self.rt.material
                last.xref = issue == 'xref'
                last.modifiers = [object()] if issue == 'stack' else []
                last.reference = issue == 'reference'
                if issue in rows[3]['mesh']:
                    rows[3]['mesh'][issue] = []
                data, warnings = self.read(rows, issue)
                self.assertNotIn('meshInstances', data)
                self.assertTrue(any('Instances expanded' in m for m in warnings))

    def test_reject_bad_plan_before_creating_nodes(self):
        for groups in [[['1', '2'], ['2', '3']], [['1', '9']], [['1']], [['1', '3']]]:
            with self.subTest(groups=groups):
                rows = [record(i) for i in (1, 2, 3)]
                rows[2]['mesh']['material_indices'] = [1]
                with patch.object(self.api, '_create') as build, self.assertRaises(ValueError):
                    self.api._apply(dict(nodes=rows, meshInstances=groups), False, set())
                build.assert_not_called()

    def test_create_reverse_order_and_parent(self):
        a, b, c = (record(i) for i in (10, 20, 30))
        b['parent'] = a['id']
        scene = dict(nodes=[b, c, a], meshInstances=[['10', '20']], fps=30, start=0, end=1)
        self.rt.interval = lambda l, r: (l, r)

        def create(row, *_):
            return self.rt.node(len(self.rt.nodes) + 1, object())

        with patch.object(self.api, '_create', side_effect=create) as build, \
                patch.object(self.api, '_set_matrix', side_effect=lambda n, m, _: setattr(n, 'matrix', m)):
            _, _, nodes = self.api._apply(scene, False, set())
        self.assertEqual(build.call_count, 2)
        self.assertIs(nodes['20'].parent, nodes['10'])
        self.assertIs(nodes['20'].baseObject, nodes['10'].baseObject)
        self.assertIsNot(nodes['30'].baseObject, nodes['10'].baseObject)
        self.assertEqual([nodes[k].matrix for k in ('10', '20', '30')], [[10], [20], [30]])
        expected = [tuple(sorted(nodes[k].handle for k in ('10', '20')))]
        self.api._verify_instances(expected)
        nodes['20'].reference = True
        with self.assertRaises(RuntimeError):
            self.api._verify_instances(expected)
        nodes['20'].reference = False
        nodes['20'].baseObject = object()
        with self.assertRaises(RuntimeError):
            self.api._verify_instances(expected)


if __name__ == '__main__':
    unittest.main()
