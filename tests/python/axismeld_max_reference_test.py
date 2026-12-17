# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise native Max reference ownership and the two patch gates without a host."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / 'scripts/modules/axismeld/exchange')]
from axismeld_max_read_test import Runtime, worker
import max_named_sets
import native_references


class References(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        scene, obj = folder / 'scene.max', folder / 'object.max'
        scene.write_bytes(b'scene')
        obj.write_bytes(b'object')
        self.payload = folder / 'payload.json'
        self.job = dict(mode='PATCH', source='source.max', target=str(folder / 'output.max'),
                        payload=str(self.payload))
        self.rt = rt = Runtime('none')
        rt.name = str
        rt.classOf = lambda node: node.kind
        rt.isSceneXrefNode = lambda node: node is self.part
        rt.isKindOf = lambda node, kind: node is self.external and kind is rt.XRefObject
        rt.getHandleByAnim = lambda node: node.anim
        rt.resetMaxFile = Mock()
        rt.loadMaxFile = Mock(return_value=True)
        rt.saveMaxFile = Mock(return_value=True)
        self.part = NS(name='Part', kind='Mesh', children=[], handle=4)
        self.scene = NS(filename=str(scene), disabled=False, tree=NS(children=[self.part]),
                        hidden=False, autoUpdate=False, boxDisp=False, overlay=False, ignoreLights=False,
                        ignoreCameras=False, ignoreShapes=False, ignoreHelpers=False, ignoreAnimation=False,
                        parent=None)
        rt.xrefs = NS(getXRefFileCount=lambda root=None: int(root is None),
                      findUnresolvedXRefs=lambda: [], getXRefFile=lambda i: self.scene)
        self.record = NS(srcFileName=str(obj), recordID=1, nested=False, enabled=True, unresolved=False,
                         empty=False, uptodate=True, xrefOptions=[], includeAll=False, autoUpdate=False,
                         itemCount=lambda kinds: 1, getItem=lambda i, kind: self.item)
        self.item = NS(srcFileName=str(obj), srcItemName='Original', xrefRecord=self.record, anim=88,
                       unresolved=False, nested=False, getSrcItem=lambda **kw: NS(kind='Editable_Poly'))
        self.binding = NS(**vars(self.item))
        self.external = NS(name='Panel', handle=7, kind='XRefObject', baseObject=self.item, material=None,
                           isAnimated=False, parent=None)
        self.local = NS(name='Panel', handle=1, kind='Mesh', parent=None, isAnimated=False)
        rt.objects = rt.geometry = [self.local, self.external]
        rt.objXRefMgr = NS(recordCount=1, getRecord=lambda i: self.record,
                           isNodeXRefed=lambda n: self.binding if n is self.external else None)
        self.mod = mod = worker(rt)
        mod._shared_nodes = lambda: []
        mod._read_node = lambda node, *args: dict(id=str(node.handle))
        mod.named_sets.snapshot = Mock()
        mod.named_sets.apply = Mock()
        mod.named_sets.verify = Mock()
        mod._verify_motion = Mock()

    def collect(self):
        return native_references.collect('MAX', self.mod._references(set()))

    def read(self):
        report = self.mod.run(dict(self.job, mode='READ'))
        return report, json.loads(self.payload.read_text(encoding='utf8'))

    def test_read_and_local_patch(self):
        report, wire = self.read()
        stamp = wire['referenceStamp']
        self.assertEqual(stamp, report['referenceStamp'])
        self.assertEqual((stamp['count'], stamp['loaded'], stamp['verified']), (2, 2, True))
        self.assertNotIn('scene.max', json.dumps([report, wire]))
        self.assertTrue(any('XRef Scene' in warning for warning in report['warnings']))
        self.part.handle += 10
        self.item.anim += 500
        self.record.recordID += 3
        self.local.name = 'Review'
        self.mod._apply = Mock(return_value=({}, {}, {}))
        self.assertEqual(self.mod.run(self.job)['referenceStamp'], stamp)
        self.rt.saveMaxFile.assert_called_once()

    def test_empty_inventory(self):
        self.rt.xrefs.getXRefFileCount = lambda: 0
        self.rt.objXRefMgr.recordCount = 0
        self.rt.objects = [self.local]
        for value in self.read():
            self.assertNotIn('referenceStamp', value)

    def test_uncertain_records_cannot_authorize_even_when_unchanged(self):
        for node, key, value in (
                (self.record, 'nested', True), (self.item, 'unresolved', True),
                (self.record, 'enabled', False), (self.scene, 'disabled', True),
                (self.rt.xrefs, 'findUnresolvedXRefs', lambda: ['scene.max']),
                (self.rt.xrefs, 'getXRefFileCount', lambda root=None: 1),
                (self.binding, 'srcItemName', 'Wrong'), (self.external, 'baseObject', NS(anim=89)),
                (self.rt.objXRefMgr, 'recordCount', 0), (self.scene.tree, 'children', [])):
            with self.subTest(key=key):
                old = getattr(node, key)
                setattr(node, key, value)
                try:
                    stamp = self.collect()
                    self.assertFalse(stamp['verified'])
                    with self.assertRaises(ValueError):
                        native_references.verify(stamp, stamp)
                finally:
                    setattr(node, key, old)

    def test_before_apply(self):
        self.mod._apply = Mock()
        self.payload.write_text('{}', encoding='utf8')
        with self.assertRaisesRegex(ValueError, 'references changed'):
            self.mod.run(self.job)
        self.payload.write_text(json.dumps(dict(referenceStamp=self.collect())), encoding='utf8')
        Path(self.record.srcFileName).write_bytes(b'replaced')
        with self.assertRaisesRegex(ValueError, 'references changed'):
            self.mod.run(self.job)
        self.mod._apply.assert_not_called()
        self.rt.saveMaxFile.assert_not_called()

    def test_reopen(self):
        self.read()
        self.mod._apply = Mock(return_value=({}, {}, {}))

        def load(path, **kw):
            if path == self.job['target']:
                self.scene.hidden = True
            return True

        self.rt.loadMaxFile.side_effect = load
        with self.assertRaisesRegex(ValueError, 'references changed'):
            self.mod.run(self.job)
        self.rt.saveMaxFile.assert_called_once()

    def test_external_rename_and_membership(self):
        self.rt.execute = Mock()
        with self.assertRaisesRegex(ValueError, 'Cannot overwrite a reference'):
            self.mod._apply(dict(nodes=[dict(id='7', changes=['name'], name='Review')]), True, set())
        mapping = {'1': self.local, '7': self.external}
        for prior, incoming in [('1', '7'), ('7', '1')]:
            keys = (prior,)
            group = dict(id=max_named_sets._uid('Local', keys), name='Review', sourceName='Local',
                         sourceHash=max_named_sets._fingerprint(max_named_sets._rows(keys)),
                         members=max_named_sets._rows([incoming]))
            with self.assertRaisesRegex(ValueError, 'REFERENCE'):
                max_named_sets._plan(self.rt, mapping, [('Local', keys)], [group], patch=True)


if __name__ == '__main__':
    unittest.main()
