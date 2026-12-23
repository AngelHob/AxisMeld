# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test Quick Select Sets in an isolated background process or a private window."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--background', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32':
        raise SystemExit('Windows and a private desktop are required')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-border', '--window-geometry', '70', '70', '1440', '900',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    env = isolated_environment(root)
    if args.background:
        import subprocess
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        with log.open('wb') as stream:
            process = subprocess.run(cmd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        result = {'returncode': process.returncode, 'background': True}
    else:
        result = run_private(cmd, env, log, timeout=120)
    data = log.read_bytes()
    result['binarySha256'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    result['cases'] = data.count(b'QUICK_CASE ')
    result['passed'] = (not result['returncode'] and not result.get('foreground') and
                        b'AXISMELD_QUICK_SETS_PASS' in data and b'Traceback' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import menubar_runtime, quick_sets as qs, view_isolation
from bl_ui import space_axismeld_menubar as bar

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True


def action(key, token='', *, name='', source=None, expected='FINISHED'):
    result = bpy.ops.object.axismeld_quick_set('EXEC_DEFAULT', True, action=key, token=token, name=name,
                                       source=menubar_runtime.source_token(C) if source is None else source)
    assert result == {expected}, (key, result)


def select(*names):
    for obj in C.selectable_objects:
        obj.select_set(obj.name in names)
    C.view_layer.objects.active = bpy.data.objects[names[0]]


def current():
    return {o.name for o in C.selected_objects}


def invariant():
    return sorted((o.name, o.users, tuple(c.name for c in o.users_collection), o.hide_render,
                   getattr(o, view_isolation.TAGS)) for o in C.scene.objects)


def fixture():
    assert bar.enabled(C)
    select('Light', 'Cube')
    before = invariant()
    action('CREATE', name='甲组')
    token, label, names = qs.rows(C.scene)[0]
    assert (label, names) == ('甲组', ['Light', 'Cube'])
    select('Camera')
    action('SELECT', token)
    assert current() == {'Light', 'Cube'} and C.active_object.name == 'Light'
    action('RENAME', token, name='角色 01')
    assert qs.rows(C.scene)[0][1] == '角色 01' and before == invariant()
    print('QUICK_CASE create-recall-rename', flush=True)
    return token


def background():
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    token = fixture()
    cube = bpy.data.objects['Cube']
    duplicate = cube.copy()
    C.scene.collection.objects.link(duplicate)
    C.view_layer.update()
    cube.name = 'Original'
    duplicate.name = 'Cube'
    select('Camera')
    duplicate.hide_select = True
    C.view_layer.update()
    action('SELECT', token, expected='CANCELLED')
    assert current() == {'Camera'}
    duplicate.hide_select = False
    C.view_layer.update()
    select('Original', 'Light')
    action('UPDATE', token)
    new = qs.rows(C.scene)[0][0]
    assert new != token
    action('SELECT', token, expected='CANCELLED')
    assert not getattr(duplicate, qs.TAGS)
    select('Camera')
    cube.hide_select = True
    C.view_layer.update()
    action('SELECT', new)
    assert current() == {'Light'}, current()
    cube.hide_select = False
    C.view_layer.update()
    print('QUICK_CASE duplicate-rename-update-stale-hidden', flush=True)
    # The auxiliary tag must not retain an unlinked object or a data-block user.
    select('Cube')
    action('CREATE', name='Temporary')
    temp = qs.rows(C.scene)[1][0]
    assert duplicate.users == 1
    C.scene.collection.objects.unlink(duplicate)
    assert duplicate.users == 0
    action('DELETE', temp)
    assert duplicate.users == 0 and not getattr(duplicate, qs.TAGS)
    library = ROOT / 'linked.blend'
    bpy.data.libraries.write(str(library), {cube})
    with bpy.data.libraries.load(str(library), link=True) as (_, output):
        output.objects = [cube.name]
    linked = output.objects[0]
    C.scene.collection.objects.link(linked)
    C.view_layer.update()
    select('Camera')
    linked.select_set(True)
    assert linked in C.selected_objects
    before = qs.rows(C.scene)
    action('CREATE', name='Mixed', expected='CANCELLED')
    assert qs.rows(C.scene) == before
    C.scene.collection.objects.unlink(linked)
    print('QUICK_CASE orphan-and-linked', flush=True)
    def roundtrip(label):
        path = ROOT / (label + '.blend')
        assert bpy.app.handlers.load_post.count(bar._quick_load) == 1
        assert bpy.app.handlers.save_pre.count(bar._quick_save) == 1
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
        assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
        assert (C.scene.session_uid, new) in qs._known

    cube.name = 'Renamed'
    initial = getattr(C.scene, qs.SETS)
    roundtrip('renamed')
    assert getattr(C.scene, qs.SETS) == initial
    select('Camera')
    action('SELECT', new)
    assert current() == {'Renamed', 'Light'}
    print('QUICK_CASE unique-rename-reopen', flush=True)
    source = bpy.data.objects['Renamed']
    copy = source.copy()
    C.scene.collection.objects.link(copy)
    copy.name = 'Original'
    copy.hide_select = True
    C.view_layer.update()
    roundtrip('ambiguous')
    select('Camera')
    action('SELECT', new, expected='CANCELLED')
    assert current() == {'Camera'}
    bpy.data.objects.remove(bpy.data.objects['Renamed'], do_unlink=True)
    bpy.data.objects['Original'].hide_select = False
    C.view_layer.update()
    roundtrip('surviving-copy')
    action('SELECT', new)
    assert current() == {'Light'}
    select('Original', 'Light')
    action('UPDATE', new)
    new = qs.rows(C.scene)[0][0]
    roundtrip('refreshed')
    select('Camera')
    action('SELECT', new)
    assert current() == {'Original', 'Light'}
    print('QUICK_CASE ambiguous-tag-and-repair', flush=True)
    roundtrip('before-replacement')
    # Replace an original immediately after opening, before even invoking the list.
    source = bpy.data.objects['Original']
    copy = source.copy()
    C.scene.collection.objects.link(copy)
    bpy.data.objects.remove(source, do_unlink=True)
    copy.name = 'Original'
    C.view_layer.update()
    roundtrip('same-name-copy')
    action('SELECT', new)
    assert current() == {'Light'}
    print('QUICK_CASE original-removed-before-recall', flush=True)
    for name in ('Original', 'Light'):
        bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
    C.view_layer.update()
    select('Camera')
    action('SELECT', new, expected='CANCELLED')
    assert current() == {'Camera'}
    action('DELETE', new)
    assert not qs.rows(C.scene)
    print('QUICK_CASE missing-members-delete', flush=True)
    # A full scene copy inherits the tags on independent objects, outside the source scene.
    select('Camera')
    action('CREATE', name='Original scene')
    new = qs.rows(C.scene)[0][0]
    first_scene = C.scene.name
    before = getattr(C.scene, qs.SETS)
    assert bpy.ops.scene.new(type='FULL_COPY') == {'FINISHED'}
    assert C.scene.name != first_scene
    copy = next(o for o in C.scene.objects if getattr(o, qs.TAGS))
    assert copy.name != 'Camera'
    action('SELECT', new)
    assert C.active_object == copy
    roundtrip('full-copy')
    first = bpy.data.scenes[first_scene]
    assert getattr(first, qs.SETS) == getattr(C.scene, qs.SETS) == before
    action('SELECT', new)
    assert C.active_object.name != 'Camera'
    action('DELETE', new)
    assert not qs.rows(C.scene) and qs.rows(first)
    C.window.scene = first
    action('SELECT', new)
    assert C.active_object.name == 'Camera'
    print('QUICK_CASE independent-scene-copy', flush=True)
    assert bpy.app.handlers.frame_change_post.count(qs.pin_new_scene) == 1
    for mode in ('FULL_COPY', 'LINK_COPY'):
        C.window.scene = first
        assert bpy.ops.scene.new(type=mode) == {'FINISHED'}
        scene = C.scene
        target = next(o for o in scene.objects if getattr(o, qs.TAGS))
        assert qs._known[scene.session_uid, new][0] == target.session_uid
        replacement = target.copy()
        scene.collection.objects.link(replacement)
        if mode == 'FULL_COPY':
            bpy.data.objects.remove(target, do_unlink=True)
        else:
            for collection in list(target.users_collection):
                if collection == scene.collection or collection in scene.collection.children_recursive:
                    collection.objects.unlink(target)
        C.view_layer.update()
        replacement.select_set(False)
        action('SELECT', new, expected='CANCELLED')
        assert not replacement.select_get()
        print('QUICK_CASE scene-copy-before-first-recall', mode, flush=True)
    print('AXISMELD_QUICK_SETS_PASS', flush=True)


def settle(n=6):
    for _ in range(n):
        yield


def suite():
    window = C.window
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def override():
        return C.temp_override(window=window, area=area, region=region)

    def key(key):
        for value in ('PRESS', 'RELEASE'):
            window.event_simulate(type=key, value=value, x=x, y=y)

    with override():
        token = fixture()
        select('Camera')
        assert bpy.ops.ed.undo_push(message='Before set recall') == {'FINISHED'}
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from settle()
    for identifier in ('maya.common.create.sets', bar._QUICK_SELECT):
        with override():
            assert bpy.ops.wm.call_menu(name=bar._MENU_NAMES[identifier]) in ({'INTERFACE'}, {'FINISHED'})
        yield from settle()
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (identifier + '.png'))) == {'FINISHED'}
        key('ESC' if identifier != bar._QUICK_SELECT else 'ONE')
        yield from settle(10)
    with override():
        assert current() == {'Cube', 'Light'}, current()
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle()
    with override():
        assert current() == {'Camera'}, current()
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from settle()
    with override():
        assert current() == {'Cube', 'Light'}, current()
        layer = C.scene.view_layers.new(name='Separate')
        select('Camera')
        pinned = menubar_runtime.source_token(C)
        assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
    print('QUICK_CASE menu-undo-redo', flush=True)
    yield from settle(14)
    other = next(w for w in C.window_manager.windows if w != window)
    assert not other.parent and other.scene == window.scene
    other.view_layer = layer
    assert other.view_layer == layer and window.view_layer != layer
    yield from settle()
    with C.temp_override(window=other):
        select('Light')
        action('SELECT', token, source=pinned, expected='CANCELLED')
        assert current() == {'Light'}, current()
    with override():
        action('SELECT', token)
        assert current() == {'Cube', 'Light'}
    with C.temp_override(window=other):
        assert current() == {'Light'}, current()
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle()
    print('QUICK_CASE second-window-view-layer', flush=True)
    with override():
        select('Cube')
        assert bpy.ops.view3d.localview(frame_selected=False) == {'FINISHED'}
        view = C.space_data
        camera = bpy.data.objects['Camera']
        camera.select_set(True)
        action('SELECT', token)
        assert view.local_view and current() == {'Cube'}
        assert camera.select_get() and not camera.local_view_get(view)
        assert bpy.ops.view3d.localview(frame_selected=False) == {'FINISHED'}
    print('QUICK_CASE local-view', flush=True)


if not bpy.app.background:
    steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_QUICK_SETS_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if bpy.app.background:
    background()
else:
    bpy.app.timers.register(tick, first_interval=.9)
