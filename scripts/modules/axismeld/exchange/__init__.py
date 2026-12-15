# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run a local Maya scene writer without passing scene data to a shell."""

import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile


_FORMATS = {'.ma', '.mb'}
_TIMEOUT = 180
_HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def find_program(ext: str) -> Path | None:
    """Prefer an explicit executable or a 2026 installation, then the newest one found."""
    if ext not in _FORMATS:
        return None
    override = os.environ.get('AXISMELD_MAYAPY')
    if override:
        program = Path(override)
        # Windows may dispatch batch files through cmd.exe even without shell=True.
        if os.name == 'nt' and program.suffix.lower() != '.exe':
            return None
        return program if program.is_absolute() and program.is_file() else None

    executable = Path('bin/mayapy.exe')
    location = os.environ.get('MAYA_LOCATION')
    if location and Path(location).is_absolute() and (Path(location) / executable).is_file():
        return Path(location) / executable
    root = Path(os.environ.get('ProgramW6432') or os.environ.get('ProgramFiles') or 'C:/Program Files') / 'Autodesk'
    installations = sorted(root.glob('Maya20[0-9][0-9]'), reverse=True)
    for folder in [root / 'Maya2026', *installations]:
        program = folder / executable
        if program.is_file():
            return program
    return None


def _environment(directory, job):
    env = os.environ.copy()
    for key in ('PYTHONPATH', 'PYTHONHOME', 'MAYA_SCRIPT_PATH', 'MAYA_MODULE_PATH', 'MAYA_PLUG_IN_PATH',
                'MAYA_SHELF_PATH', 'MAYA_ENV_DIR', 'MAYA_CUSTOM_TEMPLATE_PATH'):
        env.pop(key, None)
    for name, key in (('prefs', 'MAYA_APP_DIR'), ('project', 'MAYA_PROJECT'), ('temp', 'TEMP')):
        path = directory / name
        path.mkdir()
        env[key] = str(path)
    env.update(TMP=env['TEMP'], AXISMELD_EXCHANGE_JOB=str(job), MAYA_SKIP_USERSETUP_PY='1',
               MAYA_DISABLE_CIP='1', MAYA_DISABLE_ADP='1', MAYA_NO_HOME='1',
               PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
    return env


def _stop_tree(process):
    if process.poll() is not None:
        return
    try:
        if os.name == 'nt':
            kill = Path(os.environ['SystemRoot']) / 'System32/taskkill.exe'
            subprocess.run([str(kill), '/PID', str(process.pid), '/T', '/F'], creationflags=_HIDDEN,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if process.poll() is None:
        process.kill()
    process.wait()


def _run(command, directory, env):
    with (directory / 'process.log').open('xb') as log:
        process = subprocess.Popen(command, cwd=directory, env=env, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, creationflags=_HIDDEN,
                                   start_new_session=os.name != 'nt')
        try:
            return process.wait(timeout=_TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            _stop_tree(process)
            raise RuntimeError(
                'Scene conversion timed out. Check Autodesk licensing / 转换超时，请检查 Autodesk 授权'
            ) from exc
        except BaseException:
            _stop_tree(process)
            raise


def _valid_output(target):
    if target.is_symlink() or not target.is_file():
        return False
    with target.open('rb') as stream:
        header = stream.read(128)
    prefix = {'.ma': (b'//Maya ASCII',), '.mb': (b'FOR4', b'FOR8'),
              '.fbx': (b'Kaydara FBX Binary', b'; FBX')}
    return len(header) > 32 and header.lstrip().startswith(prefix[target.suffix.lower()])


def _exchange(source, target, work):
    src_ext, dst_ext = source.suffix.lower(), target.suffix.lower()
    ext = src_ext if dst_ext == '.fbx' else dst_ext if src_ext == '.fbx' else None
    if ext not in _FORMATS:
        raise RuntimeError('Expected FBX and a Maya file')
    if not source.is_file() or not source.stat().st_size:
        raise RuntimeError('Missing or empty scene file')
    if os.path.lexists(target) or not target.resolve().is_relative_to(work):
        raise RuntimeError('Output must be a new file inside the conversion directory')
    program = find_program(ext)
    worker = Path(__file__).with_name('maya_worker.py')
    if not program or not worker.is_file():
        raise RuntimeError('Maya converter not found / 未找到 Maya 转换程序')

    target.parent.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(dir=work, prefix='worker-'))
    job = directory / 'job.json'
    report = directory / 'report.json'
    job.write_text(json.dumps(dict(source=str(source), target=str(target), report=str(report)),
                              ensure_ascii=False), encoding='utf-8')
    # mayapy decodes non-ASCII script arguments incorrectly on some Windows systems.
    # Only copy our own bundled worker, into a new private working directory.
    with (directory / 'maya_worker.py').open('xb') as script:
        script.write(worker.read_bytes())
    command = [str(program), 'maya_worker.py']
    code = _run(command, directory, _environment(directory, job))
    if code or not report.is_file():
        with (directory / 'process.log').open('rb') as stream:
            stream.seek(max(0, stream.seek(0, 2) - 32768))
            data = stream.read()
        message = data.decode('utf-16-le' if b'\0' in data else 'utf-8', errors='ignore')
        if re.search(r'license|licensing|授权|许可证', message, re.I):
            raise RuntimeError('Maya license required / 请先打开 Maya 完成授权')
        raise RuntimeError(f'Maya conversion failed / 转换失败 ({code})')
    result = json.loads(report.read_text(encoding='utf-8-sig'))
    if not isinstance(result, dict) or result.get('ok') is not True:
        error = result.get('error') if isinstance(result, dict) else None
        raise RuntimeError(str(error or 'Invalid Maya report')[:300])
    if any(type(result.get(k)) is not int or result[k] < 0 for k in ('objects', 'meshes')):
        raise RuntimeError('Invalid Maya object counts')
    if not result['objects'] or not _valid_output(target):
        raise RuntimeError('Invalid or empty Maya conversion output')
    return result


def convert(source: Path, target: Path, work: Path) -> dict:
    """Convert to a new staging file. Only the caller publishes a verified result."""
    try:
        return _exchange(Path(source).resolve(), Path(target).absolute(), Path(work).resolve(strict=True))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f'Scene conversion failed / 场景转换失败 ({exc})') from exc
