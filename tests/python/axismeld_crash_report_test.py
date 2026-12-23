# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Windows observer state transitions with synthetic data and no external services."""

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import crash_report as report


@unittest.skipUnless(sys.platform == 'win32', 'Windows crash observer')
class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(report, 'root', return_value=self.root))
        self.token = self.enterContext(patch.object(report, 'token_for', return_value='synthetic'))
        self.post = self.enterContext(patch.object(report, 'post_issue', return_value=('sent', 17)))
        self.store = self.enterContext(patch.object(report.ct, 'WinDLL')).return_value
        self.consent = self.root / 'consent'
        self.consent.write_text('a' * 32, encoding='ascii')
        self.offline = report.JOURNAL.pack(0x41584d31, 0xC0000005, 0, 0, *([0] * 64))
        self.path = self.record()

    def record(self, version='5.4.0'):
        return report.record(self.offline, 0, version, 'abcdef12')

    def read(self):
        return json.loads(self.path.read_text('ascii'))

    def test_competing_observer(self):
        def overlap(grant):
            self.token.side_effect = None
            report.deliver(self.path)
            return 'synthetic'

        self.token.side_effect = overlap
        report.deliver(self.path)
        self.post.assert_called_once()
        self.assertEqual(self.read()['state'], 'sent')
        self.assertEqual(self.read()['issue'], 17)

    def test_preflight_write_failure(self):
        with patch.object(Path, 'replace', side_effect=PermissionError()), self.assertRaises(PermissionError):
            report.deliver(self.path)
        self.post.assert_not_called()
        self.assertEqual(self.read()['state'], 'pending')
        self.assertFalse(list(self.root.glob('*.tmp')))
        self.assertFalse(list(self.root.glob('*.stamp')))
        report.deliver(self.path)
        self.post.assert_called_once()

    def test_receipt_write_failure(self):
        original = report.save

        def save(path, item):
            if item['state'] == 'sent':
                raise PermissionError()
            original(path, item)

        with patch.object(report, 'save', side_effect=save), self.assertRaises(PermissionError):
            report.deliver(self.path)
        self.assertEqual(self.read()['state'], 'unknown')
        report.deliver(self.path)
        self.post.assert_called_once()

    def test_revoke_retry(self):
        self.store.CredDeleteW.return_value = False
        with patch.object(report.ct, 'get_last_error', return_value=5), self.assertRaises(OSError):
            report.revoke()
        self.assertTrue(report.removal_pending())
        self.assertIsNone(report.grant_id())
        report.deliver(self.path)
        self.post.assert_not_called()
        with patch.object(report.ct, 'get_last_error', return_value=1168):
            report.revoke()
        self.assertFalse(report.removal_pending())
        self.assertEqual(self.store.CredDeleteW.call_count, 2)

    def test_offline_retry_button(self):
        (self.root / 'revoking').touch()
        self.assertIsNone(report.grant_id())
        bpy = Mock()
        bpy.types.Operator = object
        bpy.app.online_access = False
        bpy.app.translations.locale = 'en_US'
        spec = importlib.util.spec_from_file_location('axismeld.crash_ui', Path(report.__file__).with_name('crash_ui.py'))
        ui = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, bpy=bpy):
            spec.loader.exec_module(ui)
            ui._observer = None
            layout = Mock()
            ui.draw(layout)
            button = layout.column.return_value.row.return_value.row.return_value
            self.assertTrue(button.enabled)
            self.assertEqual(button.operator.return_value.action, 'DISABLE')
            operator = ui.WM_OT_axismeld_crash_reports()
            operator.action = 'DISABLE'
            operator.report = Mock()
            context = Mock()
            with patch.object(report, 'revoke', side_effect=OSError()):
                self.assertEqual(operator.execute(context), {'CANCELLED'})
            context.area.tag_redraw.assert_called_once()

    def test_revoke_before_post(self):
        def revoke(grant):
            report.revoke()
            return 'synthetic'

        self.token.side_effect = revoke
        report.deliver(self.path)
        self.post.assert_not_called()
        self.assertNotEqual(self.read()['state'], 'unknown')
        self.assertFalse(list(self.root.glob('*.stamp')))
        self.consent.write_text('b' * 32, encoding='ascii')
        report.deliver(self.path)
        self.post.assert_not_called()
        self.token.side_effect = None
        report.deliver(self.record())
        self.post.assert_called_once()

    def test_revoke_during_preflight_save(self):
        original = report.save

        def save(path, item):
            original(path, item)
            if item['state'] == 'unknown':
                report.revoke()

        with patch.object(report, 'save', side_effect=save):
            report.deliver(self.path)
        self.post.assert_not_called()
        self.assertEqual(self.read()['state'], 'local')
        self.assertFalse(list(self.root.glob('*.stamp')))

    def test_prompt_cannot_undo_revocation(self):
        self.consent.unlink()
        for pending in (False, True):
            def prompt(*args):
                self.consent.write_text('b' * 32, encoding='ascii')
                if pending:
                    (self.root / 'revoking').touch()
                    self.consent.unlink()
                else:
                    report.revoke()
                args[6].value = 'ghp_' + 'X' * 24
                return 0

            with self.subTest(pending=pending), patch.object(report.ct, 'windll') as lib:
                lib.credui.CredUIPromptForCredentialsW.side_effect = prompt
                self.assertFalse(report.authorize(False))
                lib.advapi32.CredWriteW.assert_not_called()
                self.assertFalse(self.consent.exists())

    def test_new_prompt_after_completed_revoke(self):
        def prompt(*args):
            args[6].value = 'ghp_' + 'X' * 24
            return 0

        report.revoke()
        with patch.object(report.ct, 'windll') as lib:
            lib.credui.CredUIPromptForCredentialsW.side_effect = prompt
            lib.advapi32.CredWriteW.return_value = True
            self.assertTrue(report.authorize(False))
            lib.advapi32.CredWriteW.assert_called_once()
            self.assertIsNotNone(report.grant_id())
            self.assertNotEqual(report.grant_id(), 'a' * 32)
            report.deliver(self.path)
            self.post.assert_not_called()

    def test_receipt_does_not_replace_edited_record(self):
        def during_post(*args):
            data = self.read()
            data['note'] = 'local note'
            report.save(self.path, data)
            return 'sent', 18

        self.post.side_effect = during_post
        report.deliver(self.path)
        self.post.assert_called_once()
        self.assertEqual(self.read()['note'], 'local note')
        self.assertNotIn('issue', self.read())

    def test_rate_limit_does_not_consume_unattempted_signature(self):
        report.deliver(self.record('5.3.0'))
        report.deliver(self.path)
        self.assertEqual(self.read()['state'], 'suppressed')
        self.assertEqual(len(list(self.root.glob('signature-*.stamp'))), 1)
        with patch.object(report.time, 'time', return_value=time.time() + 1900):
            report.deliver(self.record())
        self.assertEqual(self.post.call_count, 2)

    def test_retention_during_post_preserves_unrelated_files(self):
        paths = ['crash-000.txt.json', 'crash-1000000000000000000-12345678.json',
                 'signature-notes.stamp', 'signature-1234567890123456.stamp']
        for name in paths:
            (self.root / name).write_bytes(b'local notes')

        def during_post(*args):
            with patch.object(report.time, 'time', return_value=time.time() + 90000):
                for _ in range(20):
                    self.record()
            self.assertFalse(self.path.exists())
            return 'sent', 18

        self.post.side_effect = during_post
        report.deliver(self.path)
        self.post.assert_called_once()
        self.assertFalse(self.path.exists())
        self.assertEqual(len(report.recent()), 20)
        for name in paths:
            self.assertEqual((self.root / name).read_bytes(), b'local notes')


if __name__ == '__main__':
    unittest.main()
