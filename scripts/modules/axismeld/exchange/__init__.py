# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run local Maya or 3ds Max converters without passing scene data to a shell."""

import json
import os
from pathlib import Path
import re
import signal
import stat
import struct
import subprocess
import tempfile


_FORMATS = {'.ma', '.mb', '.max'}
_TIMEOUT = 180
_TIMEOUT_ERROR = 'Scene conversion timed out. Check Autodesk licensing / 转换超时，请检查 Autodesk 授权'
_HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
# A successful license check often appears before unrelated scene load failures.
_LICENSE_FAILURE = re.compile(
    r'ADLSDK_STATUS_LICENSE_NOT_CHECKED_OUT'
    r'|\blicens(?:e|ing)\b.{0,80}\b(?:error|failed|failure|denied|expired|unavailable|invalid|not found)\b'
    r'|\b(?:failed|unable) to (?:obtain|acquire|check out|initialize)\b.{0,40}\blicens(?:e|ing)\b'
    r'|(?:授权|许可证).{0,20}(?:错误|失败|过期|无效|不可用)|(?:缺少|无法获取|未找到|未)(?:授权|许可证)',
    re.IGNORECASE)


_MAX_STAGES = {
    'START': ('Starting worker', '启动转换程序'),
    'LOAD': ('Loading scene', '加载场景'),
    'OBJECTS': ('Processing objects', '处理对象'),
    'NORMALS': ('Processing normals', '处理法线'),
    'ANIMATION': ('Processing animation', '处理动画'),
    'SETS': ('Processing named selection sets', '处理命名选择集'),
    'TRANSFER': ('Transferring scene data', '传输场景数据'),
    'APPLY': ('Applying changes', '应用更改'),
    'SAVE': ('Saving scene', '保存场景'),
    'REOPEN': ('Reopening scene', '重新打开场景'),
    'REPORT': ('Writing report', '写入报告'),
}
_MAX_TIMEOUT = ('3ds Max conversion timed out. Check startup or Autodesk licensing / '
                '3ds Max 转换超时，请检查程序启动或 Autodesk 授权')


class _ConversionTimeout(RuntimeError):
    pass


def _max_timeout(directory):
    """Only inspect the private worker's last checkpoint after a native Max timeout."""
    def checkpoint(pairs):
        fields = dict(pairs)
        if len(pairs) != 3 or fields.keys() != {'stage', 'current', 'total'}:
            raise ValueError
        return fields

    try:
        path = directory / 'progress.json'
        parent = directory.lstat()
        if (not stat.S_ISDIR(parent.st_mode) or
                getattr(parent, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            return _MAX_TIMEOUT
        item = path.lstat()
        if (not stat.S_ISREG(item.st_mode) or item.st_nlink != 1 or not 0 < item.st_size <= 256 or
                getattr(item, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            return _MAX_TIMEOUT
        with path.open('rb') as stream:
            opened = os.fstat(stream.fileno())
            if not os.path.samestat(item, opened) or opened.st_nlink != 1:
                return _MAX_TIMEOUT
            raw = stream.read(257)
        if len(raw) != item.st_size:
            return _MAX_TIMEOUT
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=checkpoint)
        if not isinstance(data, dict) or type(data['stage']) is not str or data['stage'] not in _MAX_STAGES:
            return _MAX_TIMEOUT
        current, total = data['current'], data['total']
        if type(current) is not int or type(total) is not int or not 0 <= current <= total <= 2147483647:
            return _MAX_TIMEOUT
        english, chinese = _MAX_STAGES[data['stage']]
        if total:
            english += f' ({current}/{total})'
            chinese += f'（{current}/{total}）'
        return (f'3ds Max conversion timed out. Last recorded stage was {english} / '
                f'3ds Max 转换超时，最后记录的阶段为{chinese}')
    except (OSError, ValueError):
        return _MAX_TIMEOUT


def _max_installation():
    if os.name != 'nt':
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Autodesk\3dsMax\28.0', 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            folder, kind = winreg.QueryValueEx(key, 'Installdir')
            if kind == winreg.REG_SZ and folder:
                return Path(folder)
    except OSError:
        pass
    return None


def _local_max(program, name):
    return (program.is_absolute() and not program.drive.startswith('\\')
            and program.name.lower() == name and program.is_file())


def find_program(ext: str) -> Path | None:
    """Prefer explicit executables, then 2026 installations. Maya also supports other releases."""
    if ext not in _FORMATS:
        return None
    root = Path(os.environ.get('ProgramW6432') or os.environ.get('ProgramFiles') or 'C:/Program Files') / 'Autodesk'
    if ext == '.max':
        # The batch variant has its own licensing requirements. Only use it on explicit request.
        for key, name in (('AXISMELD_3DSMAX', '3dsmax.exe'), ('AXISMELD_3DSMAXBATCH', '3dsmaxbatch.exe')):
            if override := os.environ.get(key):
                program = Path(override)
                return program if _local_max(program, name) else None
        for folder in (_max_installation(), root / '3ds Max 2026'):
            if folder and _local_max(folder / '3dsmax.exe', '3dsmax.exe'):
                return folder / '3dsmax.exe'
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
    installations = sorted(root.glob('Maya20[0-9][0-9]'), reverse=True)
    for folder in [root / 'Maya2026', *installations]:
        program = folder / executable
        if program.is_file():
            return program
    return None


def _environment(directory, job, *, max_scene=False):
    env = os.environ.copy()
    for key in ('AXISMELD_MAX_STANDALONE', 'PYTHONPATH', 'PYTHONHOME', 'PYTHONSTARTUP', 'PYTHONUSERBASE',
                'MAYA_SCRIPT_PATH', 'MAYA_MODULE_PATH', 'MAYA_PLUG_IN_PATH',
                'MAYA_SHELF_PATH', 'MAYA_ENV_DIR', 'MAYA_CUSTOM_TEMPLATE_PATH'):
        env.pop(key, None)
    temp = directory / 'temp'
    temp.mkdir()
    env.update(TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp), AXISMELD_EXCHANGE_JOB=str(job),
               PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
    if max_scene:
        # Do not inherit extra Python, plug-in or startup script search paths.
        for key in tuple(env):
            if key.upper().startswith('ADSK_3DSMAX_'):
                del env[key]
        folders = (('appdata', 'ADSK_3DSMAX_APPDATA_DIR'), ('autobackup', 'ADSK_3DSMAX_AUTOBACKUP_DIR'))
    else:
        folders = (('prefs', 'MAYA_APP_DIR'), ('project', 'MAYA_PROJECT'))
        env.update(MAYA_SKIP_USERSETUP_PY='1', MAYA_DISABLE_CIP='1', MAYA_DISABLE_ADP='1', MAYA_NO_HOME='1')
    for name, key in folders:
        path = directory / name
        path.mkdir()
        env[key] = str(path)
    return env


def _max_command(program, script, standalone):
    directory = script.parent
    settings, plugins = directory / '3dsmax.ini', directory / 'plugin.ini'
    for config in (settings, plugins):
        with config.open('x', encoding='utf-16') as stream:
            stream.write('')
    options = ['-i', str(settings), '-p', str(plugins), '-log', str(directory / 'max.log')]
    if standalone:
        return [str(program), '-silent', '-safescene', 'on', *options, '-U', 'PythonHost', str(script)]
    return [str(program), str(script), '-safescene', 'on', '-dm', 'on', *options,
            '-listenerlog', str(directory / 'listener.log')]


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
    if env.get('AXISMELD_MAX_STANDALONE') == '1':
        from .max_process import run_private
        try:
            return run_private(command, directory, env, _TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            raise _ConversionTimeout(_TIMEOUT_ERROR) from exc
    with (directory / 'process.log').open('xb') as log:
        process = subprocess.Popen(command, cwd=directory, env=env, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, creationflags=_HIDDEN,
                                   start_new_session=os.name != 'nt')
        try:
            return process.wait(timeout=_TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            _stop_tree(process)
            raise _ConversionTimeout(_TIMEOUT_ERROR) from exc
        except BaseException:
            _stop_tree(process)
            raise


def _valid_scene_file(target):
    if target.is_symlink() or not target.is_file():
        return False
    with target.open('rb') as stream:
        if target.suffix.lower() == '.max':
            # CFB v3 and v4 have a padded header, FAT and directory sectors.
            # Leave stream and scene validation to the native Max reader.
            header = stream.read(512)
            if len(header) != 512 or not header.startswith(bytes.fromhex('D0CF11E0A1B11AE1')):
                return False
            version, order, shift, mini_shift = struct.unpack_from('<4H', header, 26)
            if (version, shift) not in ((3, 9), (4, 12)) or order != 0xfffe or mini_shift != 6:
                return False
            sectors, remainder = divmod(stream.seek(0, os.SEEK_END), 1 << shift)
            return sectors >= 3 and remainder == 0
        header = stream.read(128)
    prefix = {'.ma': (b'//Maya ASCII',), '.mb': (b'FOR4', b'FOR8'),
              '.fbx': (b'Kaydara FBX Binary', b'; FBX')}
    return len(header) > 32 and header.lstrip().startswith(prefix[target.suffix.lower()])


def _exchange(source, target, work, *, max_fps=None):
    src_ext, dst_ext = source.suffix.lower(), target.suffix.lower()
    ext = src_ext if dst_ext == '.fbx' else dst_ext if src_ext == '.fbx' else None
    if ext not in _FORMATS:
        raise RuntimeError('Expected FBX and a Maya or 3ds Max file')
    if not source.is_file() or not source.stat().st_size:
        raise RuntimeError('Missing or empty scene file')
    if os.path.lexists(target) or not target.resolve().is_relative_to(work):
        raise RuntimeError('Output must be a new file inside the conversion directory')
    if src_ext == '.max' and not _valid_scene_file(source):
        raise RuntimeError('Invalid 3ds Max file header / 无法识别 3ds Max 场景文件头')
    payload = dict(source=str(source), target=str(target))
    if dst_ext == '.max' and max_fps is not None:
        if type(max_fps) is not int or not 1 <= max_fps <= 1000:
            raise RuntimeError('Expected an integer 3ds Max frame rate between 1 and 1000')
        payload['fps'] = max_fps
    target.parent.mkdir(parents=True, exist_ok=True)
    result = _run_job(ext, work, payload)
    if not _valid_scene_file(target):
        product = '3ds Max' if ext == '.max' else 'Maya'
        raise RuntimeError(f'Invalid or empty {product} conversion output')
    return result


def _run_job(ext, work, payload, *, direct=False):
    """Execute bundled code in a new host process, independent of the transfer format."""
    program = find_program(ext)
    max_scene = ext == '.max'
    product = '3ds Max' if max_scene else 'Maya'
    host_worker = 'max_worker.py' if max_scene else 'maya_worker.py'
    worker = Path(__file__).with_name('direct_worker.py' if direct else host_worker)
    if not program or not worker.is_file():
        raise RuntimeError(f'{product} converter not found / 未找到 {product} 转换程序')

    directory = Path(tempfile.mkdtemp(dir=work, prefix='worker-'))
    job = directory / 'job.json'
    report = directory / 'report.json'
    if direct and not max_scene and payload.get('mode') == 'READ':
        # A Python-only upgrade may lack native undo for the face directory.
        from .. import face_bookmarks
        if face_bookmarks.available():
            payload['faceBookmarksVersion'] = 1
    payload['report'] = str(report)
    job.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    # mayapy decodes non-ASCII script arguments incorrectly on some Windows systems.
    # Only copy our own bundled worker, into a new private working directory.
    local = directory / worker.name
    with local.open('xb') as script:
        script.write(worker.read_bytes())
    if direct:
        modules = (('max_direct.py', 'max_named_sets.py', 'max_corner_normals.py', 'max_subobject_sets.py',
                    'max_subobject_edits.py') if max_scene else
                   ('maya_direct.py', 'maya_worker.py', 'maya_quick_sets.py'))
        for name in (*modules, 'mesh_patches.py', 'native_references.py'):
            with (directory / name).open('xb') as stream:
                stream.write(worker.with_name(name).read_bytes())
    standalone = max_scene and program.name.lower() == '3dsmax.exe'
    command = _max_command(program, local, standalone) if max_scene else [str(program), local.name]
    env = _environment(directory, job, max_scene=max_scene)
    if standalone:
        env['AXISMELD_MAX_STANDALONE'] = '1'
    try:
        code = _run(command, directory, env)
    except _ConversionTimeout as exc:
        if max_scene and direct:
            raise RuntimeError(_max_timeout(directory)) from exc.__cause__
        raise
    if code or not report.is_file():
        log = directory / ('max.log' if standalone else 'process.log')
        data = b''
        if log.is_file() and not log.is_symlink():
            with log.open('rb') as stream:
                stream.seek(max(0, stream.seek(0, 2) - 32768))
                data = stream.read()
        # A Chinese-only UTF-16LE diagnostic can contain no NUL bytes.
        if any(_LICENSE_FAILURE.search(data.decode(encoding, errors='ignore')) for encoding in ('utf-8', 'utf-16-le')):
            raise RuntimeError(f'{product} license required / 请先打开 {product} 完成授权')
        raise RuntimeError(f'{product} conversion failed / 转换失败 ({code})')
    result = json.loads(report.read_text(encoding='utf-8-sig'))
    if not isinstance(result, dict) or result.get('ok') is not True:
        error = result.get('error') if isinstance(result, dict) else None
        raise RuntimeError(str(error or f'Invalid {product} report')[:300])
    if any(type(result.get(k)) is not int or result[k] < 0 for k in ('objects', 'meshes')):
        raise RuntimeError(f'Invalid {product} object counts')
    if not result['objects']:
        raise RuntimeError(f'Invalid or empty {product} conversion output')
    return result


def convert(source: Path, target: Path, work: Path, *, max_fps: int | None = None) -> dict:
    """Convert to a new staging file. Only the caller publishes a verified result."""
    try:
        path = Path(source)
        resolved = path.resolve()
        if resolved.suffix.lower() != path.suffix.lower():
            raise RuntimeError('Source extension changed after resolving path / 文件链接指向另一种格式')
        return _exchange(resolved, Path(target).absolute(), Path(work).resolve(strict=True),
                         max_fps=max_fps)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f'Scene conversion failed / 场景转换失败 ({exc})') from exc
