# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""A set-only Max update must cross both sides of the native hand-off."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld.exchange import direct


def request():
    return dict(version=1, fps=24, start=0, end=1, nodes=[],
                maxComponentEditsVersion=1,
                maxComponentEdits=[dict(handle='2', domain='POINT', name='ProbeSet', items=[1, 5],
                                        sourceHash=direct.fingerprint([0, 4]), topologyHash='0' * 64)])


class Route(unittest.TestCase):
    def test_whitelist_only_with_checked_read(self):
        raw = dict(quickSetsVersion=1, quickSets=[], maxComponentSetsVersion=1, nodes=[dict(id='2', type='MESH')],
                   maxComponentSets=[dict(handle='2', domain='POINT', name='ProbeSet', items=[0, 4])],
                   maxComponentWritable=['2'])
        direct.validate_max_sets(raw, reading=True)
        for bad in (['9'], ['2', '2'], ['02'], [2], {}, None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                direct.validate_max_sets(dict(raw, maxComponentWritable=bad), reading=True)
        for bad in (dict(maxComponentWritable=[]), raw):
            with self.assertRaises(ValueError):
                direct.validate_max_sets(bad, patch=True)

    def test_patch_only_and_invalid_requests(self):
        direct.validate_max_sets(request(), patch=True)
        for opts in ({}, dict(reading=True), dict(patch=True, reading=True)):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                direct.validate_max_sets(request(), **opts)
        row = request()['maxComponentEdits'][0]
        for bad in (dict(handle='01'), dict(items=[]), dict(items=[1, 1]), dict(items=[True]),
                    dict(domain='EDGE', items=[[3, 2]]), dict(domain='OBJECT'), dict(extra=0),
                    dict(sourceHash='x'), dict(topologyHash=None), dict(items=[0, 4])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                direct.validate_max_sets(dict(request(), maxComponentEdits=[dict(row, **bad)]), patch=True)
        for data in (dict(request(), maxComponentEditsVersion=True), dict(request(), maxComponentEdits=[]),
                     dict(request(), maxComponentEdits=[row, dict(row, name=row['name'].upper())])):
            with self.assertRaises(ValueError):
                direct.validate_max_sets(data, patch=True)

    def run_job(self, extension, confirmation):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            source, target = root / ('source' + extension), root / ('out' + extension)
            source.write_bytes(b'original')
            def worker(mode, old, result, work, payload):
                self.assertEqual(mode, 'PATCH')
                self.assertEqual(old, source)
                self.assertEqual(json.loads(payload.read_text(encoding='utf8')), request())
                result.write_bytes(b'changed')
                report = dict(ok=True, objects=1, meshes=1)
                if confirmation is not None:
                    report['max_component_sets'] = confirmation
                return report

            with patch.object(direct, '_valid_scene_file', return_value=True), \
                    patch.object(direct, '_work', return_value=nullcontext(root)), \
                    patch.object(direct, '_job', side_effect=worker) as job:
                def write():
                    return direct.write(target, request(), source=source, sha=direct.digest(source))
                if extension != '.max':
                    with self.assertRaises(ValueError):
                        write()
                    job.assert_not_called()
                    self.assertFalse(target.exists())
                elif type(confirmation) is int and confirmation == 1:
                    self.assertEqual(write()['max_component_sets'], 1)
                    self.assertEqual(target.read_bytes(), b'changed')
                    job.assert_called_once()
                else:
                    with self.assertRaises(RuntimeError):
                        write()
                    self.assertFalse(target.exists())
                self.assertEqual(source.read_bytes(), b'original')

    def test_native_names_are_never_truncated_to_the_local_label(self):
        data = request()
        data['maxComponentEdits'][0]['name'] = '组' * 84 + '甲'
        direct.validate_max_sets(data, patch=True)

    def test_membership_only_patch(self):
        self.run_job('.max', 1)

    def test_missing_or_wrong_receipt_cannot_publish(self):
        for value in (None, True, 0, 2):
            with self.subTest(value=value):
                self.run_job('.max', value)

    def test_no_maya_fallback(self):
        for ext in ('.ma', '.mb'):
            with self.subTest(ext=ext):
                self.run_job(ext, None)


if __name__ == '__main__':
    unittest.main()
