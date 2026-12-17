# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read or write one trusted .max scene inside a dedicated Autodesk process."""
import json
import math
import os
from pathlib import Path


def _paths(job):
    data = json.loads(job.read_text(encoding='utf-8'))
    source, target, report = (Path(data[key]) for key in ('source', 'target', 'report'))
    if (not all(path.is_absolute() for path in (source, target, report))
            or report != job.parent / 'report.json'
            or not target.resolve().is_relative_to(job.parent.parent.resolve())
            or not source.is_file() or os.path.lexists(target) or os.path.lexists(report)
            or {source.suffix.lower(), target.suffix.lower()} != {'.max', '.fbx'}):
        raise ValueError('Invalid scene conversion request')
    return source, target, report, data.get('fps')


def _fbx_plugin(rt, importing):
    plugin = rt.FBXIMPORTER if importing else rt.FBXEXPORTER
    rt.pluginManager.loadClass(plugin)
    param = rt.FBXImporterSetParam if importing else rt.FBXExporterSetParam
    param('ResetImport' if importing else 'ResetExport')
    # With animation enabled Max can emit a constant take for a static file.
    animated = importing or any(getattr(node, 'isAnimated', True) for node in rt.objects)
    param('Animation', animated)
    param('GenerateLog', False)
    if importing:
        param('Mode', rt.name('create'))
        param('FillTimeline', True)
    else:
        if animated:
            # Blender imports the FBX curves with linear interpolation. Sample the
            # evaluated motion so sparse Bezier keys retain their in-between poses.
            span = rt.animationRange
            param('BakeAnimation', True)
            param('BakeFrameStart', math.floor(span.start.frame))
            param('BakeFrameEnd', math.ceil(span.end.frame))
            param('BakeFrameStep', 1)
            param('BakeResampleAnimation', True)
            param('Resampling', float(rt.frameRate))
        param('ASCII', False)
        param('EmbedTextures', False)
        param('UpAxis', 'Z')
        param('Cameras', True)
        param('Lights', True)
    return plugin


def _convert(rt, source, target, fps):
    to_max = target.suffix.lower() == '.max'
    quiet = rt.name('noPrompt')
    rt.resetMaxFile(quiet)
    if to_max:
        rt.units.SystemType = rt.name('centimeters')
        rt.units.SystemScale = 1.0
        if fps is not None:
            if type(fps) is not int or not 1 <= fps <= 1000:
                raise ValueError('Unsupported frame rate')
            rt.frameRate = fps
        plugin = _fbx_plugin(rt, True)
        ok = rt.importFile(str(source), quiet, using=plugin)
    else:
        ok = rt.loadMaxFile(str(source), useFileUnits=True, quiet=True, allowPrompts=False)
    count = len(rt.objects)
    if not ok or not count:
        raise RuntimeError('3ds Max could not read any objects / 3ds Max 未读到可转换的对象')
    result = dict(objects=count, meshes=len(rt.geometry), fps=int(rt.frameRate))
    if os.path.lexists(target):
        raise FileExistsError('Output already exists')
    if to_max:
        ok = rt.saveMaxFile(str(target), quiet=True, useNewFile=False)
    else:
        plugin = _fbx_plugin(rt, False)
        ok = rt.exportFile(str(target), quiet, selectedOnly=False, using=plugin)
    if not ok or not target.is_file() or not target.stat().st_size:
        raise RuntimeError('3ds Max did not write the scene / 3ds Max 未能写入场景')
    if to_max:
        # Verify the native reader, not only the container signature, before publishing.
        rt.resetMaxFile(quiet)
        if (not rt.loadMaxFile(str(target), useFileUnits=True, quiet=True, allowPrompts=False)
                or len(rt.objects) != count or len(rt.geometry) != result['meshes']
                or int(rt.frameRate) != result['fps']):
            raise RuntimeError('3ds Max scene did not reopen correctly / 3ds Max 场景重开校验失败')
    return result


def main():
    from pymxs import runtime as rt
    job = Path(os.environ['AXISMELD_EXCHANGE_JOB'])
    source, target, report, fps = _paths(job)
    try:
        result = dict(ok=True, **_convert(rt, source, target, fps))
    except Exception as exc:
        result = dict(ok=False, error=f'3ds Max: {exc}'[:300])
    with report.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False)


def _standalone():
    # Only the child launched with this job's private INI may reset or quit.
    from pymxs import runtime as rt
    folder = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve().parent
    if (Path(__file__).resolve().parent != folder
            or Path(rt.getMAXIniFile()).resolve() != folder / '3dsmax.ini'):
        raise RuntimeError('Expected a dedicated 3ds Max process')
    try:
        main()
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


if os.environ.get('AXISMELD_MAX_STANDALONE') == '1':
    _standalone()
elif __name__ == '__main__' and os.environ.get('AXISMELD_EXCHANGE_JOB'):
    main()
