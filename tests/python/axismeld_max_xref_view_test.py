# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only Scene XRef snapshots. No Max installation is required."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import axismeld_max_reference_test as refs


class Point:
    def __init__(self, x, y=0, z=0):
        self.x, self.y, self.z = x, y, z

    def __mul__(self, tm):
        return Point(self.x + tm.row4.x, self.y, self.z)


class Transform:
    row1, row2, row3 = Point(1), Point(0, 1), Point(0, 0, 1)

    def __init__(self, x):
        self.row4 = Point(x)

    def __mul__(self, other):
        return Transform(self.row4.x + other.row4.x)


def panel(x):
    return NS(name='Panel', kind='Editable_Poly', baseObject=NS(kind='Editable_Poly'),
              category='GeometryClass', children=[], isHidden=False, isAnimated=True,
              modifiers=[], transform=Transform(x), objectTransform=Transform(x + 1),
              material=NS(name='Paint', kind='Standard', anim=12, diffuse=NS(r=255, g=0, b=0)))


class XRefView(unittest.TestCase):
    def setUp(self):
        base = refs.References()
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.base = base
        self.rt = rt = base.rt
        rt.objects = rt.geometry = []
        rt.objXRefMgr.recordCount = 0
        rt.isSceneXrefNode = lambda n: n not in rt.objects
        rt.superClassOf = lambda node: node.category
        rt.inverse = lambda tm: Transform(-tm.row4.x)
        rt.dot = lambda a, b: a.x*b.x + a.y*b.y + a.z*b.z
        rt.point3 = Point
        rt.normalize = lambda p: p
        rt.polyOp = NS(getNumFaces=lambda obj: 1, getNumVerts=lambda obj: 4,
                       getVert=lambda obj, i: Point(i), getFaceVerts=lambda obj, i: [1, 2, 4, 3],
                       getNumMaps=lambda obj: 2, getMapSupport=lambda *a: True,
                       getNumMapVerts=lambda *a: 4, getMapVert=lambda obj, c, v: Point(v, v),
                       getMapFace=lambda *a: [1, 4, 3, 2], getFaceMatID=lambda obj, i: 1)
        self.scenes = [base.scene]
        rt.xrefs.getXRefFileCount = lambda root=None: len(self.scenes) if root is None else 0
        rt.xrefs.getXRefFile = lambda i: self.scenes[i-1]
        self.root = NS(name='Pivot', children=[panel(130)], transform=Transform(100), parent=NS(),
                       category='Helper', kind='Dummy', isHidden=False, isAnimated=True)
        base.scene.tree.children = [self.root]
        self.mod = refs.worker(rt)
        self.mod._shared_nodes = lambda: []
        self.mod.named_sets.read = Mock(return_value=[])
        self.mod._normal_modifier = Mock(side_effect=AssertionError('Mutated XRef'))
        self.corners = Mock(return_value=[Point(0, 1)] * 4)

    def read(self):
        with patch.dict(sys.modules, max_corner_normals=NS(read=self.corners)):
            report = self.mod.run(dict(self.base.job, mode='READ'))
        self.mod.named_sets.read.assert_called_once_with(self.rt, self.rt.objects, unittest.mock.ANY)
        self.rt.saveMaxFile.assert_not_called()
        self.mod._normal_modifier.assert_not_called()
        wire = json.loads(self.base.payload.read_text(encoding='utf8'))
        self.assertEqual(report['objects'], len(wire['nodes']))
        self.assertEqual(report['meshes'], sum(n['type'] == 'MESH' for n in wire['nodes']))
        return wire, ' '.join(report['warnings'])

    def test_external_only(self):
        with patch.object(refs.native_references, '_digest_file',
                          wraps=refs.native_references._digest_file) as digest:
            wire, notes = self.read()
        digest.assert_called_once()
        self.assertIn('static', notes)
        root, part = wire['nodes']
        self.assertEqual([root['id'], part['id']], ['max-xref:1:1', 'max-xref:1:2'])
        self.assertIsNone(root['parent'])
        self.assertEqual(part['parent'], root['id'])
        self.assertEqual((root['matrix'][12], part['matrix'][12]), (1, .3))
        self.assertFalse(root['samples'] or part['samples'])
        mesh = part['mesh']
        self.corners.assert_called_once_with(self.rt, self.root.children[0], [[0, 1, 3, 2]])
        self.assertEqual(mesh['vertices'][0], [.02, 0, 0])
        self.assertEqual(mesh['normals'], [[0, 1, 0]] * 4)
        self.assertEqual(mesh['uvs'][0]['data'], [[v, v] for v in (1, 4, 3, 2)])
        self.assertEqual(mesh['material_indices'], [0])
        self.assertEqual(wire['materials']['Paint']['color'], [1, 0, 0, 1])

    def test_duplicate_trees_and_local_names(self):
        self.scenes.append(self.base.scene)
        local = NS(name='Panel', handle=1, parent=None, transform=Transform(50), isAnimated=False,
                   category='Helper', kind='Dummy')
        self.rt.objects = [local]
        self.corners.side_effect = ValueError('Cannot map')
        wire, notes = self.read()
        self.assertIn('recalculated', notes)
        self.assertEqual([n['id'] for n in wire['nodes']],
                         ['1', 'max-xref:1:1', 'max-xref:1:2', 'max-xref:2:1', 'max-xref:2:2'])
        self.assertEqual(wire['nodes'][-1]['parent'], 'max-xref:2:1')
        self.assertEqual(wire['nodes'][-1]['mesh']['normals'], [])

    def test_hidden_unverified_and_good(self):
        self.scenes.extend([NS(**dict(vars(self.base.scene), hidden=True)),
                            NS(**dict(vars(self.base.scene), filename='missing.max'))])
        wire, notes = self.read()
        self.assertIn('hidden', notes)
        self.assertIn('unverified', notes)
        self.assertFalse(wire['referenceStamp']['verified'])
        self.assertEqual(len(wire['nodes']), 2)
        self.assertEqual(self.corners.call_count, 1)

    def test_late_failure_discards_tree_and_materials(self):
        bad = panel(50)
        bad.name = 'Broken'
        bad.material.diffuse.r = float('nan')
        bad.material.name = 'Discard'
        self.root.children[0].children = [bad]
        pivot = NS(**dict(vars(self.root), children=[]))
        self.scenes.append(NS(**dict(vars(self.base.scene), tree=NS(children=[pivot]))))
        wire, notes = self.read()
        self.assertIn('incomplete', notes)
        self.assertEqual(self.corners.call_count, 2)
        self.assertEqual([n['id'] for n in wire['nodes']], ['max-xref:2:1'])
        self.assertEqual(wire['materials'], {})


if __name__ == '__main__':
    unittest.main()
