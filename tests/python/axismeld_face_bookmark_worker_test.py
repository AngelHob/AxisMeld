# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise Maya's object and face bookmark protocol without opening either host."""
import argparse
from copy import deepcopy
from pathlib import Path
import re
import sys
from types import SimpleNamespace as NS
import unittest


HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('--fixtures', type=Path, default=HERE)
parser.add_argument('--exchange', type=Path, default=HERE.parents[1] / 'scripts/modules/axismeld/exchange')
args, remaining = parser.parse_known_args()
sys.path[:0] = [str(args.exchange.resolve(strict=True)), str(args.fixtures.resolve(strict=True))]
# Import the candidate first. Both existing fixture modules also import this worker.
import maya_quick_sets as worker
import axismeld_maya_isolate_sets_test as roles
import axismeld_maya_quick_sets_test as components


NODES = {'a': ('|A', 'MESH', '|A|Shape'), 'b': ('|B', 'MESH', '|B|Shape')}
RINGS = [[0, 1, 2], [0, 2, 3]]
FACE = ('|A|Shape', 'face', [0])
WHOLE = ('|B', None, [])


def face(name, *indices):
    return dict(id='', name=name, members=[dict(id='a', domain='FACE', items=list(indices))])


def payload(groups, *, objects=None, create=False):
    data = dict(faceBookmarksVersion=1, faceBookmarks=groups)
    if objects is not None:
        data.update(isolateSetsVersion=1, isolateSets=objects)
    if create:
        data['nodes'] = [dict(id='a', type='MESH', mesh=dict(vertices=[[0, 0, 0]] * 4, faces=RINGS))]
    else:
        data['quickSetMeshes'] = {'a': dict(total=4, faces=deepcopy(RINGS))}
    return data


class Commands(roles.Commands):
    def __init__(self):
        super().__init__()
        self.writes = []
        self.add('Face', roles.BOOKMARK, [FACE])
        self.add('Whole', roles.BOOKMARK, [WHOLE])
        self.add('Quick', roles.QUICK, [FACE])

    def listRelatives(self, path, **kwargs):
        return [path + '|Shape']

    def rename(self, node, dest):
        self.writes.append(('rename', node, dest))
        return super().rename(node, dest)

    def sets(self, *values, **options):
        if not options.get('query'):
            self.writes.append((values, options))
        if 'addElement' in options:
            rows = self.table[options['addElement']]['members']
            for path in values[0]:
                match = re.fullmatch(r'(\|[AB]\|Shape)\.f\[(\d+)\]', path)
                if match:
                    rows.append((match[1], 'face', [int(match[2])]))
                else:
                    assert path in ('|A', '|B'), path
                    rows.append((path, None, []))
            return
        return super().sets(*values, **options)


class FaceWorker(unittest.TestCase):
    def setUp(self):
        self.c = Commands()
        self.rings = deepcopy(RINGS)
        mesh = NS(numVertices=4, numEdges=5, numPolygons=2, getPolygonVertices=lambda i: self.rings[i],
                  getVertices=lambda: ([3, 3], self.rings[0] + self.rings[1]),
                  getEdgeVertices=lambda i: [(0, 1), (1, 2), (2, 0), (2, 3), (3, 0)][i])
        def dag_path(dag):
            chain = dag.fullPathName().split('|')[1:]
            return NS(length=lambda: len(chain), node=lambda: '|'.join(chain), pop=chain.pop)

        om = NS(MSelectionList=roles.Selection, MItSelectionList=components.Iterator,
                MDagPath=dag_path, MFnDependencyNode=lambda uid: NS(uuid=lambda: NS(asString=lambda: uid)),
                MFn=NS(kMeshVertComponent='vtx', kMeshEdgeComponent='edge', kMeshPolygonComponent='face'),
                MFnSet=lambda node: NS(getMembers=lambda flat: components.Members(self.c.table[node]['members'])),
                MFnSingleIndexedComponent=lambda obj: obj, MFnMesh=lambda dag: mesh)
        self.scene = NS(c=self.c, om=om, warnings=set(), _editable=lambda path: None,
                        _dag=lambda path: NS(isInstanced=lambda: False))

    def read(self, **options):
        self.scene.warnings.clear()
        result = {}
        worker.read(self.scene, NODES, result, **options)
        return result

    def enabled(self):
        return self.read(face_bookmarks=True)

    def reject(self, data):
        before = deepcopy(self.c.table)
        self.c.writes.clear()
        with self.assertRaises(worker.Unsupported):
            worker.write(self.scene, NODES, data, patch=True)
        self.assertEqual(self.c.writes, [])
        self.assertEqual(self.c.table, before)

    def test_opt_in(self):
        before = deepcopy(self.c.table)
        old = self.read()
        self.assertEqual(old, self.read(face_bookmarks=False))
        self.assertNotIn('faceBookmarks', old)
        self.assertNotIn('faceBookmarksVersion', old)
        self.assertEqual([item['reason'] for item in old['isolateSetWarnings']], ['OBJECT_ONLY'])
        data = self.enabled()
        self.assertIs(type(data['faceBookmarksVersion']), int)
        self.assertEqual(data['faceBookmarksVersion'], 1)
        self.assertEqual(data['isolateSets'], old['isolateSets'])
        self.assertEqual(data['quickSets'], old['quickSets'])
        self.assertEqual([g['name'] for g in data['isolateSets']], ['Whole'])
        self.assertEqual([g['name'] for g in data['quickSets']], ['Quick'])
        item, = data['faceBookmarks']
        self.assertEqual(item['id'], self.c.table['Face']['uid'])
        self.assertEqual(item['name'], 'Face')
        self.assertEqual(item['members'], face('Face', 0)['members'])
        self.assertFalse(self.scene.warnings)
        self.assertEqual(self.c.table, before)
        del self.c.table['Face']
        self.assertEqual(self.enabled()['faceBookmarks'], [])

    def test_incomplete_mixed_and_unresolvable(self):
        for i, extra in enumerate((WHOLE, ('|A|Shape', 'vtx', [2]), ('|A|Shape', 'edge', [0]),
                                   ('|A|Shape', 'uv', [0]), ('|A|Shape', 'face', [2]),
                                   ('|Missing|Shape', 'face', [1]), ('|A', 'nested', []))):
            self.c.add('Bad' + str(i), roles.BOOKMARK, [FACE, extra])
        self.c.add('OnlyPoints', roles.BOOKMARK, [('|A|Shape', 'vtx', [1])])
        self.c.add('OnlyEdges', roles.BOOKMARK, [('|A|Shape', 'edge', [0])])
        before = deepcopy(self.c.table)
        data = self.enabled()
        for key, name in (('faceBookmarks', 'Face'), ('isolateSets', 'Whole'), ('quickSets', 'Quick')):
            self.assertEqual([item['name'] for item in data[key]], [name])
        for name in before.keys() - {'Face', 'Whole', 'Quick', 'Default', 'User'}:
            self.assertTrue(any(name in warning for warning in self.scene.warnings), name)
        self.assertEqual(before, self.c.table)
        # An otherwise valid patch must preserve unrepresentable native nodes too.
        worker.write(self.scene, NODES, payload([face('Fresh', 1)]), patch=True)
        self.assertEqual(before, {name: self.c.table[name] for name in before})

    def test_duplicate_indices(self):
        item = self.c.table['Face']
        item['members'] = [('|A|Shape', 'face', [1]), FACE]
        group, = self.enabled()['faceBookmarks']
        self.assertEqual(group['members'], face('Face', 0, 1)['members'])
        for rows in ([FACE, FACE], [('|A|Shape', 'face', [0, 1, 0])]):
            with self.subTest(rows=rows):
                item['members'] = rows
                self.assertEqual(self.enabled()['faceBookmarks'], [])
                self.assertTrue(any('DUPLICATE_MEMBER' in message for message in self.scene.warnings))
                self.assertEqual(item['members'], rows)

    def test_invalid_rows(self):
        good = face('Panel', 1)
        row, = good['members']
        for rows in (None, [], [None], [row, row], [dict(row, surprise=1)], [dict(row, id='')],
                     [dict(row, id=1)], [dict(row, id=[])], [dict(id='a', items=[0])],
                     [dict(row, items='1')], [dict(row, items=(1,))],
                     [dict(row, items=[1.0])], [dict(id='a', domain='FACE')], [dict(items=[0], domain='FACE')]):
            with self.subTest(rows=rows):
                self.reject(payload([face('First', 0), dict(good, members=rows)]))
        for bad in (None, {}, dict(good, unknown=True), dict(good, id=0), dict(good, name=' ')):
            with self.subTest(bad=bad):
                self.reject(payload([face('First', 0), bad]))
        self.reject(dict(faceBookmarksVersion=1, faceBookmarks={}))

    def test_create_and_patch(self):
        checks = worker.write(self.scene, NODES, payload([face('New', 0, 1)], create=True), patch=False)
        self.assertEqual(self.c.table['New']['marker'], roles.BOOKMARK)
        self.assertEqual(self.c.table['New']['members'], [FACE, ('|A|Shape', 'face', [1])])
        worker.verify(self.scene, NODES, checks)
        current = next(g for g in self.enabled()['faceBookmarks'] if g['name'] == 'New')
        uid = current['id']
        self.c.writes.clear()
        worker.write(self.scene, NODES, payload([current]), patch=True)
        self.assertEqual(self.c.writes, [])
        edited = dict(current, name='Detail', members=face('Detail', 1)['members'])
        checks = worker.write(self.scene, NODES, payload([edited]), patch=True)
        self.assertIn(uid, checks)
        self.assertNotIn('New', self.c.table)
        changed = self.c.table['Detail']
        self.assertEqual((changed['uid'], changed['marker'], changed['members']),
                         (uid, roles.BOOKMARK, [('|A|Shape', 'face', [1])]))
        worker.verify(self.scene, NODES, checks)
        item = next(g for g in self.enabled()['faceBookmarks'] if g['id'] == uid)
        self.assertEqual((item['name'], item['members']), ('Detail', edited['members']))

    def test_same_maya_marker_does_not_authorize_role_change(self):
        data = self.enabled()
        whole, = data['isolateSets']
        polygon, = data['faceBookmarks']
        self.assertEqual(self.c.table['Whole']['marker'], self.c.table['Face']['marker'])
        # Keep the correct old UUID, source name and hash. Only the requested role differs.
        self.reject(payload([face('First', 0), dict(whole, members=polygon['members'])]))
        self.reject(payload([], objects=[roles.group('First', 'b'), dict(polygon, members=whole['members'])]))
        self.reject(payload([dict(data['quickSets'][0], name='NotQuick')]))
        self.reject(payload([face('Whole', 0)]))
        self.reject(payload([face('Fresh', 0)], objects=[roles.group('Fresh', 'a')]))

    def test_preflight(self):
        old, = self.enabled()['faceBookmarks']
        for key in ('sourceName', 'sourceHash', 'id'):
            with self.subTest(key=key):
                self.reject(payload([face('First', 0), dict(old, **{key: 'spoof'})]))
        for domain, values in (('OBJECT', []), ('POINT', [0]), ('EDGE', [[0, 1]]), ('FACE', [1, 0]),
                               ('FACE', [True]), ('FACE', [2]), ('FACE', [0, 0]), ('FACE', [])):
            with self.subTest(domain=domain, values=values):
                item = dict(old, members=[dict(id='a', domain=domain, items=values)])
                self.reject(payload([face('First', 1), item]))
        self.c.table['Face']['members'] = [('|A|Shape', 'face', [1])]
        self.reject(payload([face('First', 1), old]))

    def test_version_and_topology(self):
        for bad in (dict(faceBookmarks=[]), dict(faceBookmarksVersion=1),
                    dict(faceBookmarksVersion=True, faceBookmarks=[]), dict(faceBookmarksVersion=2, faceBookmarks=[])):
            self.reject(bad)
        group = face('Fresh', 1)
        self.reject(dict(faceBookmarksVersion=1, faceBookmarks=[group]))
        data = payload([group])
        data['quickSetMeshes']['a']['faces'][0].reverse()
        self.reject(data)

    def test_staging_preserves_untouched_groups(self):
        self.c.add('Other', roles.BOOKMARK, [('|B|Shape', 'face', [1])])
        old = worker.component_bookmarks(self.scene, stage='INPUT')
        item = next(g for g in self.enabled()['faceBookmarks'] if g['name'] == 'Face')
        modified = dict(item, name='Renamed', members=face('Renamed', 1)['members'])
        checks = worker.write(self.scene, NODES, payload([modified, face('New', 0)]), patch=True)
        planned = worker.staged_component_bookmarks(self.scene, old, checks)
        self.assertEqual(planned.keys(), old.keys() | checks.keys())
        self.assertNotEqual(planned[item['id']], old[item['id']])
        worker.verify_component_bookmarks(self.scene, planned)
        self.c.table['Other']['members'] = [('|B|Shape', 'face', [0])]
        with self.assertRaises(worker.Unsupported):
            worker.staged_component_bookmarks(self.scene, old, checks)
        with self.assertRaises(worker.Unsupported):
            worker.verify_component_bookmarks(self.scene, planned)

    def test_incomplete_domain(self):
        del self.c.table['Quick']
        self.scene.om.MFnSingleIndexedComponent = lambda part: NS(isComplete=True, getCompleteData=lambda: count)
        count = 2
        group, = self.enabled()['faceBookmarks']
        self.assertEqual(group['members'], face('Face', 0, 1)['members'])
        count = 1
        with self.assertRaisesRegex(worker.Unsupported, 'INCOMPLETE_DOMAIN'):
            worker.component_bookmarks(self.scene, stage='INPUT')
        self.assertEqual(self.enabled()['faceBookmarks'], [])
        self.assertTrue(any('Face' in line for line in self.scene.warnings))

    def test_reopened_state(self):
        checks = worker.write(self.scene, NODES, payload([face('Fresh', 1)]), patch=True)
        saved = deepcopy(self.c.table)
        for key, value in (('uid', 'changed'), ('marker', roles.QUICK), ('members', [FACE]),
                           ('members', [WHOLE])):
            with self.subTest(key=key, value=value):
                self.c.table = deepcopy(saved)
                self.c.table['Fresh'][key] = value
                with self.assertRaises(worker.Unsupported):
                    worker.verify(self.scene, NODES, checks)
        self.c.table = deepcopy(saved)
        self.c.rename('Fresh', 'Replaced')
        with self.assertRaises(worker.Unsupported):
            worker.verify(self.scene, NODES, checks)
        self.c.table = saved
        self.rings[1].reverse()
        with self.assertRaises(worker.Unsupported):
            worker.verify(self.scene, NODES, checks)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0], *remaining])
