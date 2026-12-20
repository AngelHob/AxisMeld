# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pure command planning. No CMake, CTest, host or working tree writes."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
repo = ROOT
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', type=Path, default=ROOT, help='Checkout supplying shared audit helpers')
    repo = parser.parse_args().repo.resolve(strict=True)
sys.path[:0] = [str(ROOT / 'tools/axismeld'), str(repo / 'tools/utils'), str(repo / 'tests/python')]
import windows_delivery as wd


class DeliveryTargets(unittest.TestCase):
    directory = Path('outside checkout/build')
    cmake = Path('tool chain/cmake.exe')

    def options(self, *extra):
        return wd.configure_parser().parse_args([
            'build', '--source', '1' * 40, '--work', str(self.directory.parent), '--cmake', str(self.cmake), *extra])

    def test_default_and_custom_parallelism(self):
        for extra, jobs in (((), 2), (('--jobs', '5'), 5)):
            args = self.options(*extra)
            plan = wd.build_plan(args, self.directory)
            self.assertEqual((plan['mode'], plan['targets'], plan['jobs']), ('all', [], jobs))
            self.assertEqual(plan['buildCommand'], [
                str(self.cmake), '--build', str(self.directory), '--config', 'Release',
                '--parallel', str(jobs), '--', '/p:CL_MPCount=2'])

    def test_build_only_delivery_dependencies(self):
        args = self.options('--delivery-targets', '--jobs', '8', '--stop-after', 'configure')
        plan = wd.build_plan(args, self.directory)
        self.assertEqual((plan['mode'], plan['jobs'], plan['requestedJobs']), ('delivery-targets', 1, 8))
        targets = ['blender-launcher', 'locales', 'bf_intern_draco_bridge', 'bf_intern_meshopt_bridge',
                   'BlendThumb', 'cycles_osl_shaders', *(name + '_test' for name in wd.NATIVE_TESTS), 'blender']
        self.assertEqual(plan['targets'], targets)
        self.assertEqual(plan['buildCommand'], [
            str(self.cmake), '--build', str(self.directory), '--config', 'Release',
            '--parallel', '1', '--target', *targets, '--', '/p:CL_MPCount=2'])
        baseline = self.options()
        self.assertEqual(plan['ctestCommand'], wd.build_plan(baseline, self.directory)['ctestCommand'])
        release = self.directory / 'bin/Release'
        self.assertEqual(wd.configure_command(args, self.directory, release),
                         wd.configure_command(baseline, self.directory, release))

    def test_standalone_install_inputs(self):
        flags = wd.build_flags(self.options('--delivery-targets'))
        for option in ('WITH_DRACO', 'WITH_MESHOPTIMIZER', 'WITH_BLENDER_THUMBNAILER',
                       'WITH_CYCLES', 'WITH_CYCLES_OSL'):
            self.assertEqual(flags[option], 'ON')
        with tempfile.TemporaryDirectory() as root:
            build, candidate = Path(root) / 'cache', Path(root) / 'candidate'
            binaries = build / 'lib' / 'Release'
            binaries.mkdir(parents=True)
            expected = ('blender.shared/bf_intern_draco_bridge.dll',
                        'blender.shared/bf_intern_meshopt_bridge.dll', 'BlendThumb.dll')
            for name in expected:
                with self.assertRaisesRegex(ValueError, 'Missing delivery library'):
                    wd.verify_delivery_libraries(build)
                (binaries / Path(name).name).write_bytes(name.encode())
            wd.verify_delivery_libraries(build)
            for name in expected:
                target = candidate / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with self.assertRaisesRegex(ValueError, 'Wrong installed library'):
                    wd.verify_delivery_libraries(build, candidate)
                target.write_bytes(b'old build')
                with self.assertRaisesRegex(ValueError, 'Wrong installed library'):
                    wd.verify_delivery_libraries(build, candidate)
                target.write_bytes(name.encode())
            wd.verify_delivery_libraries(build, candidate)

    def test_new_suite_is_required_in_build_filter_and_log(self):
        self.assertIn('editor_isolate_axismeld_isolate', wd.NATIVE_TESTS)
        self.assertIn('editor_masked_copy_axismeld_masked_copy', wd.NATIVE_TESTS)
        names = (*wd.NATIVE_TESTS, 'additional_native_suite')
        with patch.object(wd, 'NATIVE_TESTS', names):
            plan = wd.build_plan(self.options('--delivery-targets'), self.directory)
            self.assertEqual(plan['nativeTests'], list(names))
            self.assertEqual(plan['targets'][6:-1], [name + '_test' for name in names])
            test = plan['ctestCommand']
            self.assertEqual(test[:-1], [str(self.cmake.with_name('ctest.exe')), '--test-dir', str(self.directory),
                                         '-C', 'Release', '--no-tests=error', '--output-on-failure', '-R'])
            for name in names:
                self.assertRegex(name, test[-1])
                self.assertIsNone(re.search(test[-1], name + '_extra'))
            log = Mock()
            lines = [f'Test #{i}: {name} .... Passed 0.03 sec' for i, name in enumerate(names, 1)]
            log.read_text.return_value = '\n'.join(lines)
            wd.verify_native_tests(log)
            for last in ('', lines[-1].replace('Passed', 'Failed'), lines[-1].replace(' ....', '_other ....')):
                log.read_text.return_value = '\n'.join([*lines[:-1], last])
                with self.assertRaises(ValueError):
                    wd.verify_native_tests(log)

    def test_matching_directory_only(self):
        args = self.options('--delivery-targets')
        self.assertEqual(wd.build_directory(args), self.directory)
        args.work = (ROOT.parent / 'candidate').resolve()
        args.repo = ROOT.resolve()
        args.reuse_build = args.work.parent / 'previous' / 'build'
        with patch.object(Path, 'resolve', lambda path, **_kw: path):
            cache = dict(wd.build_flags(args), CMAKE_HOME_DIRECTORY=str(args.repo),
                         CMAKE_COMMAND=str(args.cmake), CMAKE_CACHEFILE_DIR=str(args.reuse_build),
                         CMAKE_INSTALL_PREFIX=str(args.reuse_build / 'bin/Release'),
                         CMAKE_GENERATOR=args.generator, CMAKE_GENERATOR_PLATFORM='x64')
            with patch.object(wd, 'cache_values', return_value=cache):
                self.assertEqual(wd.build_directory(args), args.reuse_build)
            for key in cache:
                with self.subTest(key=key), patch.object(
                        wd, 'cache_values', return_value={**cache, key: 'wrong'}), self.assertRaises(ValueError):
                    wd.build_directory(args)
            args.delivery_targets = False
            with self.assertRaises(ValueError):
                wd.build_directory(args)
            args.delivery_targets = True
            for directory in (args.repo, args.repo / 'build', args.repo.parent, args.work, args.work / 'build'):
                args.reuse_build = directory
                with self.assertRaises(ValueError):
                    wd.build_directory(args)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            wd.build_plan(self.options('--delivery-targets', '--jobs', '0'), self.directory)
        for names in ((), ('x', 'x'), ('x|.*',)):
            with patch.object(wd, 'NATIVE_TESTS', names), self.assertRaises(ValueError):
                wd.build_plan(self.options('--delivery-targets'), self.directory)

    def test_receipt_requires_both_real_commands(self):
        for extra in ((), ('--delivery-targets',)):
            plan = json.loads(json.dumps(wd.build_plan(self.options(*extra), self.directory)))
            steps = {key: {} for key in ('configure', 'test-install', 'install')}
            for key in ('build', 'ctest'):
                steps[key] = {'command': plan[key + 'Command'].copy()}
            wd.verify_build_plan(plan, steps)
            for key in steps:
                with self.assertRaises(ValueError):
                    wd.verify_build_plan(plan, {k: v for k, v in steps.items() if k != key})
            for key, index in (('build', 6), ('ctest', -1)):
                changed = deepcopy(steps)
                changed[key]['command'][index] = '9'
                with self.assertRaises(ValueError):
                    wd.verify_build_plan(plan, changed)
                with self.assertRaises(ValueError):
                    wd.verify_build_plan({**plan, key + 'Command': changed[key]['command']}, changed)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
