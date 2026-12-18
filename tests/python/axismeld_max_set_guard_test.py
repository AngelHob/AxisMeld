# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline Max worker domain checks. No installed DCC or exchange parent required."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


EXCHANGE = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'
OBJECT = dict(id='1', domain='OBJECT', items=[])
FACE = dict(id='1', domain='FACE', items=[0])


def request(*members):
    return dict(quickSetsVersion=1, quickSets=[dict(id='', name='Local', members=list(members))])


class Guard(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.rt = Mock()
        self.rt.getNumNamedSelSets.return_value = 0
        with patch.object(sys, 'path', [str(EXCHANGE), *sys.path]), patch.dict(
                sys.modules, pymxs=Mock(runtime=self.rt), native_references=Mock()):
            import max_direct
            self.worker = max_direct
            self.sets = max_direct.named_sets
        self.worker._references = Mock(return_value=[])
        self.worker._shared_nodes = Mock(return_value=[])
        self.worker._progress = Mock()
        self.worker._apply = Mock(side_effect=AssertionError('geometry touched'))

    def test_unsupported_before_edits(self):
        cases = [('DOMAIN', {key: value}) for key, value in (
            ('faceBookmarksVersion', 1), ('faceBookmarks', []),
            ('faceBookmarks', request(FACE)['quickSets']),
            ('isolateSets', []), ('isolateSetsVersion', 1), ('quickSetMeshes', {}))]
        cases.extend(('NODE', request(OBJECT, bad)) for bad in (
            FACE, dict(FACE, domain='POINT'), dict(FACE, domain='EDGE'),
            dict(OBJECT, items=[0]), dict(OBJECT, faces=[0])))
        cases.append(('VERSION', dict(quickSetsVersion=True, quickSets=[])))
        payload = self.folder / 'scene.json'
        target = self.folder / 'new.max'
        for reason, data in cases:
            scene = dict(request(OBJECT), nodes=[dict(id='1')])
            scene.update(data)
            payload.write_text(json.dumps(scene), encoding='utf8')
            for mode in ('PATCH', 'CREATE'):
                with self.subTest(mode=mode, data=data), patch.dict(sys.modules, native_references=Mock()):
                    with self.assertRaisesRegex(ValueError, reason + '$'):
                        self.worker.run(dict(mode=mode, payload=str(payload), target=str(target), source='demo.max'))
            with self.assertRaisesRegex(ValueError, reason + '$'):
                self.sets.apply(self.rt, scene, {}, (), patch=True)
        self.worker._apply.assert_not_called()
        self.rt.getNumNamedSelSets.assert_not_called()
        self.rt.saveMaxFile.assert_not_called()
        self.assertFalse(target.exists())

    def test_old_and_object_requests_reach_snapshot(self):
        for data in ({}, dict(quickSetsVersion=1, quickSets=[]), request(OBJECT)):
            self.assertEqual(self.sets.snapshot(self.rt, request=data), ())
        self.assertEqual(self.rt.getNumNamedSelSets.call_count, 3)


if __name__ == '__main__':
    unittest.main()
