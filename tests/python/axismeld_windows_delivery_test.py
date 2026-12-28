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

    def test_builtin_cad_is_checked_outside_host_scripts(self):
        version = self.root / '5.4'
        (version / 'scripts/modules').mkdir(parents=True)
        args = SimpleNamespace(scripts={}, script_blobs={}, removed=set(), cad_digest=None)
        wd.verify_scripts(args, self.root, packaged=True)  # Historical source.
        args.cad_digest = '0' * 64
        with self.assertRaises(ValueError):
            wd.verify_scripts(args, self.root, packaged=True)
        folder = version / wd.cad.PACKAGE
        folder.mkdir(parents=True)
        module = folder / '__init__.py'
        module.write_text('ok', encoding='utf-8')
        args.cad_digest = wd.cad.fingerprint(folder)
        wd.verify_scripts(args, self.root, packaged=True)
        module.write_text('changed', encoding='utf-8')
        with self.assertRaises(ValueError):
            wd.verify_scripts(args, self.root, packaged=True, after_run=True)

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
                     '-DWITH_TESTS_SINGLE_BINARY:BOOL=OFF', '-DWITH_ASSERT_RELEASE:BOOL=OFF',
                     '-DWITH_PYTHON_SAFETY:BOOL=ON'):
            self.assertGreater(argv.index(flag), developer)

    def test_developer_assertions_do_not_leak_into_distribution_builds(self):
        parser = wd.configure_parser()
        base = ['build', '--work', str(self.root), '--source', 'a' * 40]
        developer = parser.parse_args([*base, '--developer-asserts'])
        public = parser.parse_args(base)
        expected = wd.build_flags(public)
        self.assertEqual(expected['WITH_ASSERT_RELEASE'], 'OFF')
        self.assertEqual(wd.build_flags(developer), {**expected, 'WITH_ASSERT_RELEASE': 'ON'})
        for args in (developer, public):
            argv = list(map(str, wd.configure_command(args, self.root, self.root / 'bin/Release')))
            flag, = [s for s in argv if s.startswith('-DWITH_ASSERT_RELEASE:')]
            self.assertEqual(flag, '-DWITH_ASSERT_RELEASE:BOOL=' + wd.build_flags(args)['WITH_ASSERT_RELEASE'])
        self.assertEqual(wd.BUILD_FLAGS, expected)

    def test_release_tree_has_one_entry_and_preserves_native_install(self):
        runtime, stage = self.root / 'native', self.root / 'stage'
        files = {
            'blender.exe': b'MZ application', 'blender-launcher.exe': b'MZ launcher',
            'blender_debug_gpu.cmd': b'debug', 'factory.CMD': b'factory', 'extra.bat': b'batch',
            'blender.shared/core.dll': b'MZ core', 'ucrtbase.dll': b'MZ runtime',
            'license/LICENSE.txt': b'license', 'portable/README.txt': b'portable',
            '5.4/python/bin/python.exe': b'MZ python', '5.4/scripts/helper.cmd': b'helper',
            'blender.pdb': b'debug symbols',
        }
        for rel, data in files.items():
            target = runtime / rel
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(data)
        skipped = wd.stage_payload(runtime, stage, ['blender.pdb'])
        self.assertEqual(set(skipped), {'blender.pdb', 'blender-launcher.exe', 'blender_debug_gpu.cmd',
                                       'factory.CMD', 'extra.bat'})
        expected = {name: data for name, data in files.items() if name not in skipped}
        expected['AxisMeld.exe'] = expected.pop('blender.exe')
        self.assertEqual({p.relative_to(stage).as_posix(): p.read_bytes()
                          for p in stage.rglob('*') if p.is_file()}, expected)
        self.assertEqual({p.relative_to(runtime).as_posix(): p.read_bytes()
                          for p in runtime.rglob('*') if p.is_file()}, files)
        self.assertEqual(wd.digest(stage / 'AxisMeld.exe'), wd.digest(runtime / 'blender.exe'))

    def test_package_readme_and_manifest_match_the_only_entry(self):
        stage = self.root / 'stage'
        stage.mkdir()
        (stage / 'AxisMeld.exe').write_bytes(b'MZ')
        args = SimpleNamespace(source=self.source, tag='axismeld-0.1.1-preview', library='a' * 40,
                               project_version='0.1.1',
                               previous_tag=wd.preview.tag_for(wd.preview.LAST_LEGACY_VERSION),
                               previous_source=wd.preview.LAST_LEGACY_SOURCE, binary_sha256=wd.digest(stage / 'AxisMeld.exe'),
                               build_flags={}, rehearsal=False)
        wd.make_manifest(args, {'resources': [], 'resource_fingerprint': 'f' * 64,
                                'startup_source_sha256': 'a' * 64}, stage, {})
        manifest = wd.read(stage / wd.MANIFEST)
        self.assertEqual(manifest['executable'], 'AxisMeld.exe')
        self.assertEqual(manifest['projectVersion'], args.project_version)
        wd.preview.check_manifest(manifest, args.project_version)
        readme = (stage / wd.README).read_text(encoding='utf-8')
        self.assertIn('启动 AxisMeld.exe', readme)
        self.assertIn('Run AxisMeld.exe', readme)
        self.assertIn('Documents/AxisMeld/5.4', readme)
        self.assertIn('independent Blender', readme)
        self.assertNotIn('blender.exe', readme.casefold())

    def test_new_gui_receipt_rejects_original_binary_path(self):
        log = self.root / 'run.log'
        suite = 'tool-switch'
        for exe in ('AxisMeld.exe', 'blender.exe'):
            header = f"AXISMELD_TEST_BINARY {self.root / exe} SHA256 {self.binary} SUITE {suite}"
            log.write_text('\n'.join([header, wd.SUITES[suite], 'Blender quit']), encoding='utf-8')
            if exe == 'AxisMeld.exe':
                wd.validate_gui_log(log, suite, self.root, self.binary, 'AxisMeld.exe')
            else:
                with self.assertRaises(ValueError):
                    wd.validate_gui_log(log, suite, self.root, self.binary, 'AxisMeld.exe')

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
