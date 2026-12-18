# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline Max import reports, using the exchange UI's actual operator methods."""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch


parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
args, other = parser.parse_known_args()
sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
import axismeld_exchange_ui_test as fixture


WORKER = 'Max sub-object sets skipped / 已跳过 Max 子对象命名集  '
LOCAL = '3ds Max component set skipped / 已跳过 3ds Max 组件集  '
EXPORT = '3ds Max skips component sets on / 3ds Max 不传递此物体上的组件集  '


class Labels(unittest.TestCase):
    def setUp(self):
        module = Path(__file__).resolve().parents[2] / 'scripts/startup/bl_ui/space_axismeld_exchange.py'
        with patch.object(fixture, 'MODULE', module):
            fixture.ExchangeUITest.setUp(self)

    def test_operator(self):
        source = self.folder / 'Panel.max'
        source.write_bytes(b'max')
        native = Mock()
        native.load.return_value = dict(objects=2, quick_sets=1, max_component_sets=6,
                                        warnings=[WORKER + 'HIDDEN_OR_FROZEN 8'] * 2)
        with patch.dict(sys.modules, {'axismeld.exchange': NS(native_scene=native)}):
            for language, named, local, warning in (
                    ('zh_HANS', '命名选择集', '本地组件集', '隐藏或冻结'),
                    ('en_US', 'Named Selection Sets', 'Local component sets', 'hidden or frozen')):
                self.context.preferences.view.language = language
                op = self.ui.AXISMELD_OT_import_max(filepath=str(source), transfer='NATIVE', trusted=True)
                self.assertEqual(op.execute(self.context), {'FINISHED'})
                skipped, done = op.report.call_args_list
                self.assertEqual(skipped.args[0], {'WARNING'})
                self.assertIn(warning, skipped.args[1])
                self.assertIn('#8', skipped.args[1])
                self.assertEqual(done.args[0], {'INFO'})
                self.assertTrue(done.args[1].endswith(f'  2  ·  {named}  1  ·  {local}  6'), done)
                for bad in (0, -1, None, True, '2'):
                    text = self.ui._set_count(self.context, dict(quick_sets=2, max_component_sets=bad), '.max')
                    self.assertEqual(text, f'  ·  {named}  2')
                self.assertEqual(self.ui._set_count(self.context, dict(max_component_sets=3), '.max'),
                                 f'  ·  {local}  3')
                self.assertEqual(self.ui._set_count(self.context, dict(max_component_sets=3), '.mb'), '')

    def test_reasons(self):
        title = 'Panel [A]  (B) · 壳体'
        worker = ('IDENTITY XREF STACK_OR_TYPE SHARED HIDDEN_OR_FROZEN EMPTY_OR_UNAVAILABLE INDICES '
                  'ENDPOINTS AMBIGUOUS_EDGE RING FOCUS LEVEL LABEL CLEAR PINNED ACTIVE_LEVEL '
                  'RESTORE_FAILED PRIVATE_READ_REQUIRED STANDALONE_REQUIRED VERSION UNAVAILABLE NEW_CODE')
        local = ('MISSING_OBJECT INSTANCE NAME_OR_DOMAIN DUPLICATE DATA EDGE_ENDPOINTS INDEX ORDER '
                 'EMPTY TOPOLOGY UNSUPPORTED_MESH MISSING_MESH DUPLICATE_FACE FACE_RING NEW_CODE')
        for language, heading, boundary, levels in (
                ('zh_HANS', '已跳过组件集', '无法写入 .max', ('点', '边', '面')),
                ('en_US', 'Component sets skipped', 'cannot be written to .max', ('vertices', 'edges', 'faces'))):
            self.context.preferences.view.language = language
            for code in worker.split():
                msg = self.ui._set_message(self.context, WORKER + code, '.max')
                self.assertIn(heading, msg)
                self.assertNotIn(code, msg)
            for domain, level in zip(('POINT', 'EDGE', 'FACE'), levels):
                wire = '3ds Max: ' + WORKER + 'INDICES 42/' + domain
                msg = self.ui._set_message(self.context, wire, '.max')
                self.assertIn('#42 · ' + level, msg)
                self.assertNotIn(domain, msg)
            for code in local.split():
                wire = f'{LOCAL}{title}  ({code})'
                msg = self.ui._set_message(self.context, wire, '.max')
                self.assertIn(heading, msg)
                self.assertIn(title, msg)
                self.assertNotIn(code, msg)
                self.assertEqual(self.ui._set_message(self.context, wire, '.ma'), wire)
            wire = EXPORT + title + '  (MAX_COMPONENT_UNSUPPORTED)'
            self.assertIn(boundary, self.ui._set_message(self.context, wire, '.max'))
            self.assertEqual(self.ui._set_message(self.context, title, '.max'), title)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0], *other])
