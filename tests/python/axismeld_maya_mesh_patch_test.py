# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya-side owner proof and single-writer tests. No host or scene files."""
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'))
import maya_direct


MESH = dict(vertices=[[.01, 0, 0], [1, 0, 0], [0, 1, 0]], faces=[[0, 1, 2]],
            uvs=[dict(name='map1', data=[[.25, 0], [1, 0], [0, 1]])])


def request(*ids):
    # Submission order deliberately differs from authorized writer order.
    return dict(meshEdits=[list(ids)], nodes=[
        dict(id=uid, type='MESH', parent=None, mesh=deepcopy(MESH), changes=['vertices', 'uvs'])
        for uid in reversed(ids)])


class Graph:
    def __init__(self):
        self.nodes = {k: ('|' + k, 'MESH', '|' + k + '|Shape') for k in ('A', 'B', 'Copy')}
        self.owners = ['|A|Shape', '|B|Shape']
        self.shaders = {0: ['SG'], 1: ['SG']}
        self.uv = ([0, 1, 0], [0, 0, 1])
        self.fn = fn = Mock(numVertices=3, isFromReferencedFile=False)
        fn.getUVSetNames.return_value = ['map1']
        fn.getColorSetNames.return_value = []
        fn.isUVSetPerInstance.return_value = False
        fn.getVertices.return_value = ([3], [0, 1, 2])
        fn.getAssignedUVs.return_value = ([3], [0, 1, 2])
        fn.getUVs.side_effect = lambda name: deepcopy(self.uv)
        fn.setUVs.side_effect = self.write_uv
        fn.getPoints.side_effect = lambda: fn.setPoints.call_args.args[0]
        fn.getConnectedShaders.side_effect = lambda i: (self.shaders[i], [0])
        self.c = c = Mock()
        c.upAxis.return_value = 'z'
        c.nodeType.return_value = 'transform'
        c.listRelatives.side_effect = lambda path, **kwargs: [path + '|Shape']
        c.referenceQuery.return_value = False
        c.lockNode.return_value = [False]
        c.listConnections.return_value = []
        c.getAttr.return_value = False
        c.attributeQuery.return_value = False
        c.ls.side_effect = lambda path, **kwargs: [self.identity(path)]
        c.rename.return_value = 'NewB'
        om = NS(MFnMesh=lambda dag: fn, MPoint=lambda *xyz: xyz, MMatrix=tuple,
                MDagPath=NS(getAllPathsTo=lambda node: [self.dag(p) for p in self.owners]),
                MFnDependencyNode=lambda item: NS(uuid=lambda: NS(asString=lambda: item)))
        scene = self.scene = maya_direct._Scene(c, om, None)
        scene._objects = lambda: ({}, self.nodes)
        scene._dag = self.dag
        scene._instances = Mock(return_value=[])
        scene._transform = Mock()

    def identity(self, path):
        if path in self.owners:
            return 'shared-uuid'
        return '|B' if path == '|NewB' else path

    def dag(self, path):
        return NS(node=lambda: self.identity(path), fullPathName=lambda: path,
                  isInstanced=lambda: path in self.owners, instanceNumber=lambda: self.owners.index(path))

    def write_uv(self, u, v, name):
        self.uv = (u, v)


class MayaMeshPatchTest(unittest.TestCase):
    def test_shared_write_once_with_independent_transform_and_name(self):
        g = Graph()
        data = request('A', 'B')
        b = data['nodes'][0]
        b.update(name='NewB', changes=['name', 'matrix', 'vertices', 'uvs'])
        g.scene.patch(data)
        g.fn.setPoints.assert_called_once_with([(1., 0., 0.), (100., 0., 0.), (0., 100., 0.)])
        g.fn.syncObject.assert_called_once_with()
        g.fn.setUVs.assert_called_once_with([.25, 1, 0], [0, 0, 1], 'map1')
        g.scene._transform.assert_called_once_with('|B', b, None, patch=True)
        g.c.rename.assert_called_once_with('|B', 'NewB', ignoreShape=True)
        g.nodes['B'] = ('|NewB', 'MESH', '|NewB|Shape')
        g.owners[1] = '|NewB|Shape'
        g.scene.verify_meshes(g.nodes)
        g.shaders[0] = ['Different']
        with self.assertRaisesRegex(RuntimeError, 'materials'):
            g.scene.verify_meshes(g.nodes)
        g.shaders[0] = ['SG']
        g.fn.getVertices.return_value = ([3], [2, 1, 0])
        with self.assertRaisesRegex(ValueError, 'topology'):
            g.scene.verify_meshes(g.nodes)
        g.fn.getVertices.return_value = ([3], [0, 1, 2])
        g.uv[0][0] = 0
        with self.assertRaisesRegex(RuntimeError, 'UV mismatch'):
            g.scene.verify_meshes(g.nodes)

    def reject(self, g, data):
        with self.assertRaises(ValueError):
            g.scene.patch(data)
        g.fn.setPoints.assert_not_called()
        g.fn.setUVs.assert_not_called()
        g.scene._transform.assert_not_called()
        g.c.rename.assert_not_called()

    def test_proof_required_even_with_identical_geometry(self):
        data = request('A', 'B')
        self.reject(Graph(), dict(nodes=data['nodes']))
        self.reject(Graph(), request('A', 'Copy'))
        self.reject(Graph(), request('A', 'B', 'Copy'))
        g = Graph()
        g.owners.append('|Omitted|Shape')
        self.reject(g, data)
        g = Graph()
        g.owners[1] = '|Other|Shape'
        self.reject(g, data)
        with self.assertRaises(ValueError):
            Graph().scene.create(data)

    def test_protected_or_mismatched_native_owners(self):
        for reason in ('locked', 'reference', 'lockPlug', 'history', 'tweak', 'perUV', 'shading', 'extra', 'faces'):
            with self.subTest(reason=reason):
                g = Graph()
                if reason == 'locked':
                    g.c.lockNode.side_effect = lambda path, **kw: [path == '|B|Shape']
                elif reason == 'reference':
                    g.c.referenceQuery.side_effect = lambda path, **kw: path == '|A'
                elif reason == 'lockPlug':
                    g.c.getAttr.side_effect = lambda plug, **kw: plug.endswith('.uvSet')
                elif reason in ('history', 'tweak'):
                    attr = '.inMesh' if reason == 'history' else '.pnts'
                    g.c.listConnections.side_effect = lambda plug, **kw: ['driver'] if plug.endswith(attr) else []
                elif reason == 'perUV':
                    g.fn.isUVSetPerInstance.return_value = True
                elif reason == 'shading':
                    g.shaders[1] = ['OtherSG']
                elif reason == 'extra':
                    g.c.listRelatives.side_effect = lambda path, **kw: [path + '|Shape', path + '|Other']
                else:
                    g.fn.getVertices.return_value = ([3], [1, 0, 2])
                self.reject(g, request('A', 'B'))

    def test_single_transform_is_still_independent(self):
        g = Graph()
        node = dict(id='A', type='MESH', parent=None, changes=['matrix'])
        g.scene.patch(dict(nodes=[node]))
        g.scene._transform.assert_called_once_with('|A', node, None, patch=True)
        g.fn.setPoints.assert_not_called()
        g.fn.setUVs.assert_not_called()


if __name__ == '__main__':
    unittest.main()
