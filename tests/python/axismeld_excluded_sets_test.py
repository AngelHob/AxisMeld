# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline tests. --fixtures points to tests/python in an unchanged checkout."""
import argparse
from pathlib import Path
import sys
import unittest


parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
parser.add_argument('--members', type=Path)
args, rest = parser.parse_known_args()
fixtures = args.fixtures.resolve(strict=True)
sys.path.insert(0, str(fixtures))
import axismeld_face_bookmark_bindings_test as base
from axismeld.exchange import set_members


class Excluded(unittest.TestCase):
    setUp = base.Bindings.setUp
    seed = base.Bindings.seed
    capture = base.Bindings.capture
    skipped = base.Bindings.skipped

    def export(self, scope='b', *, selected=False, max_only=False):
        data = dict(nodes=[n for n in base.fixture.payload()['nodes'] if n['id'] in scope])
        base.api.capture(self.ctx, data, {key: self.mapping[key] for key in scope},
                         full_scene=not selected, objects_only=max_only)
        self.assertEqual([n['id'] for n in data.pop('nodes')], list(scope))
        return data

    def test_hidden(self):
        quick = [base.source(base.fixture.group('o', 'Private', 'a'))]
        for domain, items in [('POINT', [1]), ('EDGE', [[0, 1]]), ('FACE', [0])]:
            member = dict(id='a', domain=domain, items=items)
            quick.append(base.source(dict(id=domain, name='Fast' + domain, members=[member])))
        self.seed(self.face, quick=quick)
        self.assertEqual(self.export(selected=True), {})
        self.skipped(self.export(max_only=True), 'PARTIAL', 'Private')
        self.assertEqual(self.capture('b', whole=True), {})
        self.assertNotIn('warnings', self.export('ab'))
        result = self.export()
        self.assertEqual(set(result), {'warnings'})
        warnings = result['warnings']
        self.assertEqual(len(warnings), 3)
        self.assertEqual(sum('×3' in line for line in warnings), 1)
        for message in warnings:
            self.assertIn('OUT_OF_SCOPE', message)
            self.assertNotRegex(message, 'Panel|Private|Fast|[0-9a-f]{32}')

    def test_partial(self):
        self.seed(base.source(base.fixture.face('f', 'Both', 'a', 'b')))
        result = self.export()
        self.skipped(result, 'PARTIAL_OR_COPY', 'Both')
        self.assertEqual(len(result['warnings']), 1)

    def test_same_name(self):
        self.seed(self.face, base.source(base.fixture.face('g', 'Second', 'b')))
        base.rename(self.a, 'Second')
        result = self.export()
        self.assertEqual(result['faceBookmarks'], [base.fixture.face('', 'Second', 'b')])
        warning, = result['warnings']
        self.assertNotIn('Second', warning)
        self.assertIn('OUT_OF_SCOPE', warning)

    def test_other_scene_and_corruption(self):
        self.seed(self.face)
        all_objects = self.ctx.scene.objects
        self.ctx.scene.objects = base.fixture.Objects([self.b])
        self.assertEqual(self.export(), {})
        self.ctx.scene.objects = all_objects
        self.a.axismeld_face_bookmarks = 'AMFB1:Personal'
        self.a.axismeld_component_sets = 'AMCS1:Personal'
        self.assertEqual(self.export(selected=True), {})
        errors = self.export()['warnings']
        self.assertEqual(len(errors), 2)
        for message in errors:
            self.assertIn('DATA', message)
            self.assertNotIn('Personal', message)

    def test_missing_and_copies(self):
        self.seed(self.face, quick=[base.source(base.fixture.group('o', 'Gone', 'a'))])
        self.a.axismeld_quick_members = ''
        alias = base.fixture.Object('Alias')
        alias.axismeld_face_bookmarks = self.a.axismeld_face_bookmarks
        self.ctx.scene.objects.append(alias)
        warnings = self.export()['warnings']
        self.assertEqual(len(warnings), 2)
        for message in warnings:
            self.assertIn('×1', message)
            self.assertIn('OUT_OF_SCOPE', message)
            self.assertNotRegex(message, 'Gone|Panel|Alias')


if __name__ == '__main__':
    expected = Path(__file__).resolve().parents[2] / base.EXCHANGE / 'set_members.py'
    assert Path(set_members.__file__).resolve() == expected, set_members.__file__
    unittest.main(argv=[sys.argv[0], 'Excluded', *rest])
