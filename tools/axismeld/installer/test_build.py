# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check Windows installer output handoff without compiling or installing anything."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build


def locked(code):
    error = PermissionError('in use')
    error.winerror = code
    return error


class OutputPathTests(unittest.TestCase):
    def test_reject_link_before_resolving(self):
        requested = Path('release')
        with (patch.object(build.os.path, 'lexists', return_value=True) as exists,
              patch.object(Path, 'resolve', side_effect=AssertionError('followed output link'))):
            with self.assertRaisesRegex(ValueError, 'new output directory'):
                build.output_path(requested)
            exists.assert_called_once_with(requested)

    def test_only_resolve_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            with patch.object(Path, 'resolve', autospec=True, return_value=parent) as resolve:
                self.assertEqual(build.output_path(parent / 'release'), parent / 'release')
                resolve.assert_called_once_with(parent)

    def test_dangling_directory_link(self):
        with tempfile.TemporaryDirectory() as directory:
            link = Path(directory) / 'release'
            target = Path(directory) / 'missing'
            if sys.platform == 'win32':
                # A junction needs no developer-mode symlink privileges.
                import _winapi
                target.mkdir()
                _winapi.CreateJunction(str(target), str(link))
                target.rename(target.with_name('moved'))
            else:
                link.symlink_to(target, target_is_directory=True)
            self.assertFalse(link.exists())
            self.assertTrue(build.os.path.lexists(link))
            with self.assertRaisesRegex(ValueError, 'new output directory'):
                build.output_path(link)
            self.assertTrue(build.os.path.lexists(link))
            self.assertFalse(target.exists())


class RenameTests(unittest.TestCase):
    @patch.object(build.time, 'sleep')
    def test_transient_lock(self, sleep):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source'
            target = Path(directory) / 'target'
            source.mkdir()
            output = source / 'setup.exe'
            output.write_bytes(b'tested')
            handle = Mock()
            failures = iter([5, 32, 33])

            def rename(dest):
                if code := next(failures, None):
                    raise locked(code)
                return source.rename(dest)

            handle.rename.side_effect = rename
            build.rename_output(handle, target)
            self.assertEqual((target / output.name).read_bytes(), b'tested')
            self.assertFalse(source.exists())
            self.assertEqual(sleep.call_count, 3)

    @patch.object(build.time, 'sleep')
    def test_destination_created_while_waiting(self, sleep):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'target'
            source = Mock()
            source.rename.side_effect = locked(32)
            sleep.side_effect = lambda _: target.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):
                build.rename_output(source, target)
            self.assertEqual(target.read_bytes(), b'keep')
            source.rename.assert_called_once()

    @patch.object(build.time, 'sleep')
    def test_bounded_retry_and_unrelated_failure(self, sleep):
        with tempfile.TemporaryDirectory() as directory:
            for code, calls in [(5, 9), (3, 1)]:
                with self.subTest(code=code):
                    source = Mock()
                    source.rename.side_effect = error = locked(code)
                    with self.assertRaises(OSError) as raised:
                        build.rename_output(source, Path(directory) / 'result')
                    self.assertIs(raised.exception, error)
                    self.assertEqual(source.rename.call_count, calls)
            self.assertEqual(sleep.call_count, 8)


if __name__ == '__main__':
    unittest.main()
