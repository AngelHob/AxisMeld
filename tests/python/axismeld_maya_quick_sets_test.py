# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify the standalone Maya adapter without importing a host."""
from pathlib import Path
import sys

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'))
import maya_quick_sets as q


class Mesh:
    numVertices = 4
    numEdges = 4
    faces = [0, 1, 2, 3]
    edges = [(1, 2), (2, 3), (3, 0), (0, 1)]

    def getVertices(self):
        return [4], self.faces

    def getEdgeVertices(self, index):
        return self.edges[index]


class Members:
    def __init__(self, data):
        self.data = data

    def length(self):
        return len({x[0] for x in self.data})


class Iterator:
    kDagSelectionItem = 3

    def __init__(self, members):
        self.data = members.data
        self.i = 0

    def isDone(self):
        return self.i >= len(self.data)

    def next(self):
        self.i += 1

    def itemType(self):
        return 0 if self.data[self.i][1] in {'nested', 'plug'} else self.kDagSelectionItem

    def getComponent(self):
        path, domain, items = self.data[self.i]
        return NS(fullPathName=lambda: path), NS(isNull=lambda: domain is None, apiType=lambda: domain,
                                                isComplete=False, getElements=lambda: items)


class Check(unittest.TestCase):
    def setUp(self):
        self.mesh = Mesh()
        self.nodes = {'source': ('|X', 'MESH', '|X|Shape')}
        self.data = {'Quick': [('|X|Shape', 'edge', [2])],
                     'Obj': [('|X', None, [])], 'Ordinary': [], 'Default': []}
        self.c = c = Mock()

        def ls(*args, **kwargs):
            if kwargs.get('defaultNodes'):
                return ['Default']
            if kwargs.get('uuid'):
                return ['uuid:' + args[0]]
            self.assertEqual(kwargs['exactType'], 'objectSet')
            return list(self.data)

        self.writes = []

        def sets(*args, **kwargs):
            if kwargs.get('query'):
                return 'gObjectSet' if args[0] == 'Ordinary' else 'gCharacterSet'
            self.writes.append((args, kwargs))
            if 'clear' in kwargs:
                self.data[kwargs['clear']] = []
            elif 'addElement' in kwargs:
                self.assertEqual(args[0], ['|X|Shape.e[3]'])
                self.data[kwargs['addElement']] = [('|X|Shape', 'edge', [3])]
            else:
                self.data[kwargs['name']] = []
                return kwargs['name']

        c.ls.side_effect = ls
        c.sets.side_effect = sets
        c.objExists.side_effect = self.data.__contains__
        c.listRelatives.return_value = ['|X|Shape']
        c.nodeType.return_value = 'transform'
        c.getAttr.return_value = False
        c.attributeQuery.return_value = False
        c.referenceQuery.return_value = False
        c.lockNode.return_value = [False]
        c.listConnections.return_value = []
        om = Mock()
        om.MItSelectionList = Iterator
        om.MFn = NS(kMeshVertComponent='vtx', kMeshEdgeComponent='edge', kMeshPolygonComponent='face')
        select = om.MSelectionList.return_value
        select.getDependNode.side_effect = lambda i: select.add.call_args.args[0]
        om.MFnSet.side_effect = lambda node: NS(getMembers=lambda flat: Members(self.data[node]))
        om.MFnSingleIndexedComponent.side_effect = lambda x: x
        om.MFnMesh.return_value = self.mesh
        self.scene = NS(c=c, om=om, warnings=set(), _editable=Mock(),
                        _dag=lambda path: NS(isInstanced=lambda: False))
        self.row = dict(id='source', domain='EDGE', items=[[0, 1]])
        self.group = dict(name='Added', id='', members=[self.row])
        self.proof = dict(total=4, faces=[[1, 2, 3, 0]])

    def read(self):
        data = {}
        q.read(self.scene, self.nodes, data)
        return data

    def write(self, *groups):
        return q.write(self.scene, self.nodes, dict(quickSetsVersion=1, quickSets=list(groups),
                                                  quickSetMeshes={'source': self.proof}), patch=True)

    def test_domains_in_single_index(self):
        self.data['Quick'] += [('|X|Shape', 'vtx', [2]), ('|X|Shape', 'face', [0])]
        self.assertEqual(Members(self.data['Quick']).length(), 1)
        rows = self.read()['quickSets'][0]['members']
        self.assertEqual([(r['domain'], r['items']) for r in rows],
                         [('EDGE', [[0, 3]]), ('FACE', [0]), ('POINT', [2])])

    def test_filter(self):
        result = self.read()
        self.assertEqual([g['name'] for g in result['quickSets']], ['Quick', 'Obj'])
        self.assertEqual(result['quickSets'][0]['members'][0]['items'], [[0, 3]])
        self.assertFalse(result['quickSetWarnings'])

    def test_all_or_nothing(self):
        for extra in [('|X', 'plug', []), ('|X', 'nested', []), ('|X|Shape', 'uv', [0]),
                      ('|X', None, []), ('|X|Shape', None, []), ('|Y', None, [])]:
            self.data['Mixed'] = self.data['Quick'] + [extra]
            self.assertEqual(self.read()['quickSetWarnings'][0]['name'], 'Mixed')

    def test_patch(self):
        old = self.read()['quickSets'][0]
        old['members'] = [self.row]
        checks = self.write(old)
        self.assertEqual(self.data['Obj'], [('|X', None, [])])
        self.assertEqual(len(self.writes), 2)
        self.data['Quick'] = [('|X|Shape', 'edge', [1])]
        with self.assertRaisesRegex(q.Unsupported, 'SET_CHANGED'):
            q.verify(self.scene, self.nodes, checks)

    def test_add(self):
        checks = self.write(self.group)
        self.assertEqual(list(checks), ['uuid:Added'])
        self.assertEqual(self.data['Quick'], [('|X|Shape', 'edge', [2])])

    def test_noop(self):
        self.write(*self.read()['quickSets'])
        self.assertFalse(self.writes)

    def test_identity(self):
        old = self.read()['quickSets'][0]
        for field in ('id', 'sourceName', 'sourceHash'):
            with self.assertRaises(q.Unsupported):
                self.write(self.group, dict(old, **{field: 'spoof'}))
        self.c.lockNode.return_value = [True]
        with self.assertRaises(q.Unsupported):
            self.write(old)
        self.assertFalse(self.writes)

    def test_invalid(self):
        for domain, items in [('EDGE', [[1, 0]]), ('EDGE', [[0, 2]]), ('EDGE', [[0, True]]),
                              ('POINT', [2, 2]), ('FACE', [1]), ('POINT', [-1]), ('OBJECT', [0]),
                              ('FACE', [0.0]), ('POINT', [2, 1]), ('UV', [1]), ('POINT', [])]:
            with self.assertRaises(q.Unsupported):
                self.write(dict(self.group, members=[dict(self.row, domain=domain, items=items)]))
        self.assertFalse(self.writes)

    def test_topology(self):
        for ids in [[0, 3, 2, 1], [0, 1, 2, 2], [0, 1, 3, 2], [False, 1, 2, 3]]:
            self.proof['faces'] = [ids]
            with self.assertRaises(q.Unsupported):
                self.write(self.group)
        self.assertFalse(self.writes)

    def test_names(self):
        for name in ('Quick', 'Ordinary', ' ', ' a', 'a' * 81):
            with self.assertRaises(q.Unsupported):
                self.write(dict(self.group, name=name))
        self.assertFalse(self.writes)
        for label in ('中文', '*', 'cmd;evil()', 'a:b', 'a|b'):
            self.assertRegex(q._native(label), '^AxisQuick_[a-f0-9]{32}$')

    def test_foreign_field(self):
        old = self.read()['quickSets'][0]
        self.c.attributeQuery.return_value = True
        with self.assertRaisesRegex(q.Unsupported, 'NAME_CONFLICT'):
            self.write(dict(old, name='Renamed'))
        self.c.deleteAttr.assert_not_called()
        self.assertFalse(self.writes)

    def test_proof_scope(self):
        data = dict(quickSets=[self.group], nodes=[
            dict(id='elsewhere', type='MESH'),
            dict(id='source', type='MESH', mesh=dict(vertices=[None]*4, faces=self.proof['faces']))])
        self.assertEqual(set(q._proofs(data, False)), {'source'})
        self.assertFalse(q._proofs(dict(data, quickSetMeshes={'elsewhere': {}}), True))
        self.data['Unrelated' * 12] = []
        self.write(self.group)

    def test_duplicate_identity(self):
        old = self.read()['quickSets'][0]
        with self.assertRaises(q.Unsupported):
            self.write(old, dict(old, name='New'))
        self.assertFalse(self.writes)

    def test_shared_shape_keeps_unique_transform_only(self):
        self.scene._dag = lambda path: NS(isInstanced=lambda: path == '|X|Shape')
        self.data['ShapeOnly'] = [('|X|Shape', None, [])]
        data = self.read()
        self.assertEqual([group['name'] for group in data['quickSets']], ['Obj'])
        self.assertEqual(data['quickSets'][0]['members'], [dict(id='source', domain='OBJECT', items=[])])
        self.assertEqual({w['name']: w['reason'] for w in data['quickSetWarnings']},
                         {'Quick': 'INSTANCE', 'ShapeOnly': 'SHAPE_OBJECT'})
        graph = q._Graph(self.scene, self.nodes)
        self.assertEqual(graph.resolve(data['quickSets'][0]['members'], {}), ['|X'])
        # Resolving the transform above must not cache permission to edit shared mesh data.
        with self.assertRaisesRegex(q.Unsupported, 'INSTANCE'):
            graph.resolve([self.row], {'source': self.proof})
        self.assertFalse(self.writes)

    def test_instance(self):
        self.scene._dag = lambda name: NS(isInstanced=lambda: True)
        self.assertEqual(len(self.read()['quickSetWarnings']), 2)
        with self.assertRaises(q.Unsupported):
            self.write(self.group)


if __name__ == '__main__':
    unittest.main()
