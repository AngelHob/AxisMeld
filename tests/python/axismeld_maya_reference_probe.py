# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate a private Maya reference fixture or inspect a derived copy without saving it.

Each invocation handles one format. --baseline DIR --inspect FILE only accepts a
marked descendant of this fixture. Add --renamed for LocalReview or --set-name
for an explicitly renamed LocalSet. No project or workspace is opened.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import sys
import uuid

SCRIPT = Path(__file__).resolve()
API = 20260200
FIXTURE = 'axismeld-maya-reference-v1'
KINDS = {'ma': 'mayaAscii', 'mb': 'mayaBinary'}
NAMES = {'Left': ('library', -12), 'Right': ('library', 18), 'Dormant': ('deferred', None)}
MARKER = 'axismeldReferenceProbe'


def digest(path):
    assert path.is_file() and not path.is_symlink() and path.stat().st_size, path
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')


def identity(c, node):
    uid, = c.ls(node, uuid=True)
    return uid


def save(c, path):
    assert not os.path.lexists(path)
    c.file(rename=path.as_posix())
    c.file(save=True, type=KINDS[path.suffix[1:]], prompt=False)
    assert Path(c.file(query=True, sceneName=True)).resolve(strict=True) == path
    return digest(path)


def build(c, root, ext, marker):
    libraries = {}
    for stem, width, color in (('library', 6, (.8, .25, .125)), ('deferred', 11, (.125, .25, .8))):
        c.file(new=True, force=True, executeScriptNodes=False)
        c.currentUnit(linear='cm')
        c.createNode('transform', name='AssetRoot')
        c.polyCube(name='LibraryPanel', width=width, height=4, depth=1, constructionHistory=False)
        c.parent('|LibraryPanel', '|AssetRoot', relative=True)
        panel = '|AssetRoot|LibraryPanel'
        c.setAttr(panel + '.translateY', 3)
        material = c.shadingNode('lambert', asShader=True, name='PanelPaint')
        group = c.sets(name='PanelPaintSG', renderable=True, noSurfaceShader=True, empty=True)
        c.connectAttr(material + '.outColor', group + '.surfaceShader')
        c.setAttr(material + '.color', *color, type='double3')
        c.sets(panel, edit=True, forceElement=group)
        c.select(clear=True)
        path = root / (stem + '.' + ext)
        libraries[path.name] = save(c, path)

    c.file(new=True, force=True, executeScriptNodes=False)
    c.currentUnit(linear='cm')
    c.playbackOptions(minTime=1, maxTime=2, animationStartTime=1, animationEndTime=2)
    c.polyCube(name='LocalPanel', width=2, height=3, depth=1, constructionHistory=False)
    c.addAttr('|LocalPanel', longName=MARKER, dataType='string')
    c.setAttr('|LocalPanel.' + MARKER, marker, type='string')
    assert c.sets('|LocalPanel', name='LocalSet', text='gCharacterSet') == 'LocalSet'
    for ns, (stem, offset) in NAMES.items():
        path = root / (stem + '.' + ext)
        c.file(path.as_posix(), reference=True, type=KINDS[ext], namespace=ns, deferReference=offset is None,
               executeScriptNodes=False, prompt=False)
        if offset is not None:
            c.setAttr('|' + ns + ':AssetRoot.translateX', offset)
    c.select(clear=True)
    assert all(digest(root / key) == value for key, value in libraries.items())
    return libraries


def graph(c, base, ext):
    refs = {}
    for node in sorted(set(c.ls(type='reference') or []) - {'sharedReferenceNode'}):
        filename = c.referenceQuery(node, filename=True)
        try:
            namespace = c.referenceQuery(node, namespace=True)
        except RuntimeError:
            namespace = c.file(filename, query=True, namespace=True)
        ns = namespace.lstrip(':')
        assert ns in NAMES and ns not in refs, (node, ns)
        resolved = c.referenceQuery(node, filename=True, withoutCopyNumber=True)
        raw = c.referenceQuery(node, filename=True, unresolvedName=True, withoutCopyNumber=True)
        expected = base / (NAMES[ns][0] + '.' + ext)
        assert Path(resolved).is_absolute() and Path(resolved) == expected, (resolved, expected)
        assert Path(raw).is_absolute() and Path(raw) == expected, (raw, expected)
        refs[ns] = dict(node=node, uuid=identity(c, node), namespace=ns, filename=filename,
                        resolved=resolved, raw=raw, loaded=bool(c.referenceQuery(node, isLoaded=True)))
    assert refs.keys() == NAMES.keys(), refs
    assert len({row['uuid'] for row in refs.values()}) == len(refs)
    return refs


def transform(c, path):
    return dict(path=path, uuid=identity(c, path),
                local=[round(x, 6) for x in c.xform(path, query=True, objectSpace=True, matrix=True)],
                world=[round(x, 6) for x in c.xform(path, query=True, worldSpace=True, matrix=True)])


def mesh(c, om, path):
    shape, = c.listRelatives(path, fullPath=True, shapes=True, noIntermediate=True)
    dag = om.MSelectionList().add(shape).getDagPath(0)
    fn = om.MFnMesh(dag)
    counts, indices = fn.getVertices()
    shaders, slots = fn.getConnectedShaders(dag.instanceNumber())
    return dict(transform(c, path), shape=shape, shapeUUID=identity(c, shape),
                vertices=[[round(p.x, 6), round(p.y, 6), round(p.z, 6)] for p in fn.getPoints()],
                counts=list(counts), indices=list(indices),
                groups=[om.MFnDependencyNode(s).name() for s in shaders], slots=list(slots))


def snapshot(c, om, base, spec, output):
    local, group = spec['local'], spec['group']
    refs = graph(c, base, spec['extension'])
    state = dict(references=refs, local=mesh(c, om, local), group=dict(
        name=group, uuid=identity(c, group), type=c.nodeType(group), text=c.sets(group, query=True, text=True),
        members=sorted(c.ls(c.sets(group, query=True) or [], long=True) or [])))
    dump(output, state)
    assert c.getAttr(local + '.' + MARKER) == spec['marker']
    assert not any(c.referenceQuery(n, isNodeReferenced=True) for n in (local, group, state['local']['shape']))
    assert state['group']['type'] == 'objectSet' and state['group']['text'] == 'gCharacterSet'
    assert state['group']['members'] == [local]
    assert len(state['local']['vertices']) == 8
    expected_meshes = {state['local']['shape']}
    for ns, row in refs.items():
        ref, offset = row['node'], NAMES[ns][1]
        parent = '|' + ns + ':AssetRoot'
        assert row['loaded'] == (offset is not None), row
        if offset is None:
            assert not c.objExists(parent)
            continue
        path = parent + '|' + ns + ':LibraryPanel'
        row.update(members=sorted(c.referenceQuery(ref, nodes=True, dagPath=True) or []),
                   edits=c.referenceQuery(ref, editStrings=True) or [],
                   failed=c.referenceQuery(ref, editStrings=True, failedEdits=True, successfulEdits=False) or [],
                   root=transform(c, parent), mesh=mesh(c, om, path))
        shade = ns + ':PanelPaint'
        row['material'] = dict(name=shade, uuid=identity(c, shade), color=list(c.getAttr(shade + '.color')[0]))
        dump(output, state)
        expected_meshes.add(row['mesh']['shape'])
        for item in (parent, path, row['mesh']['shape'], shade):
            assert c.referenceQuery(item, isNodeReferenced=True)
            assert c.referenceQuery(item, referenceNode=True) == ref
        assert not row['failed'] and row['edits'] and c.getAttr(parent + '.translateX') == offset
        assert row['mesh']['world'][12:15] == [offset, 3, 0], row
        assert row['mesh']['groups'] == [ns + ':PanelPaintSG'] and row['mesh']['slots'] == [0] * 6
    assert set(c.ls(type='mesh', long=True, allPaths=True, dag=True) or []) == expected_meshes
    dump(output, state)
    return state


def open_scene(c, path, base, spec, work):
    c.file(new=True, force=True, executeScriptNodes=False)
    options = dict(open=True, force=True, type=KINDS[spec['extension']], executeScriptNodes=False, prompt=False)
    if spec['inspect']:
        # Verify the generated marker and the entire library allowlist before
        # loading any reference. Do not carry forced unloads into the observation.
        c.file(path.as_posix(), loadReferenceDepth='none', **options)
        assert c.getAttr(spec['local'] + '.' + MARKER) == spec['marker']
        unloaded = graph(c, base, spec['extension'])
        dump(work / 'preflight.json', unloaded)
        assert not any(row['loaded'] for row in unloaded.values())
        c.file(new=True, force=True, executeScriptNodes=False)
    c.file(path.as_posix(), **options)


def probe(stage):
    work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert work.name == stage and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    root = work.parent
    spec = read(root / 'plan.json')
    base, ext = Path(spec['base']), spec['extension']
    os.chdir(work)
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        import maya.api.OpenMaya as om
        assert c.about(batch=True) and c.about(apiVersion=True) == API
        assert Path(c.internalVar(userAppDir=True)).resolve() == work / 'MAYA_APP_DIR'
        plugins = {p: c.pluginInfo(p, query=True, autoload=True) for p in c.pluginInfo(query=True, listPlugins=True) or []}
        dump(work / 'environment.json', dict(api=API, plugins=plugins))
        assert not any(plugins.values())
        seed = base / ('seed.' + ext)
        native = root / ('native.' + ext)
        if stage == 'seed':
            libraries = build(c, root, ext, spec['marker'])
            snapshot(c, om, base, spec, work / 'before.json')
            save(c, seed)
            assert all(digest(root / key) == value for key, value in libraries.items())
        else:
            source = Path(spec['inspect']) if stage == 'inspect' else (native if stage == 'audit' else seed)
            open_scene(c, source, base, spec, work)
        snapshot(c, om, base, spec, work / 'checks.json')
        if stage == 'save':
            save(c, native)
            snapshot(c, om, base, spec, work / 'after.json')
        c.file(new=True, force=True, executeScriptNodes=False)
    finally:
        maya.standalone.uninitialize()


def compare(original, current, spec):
    expected = deepcopy(original)
    expected['group'].update(name=spec['group'], members=[spec['local']])
    local = expected['local']
    local.update(path=spec['local'], shape=spec['local'] + '|' + local['shape'].rsplit('|', 1)[-1])
    actual = deepcopy(current)
    differences = {}
    for ns in NAMES:
        left, right = (s['references'][ns] for s in (expected, actual))
        # Copy numbers and child UUIDs are recorded separately. Never use a child
        # UUID or the order of references to match repeated loads of one asset.
        for key in ('filename', 'members', 'edits'):
            if left.get(key) != right.get(key):
                differences[ns + '.' + key] = [left.get(key), right.get(key)]
            left.pop(key, None)
            right.pop(key, None)
        for key in ('root', 'mesh', 'material'):
            if key not in left:
                continue
            for field in ('uuid', 'shapeUUID'):
                pair = [row[key].pop(field, None) for row in (left, right)]
                if pair[0] != pair[1]:
                    differences[ns + '.' + key + '.' + field] = pair
    mismatch = [k for k in expected if expected[k] != actual[k]]
    return dict(coreMatch=not mismatch, mismatched=mismatch, observedDifferences=differences,
                editsMatch=not any(k.endswith('.edits') for k in differences),
                membersMatch=not any(k.endswith('.members') for k in differences))


def launch(args):
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private

    exe, root = args.mayapy.resolve(strict=True), args.output.resolve()
    assert sys.platform == 'win32' and exe.name.lower() == 'mayapy.exe'
    assert args.output.is_absolute() and not args.output.is_symlink() and not str(root).startswith('\\')
    assert not any(root.is_relative_to(p) for p in (exe.parent, SCRIPT.parent))
    assert not any(ch in str(root) for ch in ';$%#{}')
    ext = args.extension
    spec = dict(fixture=FIXTURE, extension=ext, local='|LocalPanel', group='LocalSet',
                marker=uuid.uuid4().hex, base=str(root), inspect=None)
    inputs = {}
    if args.inspect:
        base, target = args.baseline.resolve(strict=True), args.inspect.resolve(strict=True)
        assert args.inspect.is_absolute() and not args.inspect.is_symlink() and not root.is_relative_to(base)
        assert not str(target).startswith('\\') and not str(base).startswith('\\')
        assert target.is_relative_to(base.parent) and target.suffix == '.' + ext
        previous = read(base / 'result.json')
        assert previous['fixture'] == FIXTURE and previous['extension'] == ext and previous['generated']
        assert previous['binary'] == digest(exe) and previous['sourceVerified'] is True
        for name in ('library.' + ext, 'deferred.' + ext, 'seed.' + ext, 'save/checks.json', 'plan.json'):
            assert digest(base / name) == previous['files'][name]
            inputs[str(base / name)] = previous['files'][name]
        assert str(target) not in inputs
        inputs[str(target)] = digest(target)
        spec.update(marker=read(base / 'plan.json')['marker'], base=str(base), inspect=str(target),
                    local='|LocalReview' if args.renamed else '|LocalPanel', group=args.set_name)
    stages = ('inspect',) if args.inspect else ('seed', 'save', 'audit')
    root.mkdir(parents=True)
    dump(root / 'plan.json', spec)
    files = {'plan.json': digest(root / 'plan.json')}
    report = root / 'result.json'
    result = dict(fixture=FIXTURE, extension=ext, api=API, generated=not args.inspect, passed=False,
                  script=digest(SCRIPT), binary=digest(exe), stages={}, files=files, inputs=inputs)
    dump(report, result)
    try:
        for stage in stages:
            work = root / stage
            work.mkdir()
            local = work / 'probe.py'
            shutil.copyfile(SCRIPT, local)
            log = work / 'events.log'
            print(ext, stage, log, flush=True)
            command = [str(exe), '-B', str(local), '--probe', stage]
            status = result['stages'][stage] = run_private(command, environment(work, exe, True), log, timeout=240)
            dump(report, result)
            assert status['foreground'] == status['returncode'] == 0 and status['samples'] > 0, log
            text = log.read_bytes()
            assert b'MAYA_REFERENCE_PROBE_OK' in text and b'Traceback' not in text, log
            assert all(digest(root / key) == value for key, value in files.items())
            assert all(digest(Path(key)) == value for key, value in inputs.items())
            for stem in {'seed': ('library', 'deferred', 'seed'), 'save': ('native',)}.get(stage, ()):
                name = stem + '.' + ext
                files[name] = digest(root / name)
            for path in work.glob('*.json'):
                files[stage + '/' + path.name] = digest(path)
            dump(report, result)

        reference = read(Path(spec['base']) / 'save/checks.json')
        snapshots = ('inspect/checks',) if args.inspect else (
            'seed/before', 'seed/checks', 'save/after', 'audit/checks')
        diffs = result['comparisons'] = {
            key: compare(reference, read(root / (key + '.json')), spec) for key in snapshots}
        result['sourceVerified'] = not args.inspect and diffs['seed/checks']['coreMatch']
        result['passed'] = all(item['coreMatch'] and item['editsMatch'] and item['membersMatch']
                               for item in diffs.values())
    except Exception as exc:
        result.update(failedStage=stage, error=repr(exc))
        raise
    finally:
        protected = {**inputs, **{str(root / name): value for name, value in files.items()}}
        result['changed'] = [key for key, value in protected.items() if not Path(key).is_file()
                             or Path(key).is_symlink() or digest(Path(key)) != value]
        if result['changed']:
            result['passed'] = result['sourceVerified'] = False
        dump(report, result)
    print('MAYA_REFERENCE_COMPLETE', ext, result['passed'], report, flush=True)
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    if sys.argv[1:2] == ['--probe']:
        stage, = sys.argv[2:]
        assert stage in ('seed', 'save', 'audit', 'inspect')
        probe(stage)
        print('MAYA_REFERENCE_PROBE_OK', stage, flush=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--mayapy', type=Path, required=True)
        parser.add_argument('--output', type=Path, required=True)
        parser.add_argument('--extension', choices=KINDS, required=True)
        parser.add_argument('--baseline', type=Path)
        parser.add_argument('--inspect', type=Path)
        parser.add_argument('--renamed', action='store_true')
        parser.add_argument('--set-name', default='LocalSet')
        args = parser.parse_args()
        if bool(args.inspect) != bool(args.baseline) or (not args.inspect and (args.renamed or args.set_name != 'LocalSet')):
            parser.error('Provide --baseline and --inspect together to check a derived copy')
        if not re.fullmatch(r'[a-zA-Z_][a-zA-Z0-9_]*', args.set_name):
            parser.error('Provide an exact native local set name')
        launch(args)
