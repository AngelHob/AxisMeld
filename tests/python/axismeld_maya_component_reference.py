# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure actual component set membership in isolated, synthetic Maya scenes."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')


def launch():
    script = Path(__file__).resolve()
    sys.path.insert(0, str(script.parent))
    from axismeld_monitor_runner import run_private
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mayapy', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    binary = args.mayapy.resolve(strict=True)
    root = args.output.resolve()
    if sys.platform != 'win32' or binary.name.lower() != 'mayapy.exe' or root.is_relative_to(binary.parent):
        parser.error('Provide mayapy.exe and an unused directory outside its installation')
    root.mkdir(parents=True, exist_ok=False)
    fixture = root / 'component.ma'
    data = dict(passed=False, script=sha256(script.read_bytes()).hexdigest(), stages={})
    for stage in ('seed', 'reopen'):
        profile = root / stage
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('MAYA_', 'PYTHON', 'AXISMELD_'))}
        for key in ('MAYA_APP_DIR', 'MAYA_PROJECT', 'TEMP'):
            path = profile / key
            path.mkdir(parents=True)
            env[key] = str(path)
        env.update(TMP=env['TEMP'], TMPDIR=env['TEMP'], MAYA_SKIP_USERSETUP_PY='1', MAYA_DISABLE_CIP='1',
                   MAYA_DISABLE_ADP='1', MAYA_NO_HOME='1', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                   PYTHONUTF8='1', PYTHONIOENCODING='utf-8', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
        log = profile / 'events.log'
        status = run_private([str(binary), '-B', str(script), '--probe', stage], env, log, timeout=120)
        data['stages'][stage] = status
        write(root / 'result.json', data)
        assert status['returncode'] == status['foreground'] == 0 and b'MAYA_COMPONENT_PASS' in log.read_bytes()
        if stage == 'seed':
            data['fixture'] = sha256(fixture.read_bytes()).hexdigest()
        assert data['fixture'] == sha256(fixture.read_bytes()).hexdigest()
    initial = json.loads((root / 'seed/cases.json').read_text('utf8'))
    final = json.loads((root / 'reopen/cases.json').read_text('utf8'))
    assert initial['api'] == final['api'] and initial['base'] == final['base']
    data['api'] = initial['api']
    data['members'] = {case: {label: [len(x) for x in values] for label, values in result.items()}
                       for case, result in final.items() if case != 'api'}
    assert data['members']['base']['Combined'] == [1, 1, 1]
    assert data['members']['subdivide']['Boundary'] == [1, 2, 4]
    assert data['members']['extrudeOther']['Boundary'] == [1, 1, 1]
    assert data['members']['extrudeMember']['Boundary'] == [1, 1, 5]
    for layers in (2, 3, 8):
        case = data['members'][f'repeated{layers}']
        assert case['Boundary'] == case['Combined'] == [1, 1, 4 * layers + 1]
        assert case['Roof'] == [0, 0, 4 * layers + 1]
    assert data['members']['deleteMember']['Roof'] == [0, 0, 0]
    assert data['members']['instance']['Combined'] == [2, 2, 2]
    data['passed'] = True
    write(root / 'result.json', data)
    print('MAYA_COMPONENT_REFERENCE_PASS', data['api'], len(data['members']))


def probe(stage):
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        from maya import cmds, mel
        profile = Path(os.environ['MAYA_APP_DIR']).resolve(strict=True).parent
        assert cmds.about(batch=True) and os.environ['AXISMELD_TEST_DESKTOP']
        assert Path(cmds.internalVar(userAppDir=True)).resolve() == profile / 'MAYA_APP_DIR'
        assert stage == profile.name and stage in ('seed', 'reopen')
        path = profile.parent / 'component.ma'
        result = dict(api=cmds.about(apiVersion=True))
        labels = ('Combined', 'Boundary', 'Roof', 'Anchor', 'Rim', 'Across')

        def shape(item):
            vertices = cmds.ls(cmds.polyListComponentConversion(item, toVertex=True), flatten=True)
            return sorted([list(cmds.pointPosition(v, world=True)) for v in vertices])

        positions = {}

        def capture(tag):
            case = {}
            for label in labels:
                cmds.select(clear=True)
                mel.eval('select -r ' + label + ';')
                selected = sorted(cmds.ls(sl=True, flatten=True, long=True) or [])
                groups = [[v for v in selected if '.' + d + '[' in v] for d in ('vtx', 'e', 'f')]
                assert sum(map(len, groups)) == len(selected)
                case[label] = groups
            result[tag] = case
            positions[tag] = {name: [[shape(item) for item in group] for group in case[name]]
                              for name in ('Boundary', 'Anchor', 'Rim', 'Roof')}
            write(profile / 'positions.json', positions)
            write(profile / 'cases.json', result)

        def reopen():
            cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)

        if stage == 'seed':
            assert not path.exists()
            cmds.file(new=True, force=True)
            left = cmds.polyCube(name='Left', constructionHistory=False)[0]
            right = cmds.polyCube(name='Right', constructionHistory=False)[0]
            cmds.move(5, 0, 0, right)
            cmds.polyUnite(left, right, name='Panel', constructionHistory=False)
            cmds.polyCube(name='Detail', constructionHistory=False)
            cmds.move(-5, 0, 0, 'Detail')
            face = 'Panel.f[0]'
            edge = cmds.ls(cmds.polyListComponentConversion(face, toEdge=True), flatten=True)[0]
            corners = cmds.ls(cmds.polyListComponentConversion(edge, toVertex=True), flatten=True)
            for label, members in zip(labels, [
                    ['Panel.vtx[6]', 'Panel.e[12]', face],
                    [corners[0], edge, face],
                    [face], [corners[0]], [edge],
                    ['Detail.vtx[4]', edge, face]]):
                cmds.select(members, replace=True)
                assert mel.eval('sets -text "gCharacterSet" -name "' + label + '";') == label
            capture('base')
            cmds.select(clear=True)
            cmds.file(rename=path.as_posix())
            cmds.file(save=True, type='mayaAscii', force=True)
        else:
            reopen()
            capture('base')
            for label, operation in [
                    ('subdivide', lambda: cmds.polySubdivideFacet('Panel.f[*]', divisions=1, constructionHistory=True)),
                    ('extrudeOther', lambda: cmds.polyExtrudeFacet('Panel.f[6]', localTranslateZ=0.3)),
                    ('extrudeMember', lambda: cmds.polyExtrudeFacet('Panel.f[0]', localTranslateZ=0.3)),
                    ('deleteOther', lambda: cmds.delete('Panel.f[6:11]')),
                    ('deleteMember', lambda: cmds.delete('Panel.f[0]')),
                    ('mergeOther', lambda: cmds.polyMergeVertex('Panel.vtx[8:9]', distance=2.0)),
                    ('duplicate', lambda: cmds.duplicate('Panel', name='OtherPanel')),
                    ('instance', lambda: cmds.instance('Panel', name='InstPanel')),
                    ('move', lambda: cmds.move(0.1, 0, 0, 'Panel.vtx[0]', relative=True)),
            ]:
                reopen()
                operation()
                capture(label)
            reopen()
            for layer in range(1, 9):
                z = .5 + (layer - 1) * .3
                cap, = [face for face in cmds.ls('Panel.f[*]', flatten=True)
                        if all(abs(p[2] - z) < .0001 and abs(p[0]) < 1 for p in shape(face))]
                cmds.polyExtrudeFacet(cap, localTranslateZ=.3)
                if layer in (2, 3, 8):
                    capture(f'repeated{layer}')
        print('MAYA_COMPONENT_PASS', flush=True)
    finally:
        maya.standalone.uninitialize()


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    if len(sys.argv) == 3 and sys.argv[1] == '--probe':
        probe(sys.argv[2])
    else:
        launch()
