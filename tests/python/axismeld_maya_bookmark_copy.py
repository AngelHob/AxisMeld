# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Probe a trusted, menu-created 5x3 plane. No edits to the seed or to personal files."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys

SCRIPT = Path(__file__).resolve()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def record(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), 'utf8')


def read(path):
    return json.loads(path.read_text('utf8'))


def snapshot(c):
    groups = {}
    for node in c.ls(exactType='objectSet', long=True) or []:
        if c.sets(node, query=True, text=True) == 'bookmarkModelView':
            uid, = c.ls(node, uuid=True)
            items = c.sets(node, query=True) or []
            groups[node] = dict(uuid=uid, members=sorted(c.ls(items, long=True, flatten=True) or []) if items else [])
    meshes = {}
    for shape in c.ls(type='mesh', dag=True, allPaths=True, long=True, noIntermediate=True):
        current = shape.rsplit('|', 1)[0]
        uid, = c.ls(shape, uuid=True)
        meshes[current] = dict(shape=shape, uid=uid, faces=c.polyEvaluate(shape, face=True))
    return dict(groups=groups, meshes=meshes)


def observe():
    import maya.standalone
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    os.chdir(root)
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == root / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(p, query=True, autoload=True)
                       for p in c.pluginInfo(query=True, listPlugins=True) or [])
        source = root / 'source.ma'
        baseline = read(root / 'original.json')
        actions = {
            'duplicate': lambda: c.duplicate('|Patch', name='Copy', returnRootsOnly=True),
            'instance': lambda: c.instance('|Patch', name='Alias'),
            'leaf': lambda: c.duplicate('|Patch', name='Leaf', instanceLeaf=True, returnRootsOnly=True),
            'component': lambda: c.polyChipOff('|Patch.f[7]', duplicate=True, keepFacesTogether=True,
                                               constructionHistory=False, offset=0),
            'subdivide': lambda: c.polySubdivideFacet('|Patch.f[7]', divisions=1, constructionHistory=False),
        }
        result = {}
        for key, apply in actions.items():
            c.file(new=True, force=True, executeScriptNodes=False)
            c.file(source.as_posix(), open=True, force=True, prompt=False, type='mayaAscii',
                   executeScriptNodes=False, loadReferenceDepth='none')
            c.undoInfo(state=True)
            c.select('|Patch', replace=True)
            c.flushUndo()
            before = snapshot(c)
            assert before['groups'] == baseline and before['meshes']['|Patch']['faces'] == 15
            assert before['meshes']['|Control']['faces'] == 6 and len(before['meshes']) == 2
            row = result[key] = dict(before=before)
            row['command'] = apply()
            after = row['after'] = snapshot(c)
            assert after['meshes']['|Control'] == before['meshes']['|Control']
            assert after['meshes'] != before['meshes'], key
            record(root / 'progress.json', result)
            assert not c.undoInfo(query=True, undoQueueEmpty=True), key
            c.undo()
            row['undo'] = snapshot(c)
            c.redo()
            row['redo'] = snapshot(c)
            record(root / 'progress.json', result)
            print(key, after['groups'] == before['groups'], row['undo'] == before, row['redo'] == after, flush=True)
        record(root / 'observations.json', result)
        print('MAYA_BOOKMARK_COPY_OBSERVED', flush=True)
    finally:
        maya.standalone.uninitialize()


def verify(rows):
    """Compare exact mesh identities and members. A change of shape name is reported separately."""
    copies = {'duplicate': '|Copy', 'instance': '|Alias', 'leaf': '|Leaf'}
    assert set(rows) == set(copies) | {'component', 'subdivide'}
    renamed = []
    for key, row in rows.items():
        before, after = row['before'], row['after']
        assert row['redo'] == after
        assert row['undo']['groups'] == before['groups']
        assert row['undo']['meshes'].keys() == before['meshes'].keys()
        for name, orig in before['meshes'].items():
            mesh = row['undo']['meshes'][name]
            assert mesh['uid'] == orig['uid'] and mesh['faces'] == orig['faces']
            if mesh['shape'] != orig['shape']:
                renamed.append((key, name, orig['shape'], mesh['shape']))
                assert key == 'leaf' and name == '|Patch'
        assert after['groups'].keys() == before['groups'].keys()
        assert after['meshes']['|Patch']['uid'] == before['meshes']['|Patch']['uid']
        if key in copies:
            target = copies[key]
            assert after['meshes'].keys() == before['meshes'].keys() | {target}
            assert after['meshes'][target]['faces'] == after['meshes']['|Patch']['faces'] == 15
            assert (after['meshes'][target]['uid'] != after['meshes']['|Patch']['uid']) == (key == 'duplicate')
        else:
            assert after['meshes'].keys() == before['meshes'].keys()
            assert after['meshes']['|Patch']['faces'] == (16 if key == 'component' else 18)
        for group, orig in before['groups'].items():
            assert '|Patch.f[7]' in orig['members']
            expected = set(orig['members'])
            if key in copies:
                expected.update(m.replace('|Patch.', target + '.') for m in orig['members'])
            else:
                expected.update('|Patch.f[%d]' % i for i in range(15, 16 if key == 'component' else 18))
            assert after['groups'][group] == dict(uuid=orig['uuid'], members=sorted(expected))
    return renamed


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=Path, required=True)
    parser.add_argument('--mayapy', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private
    seed = args.seed.resolve(strict=True)
    source = seed / 'patch.ma'
    state = read(seed / 'result.json')
    assert state['components'] == 'observed' and state['saved'] == state['reopened']['ma']['groups']
    expected = state['reopened']['ma']['sha256']
    assert digest(source) == expected and sorted(len(r['members']) for r in state['saved'].values()) == [1, 4, 6]
    root = args.output.resolve()
    exe = args.mayapy.resolve(strict=True)
    assert exe.name.lower() == 'mayapy.exe' and not root.is_relative_to(seed)
    root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(source, root / 'source.ma')
    record(root / 'original.json', state['saved'])
    local = root / 'probe.py'
    shutil.copyfile(SCRIPT, local)
    log = root / 'events.log'
    outcome = run_private([str(exe), '-B', str(local), '--observe'], environment(root, exe, True), log, timeout=240)
    record(root / 'launcher.json', outcome)
    assert digest(source) == digest(root / 'source.ma') == expected
    assert outcome['returncode'] == outcome['foreground'] == 0 and outcome['samples'] > 0, outcome
    assert b'MAYA_BOOKMARK_COPY_OBSERVED' in log.read_bytes() and b'Traceback' not in log.read_bytes()
    rows = read(root / 'observations.json')
    for key, row in rows.items():
        print(key, {node: len(g['members']) for node, g in row['after']['groups'].items()},
              row['before'] == row['undo'], row['after'] == row['redo'])
    print('MEMBERSHIP_VERIFIED', len(rows), 'Undo shape name changes', verify(rows))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if sys.argv[1:] == ['--observe']:
        observe()
    else:
        launch()
