# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Without Maya, exercise the PATCH-only native component bookmark guard."""

import argparse
from contextlib import nullcontext
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).parent)
    fixtures = parser.parse_args().fixtures.resolve(strict=True)
else:
    fixtures = Path(__file__).resolve().parent

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'))
import maya_quick_sets as adapter
sys.path.insert(0, str(fixtures))
import axismeld_maya_isolate_sets_test as base
sys.path.insert(0, str(Path(adapter.__file__).parent))
import maya_direct as direct

assert Path(direct.__file__).parent == Path(adapter.__file__).parent and direct.quick is adapter


class Dag:
    def __init__(self, path, chain=()):
        self.path = path
        self.chain = list(chain)

    def fullPathName(self):
        return self.path

    def length(self):
        return len(self.chain)

    def pop(self):
        self.chain.pop()

    def node(self):
        return self.chain[-1]


class Iterator(base.Iterator):
    def itemType(self):
        return -1 if self.rows[self.i] is None else self.kDagSelectionItem

    def getComponent(self):
        row = self.rows[self.i]
        if isinstance(row, str):
            return Dag(row, [row]), NS(isNull=lambda: True)
        path, chain, kind, indices = row
        return Dag(path, chain), NS(isNull=lambda: False, apiType=lambda: kind,
                                    isComplete=isinstance(indices, int), getElements=lambda: indices,
                                    getCompleteData=lambda: indices)


def component(kind=3, indices=(7,), parent='transform'):
    return ('|Patch|PatchShape', ('root', parent, 'shape'), kind, indices)


class Guard(unittest.TestCase):
    def setUp(self):
        self.c = base.Commands()
        self.c.add('Mixed', base.BOOKMARK, ['|A', component(), component(2, (4, 7)), component(1, (1, 3))])
        self.c.add('OnlyFaces', base.BOOKMARK, [component(3, (6, 7, 11, 12))])
        self.c.add('Empty', base.BOOKMARK, [])
        self.c.add('Whole', base.BOOKMARK, ['|A'])
        self.mesh = NS(numVertices=25, numEdges=40, numPolygons=16,
                       getEdgeVertices=lambda i: (0, 1), getPolygonVertices=lambda i: [0, 1, 6, 5])
        self.calls = []

        def read(node, flat):
            self.calls.append(node)
            self.assertFalse(flat)
            return self.c.table[node]['members']

        om = NS(MSelectionList=base.Selection, MItSelectionList=Iterator,
                MFnSet=lambda node: NS(getMembers=lambda flat: read(node, flat)),
                MDagPath=lambda dag: Dag(dag.path, dag.chain),
                MFnDependencyNode=lambda node: NS(uuid=lambda: NS(asString=lambda: node)),
                MFnMesh=lambda dag: self.mesh, MFnSingleIndexedComponent=lambda obj: obj,
                MFn=NS(kMeshVertComponent=1, kMeshEdgeComponent=2, kMeshPolygonComponent=3))
        self.scene = NS(c=self.c, om=om, warnings=set(), _editable=lambda node: None,
                        _dag=lambda path: NS(isInstanced=lambda: False))

    def capture(self):
        return adapter.component_bookmarks(self.scene, stage='SOURCE')

    def test_unrelated_and_renamed(self):
        self.c.add('Unrelated', 'gObjectSet', [None])
        self.c.add('NonDag', base.BOOKMARK, [None])
        self.c.add('Ordinary', base.QUICK, [None])
        before = self.capture()
        self.assertEqual(len(before), 2)
        self.assertTrue(set(self.calls).isdisjoint({'Default', 'Unrelated', 'User', 'Ordinary'}))
        self.c.table['Whole']['members'] = ['|B']
        self.c.table['Empty']['members'] = ['|A']
        rows = self.c.table['Mixed']['members']
        rows[1] = ('|Renamed|PatchShape', *rows[1][1:])
        rows.reverse()
        self.mesh.getPolygonVertices = lambda i: [6, 5, 0, 1]
        self.mesh.getEdgeVertices = lambda i: (1, 0)
        adapter.verify_component_bookmarks(self.scene, before)

    def test_mutations(self):
        before = self.capture()
        original = deepcopy(self.c.table)
        for code, change in (
                ('MISSING_OR_ROLE', lambda t: t.pop('Mixed')),
                ('MISSING_OR_ROLE', lambda t: t['Mixed'].update(marker=base.QUICK)),
                ('MISSING_OR_ROLE', lambda t: t['Mixed'].update(uid='new')),
                ('NAME', lambda t: self.c.rename('Mixed', 'Changed')),
                ('ADDED', lambda t: t['Empty'].update(members=[component()])),
                ('MEMBERS', lambda t: t['Mixed']['members'].pop(0)),
                ('MEMBERS', lambda t: t['Mixed']['members'].pop(2)),
                ('MEMBERS', lambda t: t['OnlyFaces'].update(members=[component(3, (5, 7, 11, 12))])),
                ('MEMBERS', lambda t: t['OnlyFaces'].update(members=[component(3, (6, 7, 11, 12), 'instance')]))):
            with self.subTest(code=code):
                self.c.table = deepcopy(original)
                change(self.c.table)
                with self.assertRaisesRegex(adapter.Unsupported, 'BOOKMARK_' + code):
                    adapter.verify_component_bookmarks(self.scene, before)

    def test_topology_and_complete(self):
        self.c.table['OnlyFaces']['members'] = [component(3, 16)]
        before = self.capture()
        self.mesh.getPolygonVertices = lambda i: [0, 5, 6, 1]
        with self.assertRaisesRegex(adapter.Unsupported, 'BOOKMARK_MEMBERS'):
            adapter.verify_component_bookmarks(self.scene, before)
        self.mesh.getPolygonVertices = lambda i: [0, 1, 6, 5]
        self.mesh.getEdgeVertices = lambda i: (1, 2)
        with self.assertRaisesRegex(adapter.Unsupported, 'BOOKMARK_MEMBERS'):
            adapter.verify_component_bookmarks(self.scene, before)

    def test_unprovable(self):
        before = self.capture()
        for invalid in (None, component(99), component(3, (16,)), component(1, 24)):
            self.c.table['Mixed']['members'] = [component(), invalid]
            with self.assertRaisesRegex(adapter.Unsupported, 'BOOKMARK_READ_SOURCE'):
                self.capture()
            with self.assertRaisesRegex(adapter.Unsupported, 'BOOKMARK_READ_REOPEN'):
                adapter.verify_component_bookmarks(self.scene, before)

    def test_partial_hash_and_collision(self):
        before = deepcopy(self.c.table)
        row = base.group('Mixed', 'b')
        forged = dict(row, id=self.c.table['Mixed']['uid'], sourceName='Mixed',
                      sourceHash=adapter._hash(base.group('Mixed', 'a')['members']))
        for group, code in ((forged, 'OBJECT_ONLY'), (row, 'NAME_CONFLICT')):
            payload = dict(quickSetsVersion=1, quickSets=[base.group('Valid', 'b')],
                           isolateSetsVersion=1, isolateSets=[group])
            with self.assertRaisesRegex(adapter.Unsupported, code):
                adapter.write(self.scene, base.NODES, payload, patch=True)
            self.assertEqual(before, self.c.table)
        old = self.capture()
        adapter.write(self.scene, base.NODES, dict(quickSetsVersion=1, quickSets=[base.group('Mixed', 'b')]),
                      patch=True)
        adapter.verify_component_bookmarks(self.scene, old)
        self.assertEqual(before['Mixed'], self.c.table['Mixed'])

    def test_patch_publication_gate(self):
        # Run the real orchestration against in-memory stand-ins. Only the payload
        # and the isolated worker's staged file exist in a temporary directory.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            payload = root / 'transfer.json'
            payload.write_text(json.dumps(dict(version=1, nodes=[dict(changes=['matrix'])])), encoding='utf8')
            target = root / 'changed.ma'
            job = dict(source=str(root / 'source.ma'), payload=str(payload), target=str(target), mode='PATCH')
            staged = root / 'working.ma'
            maya = Mock()
            maya.cmds.internalVar.return_value = str(root)
            maya.api.OpenMaya = self.scene.om
            refs = NS(collect=lambda *args: None, verify=lambda *args: None)
            modules = {'maya': maya, 'maya.cmds': maya.cmds, 'maya.standalone': maya.standalone,
                       'maya.api': maya.api, 'maya.api.OpenMaya': self.scene.om, 'native_references': refs}
            scene = Mock(wraps=self.scene)
            scene.c, scene.om = self.c, self.scene.om
            scene.patch = Mock()
            scene._objects = lambda: ({}, base.NODES)
            scene._instances = lambda nodes: []
            scene.instance_checks = []
            scene.instance_materials = {}
            scene.quick_checks = {}
            scene.warnings = set()
            scene.verify_meshes = scene.verify_renames = Mock()
            worker = NS(_absolute=Path, _NATIVE_TYPES={'.ma'}, _isolate=Mock(),
                        _input_path=lambda src, folder: nullcontext(src),
                        _restore_time_range=Mock(), _staged_path=lambda path: nullcontext(staged))
            hooks = dict(worker=worker, _Scene=lambda *args: scene, _configuration=Mock(),
                         _verify_configuration=Mock(), _reference_entries=Mock(),
                         _write_patch=lambda c, om, path, records: path.write_bytes(b'temporary'))
            env = dict(AXISMELD_EXCHANGE_JOB=str(root / 'job'), MAYA_APP_DIR=str(root))
            with patch.dict(sys.modules, modules), patch.dict(os.environ, env), patch.multiple(direct, **hooks):
                worker._read = Mock()
                with patch.object(scene.om, 'MFnSet', side_effect=RuntimeError('failed')):
                    with self.assertRaisesRegex(adapter.Unsupported, 'BOOKMARK_READ_SOURCE'):
                        direct.run(job)
                scene.patch.assert_not_called()
                self.assertFalse(target.exists())

                def reopen(c, _, path):
                    if path == staged:
                        self.c.table['Mixed']['members'].pop()

                worker._read = reopen
                with self.assertRaisesRegex(adapter.Unsupported, 'BOOKMARK_MEMBERS'):
                    direct.run(job)
                self.assertFalse(target.exists())
                scene.patch.assert_called_once()
                worker._read = Mock()
                direct.run(job)
                self.assertEqual(target.read_bytes(), b'temporary')


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
