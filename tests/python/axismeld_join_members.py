# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Separate then Join. Compare physical attributes, both catalogs and object relations."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
IDS = (101, 202)
SPEC = {'quick': {'A': [101], 'B': [202], 'Both': list(IDS)},
        'bookmark': {'A': [202], 'B': [101], 'Both': list(IDS)}}


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--baseline', action='store_true', help='Require the specific lost-catalog regression')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows with assertions required')
    fx = args.fixtures.resolve(strict=True)
    assert (fx / 'axismeld_separate_groups.py').is_file()
    sys.path.insert(0, str(fx))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    mode = 'baseline' if args.baseline else 'candidate'
    log = root / 'events.log'
    cmd = [str(exe), '--background', '--factory-startup', '--threads', '1', '--disable-autoexec',
           '--offline-mode', '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(fx), mode]
    result = dict(mode=mode, passed=False, candidate_passed=False, script=digest(SCRIPT), binary=digest(exe))
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1700:])
        trace = root / 'states.jsonl'
        rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['steps'] = [r['stage'] for r in rows]
        result['failures'] = {r['stage']: r['failures'] for r in rows if r['failures']}
        result['passed'] = bool(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                                and result['steps'] == ['initial', 'split', 'joined', 'reopen']
                                and not result['failures'] and b'JOIN_MEMBERS_OK' in data
                                and b'Traceback' not in data and b'Not freed memory blocks' not in data
                                and data.rstrip().endswith(b'Blender quit'))
        result['candidate_passed'] = result['passed'] and mode == 'candidate'
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def wire():
    def group(role, name, values=()):
        items = [IDS.index(i) for i in values]
        members = [dict(id='panel', domain='FACE' if values else 'OBJECT', items=items)]
        return dict(id=sha256((role + name).encode()).hexdigest()[:32], name=name, sourceName=name,
                    sourceHash=direct.fingerprint(members), members=members)

    mesh = dict(vertices=[[x, y, 0] for _ in IDS for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))],
                faces=[[0, 1, 2, 3], [4, 5, 6, 7]])
    node = dict(id='panel', name='Panel', type='MESH', parent=None, mesh=mesh,
                matrix=[float(i % 5 == 0) for i in range(16)])
    quick = [group('quick', name, ids) for name, ids in SPEC['quick'].items()]
    marks = [group('bookmark', name, ids) for name, ids in SPEC['bookmark'].items()]
    return dict(version=1, nodes=[node], fps=24, start=1, end=10, materials={},
                quickSetsVersion=1, quickSets=quick + [group('whole', 'PanelSet')],
                isolateSetsVersion=1, isolateSets=[group('view', 'PanelView')],
                faceBookmarksVersion=1, faceBookmarks=marks)


def setup():
    assert set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    C.scene.unit_settings.system = 'NONE'
    SOURCE.write_bytes(b'//Maya ASCII 2026 scene\n// Synthetic receipt fixture only.\n')
    data = wire()
    direct.validate(data)
    with patch.object(direct, 'read', return_value=(SOURCE, digest(SOURCE), data)):
        native_scene.load(C, SOURCE)
    obj, = C.scene.objects
    raw = getattr(obj, origins.MANIFEST)
    assert raw.startswith(origins.MANIFEST_PREFIX)
    payload = json.loads(raw[len(origins.MANIFEST_PREFIX):])
    receipt = obj[direct.TAG]
    tag = direct.source_tag(receipt)
    assert tag['id'] == 'panel' and tag['batch'] == payload['batch'] and tag['sha'] == digest(SOURCE)
    assert tag['quickSetManifest'] == direct.fingerprint(payload)
    rows = payload['sets'] + payload['faceBookmarks']
    assert len(rows) == len({r['origin'] for r in rows}) == 8
    tokens = {key: {r['localName']: r['origin'] for r in rows if r['kind'] == kind}
              for key, kind in [('quick', 'COMPONENT'), ('bookmark', 'FACE_BOOKMARK')]}
    whole = {r['kind']: r['origin'] for r in rows if r['kind'] in {'OBJECT', 'ISOLATE'}}
    for name, domain, values in [('ArtistFace', 'FACE', IDS), ('ArtistPoint', 'POINT', range(8))]:
        attr = obj.data.attributes.new(name, 'INT', domain)
        for item, value in zip(attr.data, values, strict=True):
            item.value = value
    return obj, dict(tokens=tokens, whole=whole, receipt=receipt, manifest=raw, extra={})


def physical(obj):
    mesh = obj.data
    rings = {}
    for poly in mesh.polygons:
        key = mesh.attributes['ArtistFace'].data[poly.index].value
        ring = [mesh.attributes['ArtistPoint'].data[i].value for i in poly.vertices]
        start = ring.index(min(ring))
        assert key not in rings
        rings[key] = ring[start:] + ring[:start]
    assert len(mesh.vertices) == len(mesh.edges) == 4 * len(rings)
    layers = {a.name: [a.domain, a.data_type] for a in mesh.attributes if a.name.startswith('.axm_')}
    labels, refs = {}, set()
    for key, role in fx.ROLES.items():
        labels[key] = {}
        for token, name, slot, total, record in groups._decode(getattr(obj, role.DIRECTORY),
                                                              directory=role.DIRECTORY):
            names = groups.evidence.layers(token, record)
            refs.update(names)
            labels[key][name] = dict(token=token, origin=record.get('origin'), slot=slot, total=total,
                                     copy=record.get('copy'), layers=sorted(names))
    return dict(rings=rings, labels=labels, layers=layers, unclaimed=sorted(layers.keys() - refs),
                missing=sorted(refs - layers.keys()), tags=getattr(obj, quick.TAGS),
                bookmarks=getattr(obj, iso.TAGS).split())


def objects_for(token):
    try:
        return [o.name for o in quick.members(C.scene, token)]
    except set_management.SetError as exc:
        return str(exc)


def inspect(stage, obj, tokens, whole, receipt, manifest, extra):
    split = stage == 'split'
    lost = MODE == 'baseline' and stage in ('joined', 'reopen')
    objects = [obj] + [o for o in C.scene.objects if o != obj]
    assert len(objects) == 1 + split
    state = {o.name: physical(o) for o in objects}
    fx.edit(objects)
    actual = fx.read_all(tokens)
    fx.mode('OBJECT')
    failures = []

    def check(test, reason):
        if not test:
            failures.append(reason)

    for index, owner in enumerate(objects):
        info = state[owner.name]
        ids = [IDS[index]] if split else list(IDS)
        check(info['rings'] == {k: list(range(4*i, 4*i+4)) for i, k in enumerate(IDS) if k in ids},
              'geometry ' + owner.name)
        check(not info['missing'], 'missing physical evidence ' + owner.name)
        check(owner.get(direct.TAG) == (None if index else receipt), 'receipt ' + owner.name)
        check(getattr(owner, origins.MANIFEST) == ('' if index else manifest), 'manifest ' + owner.name)
        for key, spec in SPEC.items():
            labels = info['labels'][key]
            expected = {name for name, values in spec.items() if set(values).intersection([101] if lost else ids)}
            check(labels.keys() == expected, f'{owner.name} {key} catalog')
            for name in expected.intersection(labels):
                row = labels[name]
                token = tokens[key][name]
                check(row['token'] == row['origin'] == token and (row['slot'], row['total']) == (0, 1)
                      and bool(row['copy']) == (index == 1 and name == 'Both'), f'{owner.name} {key} {name}')
    for key, spec in SPEC.items():
        for name, values in spec.items():
            expected = {o.name: sorted(set(values).intersection(state[o.name]['rings'])) for o in objects}
            resolved = actual[key][name]
            if lost:
                if values == [202]:
                    check(isinstance(resolved, str), f'{key} expected missing {name}')
            else:
                check(resolved == {k: v for k, v in expected.items() if v}, f'{key} members {name}')
    links = origins.object_links(C.scene)
    current = {origin: token for token, origin in links.items()}
    imported = current.get(whole['OBJECT'], whole['OBJECT'])
    check((imported != whole['OBJECT']) == (not lost and stage in ('joined', 'reopen')), 'slot revision')
    members = {k: objects_for(t) for k, t in dict(imported=imported, **extra).items() if k != 'view'}
    check(members['imported'] == ('INCOMPLETE' if lost else list(state)), 'original whole slots')
    check(links == {imported: whole['OBJECT'], whole['ISOLATE']: whole['ISOLATE']}, 'object origin links')
    if not lost and stage in ('joined', 'reopen'):
        check(members['local'] == 'INCOMPLETE', 'detached local membership')
    marks = {t: [label, count, [k for k, v in state.items() if t in v['bookmarks']]]
             for t, label, count in iso.bookmarks(C.scene)}
    check(marks.get(whole['ISOLATE']) == ['PanelView', 1, list(state)], 'original isolate')
    if split:
        check(members['local'] == [objects[1].name] and marks[extra['view']][2] == [objects[1].name], 'local')
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(stage=stage, mode=MODE, failures=failures, objects=state, members=actual,
                              whole=members, slots=quick.rows(C.scene), views=marks, tokens=tokens)), file=f)
    print(stage, failures, members, flush=True)
    return not failures


def run():
    assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert not C.preferences.filepaths.use_scripts_auto_execute and faces.available()
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = False
    obj, params = setup()
    assert inspect('initial', obj, **params)
    fx.edit([obj])
    fx.choose([202])
    assert bpy.ops.mesh.separate(type='SELECTED') == {'FINISHED'}
    fx.mode('OBJECT')
    C.view_layer.update()
    other, = [o for o in C.scene.objects if o != obj]
    params['extra']['local'] = quick.edit(bpy.data, C.scene, 'CREATE', name='LocalSet', members=[other])
    params['extra']['view'] = iso.edit(bpy.data, C.scene, 'CREATE', name='LocalView', members=[other])
    assert inspect('split', obj, **params)
    for o in (obj, other):
        o.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.join('EXEC_DEFAULT') == {'FINISHED'}
    C.view_layer.update()
    assert C.active_object == obj
    ok = inspect('joined', obj, **params)
    path = ROOT / 'joined.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    signature = digest(path)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    reopened, = C.scene.objects
    assert inspect('reopen', reopened, **params) and ok
    assert digest(path) == signature and digest(SOURCE) == direct.source_tag(params['receipt'])['sha']
    print('JOIN_MEMBERS_OK', MODE, flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as groups, face_bookmarks as faces, set_management
    from axismeld import quick_sets as quick, set_origins as origins, view_isolation as iso
    from axismeld.exchange import direct, native_scene

    fixtures, MODE = sys.argv[-2:]
    sys.path.insert(0, fixtures)
    import axismeld_separate_groups as fx

    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    SOURCE = ROOT / 'synthetic.ma'
    C = bpy.context
    fx.C, fx.bpy, fx.bmesh, fx.set_management = C, bpy, bmesh, set_management
    fx.ROLES = dict(quick=groups, bookmark=faces)
    run()
