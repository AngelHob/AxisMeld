# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline only. Simulate installation files, private registration, and command results."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_upgrade as u


def hash_bytes(value):
    return sha256(value).hexdigest()


class UninstallPolling(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(u, 'invoke'))
        self.registration = self.enterContext(patch.object(u, 'registration'))
        self.sleep = self.enterContext(patch.object(u.time, 'sleep'))
        self.row = {}

    def remove(self):
        u.remove_test_install(self.root, 'a' * 32, None, self.row)

    @staticmethod
    def marked_for_deletion():
        error = OSError('test key marked for deletion')
        error.winerror = 1018
        return error

    def test_reread_after_key_marked_for_deletion(self):
        self.registration.side_effect = [self.marked_for_deletion(), {}, None]
        self.remove()
        self.assertEqual(self.registration.call_count, 3)
        self.assertEqual(self.sleep.call_count, 2)
        self.assertTrue(self.row['registryRemoved'] and self.row['uninstalled'])

    def test_deletion_still_has_a_deadline(self):
        self.registration.side_effect = self.marked_for_deletion()
        with patch.object(u.time, 'monotonic', side_effect=[0, 301]):
            with self.assertRaisesRegex(ValueError, 'Asynchronous uninstall incomplete'):
                self.remove()
        self.assertNotIn('registryRemoved', self.row)

    def test_registration_access_error_propagates(self):
        self.registration.side_effect = PermissionError('denied')
        with self.assertRaises(PermissionError):
            self.remove()
        self.sleep.assert_not_called()
        self.assertNotIn('uninstalled', self.row)


class Upgrade(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.registry = {}
        self.enterContext(patch.object(u, 'registration', side_effect=self.registry.get))
        self.process = self.enterContext(patch.object(u.subprocess, 'run', side_effect=self.simulate))
        self.enterContext(patch.object(u.subprocess, 'CREATE_NO_WINDOW', 0, create=True))
        self.enterContext(patch.object(u.time, 'sleep', side_effect=AssertionError('unexpected worker wait')))
        self.args = SimpleNamespace(output=self.root/'output')
        self.payloads = {}
        self.calls = []
        self.fault = ''
        for side in ('old', 'new'):
            self.fixture(side)

    def fixture(self, side, extra=None, version=None, source=None):
        folder = self.root/side
        folder.mkdir(exist_ok=True)
        version = version or '2026.12.18-'+side
        setup = folder/f'AxisMeld-{version}-Setup.exe'
        setup.write_bytes(b'not executable '+side.encode())
        archive = folder/'release.zip'
        files = {u.EXE: side.encode(), 'scripts/module.py': b'example'}
        files.update(extra or {})
        source = source if source is not None else hash_bytes(side.encode())[:40]
        manifest = dict(sourceCommit=source, nativeSourceCommit=source, schemaVersion=1, executable=u.EXE,
                        binarySha256=hash_bytes(files[u.EXE]), buildId=u.preview.tag_for(version),
                        build={'rehearsal': False},
                        files=[dict(path=k, sha256=hash_bytes(v), size=len(v)) for k, v in files.items()])
        if version == '0.1.1':
            manifest.update(projectVersion=version, nativeBuildId=manifest['buildId'],
                            previousBuildId=u.preview.tag_for(u.preview.LAST_LEGACY_VERSION),
                            previousSourceCommit=u.preview.LAST_LEGACY_SOURCE)
        files[u.MANIFEST] = json.dumps(manifest).encode()
        with zipfile.ZipFile(archive, 'w') as z:
            for name, data in files.items():
                z.writestr(u.PREFIX+name, data)
        helper = b'fake helper '+side.encode()
        receipt = dict(status='passed', installerFile=setup.name, installerSha256=u.digest(setup),
                       installerBytes=setup.stat().st_size, archiveSha256=u.digest(archive),
                       uninstallerSha256=hash_bytes(helper), fileCount=len(files), sourceCommit=source,
                       binarySha256=manifest['binarySha256'])
        if version == '0.1.1':
            receipt.update(projectVersion=version, buildId=manifest['buildId'])
        (folder/'receipt.json').write_text(json.dumps(receipt), encoding='utf8')
        self.payloads[setup] = (version, files | {u.HELPER: helper})
        for key, value in dict(setup=setup, setup_sha256=u.digest(setup), zip=archive,
                               zip_sha256=u.digest(archive), receipt=None).items():
            setattr(self.args, side+'_'+key, value)

    def simulate(self, command, *, env, cwd, **kw):
        token = env['AXISMELD_INSTALL_TEST_ID']
        self.assertRegex(token, '^[0-9a-f]{32}$')
        self.assertEqual({env[k] for k in ('TEMP', 'TMP', 'TMPDIR')}, {str(cwd)})
        self.assertEqual(cwd.parent, self.args.output)
        dest = cwd/u.TARGET
        exe = Path(command[0])
        self.calls.append((cwd.name, token, command[1]))
        if exe in self.payloads:
            self.assertEqual(command[1:], ['--install', str(dest)])
            version, files = self.payloads[exe]
            for name, content in files.items():
                path = dest/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            helper = dest/u.HELPER
            self.registry[token] = dict(DisplayName='AxisMeld', DisplayVersion=version, InstallLocation=str(dest),
                                        ManifestSha256=u.digest(dest/u.MANIFEST), HelperSha256=u.digest(helper),
                                        UninstallString=f'"{helper}"', QuietUninstallString=f'"{helper}" --quiet')
            if exe == self.args.new_setup:
                if self.fault == 'redirect':
                    self.registry[token]['InstallLocation'] = str(cwd)
                if self.fault == 'user':
                    (dest/u.USER_FILES[0]).write_bytes(b'changed')
                if self.fault == 'helper':
                    helper.write_bytes(b'unknown')
                if self.fault == 'stale' and cwd.name == 'portable':
                    (dest/'unexpected.py').write_bytes(b'stale')
        else:
            self.assertEqual(command, [str(dest/u.HELPER), '--quiet'])
            self.assertEqual(self.registry[token]['InstallLocation'], str(dest))
            worker = cwd/('AxisMeld-Uninstall-'+'f'*32+'.exe')
            worker.write_bytes(exe.read_bytes())
            for name in self.payloads[self.args.new_setup][1]:
                (dest/name).unlink()
            if self.fault != 'key':
                del self.registry[token]
        return SimpleNamespace(returncode=0)

    def execute(self, expected):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(u.run(self.args), expected)
        data = json.loads((self.args.output/'result.json').read_text('utf8'))
        self.assertIs(data['passed'], expected == 0)
        return data

    @unittest.skipUnless(sys.platform == 'win32', 'Windows command shape')
    def test_both_routes(self):
        runs = self.execute(0)['runs']
        self.assertFalse(self.registry)
        self.assertNotEqual(runs['registered']['testId'], runs['portable']['testId'])
        self.assertEqual(self.calls, [(track, runs[track]['testId'], verb)
                                     for track, count in [('registered', 2), ('portable', 1)]
                                     for verb in ['--install']*count+['--quiet']])
        for row in runs.values():
            self.assertTrue(row['uninstalled'] and row['registryRemoved'])
            self.assertEqual(row['afterUninstall']['files'], 4)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows command shape')
    def test_transition_from_rc6(self):
        self.fixture('old', version=u.preview.LAST_LEGACY_VERSION, source=u.preview.LAST_LEGACY_SOURCE)
        self.fixture('new', version='0.1.1')
        self.assertTrue(self.execute(0)['passed'])

    def test_previous_build_wrong_source(self):
        self.fixture('old', version=u.preview.LAST_LEGACY_VERSION, source='a' * 40)
        self.fixture('new', version='0.1.1')
        result = self.execute(1)
        self.assertIn('Previous release source mismatch', result['error'])
        self.assertEqual(result['runs'], {})
        self.process.assert_not_called()

    @unittest.skipUnless(sys.platform == 'win32', 'Windows command shape')
    def test_upgrade_skipping_rc6(self):
        self.fixture('old', version='2026.12.21-RC5')
        self.fixture('new', version='0.1.1')
        self.assertTrue(self.execute(0)['passed'])

    def test_reject_relabelled_semantic_release(self):
        self.fixture('new', version='0.1.1')
        path = self.args.new_setup.with_name('receipt.json')
        data = json.loads(path.read_text('utf8'))
        data['projectVersion'] = '0.1.2'
        path.write_text(json.dumps(data), encoding='utf8')
        self.assertIn('identity', self.execute(1)['error'])
        self.process.assert_not_called()

    def test_wrong_pin(self):
        self.args.new_zip_sha256 = '0'*64
        self.assertIn('pin mismatch', self.execute(1)['error'])
        self.process.assert_not_called()

    def test_invalid_archive(self):
        for name in ('../escape', 'text:stream', 'root/aux.txt', 'folder\\file', 'name.', 'dir//file'):
            with self.assertRaises(ValueError):
                u.entry_path(zipfile.ZipInfo(u.PREFIX + name))
        self.fixture('old', {'AXISMELD.exe': b'collision'})
        self.assertIn('Duplicate', self.execute(1)['error'])
        self.process.assert_not_called()

    def test_receipt_binding(self):
        self.args.old_receipt = self.args.new_setup.with_name('receipt.json')
        self.assertIn('receipt mismatch', self.execute(1)['error'])
        self.process.assert_not_called()

    def test_edited_portable_module(self):
        dest = u.fresh(self.root/u.TARGET)
        script = dest/'retired.py'
        source = b'# original'
        script.write_bytes(source)
        row = {}
        with patch.object(u, 'invoke') as install:
            u.check_retired_script(self.root, 'test', None, row, u.inventory(dest), script.name)
            install.assert_called_once_with(self.root, 'test', None, row, expected=1)
        self.assertEqual(script.read_bytes(), source)
        self.assertEqual(row['protectedEdit']['changed'], [])

    def test_rejected_upgrade_must_leave_edit_intact(self):
        dest = u.fresh(self.root/u.TARGET)
        script = dest/'retired.py'
        script.write_bytes(b'# original')
        with patch.object(u, 'invoke', side_effect=lambda *a, **kw: script.write_bytes(b'# replaced')):
            with self.assertRaisesRegex(ValueError, 'Inventory mismatch at protectedEdit'):
                u.check_retired_script(self.root, 'test', None, {}, u.inventory(dest), script.name)
        self.assertEqual(script.read_bytes(), b'# replaced')

    def test_guard(self):
        with self.assertRaises(ValueError):
            u.private_key('')
        with self.assertRaises(ValueError):
            u.fresh(self.root)
        self.process.assert_not_called()

    @unittest.skipUnless(sys.platform == 'win32', 'Windows command shape')
    def test_failed_cleanup(self):
        self.fault = 'key'
        row = self.execute(1)['runs']['registered']
        self.assertIn('cleanupError', row)
        self.assertFalse(row['registryRemoved'])

    @unittest.skipUnless(sys.platform == 'win32', 'Windows command shape')
    def test_unexpected_data(self):
        self.fault = 'stale'
        row = self.execute(1)['runs']['portable']
        self.assertEqual(row['upgraded']['unexpected'], ['unexpected.py'])
        self.assertTrue(row['registryRemoved'])
        self.assertIn('cleanupError', row)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows command shape')
    def test_changed_user_file(self):
        self.fault = 'user'
        row = self.execute(1)['runs']['registered']
        self.assertEqual(row['upgraded']['changed'], [u.USER_FILES[0]])

    @unittest.skipUnless(sys.platform == 'win32', 'Windows command shape')
    def test_wrong_helper_or_registration(self):
        for fault in ('helper', 'redirect'):
            self.fault = fault
            self.args.output = self.root/fault
            row = self.execute(1)['runs']['registered']
            self.assertIn('cleanupError', row)
            self.assertNotIn('--quiet', [verb for _, _, verb in self.calls])


if __name__ == '__main__':
    unittest.main()
