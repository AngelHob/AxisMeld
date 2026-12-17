# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Standalone process and file-boundary tests. These do not require an Autodesk license."""

import json
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld import exchange
from axismeld.exchange import max_worker, maya_worker


def _max_container(version=4):
    """Synthetic CFB header plus two sectors. Only Max validates scene contents."""
    shift = 9 if version == 3 else 12
    data = bytearray(3 * (1 << shift))
    data[:8] = bytes.fromhex('D0CF11E0A1B11AE1')
    struct.pack_into('<5H', data, 24, 0x3e, version, 0xfffe, shift, 6)
    return bytes(data)


class SceneExchangeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.work = self.root / '临时 directory'
        self.work.mkdir()
        self.src = self.root / 'scene & (中文); 1.fbx'
        self.src.write_bytes(b'test input')
        self.dest = self.work / 'new.mb'
        self.header = b'FOR8' + bytes(64)
        self.ok = dict(ok=True, objects=2, meshes=1)

    def test_scene_alias_cannot_switch_host(self):
        # Simulate a file symlink even where creating one requires elevated privileges.
        alias = self.root / 'scene.max'
        actual = self.root / 'other.ma'
        actual.write_bytes(b'//Maya ASCII' + bytes(64))
        resolve = Path.resolve

        def resolve_alias(path, *args, **kwargs):
            return actual if path == alias else resolve(path, *args, **kwargs)

        with patch.object(Path, 'resolve', resolve_alias), patch.object(exchange, 'find_program') as find:
            with self.assertRaisesRegex(RuntimeError, 'extension'):
                exchange.convert(alias, self.work / 'output.fbx', self.work)
            find.assert_not_called()

    def test_program_lookup(self):
        with patch.dict(os.environ, {'ProgramFiles': str(self.root)}, clear=True):
            maya = self.root / 'Autodesk/Maya2026/bin/mayapy.exe'
            newer = self.root / 'Autodesk/Maya2027/bin/mayapy.exe'
            for program in (maya, newer):
                program.parent.mkdir(parents=True)
                program.touch()
            self.assertEqual(exchange.find_program('.ma'), maya)
            self.assertEqual(exchange.find_program('.mb'), maya)
            self.assertIsNone(exchange.find_program('.fbx'))
            os.environ['AXISMELD_MAYAPY'] = str(newer)
            self.assertEqual(exchange.find_program('.mb'), newer)
            os.environ['AXISMELD_MAYAPY'] = 'relative.exe'
            self.assertIsNone(exchange.find_program('.mb'))
            if os.name == 'nt':
                command = self.root / 'wrapper.cmd'
                command.touch()
                os.environ['AXISMELD_MAYAPY'] = str(command)
                self.assertIsNone(exchange.find_program('.ma'))

    def test_max_bake_follows_source_frames(self):
        params = {}
        node = SimpleNamespace(isAnimated=True)
        rt = SimpleNamespace(FBXEXPORTER=object(), pluginManager=SimpleNamespace(loadClass=lambda _: None),
                             FBXExporterSetParam=lambda key, value=True: params.update({key: value}),
                             objects=[node], frameRate=25, animationRange=SimpleNamespace(
                                 start=SimpleNamespace(frame=-1.25), end=SimpleNamespace(frame=23.5)))
        max_worker._fbx_plugin(rt, False)
        self.assertTrue(params['Animation'])
        self.assertTrue(params['BakeAnimation'])
        self.assertTrue(params['BakeResampleAnimation'])
        self.assertEqual(params['Resampling'], 25.0)
        self.assertEqual((params['BakeFrameStart'], params['BakeFrameEnd'], params['BakeFrameStep']), (-2, 24, 1))
        params.clear()
        node.isAnimated = False
        max_worker._fbx_plugin(rt, False)
        self.assertFalse(params['Animation'])
        self.assertNotIn('BakeAnimation', params)
        self.assertNotIn('Resampling', params)

    def test_max_program_lookup(self):
        default = self.root / 'Autodesk/3ds Max 2026/3dsmax.exe'
        registered = self.root / 'installed/3dsmax.exe'
        override = self.root / '指定版本/3dsmax.exe'
        batch = self.root / '指定版本/3dsmaxbatch.exe'
        for program in (default, registered, override, batch):
            program.parent.mkdir(parents=True, exist_ok=True)
            program.touch()
        with patch.dict(os.environ, {'ProgramFiles': str(self.root)}, clear=True), \
                patch.object(exchange, '_max_installation', return_value=registered.parent) as lookup:
            self.assertEqual(exchange.find_program('.max'), registered)
            lookup.return_value = None
            self.assertEqual(exchange.find_program('.max'), default)
            os.environ['AXISMELD_3DSMAXBATCH'] = str(batch)
            self.assertEqual(exchange.find_program('.max'), batch)
            os.environ['AXISMELD_3DSMAX'] = str(override)
            self.assertEqual(exchange.find_program('.max'), override)
            self.assertIsNone(exchange.find_program('.mb'))
            script = self.root / '3dsmax.cmd'
            script.touch()
            for key, other in (('AXISMELD_3DSMAX', batch), ('AXISMELD_3DSMAXBATCH', override)):
                for invalid in (override.name, other, script, self.root / 'missing/3dsmax.exe'):
                    os.environ[key] = str(invalid)
                    self.assertIsNone(exchange.find_program('.max'))
                del os.environ[key]

    def launch_max(self, source, target, output, *, standalone=True, max_fps=None, code=0, log=None):
        program = self.root / '3ds Max 2026' / ('3dsmax.exe' if standalone else '3dsmaxbatch.exe')
        worker = self.root / 'max_worker.py'
        worker.write_bytes(b'# isolated worker')
        inherited = dict.fromkeys(('PYTHONPATH', 'PYTHONHOME', 'PYTHONUSERBASE', 'PYTHONSTARTUP',
                                   'ADSK_3DSMAX_STARTUPSCRIPTS_ADDON_DIR', 'ADSK_3DSMAX_PLUGINS_ADDON_DIR'), 'bad')

        def run(command, directory, env):
            self.assertEqual(directory.parent, self.work)
            script = str(directory / worker.name)
            options = ['-i', str(directory / '3dsmax.ini'), '-p', str(directory / 'plugin.ini'),
                       '-log', str(directory / 'max.log')]
            if standalone:
                self.assertEqual(command, [str(program), '-silent', '-safescene', 'on', *options,
                                           '-U', 'PythonHost', script])
                self.assertEqual(env['AXISMELD_MAX_STANDALONE'], '1')
            else:
                self.assertEqual(command, [str(program), script, '-safescene', 'on', '-dm', 'on', *options,
                                           '-listenerlog', str(directory / 'listener.log')])
                self.assertNotIn('AXISMELD_MAX_STANDALONE', env)
            self.assertEqual((directory / worker.name).read_bytes(), worker.read_bytes())
            for name in ('3dsmax.ini', 'plugin.ini'):
                self.assertTrue((directory / name).is_file())
            self.assertTrue(inherited.keys().isdisjoint(env))
            for key, name in (('TEMP', 'temp'), ('TMP', 'temp'), ('TMPDIR', 'temp'),
                              ('ADSK_3DSMAX_APPDATA_DIR', 'appdata'), ('ADSK_3DSMAX_AUTOBACKUP_DIR', 'autobackup')):
                self.assertEqual(Path(env[key]), directory / name)
                self.assertTrue(Path(env[key]).is_dir())
            self.assertEqual(Path(env['AXISMELD_EXCHANGE_JOB']), directory / 'job.json')
            job = json.loads((directory / 'job.json').read_text(encoding='utf-8'))
            report = directory / 'report.json'
            payload = dict(source=str(source), target=str(target), report=str(report))
            if target.suffix.lower() == '.max' and max_fps is not None:
                payload['fps'] = max_fps
            self.assertEqual(job, payload)
            if log is not None:
                (directory / ('max.log' if standalone else 'process.log')).write_bytes(log)
            report.write_text(json.dumps(self.ok), encoding='utf-8')
            target.write_bytes(output)
            return code

        with patch.dict(os.environ, inherited, AXISMELD_MAX_STANDALONE='1'), \
                patch.object(exchange, '__file__', str(self.root / '__init__.py')), \
                patch.object(exchange, 'find_program', return_value=program), patch.object(exchange, '_run', run):
            return exchange.convert(source, target, self.work, max_fps=max_fps)

    def test_max_job_and_isolation(self):
        scene = self.work / '场景 & (1);.MAX'
        ole = _max_container()
        fbx = b'Kaydara FBX Binary' + bytes(64)
        self.assertEqual(self.launch_max(self.src, scene, ole, max_fps=24), self.ok)
        self.assertEqual(self.launch_max(scene, self.work / '返回.fbx', fbx, max_fps=30), self.ok)
        self.assertEqual(self.launch_max(self.src, self.work / 'batch.max', ole, standalone=False), self.ok)
        self.assertEqual(len(list(self.work.glob('worker-*'))), 3)
        self.assertEqual(self.src.read_bytes(), b'test input')
        self.assertEqual(scene.read_bytes(), ole)
        with self.assertRaisesRegex(RuntimeError, 'Invalid or empty 3ds Max'):
            self.launch_max(self.src, self.work / 'renamed.max', fbx)
        with self.assertRaisesRegex(RuntimeError, 'Invalid or empty 3ds Max'):
            self.launch_max(self.src, self.work / 'truncated.max', ole[:-1])

    def test_max_container_before_launch(self):
        scene = self.work / 'input.max'
        for version, size in ((3, 512), (4, 4096)):
            original = _max_container(version)
            scene.write_bytes(original)
            self.assertTrue(exchange._valid_scene_file(scene))
            damaged = [original[:33], original[:size], original[:-1], original[:-size]]
            for offset in (0, 26, 28, 30, 32):
                changed = bytearray(original)
                changed[offset] ^= 0xff
                damaged.append(changed)
            with patch.object(exchange, 'find_program', return_value=None) as lookup:
                for index, content in enumerate(damaged):
                    with self.subTest(version=version, case=index):
                        scene.write_bytes(content)
                        with self.assertRaisesRegex(RuntimeError, 'Invalid 3ds Max'):
                            exchange.convert(scene, self.work / 'unused.fbx', self.work)
                        self.assertEqual(scene.read_bytes(), content)
                lookup.assert_not_called()

    def test_max_direct_timeout_progress(self):
        from axismeld.exchange import max_process

        def timeout(command, directory, env, seconds):
            self.assertEqual(seconds, 180)
            (directory / 'progress.json').write_text(
                '{"stage":"NORMALS","current":42,"total":170}', encoding='utf-8')
            raise exchange.subprocess.TimeoutExpired(command, seconds)

        with patch.object(exchange, 'find_program', return_value=self.root / '3dsmax.exe'), \
                patch.object(max_process, 'run_private', side_effect=timeout):
            with self.assertRaises(RuntimeError) as caught:
                exchange._run_job('.max', self.work, {}, direct=True)
            message = str(caught.exception)
            self.assertIn('Processing normals', message)
            self.assertIn('处理法线', message)
            self.assertIn('42/170', message)
            self.assertNotIn('licensing', message)
            with self.assertRaises(RuntimeError) as caught:
                exchange._run_job('.max', self.work, {})
            self.assertEqual(str(caught.exception), exchange._TIMEOUT_ERROR)

        def spawn(command, *, cwd, **kwargs):
            (cwd / 'progress.json').write_text('{"stage":"SETS","current":0,"total":0}', encoding='utf-8')
            return SimpleNamespace(wait=wait)

        def wait(timeout):
            self.assertEqual(timeout, 180)
            raise exchange.subprocess.TimeoutExpired([], timeout)

        with patch.object(exchange.subprocess, 'Popen', side_effect=spawn), patch.object(exchange, '_stop_tree') as stop:
            for ext, program in (('.max', '3dsmaxbatch.exe'), ('.ma', 'mayapy.exe')):
                with patch.object(exchange, 'find_program', return_value=self.root / program), \
                        self.assertRaises(RuntimeError) as caught:
                    exchange._run_job(ext, self.work, {}, direct=True)
                if ext == '.max':
                    self.assertIn('命名选择集', str(caught.exception))
                    self.assertNotIn('0/0', str(caught.exception))
                else:
                    self.assertEqual(str(caught.exception), exchange._TIMEOUT_ERROR)
            self.assertEqual(stop.call_count, 2)

    def test_max_progress_file_boundary(self):
        path = self.work / 'progress.json'
        fallback = exchange._MAX_TIMEOUT
        self.assertIn('启动', fallback)
        self.assertIn('licensing', fallback)
        self.assertEqual(exchange._max_timeout(self.work), fallback)
        maximum = 2147483647
        for stage in 'START LOAD OBJECTS NORMALS ANIMATION SETS TRANSFER APPLY SAVE REOPEN REPORT'.split():
            row = dict(stage=stage, current=maximum, total=maximum)
            path.write_text(json.dumps(row), encoding='utf-8')
            self.assertIn(f'{maximum}/{maximum}', exchange._max_timeout(self.work), stage)
        invalid = [b'', b'{', b'[]', b'null', bytes([255]), b'{"stage":"SAVE","stage":"LOAD","current":0,"total":1}',
                   json.dumps(row).encode() + b' ' * 256]
        invalid.extend(json.dumps(obj).encode() for obj in (
            dict(row, extra='secret'), dict(row, stage='private path'), dict(row, stage=[]), dict(stage='NORMALS'),
            dict(row, current=True), dict(row, total=False, current=0), dict(row, current=1.0),
            dict(row, current='1'), dict(row, current=-1), dict(row, total=maximum + 1), dict(row, total=2)))
        for raw in invalid:
            with self.subTest(raw=raw):
                path.write_bytes(raw)
                self.assertEqual(exchange._max_timeout(self.work), fallback)
        path.write_text(json.dumps(row), encoding='utf-8')
        # Simulate links even on accounts without permission to create symlinks.
        original = Path.lstat
        for field in (dict(st_mode=0o120777), dict(st_nlink=2), dict(st_file_attributes=0x400)):
            attrs = dict(st_mode=0o100600, st_nlink=1, st_size=path.stat().st_size, st_file_attributes=0)
            linked = SimpleNamespace(**{**attrs, **field})
            with patch.object(Path, 'lstat', lambda p: linked if p == path else original(p)), \
                    patch.object(Path, 'open', side_effect=AssertionError('link was opened')):
                self.assertEqual(exchange._max_timeout(self.work), fallback)
        with patch.object(Path, 'open', side_effect=PermissionError('private path')):
            self.assertEqual(exchange._max_timeout(self.work), fallback)

    def test_max_license_diagnostics(self):
        ole = _max_container()
        for standalone, message in ((True, '许可证错误'), (False, 'ADLSDK_STATUS_LICENSE_NOT_CHECKED_OUT')):
            with self.assertRaisesRegex(RuntimeError, '3ds Max license.*授权'):
                self.launch_max(self.src, self.work / f'failed{standalone}.max', ole, code=1,
                                standalone=standalone, log=message.encode('utf-16-le'))
        log = 'License Startup Success\r\nLicense tampering checks passed\r\nScene load failed'.encode('utf-16-le')
        for i, data in enumerate((log, None)):
            with self.assertRaisesRegex(RuntimeError, '3ds Max conversion failed'):
                self.launch_max(self.src, self.work / f'unrelated{i}.max', ole, code=1, log=data)

    def test_max_invalid_paths_before_launch(self):
        scene = self.work / 'existing.max'
        scene.write_bytes(b'protected')
        with patch.object(exchange, 'find_program') as lookup:
            for source, target in ((self.src, scene), (self.src, self.root / 'outside.max'),
                                   (scene, self.dest), (scene, self.work / 'other.max')):
                with self.assertRaises(RuntimeError):
                    exchange.convert(source, target, self.work)
            with self.assertRaisesRegex(RuntimeError, 'Invalid 3ds Max'):
                exchange.convert(scene, self.work / 'rejected.fbx', self.work)
            for fps in (False, True, 0, 1001, 23.976, '24'):
                with self.assertRaisesRegex(RuntimeError, 'frame rate'):
                    exchange.convert(self.src, self.work / 'rate.max', self.work, max_fps=fps)
            lookup.assert_not_called()
        self.assertEqual(scene.read_bytes(), b'protected')

    @unittest.skipUnless(sys.platform == 'win32' and 'bpy' not in sys.modules, 'Requires standalone Windows Python')
    def test_private_max_process(self):
        # Query the child desktop from console Python. Do not start Max or create a window.
        env = dict(os.environ, AXISMELD_MAX_STANDALONE='1', AXISMELD_EXCHANGE_JOB=str(self.src))
        child = [sys.executable, '-I', '-B', '-c']
        probe = (
            "import ctypes as c,os,sys\n"
            "from pathlib import Path\n"
            "user = c.windll.user32\n"
            "user.GetThreadDesktop.restype = c.c_void_p\n"
            "desktop = c.c_void_p(user.GetThreadDesktop(c.windll.kernel32.GetCurrentThreadId()))\n"
            "name = c.create_unicode_buffer(128)\n"
            "assert user.GetUserObjectInformationW(desktop, 2, name, c.sizeof(name), c.byref(c.c_ulong()))\n"
            "assert os.environ['AXISMELD_EXCHANGE_JOB'] == sys.argv[1]\n"
            "Path('probe.txt').write_text(name.value, encoding='utf-8')\n"
            "sys.exit(13)\n")
        self.assertEqual(exchange._run([*child, probe, str(self.src)], self.work, env), 13)
        self.assertRegex((self.work / 'probe.txt').read_text(encoding='utf-8'), r'^AxisMeldMax_[0-9a-f]{32}$')
        with self.assertRaises(OSError):
            exchange._run([str(self.work / 'missing.exe')], self.work, env)
        with patch.object(exchange, '_TIMEOUT', 0.15), self.assertRaisesRegex(RuntimeError, 'timed out'):
            exchange._run([*child, 'import time; time.sleep(30)'], self.work, env)

    def test_reject_invalid_paths_before_launch(self):
        self.dest.write_bytes(b'existing')
        with patch.object(exchange, '_run') as run:
            for path in (self.dest, self.root / 'outside.mb', self.work / '../outside.mb',
                         self.work / 'nested.fbx', self.work / 'invalid.exe'):
                with self.assertRaises(RuntimeError):
                    exchange.convert(self.src, path, self.work)
            run.assert_not_called()
        self.assertEqual(self.dest.read_bytes(), b'existing')
        self.assertEqual(self.src.read_bytes(), b'test input')

    def test_fbx_relative_images_and_cleanup(self):
        target = self.work / 'converted.fbx'
        texture = self.root / 'sourceimages' / 'mark.png'
        with maya_worker._staged_path(target) as staged:
            self.assertTrue(staged.is_file())
            self.assertNotEqual(staged, target)
            relative = os.path.relpath(texture, staged.parent)
            staged.rename(target)
        self.assertEqual((target.parent / relative).resolve(), texture)
        target.write_bytes(b'protected')
        with self.assertRaises(ValueError), maya_worker._staged_path(target) as partial:
            partial.write_bytes(b'partial')
            raise ValueError('conversion failed')
        self.assertFalse(partial.exists())
        self.assertEqual(target.read_bytes(), b'protected')

    def test_private_maya_input_and_cleanup(self):
        source = self.root / 'test ; 中文.ma'
        source.write_bytes(b'input')
        protected = self.work / 'input.ma'
        protected.write_bytes(b'protected')
        with maya_worker._input_path(source, self.work) as private:
            self.assertEqual(private.parent.parent, self.work)
            self.assertEqual(private.read_bytes(), source.read_bytes())
            self.assertEqual(private.suffix, '.ma')
        self.assertFalse(private.parent.exists())
        self.assertEqual(protected.read_bytes(), b'protected')
        for original in (self.src, self.root / 'ordinary file.mb'):
            with maya_worker._input_path(original, self.work) as unchanged:
                self.assertEqual(unchanged, original)

    def test_local_texture_boundary(self):
        folder = self.root / 'images'
        folder.mkdir()
        image = folder / 'mark.png'
        image.write_bytes(b'test')
        self.assertEqual(maya_worker._local_image(self.root, 'images/mark.png'), image)
        for rejected in ('', 'images', 'images/missing.png', '../images/mark.png',
                         str(image), 'file:mark.png', 'images/<UDIM>.png', '$ROOT/mark.png'):
            self.assertIsNone(maya_worker._local_image(self.root, rejected))
        with patch.object(Path, 'stat', side_effect=AssertionError('unexpected filesystem access')):
            for unsafe in ('//server/share/mark.png', 'C:/other/mark.png', 'images/../mark.png'):
                self.assertIsNone(maya_worker._local_image(self.root, unsafe))

    def launch(self, *, result=None, code=0, log=b'', output=None):
        def run(command, directory, env):
            self.assertEqual(command[1:], ['maya_worker.py'])
            self.assertEqual((directory / command[1]).read_bytes(),
                             Path(exchange.__file__).with_name('maya_worker.py').read_bytes())
            self.assertNotIn(str(self.src), command)
            self.assertNotIn(str(self.dest), command)
            self.assertEqual(env['TMP'], env['TEMP'])
            for key in ('TEMP', 'MAYA_APP_DIR', 'MAYA_PROJECT'):
                self.assertTrue(Path(env[key]).is_dir() and Path(env[key]).is_relative_to(self.work))
            for key in ('MAYA_SKIP_USERSETUP_PY', 'MAYA_DISABLE_CIP', 'MAYA_DISABLE_ADP', 'MAYA_NO_HOME',
                        'PYTHONDONTWRITEBYTECODE'):
                self.assertEqual(env[key], '1')
            self.assertNotIn('PYTHONHOME', env)
            self.assertNotIn('MAYA_SCRIPT_PATH', env)
            job = json.loads(Path(env['AXISMELD_EXCHANGE_JOB']).read_text(encoding='utf-8'))
            self.assertEqual(Path(job['source']), self.src)
            self.assertEqual(Path(job['target']), self.dest)
            (directory / 'process.log').write_bytes(log)
            if result is not None:
                Path(job['report']).write_text(json.dumps(result), encoding='utf-8')
            if output is not None:
                self.dest.write_bytes(output)
            return code

        with patch.dict(os.environ, {'PYTHONHOME': 'bad', 'MAYA_SCRIPT_PATH': 'bad'}), \
                patch.object(exchange, 'find_program', return_value=Path(sys.executable)), \
                patch.object(exchange, '_run', side_effect=run):
            return exchange.convert(self.src, self.dest, self.work)

    def test_maya_job_and_isolation(self):
        self.assertEqual(self.launch(result=self.ok, output=self.header), self.ok)
        self.assertEqual(self.src.read_bytes(), b'test input')

    def test_maya_license_failure(self):
        for code, log in ((1, 'License Startup Error'.encode('utf-16-le')),
                          (1, '许可证错误'.encode('utf-8'))):
            with self.assertRaisesRegex(RuntimeError, 'Maya license.*授权'):
                self.launch(code=code, log=log)

    def test_reject_missing_invalid_and_false_reports(self):
        for result in (None, [], {'ok': False}, {'ok': True}, dict(self.ok, meshes=-1),
                       dict(self.ok, objects=True), dict(self.ok, objects=0)):
            with self.assertRaises(RuntimeError):
                self.launch(result=result)
        with self.assertRaisesRegex(RuntimeError, 'marker'):
            self.launch(result={'ok': False, 'error': 'marker'})
        with self.assertRaises(RuntimeError):
            self.launch(result=self.ok)
        with self.assertRaises(RuntimeError):
            self.launch(result=self.ok, output=b'Kaydara FBX Binary' + bytes(64))

    @unittest.skipIf('bpy' in sys.modules, 'Requires standalone Python')
    def test_isolated_process_and_unicode_job(self):
        # Use Python as a controlled subprocess without running either Autodesk product.
        script = self.root / 'maya_worker.py'
        script.write_text(
            "import os,json,sys\n"
            "from pathlib import Path\n"
            "assert len(sys.argv) == 1 and 'PYTHONPATH' not in os.environ\n"
            "job = json.loads(Path(os.environ['AXISMELD_EXCHANGE_JOB']).read_text(encoding='utf8'))\n"
            "assert Path(job['source']).read_bytes() == b'test input'\n"
            "Path(job['target']).write_bytes(b'//Maya ASCII' + bytes(64))\n"
            "Path(job['report']).write_text(json.dumps(dict(ok=True, objects=2, meshes=1)))\n",
            encoding='utf-8')
        with patch.object(exchange, '__file__', str(self.root / '__init__.py')), \
                patch.dict(os.environ, {'AXISMELD_MAYAPY': sys.executable, 'PYTHONPATH': 'invalid'}):
            self.assertEqual(exchange.convert(self.src, self.work / 'subdir/输出.ma', self.work), self.ok)

    @unittest.skipIf('bpy' in sys.modules, 'Requires standalone Python')
    def test_timeout(self):
        with patch.object(exchange, '_TIMEOUT', 0.15), self.assertRaisesRegex(RuntimeError, 'timed out'):
            exchange._run([sys.executable, '-c', 'import time; time.sleep(30)'], self.work, os.environ.copy())


if __name__ == '__main__':
    unittest.main()
