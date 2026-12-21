# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline preview numbering checks. No native runtime required."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/axismeld'))
import preview_version as preview
import windows_delivery as wd

RC6 = 'axismeld-2026.12.21-rc6-preview'
FIRST_TAG = 'axismeld-0.1.1-preview'
VERSION = '0.1.1'


class PreviewTests(unittest.TestCase):
    def test_native_source(self):
        version = preview.source_version((ROOT / preview.IDENTITY).read_text(encoding='utf-8'))
        self.assertGreaterEqual(preview.version_key(version), preview.version_key(VERSION))
        legacy = '  return "0.1.0-dev";'
        self.assertEqual(preview.source_version(legacy, historical=True), '0.1.0-dev')
        with self.assertRaises(ValueError):
            preview.source_version(legacy)

    def test_order(self):
        preview.check_increase(VERSION, RC6)
        preview.check_increase('0.1.10', 'axismeld-0.1.9-preview')
        preview.check_increase('0.2.0', 'axismeld-0.1.99-preview', [RC6])
        preview.check_increase('1.0.0', 'axismeld-0.9.99-preview')
        for bad in ('2026.12.20-RC100', '2026.12.21-RC6', '2026.12.21-RC07',
                    '2027.02.29-RC1', '2027.01.01-RC0', '2027.1.1-RC1', '2027.01.01-rc1',
                    '00.1.1', '0.01.1', '0.1.01', '0.1', '0.1.1.1', 'v0.1.1', '0.1.1-preview', '0.1.1+rev'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                preview.version_key(bad)
        for version, tag in (('0.1.2', RC6), (VERSION, 'axismeld-2026.12.21-rc5-preview'),
                             ('0.1.0', FIRST_TAG), ('0.1.9', 'axismeld-0.1.10-preview'),
                             ('2027.01.01-RC1', FIRST_TAG), (VERSION, 'axismeld-0.1.0-preview')):
            with self.subTest(version=version, tag=tag), self.assertRaises(ValueError):
                preview.check_increase(version, tag)
        for existing in (FIRST_TAG, 'axismeld-0.2.0-preview', 'axismeld-2026.12.22-rc1-preview'):
            with self.assertRaises(ValueError):
                preview.check_increase(VERSION, RC6, [existing])
        with self.assertRaisesRegex(ValueError, 'predates'):
            preview.check_increase('0.1.3', FIRST_TAG, ['axismeld-0.1.2-preview'])

    @patch.object(wd, 'git')
    @patch.object(wd, 'committed_version', return_value=VERSION)
    def test_package(self, committed, git):
        git.side_effect = lambda repo, cmd, *args: b'{}' if cmd == 'show' else b''
        args = SimpleNamespace(source='f' * 40, repo=ROOT, tag=FIRST_TAG, previous_tag=RC6,
                               previous_source=preview.LAST_LEGACY_SOURCE, rehearsal=False)
        self.assertEqual(wd.check_package_version(args), VERSION)
        for changes in (dict(tag=RC6), dict(previous_source=None, previous_tag=None),
                        dict(previous_tag=FIRST_TAG), dict(previous_source='b' * 40)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                wd.check_package_version(SimpleNamespace(**(vars(args) | changes)))
        git.side_effect = [b'', b'{"releaseUrl":"published","buildId":"axismeld-0.1.1-preview"}']
        with self.assertRaisesRegex(ValueError, 'newer'):
            wd.check_package_version(args)
        git.side_effect = [b'', b'{"releaseUrl":"published","buildId":"axismeld-0.1.1-preview"}']
        committed.side_effect = ['0.1.2', VERSION]
        args.previous_source, args.previous_tag = 'b' * 40, FIRST_TAG
        args.tag = 'axismeld-0.1.2-preview'
        self.assertEqual(wd.check_package_version(args), '0.1.2')

    def test_candidate(self):
        for value in (VERSION, '0.1.0-dev', '2026.12.21-RC6', '0.1.2', ''):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp, patch.object(wd, 'command') as run:
                args = SimpleNamespace(work=Path(tmp), candidate=Path(tmp), project_version=VERSION)
                line = f'AxisMeld {value} (based on Blender 5.4.0 Alpha)\n' if value else ''
                (args.work / 'candidate-version.log').write_text(line, encoding='utf-8')
                if value == VERSION:
                    wd.check_candidate_version(args)
                else:
                    with self.assertRaisesRegex(ValueError, '--version'):
                        wd.check_candidate_version(args)
                self.assertEqual(run.call_args.args[2], [args.candidate / wd.NATIVE_EXE, '--version'])

    def test_manifest(self):
        data = dict(projectVersion=VERSION, buildId=FIRST_TAG, nativeBuildId=FIRST_TAG, previousBuildId=RC6,
                    previousSourceCommit=preview.LAST_LEGACY_SOURCE, build=dict(rehearsal=False))
        preview.check_manifest(data, VERSION)
        for changes in (dict(projectVersion='0.1.0-dev'), dict(nativeBuildId=RC6),
                        dict(buildId=RC6), dict(previousBuildId=FIRST_TAG), dict(previousBuildId=None),
                        dict(previousSourceCommit='f' * 40), dict(build=dict(rehearsal='false'))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                preview.check_manifest(data | changes, VERSION)


if __name__ == '__main__':
    unittest.main()
