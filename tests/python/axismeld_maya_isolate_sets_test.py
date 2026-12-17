# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test the isolated Maya set adapter's role boundary without loading any host."""

from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'))
import maya_quick_sets as adapter


QUICK = 'gCharacterSet'
BOOKMARK = 'bookmarkModelView'
NODES = {'a': ('|A', 'EMPTY', None), 'b': ('|B', 'EMPTY', None)}


def group(name, *ids):
    return dict(id='', name=name, members=[dict(id=uid, domain='OBJECT', items=[]) for uid in ids])


class Selection:
    def add(self, node):
        self.node = node

    def getDependNode(self, index):
        return self.node


class Iterator:
    kDagSelectionItem = 1

    def __init__(self, rows):
        self.rows = rows
        self.i = 0

    def isDone(self):
        return self.i == len(self.rows)

    def next(self):
        self.i += 1

    def itemType(self):
        return self.kDagSelectionItem

    def getComponent(self):
        path, sep, _ = self.rows[self.i].partition('.')
        return NS(fullPathName=lambda: path), NS(isNull=lambda: not sep)


class Commands:
    def __init__(self):
        self.table = {}
        self.serial = 0
        self.add('User', 'gObjectSet', ['|B'])
        self.add('Default', BOOKMARK, ['|B'])

    def add(self, name, marker, paths):
        assert not self.objExists(name)
        self.serial += 1
        self.table[name] = dict(uid=str(self.serial), marker=marker, members=paths, attrs={})
        return name

    def ls(self, node=None, *, uuid=False, defaultNodes=False, exactType=None, long=False):
        if uuid:
            return [node if node.startswith('|') else self.table[node]['uid']]
        assert long
        if defaultNodes:
            return ['Default']
        assert exactType == 'objectSet'
        return list(self.table)

    def sets(self, *args, **options):
        if options.get('query'):
            assert options['text']
            return self.table[args[0]]['marker']
        if options.get('empty'):
            return self.add(options['name'], options['text'], [])
        if 'clear' in options:
            self.table[options['clear']]['members'].clear()
        else:
            self.table[options['addElement']]['members'].extend(args[0])

    def rename(self, node, dest):
        assert not self.objExists(dest)
        self.table[dest] = self.table.pop(node)
        return dest

    def objExists(self, name):
        return name in self.table or name in ('A', 'B', 'persp')

    def attributeQuery(self, attr, *, node, exists):
        return attr in self.table[node]['attrs']

    def getAttr(self, plug, **kwargs):
        if kwargs.get('type'):
            return 'string'
        if kwargs.get('lock'):
            return False
        node, attr = plug.split('.')
        return self.table[node]['attrs'].get(attr, False)

    def addAttr(self, name, *, longName, dataType):
        assert longName not in self.table[name]['attrs'] and dataType == 'string'
        self.table[name]['attrs'][longName] = None

    def setAttr(self, plug, value, **kwargs):
        node, attr = plug.split('.')
        self.table[node]['attrs'][attr] = value

    def deleteAttr(self, plug):
        node, attr = plug.split('.')
        del self.table[node]['attrs'][attr]

    def listRelatives(self, *args, **kwargs):
        return []

    def nodeType(self, path):
        return 'transform'

    def lockNode(self, path, **kwargs):
        return [False]

    def referenceQuery(self, path, **kwargs):
        return False

    def listConnections(self, path, **kwargs):
        return []


class Roles(unittest.TestCase):
    def setUp(self):
        self.c = Commands()
        om = NS(MSelectionList=Selection, MItSelectionList=Iterator,
                MFnSet=lambda node: NS(getMembers=lambda flat: self.c.table[node]['members']),
                MFn=NS(kMeshVertComponent=1, kMeshEdgeComponent=2, kMeshPolygonComponent=3))
        self.scene = NS(c=self.c, om=om, warnings=set(), _editable=lambda node: None,
                        _dag=lambda path: NS(isInstanced=lambda: False))

    def read(self):
        payload = {}
        adapter.read(self.scene, NODES, payload)
        return payload

    def apply(self, *, bookmarks=None, quick=None, create=False):
        data = {}
        if quick is not None:
            data.update(quickSetsVersion=1, quickSets=quick)
        if bookmarks is not None:
            data.update(isolateSetsVersion=1, isolateSets=bookmarks)
        return adapter.write(self.scene, NODES, data, patch=not create)

    def test_empty_protocol_and_old_calls(self):
        self.apply(quick=[group('Fast', 'a')], create=True)
        payload = self.read()
        self.assertEqual(payload['quickSets'][0]['name'], 'Fast')
        self.assertEqual(payload['isolateSetsVersion'], 1)
        self.assertEqual(payload['isolateSets'], [])
        self.assertEqual(payload['isolateSetWarnings'], [])
        self.assertEqual(self.apply(), {})

    def test_same_name_different_roles_and_members(self):
        untouched = deepcopy(self.c.table)
        for name in ('Both', '同名 书签', 'persp'):
            checks = self.apply(quick=[group(name, 'a')], bookmarks=[group(name, 'b')], create=True)
            adapter.verify(self.scene, NODES, checks)
            payload = self.read()
            q, b = [next(g for g in payload[key] if g['name'] == name)
                    for key in ('quickSets', 'isolateSets')]
            self.assertNotEqual(q['id'], b['id'])
            self.assertEqual(q['members'], group(name, 'a')['members'])
            self.assertEqual(b['members'], group(name, 'b')['members'])
        for name, row in untouched.items():
            self.assertEqual(row, self.c.table[name])

    def test_bookmark_only_patch_and_reopen_marker(self):
        self.apply(quick=[group('Fast', 'a')], bookmarks=[group('Lens', 'a')])
        old = self.read()['isolateSets'][0]
        checks = self.apply(bookmarks=[dict(old, name='Fast', members=group('Fast', 'b')['members'])])
        data = self.read()
        edited = data['isolateSets'][0]
        self.assertEqual((edited['name'], edited['id']), ('Fast', old['id']))
        self.assertEqual(edited['members'], group('Fast', 'b')['members'])
        self.assertEqual(data['quickSets'][0]['members'], old['members'])
        node = next(v for v in self.c.table.values() if v['uid'] == old['id'])
        node['marker'] = QUICK
        with self.assertRaisesRegex(adapter.Unsupported, 'ROLE_CONFLICT'):
            adapter.verify(self.scene, NODES, checks)

    def test_cross_role_patch_before_any_mutation(self):
        self.apply(quick=[group('Fast', 'a')], bookmarks=[group('Keep', 'a')])
        data = self.read()
        before = deepcopy(self.c.table)
        for kw in (dict(quick=[data['isolateSets'][0]]),
                   dict(quick=[group('First', 'b')], bookmarks=[data['quickSets'][0]])):
            with self.assertRaisesRegex(adapter.Unsupported, 'ROLE_CONFLICT'):
                self.apply(**kw)
        self.assertEqual(before, self.c.table)

    def test_protected_and_stale(self):
        self.apply(bookmarks=[group('Keep', 'a')])
        old = self.read()['isolateSets'][0]
        before = deepcopy(self.c.table)
        for row in (group('User', 'a'), group('Keep', 'b'), dict(old, sourceHash='stale'),
                    dict(old, sourceName='Other'), dict(old, name='User')):
            with self.assertRaises(adapter.Unsupported):
                self.apply(bookmarks=[row])
        self.assertEqual(before, self.c.table)

    def test_foreign_display_attributes(self):
        node = self.c.add('Native', BOOKMARK, ['|A'])
        self.c.table[node]['attrs']['axismeldQuickSetName'] = json.dumps('Fake')
        self.c.table['User']['attrs']['axismeldIsolateSetName'] = json.dumps('Native')
        self.c.add('AxisIsolate_' + 'a'*32, BOOKMARK, ['|A'])
        self.c.table['AxisIsolate_' + 'a'*32]['attrs']['axismeldIsolateSetName'] = json.dumps('Fake')
        alias = self.c.add(adapter._native('快速选择'), BOOKMARK, ['|B'])
        self.c.table[alias]['attrs']['axismeldQuickSetName'] = json.dumps('快速选择')
        data = self.read()
        self.assertEqual(data['quickSets'], [])
        self.assertEqual([g['name'] for g in data['isolateSets']], ['Native'])
        self.assertEqual({w['reason'] for w in data['isolateSetWarnings']}, {'NAME_CONFLICT', 'ROLE_CONFLICT'})

    def test_non_object_empty_duplicate_and_unknown(self):
        self.c.add('Part', BOOKMARK, ['|A', '|B.vtx[0]'])
        self.c.add('Empty', BOOKMARK, [])
        self.c.add('Repeat', BOOKMARK, ['|A', '|A'])
        self.c.add('Missing', BOOKMARK, ['|C'])
        data = self.read()
        self.assertEqual(data['isolateSets'], [])
        self.assertEqual({w['reason'] for w in data['isolateSetWarnings']},
                         {'OBJECT_ONLY', 'EMPTY', 'DUPLICATE_MEMBER', 'UNKNOWN_NODE'})
        self.assertEqual(data['quickSetWarnings'], [])
        before = deepcopy(self.c.table)
        for row in (group('Bad'), group('Bad', 'a', 'a'), group('Bad', 'unknown'),
                    dict(group('Bad'), members=[dict(id='a', domain='FACE', items=[0])]),
                    dict(group('Bad'), members=[dict(id='a', domain='OBJECT', items=[1])])):
            with self.assertRaises(adapter.Unsupported):
                self.apply(quick=[group('First', 'b')], bookmarks=[row])
        self.assertEqual(before, self.c.table)

    def test_version_required(self):
        for payload in (dict(isolateSets=[]), dict(isolateSetsVersion=1),
                        dict(isolateSetsVersion=True, isolateSets=[]), dict(isolateSetsVersion=2, isolateSets=[])):
            with self.assertRaisesRegex(adapter.Unsupported, 'BAD_VERSION'):
                adapter.write(self.scene, NODES, payload, patch=True)


if __name__ == '__main__':
    unittest.main()
