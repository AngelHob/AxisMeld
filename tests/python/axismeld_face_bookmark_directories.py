# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""AMCS1 quick sets and AMFB1 face bookmarks on the same edit mesh."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('data', 'window', 'copies'), default='data')
    parser.add_argument('--shared', action='store_true', help='Link an empty alias before creating groups')
    args = parser.parse_args()
    if args.case == 'copies' and args.shared:
        parser.error('copies creates its own linked pair')
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    binary, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True, exist_ok=False)
    report = dict(binary=digest(binary), script=digest(SCRIPT), shared=args.shared, passed=False, stages={})
    blend = root / 'dual.blend'
    for stage in (('save', 'reload') if args.case == 'data' else (args.case,)):
        work = root / stage
        work.mkdir()
        log = work / 'events.log'
        flags = (['--enable-event-simulate', '--window-geometry', '40', '40', '1680', '960'] if stage == 'window'
                 else ['--background', '--factory-startup', '--threads', '1'])
        command = [str(binary), '--offline-mode', '--disable-autoexec', *flags,
                   '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage, str(int(args.shared))]
        status = run_private(command, isolated_environment(work), log, timeout=180)
        data = log.read_bytes()
        trace = work / 'states.jsonl'
        status['steps'] = [json.loads(line)['stage'] for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
        report['stages'][stage] = status
        (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
        sys.stdout.buffer.write(data[-2600:])
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert (f'DUAL_BOOKMARK_OK {stage}'.encode() in data and b'Traceback' not in data
                and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit')), log
        if stage == 'save':
            report['file'] = digest(blend)
        if stage == 'reload':
            assert digest(blend) == report['file']
    report['passed'] = True
    (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bmesh
import bpy
from axismeld import component_evidence as evidence, component_sets as quick, face_bookmarks as bookmarks
from axismeld import menubar_runtime, set_management, view_isolation

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
FILE = ROOT.parent / 'dual.blend'
STAGE, flag = sys.argv[-2:]
SHARED = flag == '1'
assert __debug__ and STAGE == ROOT.name and STAGE in ('window', 'save', 'reload', 'copies') and flag in ('0', '1')
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert bpy.app.background == (STAGE != 'window') and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert bpy.app.axismeld_face_bookmarks == 1 and bookmarks.available()
assert quick.FACE_DIRECTORY == bookmarks.DIRECTORY == 'axismeld_face_bookmarks'
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
TITLE, ART, UV = 'Panel', 'ArtistCorners', 'SurfaceUV'
ROLES = ((quick, 'AMCS1:'), (bookmarks, 'AMFB1:'))
INITIAL = (0, 1, 2)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}
    C.view_layer.update()


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def choose(*faces):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = mesh()
    bm.select_mode = {'FACE'}
    bm.faces.ensure_lookup_table()
    bm.select_history.clear()
    for i in faces:
        bm.faces[i].select_set(True)
        bm.select_history.add(bm.faces[i])
    bm.faces.active = bm.faces[faces[-1]]
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for old in list(C.scene.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    data = bpy.data.meshes.new('Panels')
    vertices = [(3 * n + x, y, 0) for n in INITIAL for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    data.from_pydata(vertices, [], [tuple(range(i, i + 4)) for i in range(0, 12, 4)])
    data.update()
    for domain in ('POINT', 'FACE'):
        attr = data.attributes.new('Artist' + domain, 'INT', domain)
        for i, entry in enumerate(attr.data):
            entry.value = 100 + i
    uv = data.uv_layers.new(name=UV)
    for i, entry in enumerate(uv.uv):
        entry.vector = (i / 16, 1 - i / 16)
    attr = data.attributes.new(ART, 'FLOAT_VECTOR', 'CORNER')
    for i, entry in enumerate(attr.data):
        entry.vector = (i, 2, -3)
    data.attributes.active = attr
    obj = bpy.data.objects.new('Source', data)
    C.scene.collection.objects.link(obj)
    if SHARED:
        alias = bpy.data.objects.new('Alias', data)
        C.scene.collection.objects.link(alias)
    C.view_layer.update()
    for owner in C.scene.objects:
        owner.select_set(True)
    C.view_layer.objects.active = obj
    mode('EDIT')
    C.tool_settings.mesh_select_mode = (False, False, True)
    assert not quick.rows(C) and not bookmarks.rows(C)
    choose(0)
    first = quick.edit(C, 'CREATE', name=TITLE)
    assert list(quick.rows(C)) == [(first, TITLE, 'FACE')] and not bookmarks.rows(C)
    old = getattr(obj, quick.DIRECTORY)
    choose(1)
    second = bookmarks.edit(C, 'CREATE', name=TITLE)
    assert first and second and first != second and getattr(obj, quick.DIRECTORY) == old
    return first, second


def geometry():
    bm = mesh()
    seqs = (bm.verts, bm.edges, bm.faces)
    ids = {e: (kind, i) for kind, seq in enumerate(seqs) for i, e in enumerate(seq)}
    points = bm.verts.layers.int['ArtistPOINT']
    faces = bm.faces.layers.int['ArtistFACE']
    artist = bm.loops.layers.float_vector[ART]
    uv = bm.loops.layers.uv[UV]
    patches, rings = [], []
    for face in bm.faces:
        patch = face[faces] - 100
        patches.append(patch)
        ring = []
        for loop in face.loops:
            i = loop.vert[points] - 100
            x, y = ((0, 0), (1, 0), (1, 1), (0, 1))[i % 4]
            assert i // 4 == patch and tuple(loop.vert.co) == (3 * patch + x, y, 0)
            assert tuple(loop[artist]) == (i, 2, -3) and tuple(loop[uv].uv) == (i / 16, 1 - i / 16)
            ring.append(i)
        assert len(ring) == 4 and len(set(ring)) == 4
        assert all((b - a) % 4 == 1 for a, b in zip(ring, ring[1:] + ring[:1]))
        rings.append(ring)
    assert len(bm.verts) == len(bm.edges) == 4 * len(patches)
    assert all(len(v.link_faces) == 1 for v in bm.verts)
    assert C.object.data.attributes.active.name == ART and C.object.data.uv_layers.active.name == UV
    layers = {}
    for store, seq, cast in ((bm.verts.layers.float_vector, bm.verts, tuple),
                             (bm.edges.layers.int, bm.edges, int), (bm.faces.layers.int, bm.faces, int)):
        for name in store.keys():
            if name.startswith('.axm_'):
                layer = store[name]
                assert name not in layers
                layers[name] = [cast(e[layer]) for e in seq]
    return dict(patches=patches, rings=rings, layers=layers, active=ids.get(bm.faces.active),
                history=[ids[e] for e in bm.select_history], hidden=[ids[e] for e in ids if e.hide],
                selected=[[i for i, e in enumerate(seq) if e.select] for seq in seqs])


def verify(stage, tokens, patches):
    C.view_layer.update()
    obj = C.scene.objects['Source']
    assert C.mode == 'EDIT_MESH' and C.edit_object == C.active_object == obj
    assert tuple(C.tool_settings.mesh_select_mode) == (False, False, True)
    assert len(C.scene.objects) == obj.data.users == 1 + int(SHARED)
    assert not view_isolation.bookmarks(C.scene)
    if SHARED:
        alias = C.scene.objects['Alias']
        assert alias.data == obj.data and alias.mode == 'OBJECT' and alias.select_get()
        assert all(not getattr(alias, role.DIRECTORY) for role, _ in ROLES)
    before = geometry()
    assert sorted(before['patches']) == sorted(patches) and not before['hidden']
    required, raw, resolved = set(), [], []
    for index, (role, prefix) in enumerate(ROLES):
        token = tokens[index]
        text = getattr(obj, role.DIRECTORY)
        raw.append(text)
        rows = [(token, TITLE, 'FACE')] if token else []
        assert list(role.rows(C)) == rows
        if index == 0:
            assert list(quick.menu_rows(C)) == rows
        if not token:
            assert not text
            resolved.append([])
            continue
        assert text.startswith(prefix)
        row, = json.loads(text[len(prefix):])
        assert row[:4] == [token, TITLE, 0, 1]
        record = row[4]
        assert record['domain'] == 'FACE' and record['total'] == 4 * len(patches)
        names = evidence.layers(token, record)
        assert required.isdisjoint(names), (stage, required, names)
        required.update(names)
        members = tuple(i for i, key in enumerate(before['patches']) if key == index)
        assert members and role.members(C, token) == {obj: {'FACE': members}}
        assert evidence.resolve(mesh(), token, record) == {'FACE': members}
        resolved.append(list(members))
        try:
            ROLES[1 - index][0].members(C, token)
        except set_management.SetError as exc:
            assert str(exc) == 'MISSING', exc
        else:
            raise AssertionError('Other role accepted this token')
    assert required == before['layers'].keys(), (stage, required, before['layers'].keys())
    assert geometry() == before
    value = dict(before, raw=raw, members=resolved)
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **value)), file=stream)
    print('CHECK', stage, before['patches'], resolved, flush=True)
    return value


def unchanged_survivor(before, after, index):
    assert before['raw'][index] == after['raw'][index]
    assert before['members'][index] == after['members'][index]
    assert all(before['layers'][key] == values for key, values in after['layers'].items())
    assert all(before[k] == after[k] for k in ('rings', 'patches', 'active', 'history', 'selected'))


def persistent(state):
    return sha256(json.dumps([state[k] for k in ('raw', 'members', 'patches', 'rings', 'layers')],
                             sort_keys=True).encode()).hexdigest()


def save():
    tokens = setup()
    choose(0, 1)
    verify('initial', tokens, INITIAL)
    assert bpy.ops.mesh.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
    state = verify('duplicated', tokens, INITIAL + (0, 1))
    assert state['selected'][2] == [3, 4] and state['patches'][:3] == list(INITIAL)
    (ROOT / 'expected.json').write_text(json.dumps([tokens, persistent(state)]), encoding='utf8')
    mode('OBJECT')
    assert C.object.data.attributes.active.name == ART and not FILE.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE)) == {'FINISHED'}


def reload_saved():
    tokens, fingerprint = json.loads((ROOT.parent / 'save' / 'expected.json').read_text('utf8'))
    assert bpy.ops.wm.open_mainfile(filepath=str(FILE), load_ui=False, use_scripts=False) == {'FINISHED'}
    mode('EDIT')
    patches = INITIAL + (0, 1)
    state = verify('reopen', tokens, patches)
    assert persistent(state) == fingerprint
    bookmarks.edit(C, 'DELETE', token=tokens[1])
    remaining = verify('delete-bookmark', (tokens[0], ''), patches)
    unchanged_survivor(state, remaining, 0)
    quick.edit(C, 'DELETE', token=tokens[0])
    verify('delete-last', ('', ''), patches)


def activate(obj):
    for other in C.scene.objects:
        other.select_set(other == obj)
    C.view_layer.objects.active = obj
    C.view_layer.update()


def copies():
    tokens = setup()
    source = C.edit_object
    # Synthetic origin only. All tracking data and occurrence IDs must come from native edits.
    key = bookmarks.DIRECTORY
    prefix = ROLES[1][1]
    items = json.loads(getattr(source, key)[len(prefix):])
    items[0][4]['origin'] = set_management.new_token()
    setattr(source, key, prefix + json.dumps(items, separators=(',', ':')))
    original = verify('original', tokens, INITIAL)
    mode('OBJECT')
    targets = []
    for linked in (False, True):
        activate(source)
        assert bpy.ops.object.duplicate('EXEC_DEFAULT', False, linked=linked) == {'FINISHED'}
        obj = C.object
        assert obj != source and (obj.data == source.data) == linked
        targets.append(obj)
    assert len(C.scene.objects) == 3 and source.data.users == 2 and targets[0].data.users == 1
    seen = [set(), set()]
    for stage, obj in zip(('independent', 'linked', 'original-after'), [*targets, source]):
        activate(obj)
        mode('EDIT')
        assert C.edit_object == obj
        state = geometry()
        assert all(state[k] == original[k] for k in ('patches', 'rings', 'layers'))
        raw = []
        for i, (role, header) in enumerate(ROLES):
            text = getattr(obj, role.DIRECTORY)
            raw.append(text)
            assert text.startswith(header)
            row, = json.loads(text[len(header):])
            old, = json.loads(original['raw'][i][len(header):])
            if obj == source:
                assert text == original['raw'][i]
            else:
                occurrence = row[4].pop('copy')
                assert set_management.valid_token(occurrence) and occurrence not in seen[i]
                seen[i].add(occurrence)
                # A second occurrence belongs to the same Maya set. A group's
                # origin is distinct from the object's detached exchange receipt.
                assert row == old
            assert list(role.rows(C)) == [(tokens[i], TITLE, 'FACE')]
            assert role.members(C, tokens[i]) == {obj: {'FACE': (i,)}}
        assert geometry() == state
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(stage=stage, owner=obj.name, mesh=obj.data.name, raw=raw, **state)), file=stream)
        mode('OBJECT')


def settle(count=10):
    for _ in range(count):
        yield


def tap(key, *, ctrl=False, shift=False):
    region = C.region

    def event(code, value='PRESS', **mods):
        C.window.event_simulate(type=code, value=value, x=region.x + region.width // 2,
                                y=region.y + region.height // 2, **mods)
    if ctrl:
        event('LEFT_CTRL', ctrl=True)
    if shift:
        event('LEFT_SHIFT', shift=True)
    event(key, ctrl=ctrl, shift=shift)
    event(key, 'RELEASE', ctrl=ctrl, shift=shift)
    if shift:
        event('LEFT_SHIFT', 'RELEASE')
    if ctrl:
        event('LEFT_CTRL', 'RELEASE')
    yield from settle()


def window():
    class TEST_OT_delete_bookmark(bpy.types.Operator):
        bl_idname = 'test.delete_bookmark'
        bl_label = 'Delete test face bookmark'
        bl_options = {'UNDO', 'INTERNAL'}

        def execute(self, context):
            bookmarks.edit(context, 'DELETE', token=next(iter(bookmarks.rows(context)))[0])
            return {'FINISHED'}

    yield from settle()
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.window.workspace['axismeld_maya_layout'] = 1
    bpy.utils.register_class(TEST_OT_delete_bookmark)
    yield from settle()
    tokens, patches = setup(), INITIAL
    yield from settle()
    for stage, face in (('quick-face', 0), ('unrelated', 2), ('delete-quick', None),
                        ('bookmark-alone', 1), ('delete-bookmark', None)):
        if face is not None:
            choose(face)
            assert bpy.ops.ed.undo_push(message='Select ' + stage) == {'FINISHED'}
            yield from settle(4)
        previous = tokens, patches
        before = verify('before-' + stage, *previous)
        if face is not None:
            assert bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command='mesh.duplicate_components') == {'FINISHED'}
            yield from settle()
            patches += (face,)
        elif stage == 'delete-quick':
            assert bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, action='DELETE', token=tokens[0],
                                                  source=menubar_runtime.source_token(C),
                                                  owners=quick.signature(C)) == {'FINISHED'}
            tokens = ('', tokens[1])
        else:
            assert bpy.ops.test.delete_bookmark('EXEC_DEFAULT', True) == {'FINISHED'}
            tokens = ('', '')
        yield from settle(4)
        after = verify(stage, tokens, patches)
        if face is not None:
            assert after['patches'] == list(patches) and after['selected'][2] == [len(patches) - 1]
        elif tokens[1]:
            unchanged_survivor(before, after, 1)
        yield from tap('Z', ctrl=True)
        assert verify('undo-' + stage, *previous) == before
        yield from tap('Z', shift=True)
        assert verify('redo-' + stage, tokens, patches) == after
    bpy.utils.unregister_class(TEST_OT_delete_bookmark)


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            next(steps)
        return .035
    except StopIteration:
        print('DUAL_BOOKMARK_OK', STAGE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if STAGE == 'window':
    steps = window()
    bpy.app.timers.register(tick, first_interval=.6)
else:
    {'save': save, 'reload': reload_saved, 'copies': copies}[STAGE]()
    print('DUAL_BOOKMARK_OK', STAGE, flush=True)
