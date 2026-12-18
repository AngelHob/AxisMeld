# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Join imported objects in both directions and inspect actual undo/redo states."""
import argparse
from hashlib import file_digest, sha256
from unittest.mock import patch
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
STAGES = ['initial', 'join', 'undo', 'redo', 'undo-again', 'branch', 'branch-undo', 'branch-redo']


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env.pop('AXISMELD_TEST_ISOLATE_COMPONENTS', None)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--window-geometry', '40', '40', '1440', '900',
           '--python-exit-code', '1', '--python', str(SCRIPT)]
    result = dict(binary=digest(exe), script=digest(SCRIPT), passed=False)
    try:
        result.update(run_private(cmd, env, log, timeout=150))
        text = log.read_bytes()
        trace = root / 'states.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        stages = [row['stage'] for row in rows]
        errors = {row['stage']: row['errors'] for row in rows if row['errors']}
        passed = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                  and b'JOIN_HISTORY_DONE' in text and b'Traceback' not in text
                  and b'Not freed memory blocks' not in text and text.rstrip().endswith(b'Blender quit')
                  and not errors and stages == STAGES)
        result.update(passed=passed, stages=stages, errors=errors)
        sys.stdout.buffer.write(text[-2600:])
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
import bmesh
from axismeld import component_sets as groups, face_bookmarks as bookmarks, set_management
from axismeld import quick_sets as quick, set_origins as origins, view_isolation as iso
from axismeld.exchange import direct, native_scene

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
C = bpy.context
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert not C.preferences.filepaths.use_scripts_auto_execute and bookmarks.available()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
    assert Path(path).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
SOURCE = ROOT / 'synthetic.ma'
DEST = ROOT / 'must-not-write.ma'
ROLES = {'COMPONENT': groups, 'FACE_BOOKMARK': bookmarks}
WHOLE = ('A', 'B', 'AB', 'BC', 'ABC')


def settle(n=8):
    for _ in range(n):
        yield


def wire():
    def node(key):
        points = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]]
        polygons = [[0, 1, 2, 3]]
        if key == 'B':
            points.extend([[2, 0, 0], [2, 1, 0]])
            polygons.append([1, 4, 5, 2])
        return dict(id=key, name=key, type='MESH', parent=None, mesh=dict(vertices=points, faces=polygons),
                    matrix=[float(i % 5 == 0) for i in range(16)])

    def group(kind, name, owners, domain='OBJECT'):
        selection = {'OBJECT': ([], []), 'POINT': ([3], [1, 5]), 'EDGE': ([[0, 3]], [[4, 5]]),
                     'FACE': ([0], [1])}[domain]
        members = [dict(id=k, domain=domain, items=selection[int(k == 'B')]) for k in owners]
        return dict(id=sha256((kind + name).encode()).hexdigest()[:32], name=name, sourceName=name,
                    sourceHash=direct.fingerprint(members), members=members)

    sets = [group('OBJECT', 'Whole' + keys, keys) for keys in WHOLE]
    views = [group('ISOLATE', 'Whole' + keys, keys) for keys in WHOLE]
    marks = []
    for keys, reverse in [('A', 'B'), ('B', 'A'), ('AB', 'AB')]:
        for domain in ('POINT', 'EDGE', 'FACE'):
            sets.append(group('COMPONENT', domain + keys, keys, domain))
        marks.append(group('FACE_BOOKMARK', 'FACE' + keys, reverse, 'FACE'))
    return dict(version=1, nodes=[node(k) for k in 'ABC'], fps=24, start=1, end=10, materials={},
                quickSetsVersion=1, quickSets=sets, isolateSetsVersion=1, isolateSets=views,
                faceBookmarksVersion=1, faceBookmarks=marks)


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    C.scene.unit_settings.system = 'NONE'
    SOURCE.write_bytes(b'//Maya ASCII 2026 scene\n// Synthetic binding fixture only.\n')
    checksum = digest(SOURCE)
    data = wire()
    direct.validate(data)
    with patch.object(direct, 'read', return_value=(SOURCE, checksum, data)):
        native_scene.load(C, SOURCE)
    anchor = C.scene.objects['A']
    raw = getattr(anchor, origins.MANIFEST)
    assert raw.startswith(origins.MANIFEST_PREFIX)
    payload = json.loads(raw[len(origins.MANIFEST_PREFIX):])
    rows = payload['sets'] + payload['faceBookmarks']
    lookup = {g['id']: g for key in ('quickSets', 'faceBookmarks', 'isolateSets') for g in data[key]}
    assert len(rows) == len(lookup) == len({r['origin'] for r in rows}) == 22
    ref = dict(sha=checksum, manifest=raw, ids={}, tags={}, geometry={}, groups={}, whole={})
    for key in 'ABC':
        obj = C.scene.objects[key]
        mesh = obj.data
        ref['ids'][key] = (obj.session_uid, mesh.session_uid)
        receipt = ref['tags'][key] = obj[direct.TAG]
        tag = direct.source_tag(receipt)
        assert tag['id'] == key and tag['sha'] == checksum and tag['batch'] == payload['batch']
        assert tag['quickSetManifest'] == direct.fingerprint(payload)
        obj.select_set(key != 'C')
        labels = ref['geometry'][key] = {}
        for domain in ('POINT', 'EDGE', 'FACE'):
            attr = mesh.attributes.new('Artist' + domain, 'INT', domain)
            labels[domain] = []
            for i, item in enumerate(attr.data):
                item.value = 100 * (1 + 'ABC'.index(key)) + i
                labels[domain].append(item.value)
    for row in rows:
        role, name, token = row['kind'], row['localName'], row['origin']
        members = lookup[row['id']]['members']
        if role not in ROLES:
            ref['whole'][token] = (role, name, [m['id'] for m in members])
            continue
        domain = members[0]['domain']
        selected = {}
        for member in members:
            key, indices = member['id'], member['items']
            if domain == 'EDGE':
                edges = C.scene.objects[key].data.edges
                table = {tuple(sorted(e.vertices)): e.index for e in edges}
                indices = [table[tuple(pair)] for pair in indices]
            selected[key] = [ref['geometry'][key][domain][i] for i in indices]
        ref['groups'][token] = (role, name, domain, selected)
    C.view_layer.objects.active = anchor
    C.view_layer.update()
    assert bpy.ops.ed.undo_push(message='Three independent source objects') == {'FINISHED'}
    return ref


def inspect_object(obj, key, inputs, ref, errors):
    mesh = obj.data
    if (obj.session_uid, mesh.session_uid) != ref['ids'][key]:
        errors.append(key + ' identity')
    raw = {role: getattr(obj, module.DIRECTORY) for role, module in ROLES.items()}
    result = dict(directories=raw, receipt=obj.get(direct.TAG), manifest=getattr(obj, origins.MANIFEST),
                  quick=getattr(obj, quick.TAGS), view=getattr(obj, iso.TAGS), layers={}, records={})
    if result['receipt'] != ref['tags'][key] or result['manifest'] != (ref['manifest'] if key == 'A' else ''):
        errors.append(key + ' receipt or manifest changed')
    labels = result['labels'] = {}
    for domain in ('POINT', 'EDGE', 'FACE'):
        labels[domain] = [v.value for v in mesh.attributes['Artist' + domain].data]
        if labels[domain] != [v for src in inputs for v in ref['geometry'][src][domain]]:
            errors.append(f'{key} {domain} native offsets')
    for attr in mesh.attributes:
        if attr.name.startswith('.axm_'):
            values = [list(v.vector) if attr.data_type == 'FLOAT_VECTOR' else v.value for v in attr.data]
            result['layers'][attr.name] = [attr.domain, attr.data_type, values]
    required = set()
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        for role, text in raw.items():
            records = result['records'][role] = {}
            wanted = {t: r for t, r in ref['groups'].items() if r[0] == role and set(inputs).intersection(r[3])}
            for token, name, slot, size, record in groups._decode(text, directory=ROLES[role].DIRECTORY):
                required.update(groups.evidence.layers(token, record))
                actual = groups._resolve(bm, token, record, mesh=mesh)
                members = {d: sorted(labels[d][i] for i in indices) for d, indices in actual.items()}
                records[token] = dict(name=name, members=members, slot=slot, total=size, origin=record.get('origin'))
                _, title, domain, selected = wanted[token]
                expected = sorted(i for src in inputs for i in selected.get(src, []))
                pair = (0, 1) if len(inputs) == 2 else (list(selected).index(key), len(selected))
                if (name != title or members != {domain: expected} or (slot, size) != pair
                        or record.get('origin') != token or 'copy' in record):
                    errors.append(f'{key} {role} {name} membership/identity')
            if records.keys() != wanted.keys():
                errors.append(f'{key} {role} token inventory')
        if required != result['layers'].keys():
            errors.append(key + ' physical layers')
    except (ValueError, RuntimeError, KeyError, TypeError, IndexError, AssertionError) as exc:
        errors.append(f'{key} {type(exc).__name__} {exc} at {traceback.extract_tb(exc.__traceback__)[-1].lineno}')
    finally:
        bm.free()
    return result


def inspect_scene(owners, ref, errors):
    scene = C.scene
    state = {field: getattr(scene, field) for field in (quick.SETS, iso.BOOKMARKS, origins.OBJECT_LINKS)}
    slots = {token: (name, labels) for token, name, labels in quick.rows(scene)}
    views = {token: (name, count) for token, name, count in iso.bookmarks(scene)}
    current = {origin: token for token, origin in origins.object_links(scene).items()}
    if (slots.keys() | views.keys() != set(current.values()) or slots.keys() & views.keys()
            or current.keys() != ref['whole'].keys()):
        errors.append('whole set tokens or origin links')
    state['resolved'] = {}
    tags = {k: [] for k in owners}
    views_expected = {k: [] for k in owners}
    for origin, (kind, name, keys) in ref['whole'].items():
        live = [k for k in keys if k in owners]
        token = current.get(origin, origin)
        changed = kind == 'OBJECT' and 0 < len(live) < len(keys)
        if (token != origin) != changed:
            errors.append(f'{name} {kind} unexpected token change')
        if kind == 'OBJECT':
            for i, k in enumerate(live):
                tags[k].append(f'{token}:{i}')
            try:
                actual = [o.session_uid for o in quick.members(scene, token)]
            except set_management.SetError as exc:
                actual = str(exc)
            expected = [ref['ids'][k][0] for k in live] if live else 'INCOMPLETE'
            label, labels = slots.get(token, (None, []))
            valid = label == name and len(labels) == max(1, len(live)) and actual == expected
            if live:
                valid = valid and labels == [owners[k].name for k in live]
        else:
            for k in live:
                views_expected[k].append(token)
            actual = sorted(k for k, o in owners.items() if token in iso._tags(getattr(o, iso.TAGS)))
            valid = actual == live and views.get(token) == (name, max(1, len(live)))
        state['resolved'][token] = actual
        if not valid:
            errors.append(f'{name} {kind} {actual}')
    for k, obj in owners.items():
        if sorted(getattr(obj, quick.TAGS).split()) != sorted(tags[k]):
            errors.append(f'{k} quick tags')
        if sorted(iso._tags(getattr(obj, iso.TAGS))) != sorted(views_expected[k]):
            errors.append(f'{k} bookmark tags')
    return state


def snapshot(stage, ref, active=None, previous=None):
    C.view_layer.update()
    errors = []
    assert C.mode == 'OBJECT'
    by_id = {o.session_uid: o for o in C.scene.objects}
    owners = {k: by_id[ref['ids'][k][0]] for k in (active + 'C' if active else 'ABC')}
    assert len(by_id) == len(owners)
    state = dict(scene=inspect_scene(owners, ref, errors), objects={})
    for key, obj in owners.items():
        inputs = active + ('B' if active == 'A' else 'A') if active and key == active else key
        state['objects'][key] = inspect_object(obj, key, inputs, ref, errors)
    rejection = None
    if active:
        if C.active_object != owners[active]:
            errors.append('wrong active object')
        with patch.object(direct, 'write', side_effect=AssertionError('Unexpected native write')):
            try:
                native_scene._patch(C, [owners[active]], DEST)
            except ValueError as exc:
                rejection = str(exc)
        if not rejection or not rejection.startswith(('Mesh instance links changed', 'Invalid quick set binding')):
            errors.append('expected incomplete batch or absent source anchor')
    if previous is not None and previous != state:
        errors.append('raw data or membership changed on history traversal')
    if digest(SOURCE) != ref['sha'] or DEST.exists():
        errors.append('source or destination changed')
    if stage == 'branch' and bpy.ops.ed.redo.poll():
        errors.append('stale redo available')
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, errors=errors, state=state, rejection=rejection)), file=stream)
    print(stage, errors, rejection, flush=True)
    return state


def suite():
    yield from settle(16)
    ref = setup()
    yield from settle()
    original = snapshot('initial', ref)
    for key, prefix in [('A', ''), ('B', 'branch-')]:
        C.view_layer.objects.active = C.scene.objects[key]
        assert {o.session_uid for o in C.selected_objects} == {ref['ids'][k][0] for k in 'AB'}
        if prefix:
            assert bpy.ops.ed.redo.poll(), 'switching active object should not add an undo step'
        assert bpy.ops.object.join('EXEC_DEFAULT', True) == {'FINISHED'}
        yield from settle()
        merged = snapshot('branch' if prefix else 'join', ref, key)
        assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from settle()
        snapshot(prefix + 'undo', ref, previous=original)
        assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from settle()
        snapshot(prefix + 'redo', ref, key, merged)
        if not prefix:
            assert bpy.ops.ed.undo() == {'FINISHED'}
            yield from settle()
            snapshot('undo-again', ref, previous=original)


steps = suite()


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            next(steps)
        return .04
    except StopIteration:
        print('JOIN_HISTORY_DONE', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
