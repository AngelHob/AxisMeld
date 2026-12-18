# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise a reused whole-object slot through Join, Duplicate, Join and two full rewinds."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
TRAVERSAL = [('undo', (2, 1, 0)), ('redo', (1, 2, 3)), ('rewind', (2, 1, 0))]
STAGES = ['initial', 'join', 'duplicate', 'join-again',
          *(f'{action}-{index}' for action, path in TRAVERSAL for index in path), 'save', 'reopen']


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    blend = root / 'restored.blend'
    result = dict(binary=digest(exe), script=digest(SCRIPT), passed=False, runs={})
    try:
        for stage in ('window', 'reopen'):
            work = root / stage
            work.mkdir()
            flags = (['--window-geometry', '40', '40', '1440', '900'] if stage == 'window' else
                     ['--background', '--factory-startup', '--threads', '1'])
            cmd = [str(exe), *flags, '--offline-mode', '--disable-autoexec',
                   '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
            log = work / 'events.log'
            status = result['runs'][stage] = run_private(cmd, isolated_environment(work), log, timeout=180)
            text = log.read_bytes()
            sys.stdout.buffer.write(text[-1600:])
            status['passed'] = (status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
                                and ('JOIN_CHAIN_DONE ' + stage).encode() in text
                                and text.rstrip().endswith(b'Blender quit') and blend.is_file()
                                and not any(word in text for word in
                                            (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed:')))
            if not status['passed']:
                break
            status['blend'] = digest(blend)
            status['source'] = digest(root / 'synthetic.ma')
    finally:
        trace = root / 'states.jsonl'
        rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['stages'] = [r['stage'] for r in rows]
        result['errors'] = {r['stage']: r['errors'] for r in rows if r['errors']}
        runs = result['runs']
        result['passed'] = (len(runs) == 2 and all(r['passed'] for r in runs.values())
                            and runs['window']['blend'] == runs['reopen']['blend']
                            and runs['window']['source'] == runs['reopen']['source']
                            and not result['errors'] and result['stages'] == STAGES)
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
from axismeld import quick_sets as quick, set_origins as origins
from axismeld.exchange import direct, native_scene

C = bpy.context
STAGE = sys.argv[sys.argv.index('--')+1]
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and STAGE in ('window', 'reopen') and WORK.name == STAGE
assert bpy.app.background == (STAGE == 'reopen') and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not C.preferences.filepaths.use_scripts_auto_execute
for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
    assert Path(path).resolve().is_relative_to(WORK)
C.preferences.use_preferences_save = False
ROOT = WORK.parent
SOURCE, BLEND = ROOT / 'synthetic.ma', ROOT / 'restored.blend'
MARKERS = {'A': [101], 'B': [201, 202]}
BOTH = MARKERS['A'] + MARKERS['B']
GEOMETRY = [MARKERS, {'A': BOTH}, {'A': BOTH, 'D': BOTH}, {'A': BOTH * 2}]


def wire():
    def node(key, name):
        verts = [[i*2+x, y, 0] for i in range(len(MARKERS[key])) for x, y in ((0, 0), (1, 0), (0, 1))]
        faces = [list(range(i, i+3)) for i in range(0, len(verts), 3)]
        return dict(id=key, name=name, type='MESH', parent=None, mesh=dict(vertices=verts, faces=faces),
                    matrix=[float(i % 5 == 0) for i in range(16)])
    members = [dict(id=key, domain='OBJECT', items=[]) for key in 'AB']
    group = dict(id='1'*32, name='Pair', sourceName='Pair', sourceHash=direct.fingerprint(members),
                 members=members)
    return dict(version=1, nodes=[node('A', 'Panel'), node('B', 'Panel.001')], fps=24, start=1, end=10,
                materials={}, quickSetsVersion=1, quickSets=[group], isolateSetsVersion=1, isolateSets=[])


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    C.scene.unit_settings.system = 'NONE'
    SOURCE.write_bytes(b'//Maya ASCII 2026 scene\n// Synthetic binding fixture only.\n')
    data = wire()
    direct.validate(data)
    checksum = digest(SOURCE)
    with patch.object(direct, 'read', return_value=(SOURCE, checksum, data)):
        native_scene.load(C, SOURCE)
    owners = {direct.source_tag(obj[direct.TAG])['id']: obj for obj in C.scene.objects}
    assert set(owners) == {'A', 'B'}
    manifest = getattr(owners['A'], origins.MANIFEST)
    assert manifest.startswith(origins.MANIFEST_PREFIX)
    payload = json.loads(manifest[len(origins.MANIFEST_PREFIX):])
    entry, = payload['sets']
    assert entry['owners'] == ['A', 'B'] and entry['kind'] == 'OBJECT'
    ref = dict(origin=entry['origin'], checksum=checksum, ids={}, receipts={}, manifest=manifest)
    ref['original_b'] = owners['B'].name
    for key, obj in owners.items():
        ref['ids'][key] = [obj.session_uid, obj.data.session_uid]
        raw = ref['receipts'][key] = obj[direct.TAG]
        receipt = direct.source_tag(raw)
        assert receipt['sha'] == checksum and receipt['batch'] == payload['batch']
        assert receipt['quickSetManifest'] == direct.fingerprint(payload)
        attr = obj.data.attributes.new('ArtistFace', 'INT', 'FACE')
        for element, number in zip(attr.data, MARKERS[key], strict=True):
            element.value = number
        obj.select_set(True)
    C.view_layer.objects.active = owners['A']
    C.view_layer.update()
    assert bpy.ops.ed.undo_push(message='Original pair before Join') == {'FINISHED'}
    return ref


def inspect(stage, index, ref, previous=None, retired=()):
    C.view_layer.update()
    assert C.mode == 'OBJECT'
    errors = []
    expected = GEOMETRY[index]
    if STAGE == 'window':
        by_uid = {obj.session_uid: obj for obj in C.scene.objects}
        owners = {key: by_uid[ref['ids'][key][0]] for key in expected}
    else:
        owners = {direct.source_tag(obj[direct.TAG])['id']: obj for obj in C.scene.objects}
    assert set(owners) == set(expected) and len(owners) == len(C.scene.objects)
    rows = quick.rows(C.scene)
    (token, label, labels), = rows
    links = origins.object_links(C.scene)
    if label != 'Pair' or labels != [owners[k].name for k in expected]:
        errors.append('missing or incorrect slot labels')
    if token in retired:
        errors.append('compressed membership reused an earlier token')
    if links != {token: ref['origin']}:
        errors.append('origin mapping changed')
    if digest(SOURCE) != ref['checksum']:
        errors.append('source modified')
    try:
        members = quick.members(C.scene, token)
        actual = [obj.session_uid for obj in members]
        if members != tuple(owners[k] for k in expected):
            errors.append('incorrect ordered members')
    except ValueError as exc:
        actual = str(exc)
        errors.append('quick.members ' + str(exc))
    state = dict(rows=rows, links=links, directory=getattr(C.scene, quick.SETS),
                 origins=getattr(C.scene, origins.OBJECT_LINKS), objects={})
    ids = {}
    for slot, key in enumerate(expected):
        obj = owners[key]
        ids[key] = [obj.session_uid, obj.data.session_uid]
        if STAGE == 'window' and ids[key] != ref['ids'][key]:
            errors.append(key + ' identity')
        item = state['objects'][key] = dict(name=obj.name, receipt=obj.get(direct.TAG),
                                           manifest=getattr(obj, origins.MANIFEST), tags=getattr(obj, quick.TAGS),
                                           faces=[v.value for v in obj.data.attributes['ArtistFace'].data])
        if item['receipt'] != ref['receipts'].get(key) or item['manifest'] != (ref['manifest'] if key == 'A' else ''):
            errors.append(key + ' source binding')
        if item['faces'] != expected[key] or item['tags'] != f'{token}:{slot}':
            errors.append(key + ' face markers or tag')
    if previous is not None and state != previous:
        errors.append('stored state differs')
    evidence = dict(stage=stage, state=state, ids=ids, members=actual, errors=errors)
    if index == 2:
        evidence['reused_label'] = owners['D'].name == ref['original_b']
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(evidence), file=stream)
    print(stage, actual, errors, flush=True)
    return state


def settle(n=8):
    for _ in range(n):
        yield


def merge():
    assert len(C.selected_objects) == 2
    assert bpy.ops.object.join('EXEC_DEFAULT', True) == {'FINISHED'}


def suite():
    yield from settle(16)
    ref = setup()
    yield from settle()
    states = [inspect('initial', 0, ref)]
    merge()
    yield from settle()
    states.append(inspect('join', 1, ref, retired=[ref['origin']]))
    assert len(C.selected_objects) == 1 and C.active_object.session_uid == ref['ids']['A'][0]
    assert bpy.ops.object.duplicate('EXEC_DEFAULT', True, linked=False) == {'FINISHED'}
    yield from settle()
    ref['ids']['D'] = [C.active_object.session_uid, C.active_object.data.session_uid]
    for i in range(2):
        assert ref['ids']['D'][i] not in (ref['ids']['A'][i], ref['ids']['B'][i])
    states.append(inspect('duplicate', 2, ref))
    for obj in C.scene.objects:
        obj.select_set(True)
        if obj.session_uid == ref['ids']['A'][0]:
            C.view_layer.objects.active = obj
    del obj
    C.view_layer.update()
    assert C.active_object.session_uid == ref['ids']['A'][0]
    merge()
    yield from settle()
    states.append(inspect('join-again', 3, ref, retired=[s['rows'][0][0] for s in states]))
    for action, path in TRAVERSAL:
        for index in path:
            op = bpy.ops.ed.redo if action == 'redo' else bpy.ops.ed.undo
            assert op() == {'FINISHED'}
            yield from settle()
            inspect(f'{action}-{index}', index, ref, previous=states[index])
    (ROOT / 'reference.json').write_text(json.dumps([ref, states[0]]), encoding='utf8')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(BLEND)) == {'FINISHED'}
    yield from settle()
    inspect('save', 0, ref, previous=states[0])


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            next(steps)
        return .04
    except StopIteration:
        print('JOIN_CHAIN_DONE window', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if STAGE == 'window':
    C.preferences.view.show_splash = False
    C.preferences.edit.use_global_undo = True
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
else:
    ref, original = json.loads((ROOT / 'reference.json').read_text('utf8'))
    assert bpy.ops.wm.open_mainfile(filepath=str(BLEND), load_ui=False, use_scripts=False) == {'FINISHED'}
    inspect('reopen', 0, ref, previous=original)
    print('JOIN_CHAIN_DONE reopen', flush=True)
