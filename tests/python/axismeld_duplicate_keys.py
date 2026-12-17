# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop Ctrl+D / Ctrl+Shift+D, real undo, redo and branch replacement.

Only fixture setup creates data programmatically. All duplicate and history
operations are simulated key presses in the 3D View. No external host is used.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('Requires the Windows private desktop runner')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    program = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(program.parent)
    root.mkdir(parents=True)
    script = Path(__file__).resolve()
    cmd = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1', '--python',
           str(script)]
    log = root / 'events.log'
    result = run_private(cmd, isolated_environment(root), log, timeout=120)
    text = log.read_bytes()
    with program.open('rb') as stream:
        binary = hashlib.file_digest(stream, 'sha256').hexdigest()
    trace = root / 'states.jsonl'
    stages = [json.loads(line)['stage'] for line in trace.read_text('utf8').splitlines()] if trace.is_file() else []
    result.update(stages=stages, binary=binary, script=hashlib.sha256(script.read_bytes()).hexdigest(),
                  passed=(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0 and len(stages) == 12
                          and b'DUPLICATE_KEYS_OK' in text and b'Traceback' not in text
                          and text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text))
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-3500:])
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
from axismeld import quick_sets as quick, set_origins as origins, view_isolation as isolation
from axismeld.exchange import direct
from bl_ui import space_axismeld_layout as layout

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.edit.use_global_undo = True
PRESET = 'AxisMeld_Maya_2026'


def settle(n=8):
    for _ in range(n):
        yield


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for ob in list(C.scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    collection = bpy.data.collections.new('Pair')
    C.scene.collection.children.link(collection)
    for name, x in (('Parent', -1), ('Child', 2)):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        mesh.update()
        mesh['artist_mesh'] = name
        ob = bpy.data.objects.new(name, mesh)
        collection.objects.link(ob)
        ob.location.x = x
        ob['artist_object'] = name
    C.view_layer.update()
    parent, child = (C.scene.objects[n] for n in ('Parent', 'Child'))
    child.parent = parent
    # One synthetic private receipt and one unrelated artist property of the same name.
    manifest = dict(version=1, batch='b' * 32, sets=[])
    fields = {k: 'c' * 64 for k in ('name', 'structure', 'vertices', 'uvs', 'normals', 'materials',
                                     'camera', 'light', 'matrix', 'samples')}
    receipt = json.dumps(dict(version=1, batch=manifest['batch'], source=str(ROOT / 'synthetic.ma'),
                              sha='a' * 64, members=direct.mesh_members(['node'], []), id='node',
                              fps=24, frames=[1, 10], fields=fields, quickSetManifest=direct.fingerprint(manifest)))
    assert direct.is_source_tag(receipt)
    parent[direct.TAG] = receipt
    setattr(parent, origins.MANIFEST, origins.MANIFEST_PREFIX + json.dumps(manifest))
    child[direct.TAG] = 'artist-owned'
    child[origins.MANIFEST] = 'user-manifest'
    parent.select_set(True)
    child.select_set(True)
    C.view_layer.objects.active = parent
    C.view_layer.update()
    # The collection order differs from the deliberate slot order.
    quick.edit(bpy.data, C.scene, 'CREATE', name='Ordered', members=[child, parent])
    isolation.edit(bpy.data, C.scene, 'CREATE', name='Panel', members=[parent])
    assert bpy.ops.ed.undo_push(message='Before duplicate hotkeys') == {'FINISHED'}
    return receipt, getattr(parent, origins.MANIFEST)


def inspect(stage, authority, linked=None):
    C.view_layer.update()
    scene = C.scene
    assert layout.is_maya_panel(C) and C.mode == 'OBJECT' and C.window_manager.keyconfigs.active.name == PRESET
    print('CHECK', stage, 'modal', [op.bl_idname for op in C.window.modal_operators],
          'objects', [(ob.session_uid, ob.name, ob.select_get(), getattr(ob, quick.TAGS),
                       getattr(ob, isolation.TAGS), direct.is_source_tag(ob.get(direct.TAG)))
                      for ob in scene.objects], 'sets', getattr(scene, quick.SETS), flush=True)
    assert not C.window.modal_operators
    parent, child = scene.objects['Parent'], scene.objects['Child']
    assert (parent[direct.TAG], getattr(parent, origins.MANIFEST)) == authority
    original = {parent, child}
    copies = set(scene.objects) - original
    expected = [child, parent]
    bookmarks = {parent}
    active = parent
    if linked is None:
        assert not copies
    else:
        assert len(copies) == 2
        p, = (o for o in copies if o.parent is None)
        c, = copies - {p}
        assert c.parent == p
        active = p
        assert direct.TAG not in p and not getattr(p, origins.MANIFEST)
        for source, new in ((parent, p), (child, c)):
            assert (source.data == new.data) == linked
            assert new.matrix_world == source.matrix_world and new.matrix_local == source.matrix_local
        if not linked:
            expected += [c, p]
            bookmarks.add(p)
    assert parent.parent is None and child.parent == parent
    assert tuple(parent.matrix_world.translation) == (-1, 0, 0)
    assert tuple(child.matrix_world.translation) == (1, 0, 0)
    assert set(C.selected_objects) == (copies or original) and C.view_layer.objects.active == active
    (token, label, slots), = quick.rows(scene)
    (tag, bookmark, _), = isolation.bookmarks(scene)
    assert label == 'Ordered' and bookmark == 'Panel' and len(slots) == len(expected)
    assert tuple(quick.members(scene, token)) == tuple(expected)
    assert {o for o in scene.objects if tag in getattr(o, isolation.TAGS).split()} == bookmarks
    rows = []
    for ob in sorted(scene.objects, key=lambda o: o.session_uid):
        role = 'Child' if ob.parent else 'Parent'
        assert ob['artist_object'] == ob.data['artist_mesh'] == role
        assert [c.name for c in ob.users_collection] == ['Pair']
        assert [tuple(v.co) for v in ob.data.vertices] == [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        if role == 'Child':
            assert ob[direct.TAG] == 'artist-owned' and ob[origins.MANIFEST] == 'user-manifest'
        tags = getattr(ob, quick.TAGS)
        assert tags == (f'{token}:{expected.index(ob)}' if ob in expected else '')
        rows.append(dict(uid=ob.session_uid, mesh=ob.data.session_uid, obj=ob.name, selected=ob.select_get(),
                         parent=ob.parent.session_uid if ob.parent else None, tags=tags,
                         bookmark=getattr(ob, isolation.TAGS), source=direct.is_source_tag(ob.get(direct.TAG))))
    state = dict(objects=rows, active=active.session_uid, quick=getattr(scene, quick.SETS),
                 bookmarks=getattr(scene, isolation.BOOKMARKS))
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as log:
        log.write(json.dumps(dict(stage=stage, **state)) + '\n')
    print(stage, 'quick', [o.name for o in expected], 'bookmark', sorted(o.name for o in bookmarks), flush=True)
    return state


def suite():
    yield from settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(PRESET, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from settle(12)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def override():
        return C.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', **mods):
        win.event_simulate(type=key, value=value, x=region.x + region.width // 2,
                           y=region.y + region.height // 2, **mods)

    def tap(key, ctrl=False, shift=False):
        print('KEY', key, 'ctrl', ctrl, 'shift', shift, flush=True)
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        event(key, ctrl=ctrl, shift=shift)
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from settle(10)

    with override():
        authority = setup()
    event('MOUSEMOVE', 'NOTHING')
    yield from settle()
    with override():
        before = inspect('ready', authority)
    # Replace the redo branch twice, and exercise the old ordinal slots again
    # with new IDs. No RNA object references survive a history step.
    first = None
    for label, linked in (('copy', False), ('linked', True), ('branch', False)):
        yield from tap('D', ctrl=True, shift=linked)
        with override():
            after = inspect(label, authority, linked)
            if label == 'copy':
                first = after
            if label == 'branch':
                assert first['active'] != after['active']
        yield from tap('Z', ctrl=True)
        with override():
            assert inspect(label + '-undo', authority) == before
        yield from tap('Z', shift=True)
        with override():
            assert inspect(label + '-redo', authority, linked) == after
        if label != 'branch':
            yield from tap('Z', ctrl=True)
            with override():
                assert inspect(label + '-undo-again', authority) == before


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('DUPLICATE_KEYS_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
