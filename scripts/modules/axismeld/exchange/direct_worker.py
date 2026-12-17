# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Entry point copied into a private, single-use host directory."""

import json
import os
from pathlib import Path
import sys


def convert(folder, max_scene):
    job = json.loads((folder / 'job.json').read_text(encoding='utf-8'))
    mode = job['mode']
    if mode not in {'READ', 'CREATE', 'PATCH'}:
        raise ValueError('Invalid transfer mode')
    if Path(job['payload']) != folder.parent / 'transfer.json':
        raise ValueError('Unexpected data path')
    formats = {'.max'} if max_scene else {'.ma', '.mb'}
    for key, required in (('source', mode != 'CREATE'), ('target', mode != 'READ')):
        if not required:
            if job[key] is not None:
                raise ValueError('Unexpected scene path')
            continue
        path = Path(job[key])
        if not path.is_absolute() or path.suffix.lower() not in formats:
            raise ValueError('Unexpected scene type')
        if key == 'source' and (not path.is_file() or path.is_symlink()):
            raise ValueError('Missing source')
        if key == 'target' and (os.path.lexists(path) or path.parent != folder.parent):
            raise ValueError('Unexpected output path')
    sys.path.insert(0, str(folder))
    if max_scene:
        import max_direct as host
    else:
        import maya_direct as host
    return host.run(job)


def main():
    folder = Path(__file__).resolve().parent
    if Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve() != folder / 'job.json':
        raise RuntimeError('Missing private host job')
    standalone = os.environ.get('AXISMELD_MAX_STANDALONE') == '1'
    if standalone:
        from pymxs import runtime as rt
        if Path(rt.getMAXIniFile()).resolve() != folder / '3dsmax.ini':
            raise RuntimeError('Expected a dedicated Max session')
    try:
        try:
            result = convert(folder, (folder / 'max_direct.py').is_file())
            report = dict(result, ok=True)
        except Exception as exc:
            report = dict(ok=False, error=(str(exc).strip() or type(exc).__name__)[:300])
        with (folder / 'report.json').open('x', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, allow_nan=False)
    finally:
        if standalone:
            rt.quitMax(rt.name('noPrompt'), quiet=True)


if os.environ.get('AXISMELD_EXCHANGE_JOB'):
    main()
