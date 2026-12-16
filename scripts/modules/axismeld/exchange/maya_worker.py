# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Convert one trusted FBX or Maya scene with a private mayapy session."""

from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import tempfile


_NATIVE_TYPES = {'.ma': 'mayaAscii', '.mb': 'mayaBinary'}


def _absolute(value):
    path = Path(value)
    if not path.is_absolute() or not path.name or path.name.endswith((' ', '.')) or ':' in path.name:
        raise ValueError('Expected an absolute file path')
    return path


def _isolate(profile):
    # Do not initialize Maya with the caller's preferences or startup scripts.
    for key in ('MAYA_SCRIPT_PATH', 'MAYA_MODULE_PATH', 'MAYA_PLUG_IN_PATH', 'MAYA_SHELF_PATH',
                'MAYA_ENV_DIR', 'MAYA_CUSTOM_TEMPLATE_PATH', 'PYTHONPATH', 'PYTHONHOME'):
        os.environ.pop(key, None)
    for child in ('app', 'projects', 'tmp'):
        (profile / child).mkdir()
    os.environ.update(MAYA_APP_DIR=str(profile / 'app'), MAYA_PROJECT=str(profile / 'projects'),
                      TEMP=str(profile / 'tmp'), TMP=str(profile / 'tmp'), MAYA_SKIP_USERSETUP_PY='1',
                      MAYA_DISABLE_CIP='1', MAYA_DISABLE_ADP='1', MAYA_NO_HOME='1')


def _read(cmds, mel, path):
    cmds.file(new=True, force=True, executeScriptNodes=False)
    kind = _NATIVE_TYPES.get(path.suffix.lower(), 'FBX')
    if kind == 'FBX':
        mel.eval('FBXResetImport;')
        # The standalone default drops animation. Automatic take selection also
        # reads static FBX files, which have no take at index 1.
        mel.eval('FBXImportSetTake -takeIndex -1;')
        mel.eval('FBXImportSetMayaFrameRate -v true;')
        mel.eval('FBXImportFillTimeline -v true;')
    cmds.file(path.as_posix(), open=True, force=True, type=kind, executeScriptNodes=False, prompt=False)

    # Exclude the persistent perspective and orthographic camera transforms.
    objects = set(cmds.ls(type='transform', long=True))
    for camera in cmds.ls(type='camera', long=True):
        if cmds.camera(camera, query=True, startupCamera=True):
            objects.difference_update(cmds.listRelatives(camera, parent=True, fullPath=True) or [])
    if not objects:
        raise RuntimeError('No objects were read by Maya')
    return {
        'objects': len(objects),
        'meshes': len(cmds.ls(type='mesh', long=True, noIntermediate=True)),
        'unit': cmds.currentUnit(query=True, linear=True),
        'time_unit': cmds.currentUnit(query=True, time=True),
        'up': cmds.upAxis(query=True, axis=True),
    }


def _restore_time_range(cmds):
    # Maya stores the timeline in a startup script, which is intentionally disabled.
    # Accept only the numeric data in Maya's standard four-field record. Never run it.
    attr = 'sceneConfigurationScriptNode.before'
    if not cmds.objExists(attr):
        return
    record = (cmds.getAttr(attr) or '').split()
    if (len(record) != 9 or record[0] != 'playbackOptions' or
            record[1::2] != ['-min', '-max', '-ast', '-aet']):
        return
    try:
        values = [float(value) for value in record[2::2]]
    except ValueError:
        return
    low, high, start, end = values
    if all(math.isfinite(value) for value in values) and low <= high and start <= end:
        cmds.playbackOptions(minTime=low, maxTime=high, animationStartTime=start, animationEndTime=end)


def _write(cmds, mel, path):
    kind = _NATIVE_TYPES.get(path.suffix.lower())
    if kind:
        cmds.file(rename=path.as_posix())
        cmds.file(save=True, type=kind, prompt=False)
    else:
        # All paths are data passed directly to Maya. Only fixed plugin settings use MEL.
        _restore_time_range(cmds)
        mel.eval('FBXResetExport;')
        mel.eval('FBXExportSmoothingGroups -v true;')
        mel.eval('FBXExportEmbeddedTextures -v false;')
        # Replace only the empty temporary file reserved by _staged_path.
        cmds.file(path.as_posix(), exportAll=True, type='FBX export', options='v=0;', prompt=False, force=True)
    if not path.is_file() or not path.stat().st_size:
        raise RuntimeError('Maya produced no output')


@contextmanager
def _staged_path(target):
    suffix = target.suffix.lower()
    if suffix == '.fbx':
        # FBX stores image paths relative to its directory. Only rename the
        # verified file within that directory, keeping those links intact.
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix='axm-', suffix=suffix, delete=False) as tmp:
            staged = Path(tmp.name)
        try:
            yield staged
        finally:
            staged.unlink(missing_ok=True)
    else:
        with tempfile.TemporaryDirectory(dir=target.parent, prefix='axm-') as stage:
            yield Path(stage) / ('scene' + suffix)


def convert(source, target, job_dir):
    suffixes = {source.suffix.lower(), target.suffix.lower()}
    if '.fbx' not in suffixes or not suffixes.intersection(_NATIVE_TYPES):
        raise ValueError('Expected one FBX file and one MA or MB file')
    if not source.is_file() or not source.stat().st_size:
        raise ValueError('Scene file missing or empty')
    if os.path.lexists(target):
        raise FileExistsError('Output file already exists')

    # mayaLog stays open until mayapy exits. The parent cleans its whole job
    # directory after waiting for this process, including the private profile.
    _isolate(Path(tempfile.mkdtemp(dir=job_dir, prefix='maya-')))
    with _staged_path(target) as staged:
        import maya.standalone

        maya.standalone.initialize(name='python')
        try:
            import maya.cmds as cmds
            import maya.mel as mel

            if not cmds.about(batch=True) or Path(cmds.internalVar(userAppDir=True)).resolve() != Path(
                    os.environ['MAYA_APP_DIR']).resolve():
                raise RuntimeError('Maya did not initialize an isolated session')
            cmds.loadPlugin('fbxmaya', quiet=True)
            original = _read(cmds, mel, source)
            _write(cmds, mel, staged)
            verified = _read(cmds, mel, staged)
            if original['meshes'] and not verified['meshes']:
                raise RuntimeError('No meshes survived conversion')
            if staged.suffix in _NATIVE_TYPES and any(
                    verified[key] != original[key] for key in ('objects', 'meshes')):
                raise RuntimeError('Object counts changed after reopening the Maya scene')
            cmds.file(new=True, force=True, executeScriptNodes=False)
        finally:
            maya.standalone.uninitialize()

        # Publish only the verified file. On Windows rename refuses a destination
        # created by another process between validation and the final move.
        if os.path.lexists(target):
            raise FileExistsError('Output file already exists')
        staged.rename(target)
    return verified


def main():
    path = _absolute(os.environ['AXISMELD_EXCHANGE_JOB'])
    job = json.loads(path.read_text(encoding='utf-8-sig'))
    report = _absolute(job['report'])
    if report.suffix.lower() != '.json':
        raise ValueError('Expected a JSON report path')
    with report.open('x', encoding='utf-8') as stream:
        try:
            result = convert(_absolute(job['source']), _absolute(job['target']), path.parent)
            payload = {'ok': True, **result}
        except Exception as exc:
            payload = {'ok': False, 'error': (str(exc).strip().splitlines() or [type(exc).__name__])[0][:240]}
        json.dump(payload, stream, ensure_ascii=False)


if __name__ == '__main__':
    main()
