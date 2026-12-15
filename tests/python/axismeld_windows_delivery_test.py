# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline unit checks for tools/axismeld/windows_delivery.py."""
import json
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/axismeld'))
import windows_delivery as wd


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.archive = self.root / 'preview.zip'
        self.dest = self.root / 'extract'
        self.source = 'a' * 40
        self.binary = 'b' * 64

    def make_zip(self, extra=None):
        manifest = dict(sourceCommit=self.source, nativeSourceCommit=self.source, binarySha256=self.binary,
                        files=[dict(path='blender.exe', size=2)])
        with zipfile.ZipFile(self.archive, 'w') as z:
            z.writestr(wd.PREFIX + '/' + wd.MANIFEST, json.dumps(manifest))
            z.writestr(wd.PREFIX + '/blender.exe', 'MZ')
            if extra:
                z.writestr(extra, '')
        return wd.digest(self.archive)

    def test_safe_archive(self):
        root = wd.extract(self.archive, self.dest, self.make_zip(), self.source, self.binary)
        self.assertEqual((root / 'blender.exe').read_bytes(), b'MZ')
        with self.assertRaises(FileExistsError):
            wd.extract(self.archive, self.dest, wd.digest(self.archive), self.source, self.binary)

    def test_bad_digest_or_source_creates_no_directory(self):
        sha = self.make_zip()
        for zip_hash, revision, binary in [('0' * 64, self.source, self.binary),
                                           (sha, 'c' * 40, self.binary), (sha, self.source, 'c' * 64)]:
            with self.assertRaises(ValueError):
                wd.extract(self.archive, self.dest, zip_hash, revision, binary)
            self.assertFalse(self.dest.exists())

    def test_path_aliases(self):
        for name in ('../x', '/x', 'C:/x', 'x:y', 'x\\y', 'x./z', 'x /z', 'x//y', 'x/./y',
                     'foo.', 'foo ', 'NUL', 'nul.txt', 'COM1.dat', 'con .exe', 'AUX', 'LPT².txt', 'a?b'):
            with self.subTest(name=name):
                self.assertFalse(wd.safe_member(wd.PREFIX + '/' + name))
        self.assertFalse(wd.safe_member('WrongRoot/blender.exe'))
        self.assertTrue(wd.safe_member(wd.PREFIX + '/5.4/scripts/modules/axismeld/__init__.py'))

    def test_archive_collisions_links_and_unlisted_files(self):
        link = zipfile.ZipInfo(wd.PREFIX + '/link')
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for extra in (wd.PREFIX + '/BLENDER.EXE', wd.PREFIX + '/Blender.exe/child',
                      wd.PREFIX + '/foreign.dll', link):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                wd.extract(self.archive, self.dest, self.make_zip(extra), self.source, self.binary)
            self.assertFalse(self.dest.exists())

    def test_candidate_checks_both_missing_and_added_files(self):
        runtime = self.root / 'install'
        runtime.mkdir()
        exe = runtime / 'blender.exe'
        exe.write_bytes(b'MZ')
        log = self.root / 'install.log'
        log.write_text(f'-- Installing: {runtime}\n-- Installing: {exe}\n', encoding='utf-8')
        wd.verify_install_log(runtime, log)
        exe.rename(runtime / 'foreign.dll')
        with self.assertRaises(ValueError):
            wd.verify_install_log(runtime, log)
        exe.write_bytes(b'MZ')
        with self.assertRaises(ValueError):
            wd.verify_install_log(runtime, log)

    def test_developer_defaults_cannot_override_portable_settings(self):
        args = SimpleNamespace(repo=self.root, cmake='cmake', generator='Visual Studio 18 2026')
        build = self.root / 'build'
        argv = list(map(str, wd.configure_command(args, build, build / 'bin/Release')))
        developer = next(i for i, s in enumerate(argv) if s.endswith('blender_developer.cmake'))
        for flag in ('-DWITH_WINDOWS_BUNDLE_CRT:BOOL=ON', '-DWITH_CYCLES_NATIVE_ONLY:BOOL=OFF',
                     '-DWITH_TESTS_SINGLE_BINARY:BOOL=OFF'):
            self.assertGreater(argv.index(flag), developer)

    def test_gui_requires_exact_runtime_and_successful_quit(self):
        log = self.root / 'run.log'
        suite = 'tool-switch'
        header = f"AXISMELD_TEST_BINARY {self.root / 'blender.exe'} SHA256 {self.binary} SUITE {suite}"
        lines = [header, wd.SUITES[suite], 'Blender quit']
        log.write_text('\n'.join(lines), encoding='utf-8')
        wd.validate_gui_log(log, suite, self.root, self.binary)
        for bad in (lines[:2], lines[1:], lines + [header], lines + ['Traceback (most recent call last):']):
            log.write_text('\n'.join(bad), encoding='utf-8')
            with self.assertRaises(ValueError):
                wd.validate_gui_log(log, suite, self.root, self.binary)


if __name__ == '__main__':
    unittest.main()
