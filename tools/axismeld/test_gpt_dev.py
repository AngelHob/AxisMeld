# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline tests. Exercise a real temporary Git repository without any API access."""

from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import gpt_dev as dev


class DevTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.enterContext(patch.object(dev, 'ROOT', self.root))
        self.out = self.enterContext(redirect_stdout(StringIO()))
        self.http = self.enterContext(patch.object(dev.request, 'build_opener'))
        self.open = self.http.return_value.open
        self.enterContext(patch.object(dev, 'api_key', return_value='local-test-token'))
        self.name = 'scripts/unit.py'
        self.path = self.root / self.name
        self.path.parent.mkdir()
        self.path.write_bytes(b'# hidden\nx = 1\ny = 2\n')
        dev.git('init', '-q')
        dev.git('add', self.name)
        dev.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgsign=false',
                'commit', '-qm', 'baseline')
        self.task = dict(task='修改 x', files=[dict(path=self.name, lines=[[2, 2]], edit=True)])
        self.edit = dict(path=self.name, before='x = 1', after='x = 3')
        result = dict(diagnosis='change x', edits=[self.edit], checks=['check x'])
        self.reply = dict(status='completed', model='test', usage=dict(total_tokens=57),
                          output=[dict(type='message', content=[dict(type='output_text', text=json.dumps(result))])])

    def run_tool(self, *args):
        task = self.root / 'test.json'
        task.write_text(json.dumps(self.task), encoding='utf-8')
        self.open.return_value = BytesIO(json.dumps(self.reply).encode())
        with patch.object(sys, 'argv', ['gpt_dev', '--task', str(task), '--out', str(self.root), *args]):
            dev.main()

    def test_offline_and_missing_key_do_not_connect(self):
        self.run_tool()
        dev.api_key.assert_not_called()
        dev.api_key.return_value = ''
        with self.assertRaisesRegex(ValueError, 'OPENAI_API_KEY'):
            self.run_tool('--send')
        self.http.assert_not_called()

    def test_one_request_limits_context_and_checks_patch_without_applying(self):
        self.run_tool('--send')
        self.open.assert_called_once()
        req = self.open.call_args.args[0]
        self.assertEqual(req.full_url, 'https://api.openai.com/v1/responses')
        self.assertEqual(req.get_method(), 'POST')
        self.assertEqual(req.get_header('Authorization'), 'Bearer local-test-token')
        body = json.loads(req.data)
        self.assertFalse(body['store'])
        self.assertTrue(body['text']['format']['strict'])
        self.assertNotIn('hidden', body['input'])
        self.assertNotIn('local-test-token', str(body) + self.out.getvalue())
        run, = self.root.glob('axismeld-gpt-*')
        self.assertEqual(json.loads((run / 'usage.json').read_bytes())['usage']['total_tokens'], 57)
        diff = (run / 'change.patch').read_bytes()
        self.assertIn(b'+x = 3', diff)
        self.assertFalse(dev.git('status', '--porcelain', '--', self.name))
        dev.git('apply', '--check', '-', data=diff)

    def test_refusal_or_incomplete_is_not_a_patch(self):
        for response in ({'status': 'incomplete'}, dict(self.reply, output=[
                dict(type='message', content=[dict(type='refusal')])])):
            with self.assertRaises(ValueError):
                dev.parse_result(response)

    def test_http_error_is_redacted_and_never_retried(self):
        self.open.side_effect = dev.error.HTTPError(dev.ENDPOINT, 401, 'local-test-token', {}, None)
        with self.assertRaisesRegex(ValueError, '401') as exc:
            self.run_tool('--send')
        self.assertNotIn('local-test-token', str(exc.exception))
        self.open.assert_called_once()

    def test_only_committed_clean_sources(self):
        for name in ('scripts/../secret.py', '.env', 'scripts/untracked.py', 'C:/scripts/unit.py'):
            with self.assertRaises(ValueError):
                dev.prepare(dict(self.task, files=[dict(path=name)]), 'test', 200)
        self.path.write_bytes(b'x = 0\n')
        with self.assertRaisesRegex(ValueError, 'Local changes'):
            self.run_tool('--send')
        self.http.assert_not_called()

    def test_reject_unscoped_invalid_and_overlapping_edits(self):
        _, sources, _ = dev.prepare(self.task, 'test', 200)
        for edits in ([dict(self.edit, path='scripts/else.py')], [dict(self.edit, before='y = 2')],
                      [dict(self.edit, before=' = ')], [dict(self.edit, after='def !')],
                      [self.edit, self.edit], [dict(self.edit, shell='run')]):
            with self.assertRaises((ValueError, SyntaxError)):
                dev.make_patch(sources, edits)
        self.task['files'][0]['edit'] = False
        _, readonly, _ = dev.prepare(self.task, 'test', 200)
        with self.assertRaises(ValueError):
            dev.make_patch(readonly, [self.edit])

    def test_reject_secrets_large_inputs_and_redirects(self):
        for task in ('sk-' + 'X' * 40, 'a' * dev.MAX_BYTES):
            with self.assertRaises(ValueError):
                dev.prepare(dict(self.task, task=task), 'test', 200)
        with self.assertRaises(ValueError):
            dev.NoRedirect().redirect_request()
        with self.assertRaises(ValueError):
            dev.submit('local-test-token', b'local-test-token')
        self.http.assert_not_called()


if __name__ == '__main__':
    unittest.main()
