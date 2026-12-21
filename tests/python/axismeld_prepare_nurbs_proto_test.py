# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline tests. Supply --archive to also audit the official Windows release."""

import argparse
import ast
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/axismeld'))
import prepare_nurbs_proto as adapter


class Prepare(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / 'input.zip'
        self.output = self.root / 'adapted.zip'

    def test_foreign_archive_is_never_loaded(self):
        self.source.write_bytes(b'X' * adapter.SOURCE_SIZE)
        with patch.object(adapter, 'ZipFile', side_effect=AssertionError('unverified input read')):
            with self.assertRaisesRegex(ValueError, 'unmodified'):
                adapter.prepare(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_existing_file_and_in_place_edit_are_refused(self):
        self.source.write_bytes(b'original')
        self.output.write_bytes(b'owned')
        for path in (self.output, self.source):
            with self.assertRaises(FileExistsError):
                adapter.prepare(self.source, path)
        self.assertEqual(b'owned', self.output.read_bytes())
        self.assertEqual(b'original', self.source.read_bytes())

    def test_extension_filename_must_be_zip(self):
        with self.assertRaisesRegex(ValueError, 'zip'):
            adapter.prepare(self.source, self.root / 'output.py')

    def test_keymap_anchor_must_be_unique(self):
        anchor = b'kc = bpy.context.window_manager.keyconfigs.addon\n'
        for text in (b'', 2 * anchor):
            with self.assertRaisesRegex(ValueError, 'toolpie.py'):
                adapter._adapt('toolpie.py', text)
        self.assertNotIn(b'keyconfigs.addon', adapter._adapt('toolpie.py', anchor + b'other = 1\n'))
        with self.assertRaises(SyntaxError):
            adapter._adapt('toolpie.py', anchor + b'def invalid(\n')

    def test_incomplete_step_adapter_is_rejected(self):
        for source in ('begin', 'end', 'begin end end', 'begin begin end', 'end begin'):
            with self.assertRaises(ValueError):
                adapter._replace_block(source, 'begin', 'end', 'replacement')

    def test_synthetic_fault_preserves_neighboring_files(self):
        with ZipFile(self.source, 'x') as stream:
            for name in adapter.KEYMAP_FILES.union(adapter._CHANGES):
                stream.writestr(name, b'invalid')
        before = self.source.read_bytes()
        with patch.multiple(adapter, SOURCE_SIZE=len(before), SOURCE_SHA256=hashlib.sha256(before).hexdigest()):
            with self.assertRaises(ValueError):
                adapter.prepare(self.source, self.output)
        self.assertEqual(list(self.root.iterdir()), [self.source])
        self.assertEqual(before, self.source.read_bytes())


def audit(archive):
    """Do not load the kernel. Verify exact member contents and stable rebuilds."""
    with tempfile.TemporaryDirectory() as directory:
        dest = Path(directory) / 'candidate.zip'
        digest = adapter.prepare(archive, dest)
        assert adapter.prepare(archive, dest.with_name('second.zip')) == digest
        assert hashlib.sha256(dest.read_bytes()).hexdigest() == digest
        with ZipFile(archive) as source, ZipFile(dest) as out:
            assert out.namelist() == [*source.namelist(), 'AXISMELD.txt']
            actual = {name for name in source.namelist() if source.read(name) != out.read(name)}
            assert actual == adapter.KEYMAP_FILES.union(adapter._CHANGES)
            for name in out.namelist():
                if name.endswith('.py'):
                    text = out.read(name).decode('utf-8')
                    ast.parse(text, filename=name)
                    assert 'keyconfigs.addon' not in text, name
                if name.endswith('.pyd'):
                    assert source.read(name) == out.read(name)
        print('Verified all release members, unchanged kernel and independent rebuild', digest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path)
    args, other = parser.parse_known_args()
    if args.archive:
        if not __debug__:
            raise RuntimeError('Run with assertions enabled')
        audit(args.archive)
    unittest.main(argv=[sys.argv[0], *other])
