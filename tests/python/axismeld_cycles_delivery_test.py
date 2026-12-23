# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Windows release checks without running any GPU or loading native binaries."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/axismeld'))
import windows_delivery as wd
import cycles_delivery as gpu


class CyclesDelivery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.version = self.root / '5.4'
        self.lib = self.version / 'scripts/addons_core/cycles/lib'
        self.lib.mkdir(parents=True)
        for name in gpu.KERNELS:
            (self.lib / name).write_bytes(b'\x28\xb5\x2f\xfd' + name.encode())
        self.aot = self.root / 'cycles_kernel_oneapi_aot.dll'
        (self.root / 'blender.exe').write_bytes(self.aot.name.encode() + b'\x00')
        for folder, names in [('blender.shared', gpu.SHARED), ('blender.crt', gpu.CRT), ('.', [self.aot.name])]:
            path = self.root / folder
            path.mkdir(exist_ok=True)
            if folder != '.':
                files = ''.join(f'<file name="{name}"/>' for name in names)
                (path / (folder + '.manifest')).write_text(f'<assembly>{files}</assembly>', encoding='utf8')
            for name in names:
                (path / name).write_bytes(b'MZ' + bytes(58) + b'\x40\0\0\0PE\0\0\x64\x86')

    def inventory(self):
        return gpu.inventory(self.root, self.version, 'blender.exe')

    def test_inventory_and_legacy_boundary(self):
        self.assertFalse(wd.requires_gpu('0.1.5'))
        self.assertFalse(wd.requires_gpu(wd.preview.LEGACY_BINARY))
        self.assertTrue(wd.requires_gpu('0.1.6'))
        self.assertTrue(wd.requires_gpu('0.1.10'))
        data = self.inventory()
        self.assertEqual(len(data['kernels']), 38)
        self.assertEqual(len(data['libraries']), 11)

    def test_missing_and_corrupt_kernel(self):
        kernel = self.lib / 'kernel_sm_86.cubin.zst'
        kernel.write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError, 'Zstandard'):
            self.inventory()
        kernel.unlink()
        with self.assertRaisesRegex(ValueError, 'kernel_sm_86'):
            self.inventory()

    def test_runtime_dependencies(self):
        loader = self.root / 'blender.shared/ze_loader.dll'
        loader.rename(loader.with_suffix('.missing'))
        with self.assertRaises(FileNotFoundError):
            self.inventory()
        loader.write_bytes(b'other binary')
        with self.assertRaisesRegex(ValueError, 'x64'):
            self.inventory()

    def test_loader_must_be_in_shared_manifest(self):
        manifest = self.root / 'blender.shared/blender.shared.manifest'
        manifest.write_text(manifest.read_text().replace('ze_loader.dll', 'missing.dll'))
        with self.assertRaisesRegex(ValueError, 'ze_loader'):
            self.inventory()

    def test_oneapi_reference_and_stale_jit(self):
        (self.root / 'blender.exe').write_bytes(b'other build')
        with self.assertRaisesRegex(ValueError, 'reference'):
            self.inventory()
        (self.root / 'cycles_kernel_oneapi_jit.dll').touch()
        with self.assertRaisesRegex(ValueError, 'AOT'):
            self.inventory()

    def test_build_command_and_unicode_temp(self):
        args = wd.configure_parser().parse_args([
            'build', '--source', '0' * 40, '--work', str(self.root), '--cycles-kernels', 'kernels',
            '--optix-root', 'sdk', '--ocloc-dir', 'intel/bin'])
        build = Path('cache')
        argv = wd.configure_command(args, build, build / 'bin/Release')
        self.assertIn('-DOPTIX_INCLUDE_DIR:PATH=sdk/include', argv)
        self.assertIn('-DOCLOC_INSTALL_DIR:PATH=intel/bin', argv)
        self.assertIn('-DWITH_CYCLES_ONEAPI_BINARIES:BOOL=ON', argv)
        self.assertIn('-DCYCLES_ONEAPI_INTEL_BINARIES_ARCH:STRING=dg2;mtl;arl-h;bmg;lnl;ptl', argv)
        before = os.environ.copy()
        args.work = self.root / '中文'
        with self.assertRaisesRegex(ValueError, 'ASCII'):
            wd.compiler_environment(args, build)
        self.assertEqual(before, dict(os.environ))


if __name__ == '__main__':
    unittest.main()
