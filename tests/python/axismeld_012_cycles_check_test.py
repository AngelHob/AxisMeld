# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Synthetic log and result boundaries. These tests never start a GPU process."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_012_cycles_check import classify
from axismeld_016_cycles_gpu import sample_batches


class VerificationTest(unittest.TestCase):
    def setUp(self):
        self.probe = dict(compiled=True, errors=[], devices=[dict(name='test', driver_ok=True)], ze_init_gpu_only='0x0')
        self.render = dict(backend='HIP', passed=True, device='test', batches=dict(preview=[2], final=[2]))

    def test_no_device_and_missing_drivers(self):
        no_devices = dict(self.probe, devices=[])
        self.assertEqual(classify('HIP', False, no_devices), 'NO_DEVICE')
        self.assertEqual(classify('HIP', True, no_devices), 'DEVICE_FAILED')
        self.assertEqual(classify('ONEAPI', True, dict(self.probe, ze_init_gpu_only='0x78000001')), 'DEVICE_FAILED')
        self.assertEqual(classify('ONEAPI', False, dict(no_devices, errors=['loader'])), 'DEPENDENCY_FAILED')
        self.assertEqual(classify('HIP', True, self.probe), 'ENUMERATED')

    def test_two_stages_and_fallback(self):
        good = 'Using precompiled kernel.'
        self.assertEqual(classify('HIP', True, self.probe, render=self.render, log=good), 'GPU_RENDERED')
        self.assertEqual(classify('HIP', True, self.probe, render=self.render), 'KERNEL_UNCONFIRMED')
        for wrong in (dict(batches=dict(final=[4])), dict(backend='ONEAPI'), dict(device='other'), dict(passed=False)):
            self.assertEqual(classify('HIP', True, self.probe, render=self.render | wrong, log=good), 'DEVICE_FAILED')
        for text in ('Falling back to CPU', 'device: CPU (cpu)'):
            self.assertEqual(classify('HIP', True, self.probe, render={}, log=text), 'CPU_FALLBACK')

    def test_samples_match_selected_backend_and_device(self):
        for backend in ('HIP', 'ONEAPI'):
            lines = [line for stage in ('preview', 'final') for line in (
                'GPU_STAGE ' + stage, f'Rendered 2 samples in 1 s (0.5 seconds per sample), device: {backend} (test)')]
            self.assertEqual(sample_batches(lines, backend, 'test'), self.render['batches'])
            for wrong in (lines[:2], [*lines, lines[1].replace(backend, 'CPU')]):
                with self.assertRaises(ValueError):
                    sample_batches(wrong, backend, 'test')


if __name__ == '__main__':
    unittest.main()
