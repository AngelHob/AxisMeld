# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya reference inventory and publication guards, without a host or a real project."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'))
import maya_direct as direct
import native_references as refs


class Inventory:
    def __init__(self, root):
        self.rows = {}
        self.deferred_queries = []
        for name in ('Left', 'Right', 'Dormant'):
            active = name != 'Dormant'
            file = root / ('library.ma' if active else 'deferred.mb')
            file.write_bytes(b'fixture')
            self.rows[name] = dict(loaded=active, uid='uuid-' + name, namespace=':' + name, parent=None,
                                   edits=['setAttr ' + name] if active else [], failed=[],
                                   resolved=str(file), raw=str(file), path='|' + name + ':PrivateRoot')
        self.om = NS(MFnReference=self.reference, MSelectionList=lambda: NS(
            add=lambda node: NS(getDependNode=lambda index: node)),
            MFnDependencyNode=lambda parent: NS(uuid=lambda: NS(asString=lambda: parent.uid)),
            MFn=NS(kDagNode=1), MDagPath=NS(getAllPathsTo=lambda member: [member]))

    def ls(self, node=None, **flags):
        if flags.get('uuid'):
            return [self.rows[node]['uid']]
        assert flags == {'type': 'reference'}
        return ['sharedReferenceNode', *self.rows]

    def referenceQuery(self, node, **flags):
        row = self.rows[node]
        if flags.get('filename'):
            if not flags.get('withoutCopyNumber'):
                return row['resolved'] + '{2}'
            return row['raw' if flags.get('unresolvedName') else 'resolved']
        if flags.get('isLoaded'):
            return row['loaded']
        if flags.get('namespace'):
            if row['namespace'] is None:
                raise RuntimeError('no associated namespace')
            return row['namespace']
        if flags.get('editStrings'):
            return row['failed' if flags.get('failedEdits') else 'edits']
        assert flags.get('nodes') and flags.get('dagPath') and row['loaded']
        return [node + ':Part']

    def reference(self, node):
        row = self.rows[node]

        def members():
            if not row['loaded']:
                self.deferred_queries.append(node)
                raise AssertionError('queried live objects of a deferred library')
            return [NS(hasFn=lambda kind: kind == 1, fullPathName=lambda: row['path'])]

        return NS(nodes=members, parentReference=lambda: NS(uid=row['parent'], isNull=lambda: row['parent'] is None))

    def stamp(self):
        return refs.collect('MAYA', direct._reference_entries(self, self.om))


class MayaReferences(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.graph = Inventory(self.root)

    def test_repeated_files_and_deferred_identity(self):
        g = self.graph
        with patch.object(refs, '_digest_file', wraps=refs._digest_file) as digest:
            stamp = g.stamp()
            self.assertEqual(digest.call_count, 2)
        self.assertEqual((stamp['count'], stamp['loaded'], stamp['verified']), (3, 2, True))
        for private in ('library.ma', 'Dormant', 'PrivateRoot', 'setAttr', 'uuid-'):
            self.assertNotIn(private, json.dumps(stamp))
        g.rows = dict(reversed(list(g.rows.items())))
        self.assertEqual(g.stamp(), stamp)
        for name, field, value in (('Left', 'edits', ['different']), ('Right', 'parent', 'uuid-Left'),
                                   ('Right', 'path', '|Top|Right:PrivateRoot'), ('Right', 'namespace', ':Other'),
                                   ('Dormant', 'uid', 'new-uuid'), ('Dormant', 'loaded', True)):
            with self.subTest(field=field), patch.dict(g.rows[name], {field: value}):
                self.assertNotEqual(g.stamp(), stamp)
        self.assertFalse(g.deferred_queries)
        (self.root / 'deferred.mb').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            refs.verify(stamp, g.stamp())

    def test_deferred_namespace_requires_exact_copy_and_reverse_identity(self):
        g = self.graph
        dormant = g.rows['Dormant']
        dormant.update(namespace=None, raw=g.rows['Left']['raw'], resolved=g.rows['Left']['resolved'])

        def query(path, **flags):
            self.assertEqual(path, dormant['resolved'] + '{2}')
            if flags == dict(query=True, referenceNode=True):
                return 'Dormant'
            self.assertEqual(flags, dict(query=True, namespace=True))
            return 'StoredNamespace'

        g.file = Mock(side_effect=query)
        stamp = g.stamp()
        self.assertTrue(stamp['verified'])
        self.assertEqual(g.file.call_count, 2)
        g.file = Mock(return_value='Left')
        self.assertFalse(g.stamp()['verified'])
        g.file.assert_called_once()
        with patch.dict(g.rows['Left'], namespace=None), patch.dict(dormant, namespace='Dormant'):
            g.file = Mock(side_effect=AssertionError('fallback on a live reference'))
            self.assertFalse(g.stamp()['verified'])

    def test_unverified_is_not_empty(self):
        g = self.graph
        for overrides in (dict(raw='library.ma'), dict(raw=str(self.root / 'other.ma')),
                          dict(uid='uuid-Left'), dict(namespace=''), dict(failed=['failed edit'])):
            with self.subTest(fields=overrides), patch.dict(g.rows['Right'], overrides):
                stamp = g.stamp()
                self.assertEqual(stamp['count'], 3)
                self.assertFalse(stamp['verified'])
                with self.assertRaises(ValueError):
                    refs.verify(stamp, stamp)
        with patch.object(g, 'referenceQuery', side_effect=RuntimeError('unavailable')):
            self.assertFalse(g.stamp()['verified'])
        g.rows.clear()
        self.assertIsNone(g.stamp())

    def execute(self, mode, *, after_save=None):
        # Exercise the real worker branch and staging directory. Mock only the
        # Maya runtime, scene mutation and its native file operations.
        g = self.graph
        g.about = lambda **kw: True
        g.internalVar = lambda **kw: os.environ['MAYA_APP_DIR']
        g.file = Mock()
        api = NS(OpenMaya=g.om)
        standalone = NS(initialize=Mock(), uninitialize=Mock())
        maya = NS(cmds=g, standalone=standalone, api=api)
        modules = {'maya': maya, 'maya.cmds': g, 'maya.standalone': standalone,
                   'maya.api': api, 'maya.api.OpenMaya': g.om}
        scene = self.scene = Mock(instance_materials={}, quick_checks={}, instance_checks=[], warnings=set())
        scene.c.ls.return_value = []  # No native bookmark nodes in this reference-only fixture.
        scene.read.return_value = dict(nodes=[dict(type='MESH')])
        scene._objects.return_value = {}, {}
        scene._instances.return_value = []

        def save(_cmds, _om, path, _records):
            path.write_bytes(b'staged')
            if after_save:
                after_save()

        with ExitStack() as stack:
            stack.enter_context(patch.dict(sys.modules, modules))
            stack.enter_context(patch.dict(os.environ, AXISMELD_EXCHANGE_JOB=str(self.root / 'job.json')))
            stack.enter_context(patch.multiple(direct, _Scene=Mock(return_value=scene), _configuration=Mock(),
                                               _verify_configuration=Mock(), _write_patch=save))
            stack.enter_context(patch.multiple(direct.worker, _read=Mock(), _restore_time_range=Mock()))
            return direct.run(dict(mode=mode, source=str(self.root / 'seed.ma'), target=str(self.root / 'out.ma'),
                                   payload=str(self.root / 'wire.json')))

    def test_read_and_unchanged_patch(self):
        info = self.execute('READ')
        payload = self.root / 'wire.json'
        wire = json.loads(payload.read_text(encoding='utf8'))
        self.assertEqual(info['referenceStamp'], wire['referenceStamp'])
        self.assertEqual(wire['referenceStamp'], self.graph.stamp())
        payload.write_text(json.dumps(dict(wire, version=1, nodes=[dict(changes=['name'])])), encoding='utf8')
        self.assertEqual(self.execute('PATCH')['referenceStamp'], wire['referenceStamp'])
        self.assertEqual((self.root / 'out.ma').read_bytes(), b'staged')

    def test_no_references_no_new_field(self):
        self.graph.rows.clear()
        self.assertNotIn('referenceStamp', self.execute('READ'))
        self.assertNotIn('referenceStamp', json.loads((self.root / 'wire.json').read_bytes()))

    def test_stale_before_edit_or_after_save_never_publishes(self):
        payload = self.root / 'wire.json'
        wire = dict(version=1, nodes=[dict(changes=['name'])])
        payload.write_text(json.dumps(wire), encoding='utf8')
        with self.assertRaises(ValueError):
            self.execute('PATCH')
        self.scene.patch.assert_not_called()
        wire['referenceStamp'] = self.graph.stamp()
        payload.write_text(json.dumps(wire), encoding='utf8')
        with self.assertRaises(ValueError):
            self.execute('PATCH', after_save=lambda: self.graph.rows['Right'].update(edits=[]))
        self.scene.patch.assert_called_once()
        self.assertFalse((self.root / 'out.ma').exists())


if __name__ == '__main__':
    unittest.main()
