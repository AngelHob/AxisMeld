# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Standalone process and file-boundary tests. These do not require an Autodesk license."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld import exchange
from axismeld.exchange import maya_worker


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
