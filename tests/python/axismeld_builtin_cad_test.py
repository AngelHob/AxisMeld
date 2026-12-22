# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Built-in CAD delivery boundaries. No Blender or download needed."""
from hashlib import file_digest
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/axismeld'))
import builtin_cad as cad
import windows_delivery as delivery


class CadPackageTests(unittest.TestCase):
    def test_legacy_release_has_no_cad_dependencies(self):
        self.assertIsNone(delivery.stage_cad(SimpleNamespace(cad_digest=None), None, None))

    def test_input_rejected_before_staging(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / cad.WINDOWS).write_bytes(b'not the official input')
            with self.assertRaisesRegex(ValueError, 'unmodified'):
                cad.stage(root, root / 'runtime', root / 'sources.zip')
            self.assertEqual([p.name for p in root.iterdir()], [cad.WINDOWS])

    def test_identity_tracks_names_and_contents(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'a.py').write_bytes(b'source')
            target = root / 'kernel.pyd'
            target.write_bytes(b'kernel')
            expected = cad.fingerprint(root)
            cad.verify(root, expected)
            target.write_bytes(b'edit')
            with self.assertRaises(ValueError):
                cad.verify(root, expected)
            target.write_bytes(b'kernel')
            target.rename(root / 'renamed.pyd')
            with self.assertRaises(ValueError):
                cad.verify(root, expected)
            (root / 'renamed.pyd').unlink()
            with self.assertRaises(ValueError):
                cad.verify(root, expected)
            target.write_bytes(b'kernel')
            cache = root / '__pycache__'
            cache.mkdir()
            (cache / 'a.cpython-313.pyc').write_bytes(b'compiled')
            with self.assertRaises(ValueError):
                cad.verify(root, expected)
            cad.verify(root, expected, after_run=True)
            (cache / 'unexpected.py').touch()
            with self.assertRaises(ValueError):
                cad.verify(root, expected, after_run=True)

    def test_no_overwriting_foreign_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'existing'
            target.mkdir()
            marker = target / 'marker'
            marker.write_text('untouched')
            with self.assertRaises(FileExistsError):
                cad.stage(Path(folder), target, Path(folder) / 'new.zip')
            self.assertEqual(marker.read_text(), 'untouched')

    @unittest.skipUnless(os.getenv('AXISMELD_CAD_INPUTS'), 'Local, pinned CAD archives required')
    def test_offline_bundle(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            stage, release = directory / 'stage', directory / 'release'
            (stage / '5.4/scripts/modules').mkdir(parents=True)
            release.mkdir()
            args = SimpleNamespace(project_version='0.1.3', cad_inputs=Path(os.environ['AXISMELD_CAD_INPUTS']),
                                   cad_digest=(ROOT / cad.LOCK).read_text().strip())
            record = delivery.stage_cad(args, stage, release)
            target = stage / '5.4' / cad.PACKAGE
            sources = release / record['sourceFile']
            self.assertEqual(sources.name, 'AxisMeld-0.1.3-CAD-Sources.zip')
            with sources.open('rb') as handle:
                checksum = file_digest(handle, 'sha256').hexdigest()
            self.assertEqual(sources.with_suffix('.zip.sha256').read_text('ascii'),
                             f'{checksum}  {sources.name}\n')
            self.assertEqual(record['sourceSha256'], checksum)
            self.assertEqual(record['runtimeSha256'], cad.fingerprint(target))
            self.assertTrue((target / cad.KERNEL).is_file())
            self.assertFalse((target / 'blender_manifest.toml').exists())
            self.assertFalse(list(target.rglob('*.zip')))
            self.assertIn('0.20.1', (target / 'AXISMELD.txt').read_text('utf-8'))
            with ZipFile(sources) as archive:
                self.assertIsNone(archive.testzip())
                files = set(archive.namelist())
                self.assertTrue({'README.txt', 'kernel_build/CMakeLists.txt',
                                 'kernel_build/ext/SmPyBlenderExt.cpp',
                                 'third_party/eigen/Eigen/SparseCore',
                                 'third_party/pybind11_pkg/pybind11/include/pybind11/pybind11.h',
                                 'third_party/usd-brep/source/SmPyLib/src/SmPyMain.cpp',
                                 'blender_nurbs/__init__.py', 'tools/axismeld/prepare_nurbs_proto.py'} <= files)
                self.assertFalse(any(name.endswith('.pyd') for name in files))
                self.assertEqual(len(files), len(archive.infolist()))
                for path in target.rglob('*'):
                    if path.is_file() and path != target / cad.KERNEL:
                        rel = path.relative_to(target).as_posix()
                        self.assertEqual(archive.read('axismeld_nurbs/' + rel), path.read_bytes(), rel)


if __name__ == '__main__':
    unittest.main()
