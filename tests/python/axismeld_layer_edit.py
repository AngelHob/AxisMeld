# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise Layer Editor membership changes on an isolated Windows desktop."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    import argparse
    import hashlib
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('A private Windows desktop is required')
    script = Path(__file__).resolve()
    sys.path[:0] = [str(script.parent), str(Path.cwd() / 'tests' / 'python')]
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    log = output / 'events.log'
    command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--window-border', '--window-geometry', '80', '80', '1440', '900',
               '--enable-event-simulate', '--python-exit-code', '1', '--python', str(script)]
    with tempfile.TemporaryDirectory(prefix='layer-edit-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        result = run_private(command, env, log, timeout=180)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    data = log.read_bytes()
    evidence = output / 'samples.json'
    tests = json.loads(evidence.read_text(encoding='utf8')) if evidence.is_file() else {}
    result['cases'] = len(tests)
    result['failed'] = [label for label, record in tests.items() if not record['passed']]
    result['passed'] = (bool(tests) and not result['returncode'] and not result['foreground'] and
                        not result['failed'] and b'AXISMELD_LAYER_EDIT_PASS' in data and
                        b'Traceback' not in data and b'property not found' not in data)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
from bl_ui import space_axismeld_dock as dock

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
prefs = C.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = False
prefs.view.show_tooltips = False
prefs.view.language = 'en_US'
prefs.view.use_translate_interface = True
prefs.edit.use_global_undo = True
records = {}


def wait(n=6):
    for _ in range(n):
        yield


def override(win, region='UI'):
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    return C.temp_override(window=win, area=area, region=next(r for r in area.regions if r.type == region))


def snap(win, name):
    with override(win):
        path = ART / (name + '.png')
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        assert path.stat().st_size


def fixture(win):
    root = win.scene.collection
    other = bpy.data.scenes.new('Second')
    win.scene.name = 'First'

    def collection(name, parent):
        result = bpy.data.collections.new(name)
        parent.children.link(result)
        return result

    def new(group, name):
        obj = bpy.data.objects.new(name, None)
        group.objects.link(obj)
        return obj

    # Same name, different library identity. The library itself must not change.
    library = ROOT / 'fixture.blend'
    source = bpy.data.collections.new('Assets')
    remote = new(source, 'LinkedObject')
    linked_scene = bpy.data.scenes.new('ReadOnly')
    linked_scene.collection.children.link(source)
    linked_scene.view_layers[0].update()
    bpy.data.libraries.write(str(library), {source, linked_scene})
    bpy.data.scenes.remove(linked_scene)
    bpy.data.objects.remove(remote)
    bpy.data.collections.remove(source)
    collection('Skipped', root).hide_viewport = True
    collection('Excluded', root)
    assets = collection('Assets', root)
    other.collection.children.link(assets)
    assets.hide_render = True
    child = collection('Parts', assets)
    new(child, 'Nested')
    shared = new(child, 'Shared')
    shared.hide_render = True
    assets.objects.link(shared)
    new(assets, 'Only')
    new(assets, 'Keep')
    new(assets, 'Hidden').hide_viewport = True
    new(assets, 'Locked').hide_select = True
    local = bpy.data.collections['Collection']
    local.objects.link(new(assets, 'Here'))
    remote_safe = collection('ThereSafe', other.collection)
    remote_safe.objects.link(new(assets, 'There'))
    new(local, 'Child').parent = bpy.data.objects['Cube']
    new(local, 'Extra')
    collection('Empty', root)
    collection('Spare', root)
    with bpy.data.libraries.load(str(library), link=True) as (_, target):
        target.collections = ['Assets']
        target.scenes = ['ReadOnly']
    root.children.link(target.collections[0])
    win.view_layer.update()
    win.view_layer.layer_collection.children['Excluded'].exclude = True
    win.view_layer.update()
    assert win.view_layer.objects.active.name == 'Cube'


def identity(item):
    return ('library/' if item.library else '') + item.name


def graph(win):
    # Undo rebuilds RNA pointers, including the LayerCollection hierarchy.
    def branch(layer):
        return (identity(layer.collection), layer.exclude, layer.holdout, layer.indirect_only,
                layer.hide_viewport, [branch(c) for c in layer.children])

    def flags(item):
        return (item.hide_render, item.hide_select, item.hide_viewport)

    groups = {identity(group): group for group in bpy.data.collections}
    groups.update({'root/' + scene.name: scene.collection for scene in bpy.data.scenes})
    with override(win, 'WINDOW'):
        return {
            'members': {name: sorted(identity(ob) for ob in group.objects) for name, group in groups.items()},
            'groups': {name: flags(group) for name, group in groups.items()},
            'layers': {s.name: [(vl.name, vl.use, branch(vl.layer_collection))
                                for vl in s.view_layers] for s in bpy.data.scenes},
            'objects': {identity(ob): (flags(ob), identity(ob.parent) if ob.parent else None)
                        for ob in bpy.data.objects},
            'active': C.active_object.name if C.active_object else None,
            'selected': sorted(ob.name for ob in C.selected_objects),
            'mode': C.mode,
        }


def select(win, *names):
    with override(win, 'WINDOW'):
        for ob in win.view_layer.objects:
            ob.select_set(ob.name in names)
        win.view_layer.objects.active = bpy.data.objects[names[0]] if names else None
        win.view_layer.update()
        C.area.tag_redraw()
    yield from wait(8)
    assert graph(win)['selected'] == sorted(names)


def seed(win, label):
    with override(win, 'WINDOW'):
        assert bpy.ops.ed.undo_push(message='Layer edit fixture ' + label) == {'FINISHED'}


def check(label, passed, **data):
    records[label] = dict(passed=passed, **data)
    (ART / 'samples.json').write_text(json.dumps(records, indent=2), encoding='utf8')
    print('PASS' if passed else 'FAIL', label, flush=True)
    assert passed, label


def position(win, row, column='menu', offset=0):
    with override(win):
        r = C.region
        scale = prefs.system.ui_scale
        # Excluded and globally hidden rows are omitted. Parts is below the separator.
        x = {'members': 26, 'name': 81, 'menu': 215, 'eye': 235}[column]
        y = 379 + row * 25 + (11 if row == 5 else 0) + offset
        return r.x + round(x * scale), r.y + r.height - round(y * scale)


def key(win, point, kind, **mods):
    x, y = point
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y, **mods)
    yield from wait(3)
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type=kind, value=value, x=x, y=y, **mods)
        yield from wait(2)
    yield from wait(6)


def open_row(win, row, label, offset=0):
    point = position(win, row, offset=offset)
    yield from key(win, point, 'LEFTMOUSE')
    snap(win, label + '-menu')
    return point


def start(win):
    with override(win, 'WINDOW'):
        check('native-workspace', not bpy.ops.outliner.axismeld_layer_edit.poll())
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(16)
    with override(win, 'WINDOW'):
        fixture(win)
        assert dock._show(win, C.area, 'Channel Box')
    seed(win, 'Initial')
    yield from wait(12)
    snap(win, 'initial')


def local(name):
    return next(c for c in bpy.data.collections if not c.library and c.name == name)


def execute(win, token, action):
    with override(win, 'WINDOW'):
        return bpy.ops.outliner.axismeld_layer_edit('EXEC_DEFAULT', True, token=token, action=action)


def expected(before, *, add=None, remove=None):
    wanted = deepcopy(before)
    for group, names in (add or {}).items():
        assert not set(names) & set(wanted['members'][group])
        wanted['members'][group] = sorted(wanted['members'][group] + list(names))
    for group, names in (remove or {}).items():
        for name in names:
            wanted['members'][group].remove(name)
    return wanted


def menu_action(win, row, action, label, *, offset=0):
    point = yield from open_row(win, row, label, offset)
    scale = prefs.system.ui_scale
    # Right-aligned dropdown opens below the row in the controlled window.
    item = point[0] - round(88 * scale), point[1] - round((24 if action == 'ADD' else 44) * scale)
    yield from key(win, item, 'LEFTMOUSE')
    yield from wait(6)
    snap(win, label + '-after')


def history(win, label, before, after, *, native=False, restore=True):
    point = position(win, 1, column='name')
    yield from key(win, point, 'Z', ctrl=True)
    yield from wait()
    undo = graph(win)
    snap(win, label + '-undo')
    if native:
        yield from key(win, point, 'Z', ctrl=True, shift=True)
    else:
        yield from key(win, point, 'Y', ctrl=True)
    yield from wait()
    redo = graph(win)
    snap(win, label + '-redo')
    check(label + '-history', undo == before and redo == after, undo=undo, redo=redo)
    if restore:
        yield from key(win, point, 'Z', ctrl=True)
        yield from wait()
        assert graph(win) == before


def run_menu(win, row, action, label, *, add=None, remove=None, offset=0,
             native=False, repeat_token=None, restore=True):
    seed(win, label)
    before = graph(win)
    wanted = expected(before, add=add, remove=remove)
    yield from menu_action(win, row, action, label, offset=offset)
    after = graph(win)
    check(label, after == wanted, before=before, expected=wanted, after=after)
    if repeat_token:
        status = execute(win, str(local(repeat_token).session_uid), action)
        yield from wait()
        # Also prove there is no extra undo step by undoing the previous UI action next.
        check(label + '-repeat', status == {'CANCELLED'} and graph(win) == after, status=sorted(status))
    yield from history(win, label, before, after, native=native, restore=restore)


def blocked(win, label, token, action='ADD'):
    before = graph(win)
    status = execute(win, token, action)
    after = graph(win)
    check(label, status == {'CANCELLED'} and before == after, status=sorted(status), before=before, after=after)


def assets_layer(win):
    return next(layer for layer in win.view_layer.layer_collection.children if layer.collection == local('Assets'))


def visibility(win):
    yield from select(win, 'Cube')
    for local_only in (False, True):
        with override(win):
            C.space_data.use_local_collections = local_only
            C.area.tag_redraw()
        yield from wait(8)
        eye = position(win, 1, column='eye')
        yield from key(win, eye, 'LEFTMOUSE')
        yield from wait()
        label = 'local' if local_only else 'eye'
        with override(win, 'WINDOW'):
            hidden = not assets_layer(win).visible_get()
            assert 'Only' not in {ob.name for ob in C.visible_objects}
        assert hidden and assets_layer(win).hide_viewport != local_only
        yield from run_menu(win, 1, 'ADD', label + '-hidden', add={'Assets': ['Cube']})
        yield from run_menu(win, 5, 'ADD', label + '-parent-hidden', add={'Parts': ['Cube']})
        with override(win, 'WINDOW'):
            assert not assets_layer(win).visible_get()
        yield from key(win, eye, 'LEFTMOUSE')
        yield from wait()
        with override(win, 'WINDOW'):
            assert assets_layer(win).visible_get() and 'Only' in {ob.name for ob in C.visible_objects}
    with override(win):
        C.space_data.use_local_collections = False
        C.area.tag_redraw()
    yield from wait(8)


def retained_paths(win):
    # Hiding an alternate path is not the same as unlinking it.
    def alternate(kind):
        if kind == 'hide_viewport':
            return local('ThereSafe')
        return bpy.data.scenes['Second'].view_layers[0].layer_collection.children['ThereSafe']

    for kind in ('hide_viewport', 'exclude'):
        setattr(alternate(kind), kind, True)
        yield from select(win, 'There')
        yield from run_menu(win, 1, 'REMOVE', 'retained-' + kind, add={'root/First': ['There']},
                            remove={'Assets': ['There']})
        setattr(alternate(kind), kind, False)
    win.scene.collection.objects.link(bpy.data.objects['Only'])
    yield from select(win, 'Only')
    yield from run_menu(win, 1, 'REMOVE', 'retained-root', add={'root/Second': ['Only']},
                        remove={'Assets': ['Only']})
    win.scene.collection.objects.unlink(bpy.data.objects['Only'])


def native_view(win):
    yield from select(win, 'Cube')
    prefs.view.language = 'en_US'
    with override(win):
        assert dock._activate(C.area, 'View')
    yield from wait(10)
    with override(win):
        r = C.region
        scale = prefs.system.ui_scale
        expand = (r.x + round(22 * scale), r.y + r.height - round(562 * scale))
    yield from key(win, expand, 'LEFTMOUSE')
    yield from wait()
    snap(win, 'native')
    seed(win, 'native')
    before = graph(win)
    with override(win, 'WINDOW'):
        assert 'Only' in {ob.name for ob in C.visible_objects}
    point = position(win, 0, column='members', offset=249)
    yield from key(win, point, 'LEFTMOUSE')
    after = graph(win)
    with override(win, 'WINDOW'):
        visible = {ob.name for ob in C.visible_objects}
    snap(win, 'native-isolate')
    check('native-isolate', 'Only' not in visible and 'Cube' in visible and
          before['selected'] == after['selected'] and before['members'] == after['members'])
    with override(win, 'WINDOW'):
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    assert graph(win) == before
    with override(win):
        assert dock._activate(C.area, 'Channel Box')
    prefs.view.language = 'zh_HANS'
    yield from wait(8)


def protection(win):
    yield from select(win, 'Cube')
    linked = next(group for group in bpy.data.collections if group.name == 'Assets' and group.library)
    blocked(win, 'linked-collection', str(linked.session_uid))
    # A linked collection cannot enter the public operation. Exercise the same
    # preflight separately against a real linked scene that also owns it.
    from bl_ui import space_axismeld_layer_edit as layer_edit
    assert not bpy.data.scenes['ReadOnly'].is_editable
    try:
        list(layer_edit._root_links(linked, set(linked.objects)))
    except ValueError as error:
        check('readonly-root-preflight', str(error) == 'read-only scene')
    else:
        raise AssertionError('Read-only scene root allowed')
    blocked(win, 'unknown', '-1')
    for name in ('Excluded', 'Skipped', 'ThereSafe'):
        blocked(win, 'not-in-list-' + name, str(local(name).session_uid))
    old = bpy.data.collections.new('Obsolete')
    stale_token = str(old.session_uid)
    bpy.data.collections.remove(old)
    blocked(win, 'stale', stale_token)

    # The linked and local Assets rows have the same name.
    point = yield from open_row(win, 4, 'library-disabled')
    yield from key(win, point, 'ESC')
    yield from select(win)
    blocked(win, 'empty-selection', str(local('Assets').session_uid))
    yield from select(win, 'Cube')
    with override(win, 'WINDOW'):
        win.view_layer.objects.active = None
        C.area.tag_redraw()
    yield from wait(8)
    assert graph(win)['selected'] == ['Cube'] and graph(win)['active'] is None
    yield from run_menu(win, 2, 'ADD', 'no-active', add={'Empty': ['Cube']}, offset=-206)

    yield from select(win, 'Cube')
    with override(win, 'WINDOW'):
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from wait(8)
    with override(win):
        assert not bpy.ops.outliner.axismeld_layer_edit.poll()
    before = graph(win)
    point = yield from open_row(win, 1, 'edit-disabled', offset=21)
    yield from key(win, point, 'ESC')
    check('edit-disabled', graph(win) == before and before['mode'] == 'EDIT_MESH')
    with override(win, 'WINDOW'):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from wait(8)

    # A valid object goes first. A direct or indirect instance cycle must reject
    # the entire request without having linked the preceding object.
    for name, target in (('Loop', 'Assets'), ('Indirect', 'Spare')):
        obj = bpy.data.objects.new(name, None)
        local('Collection').objects.link(obj)
        obj.instance_type = 'COLLECTION'
        obj.instance_collection = local(target)
    local('Spare').objects.link(bpy.data.objects['Loop'])
    win.view_layer.update()
    for name in ('Loop', 'Indirect'):
        yield from select(win, 'Cube', name)
        blocked(win, 'cycle-' + name, str(local('Assets').session_uid))
        blocked(win, 'cycle-child-' + name, str(local('Parts').session_uid))


def roundtrip(win):
    yield from select(win, 'Cube', 'Extra')
    yield from run_menu(win, 2, 'ADD', 'add-to-save', add={'Empty': ['Cube', 'Extra']}, restore=False)
    yield from select(win, 'Only', 'Shared', 'Nested', 'Here', 'There')
    yield from run_menu(win, 1, 'REMOVE', 'remove-to-save',
                        add={'root/First': ['Only', 'There'], 'root/Second': ['Only', 'Here']},
                        remove={'Assets': ['Only', 'Shared', 'Here', 'There']}, restore=False)
    before = graph(win)
    path = ROOT / 'membership.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False, relative_remap=False) == {'FINISHED'}
    assert path.stat().st_size > 0
    yield from wait(6)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from wait(18)
    win = next(w for w in C.window_manager.windows if not w.parent and not w.screen.is_temporary)
    after = graph(win)
    snap(win, 'reopened')
    check('saved-reopened', before == after, before=before, after=after)


def suite():
    win = C.window
    yield from start(win)
    before = graph(win)
    point = yield from open_row(win, 1, 'assets')
    yield from key(win, point, 'ESC')
    check('cancel', graph(win) == before, before=before, after=graph(win))

    # Mix new members, an existing member and an unselected parented child.
    yield from select(win, 'Cube', 'Extra', 'Here')
    yield from run_menu(win, 1, 'ADD', 'add', add={'Assets': ['Cube', 'Extra']}, repeat_token='Assets')
    prefs.view.language = 'zh_HANS'
    yield from wait(8)
    yield from select(win, 'Only', 'Shared', 'Nested', 'Here', 'There')
    # Assets is linked into both scenes. Only needs both roots, Here only the
    # second root and There only the first. Shared keeps its path through Parts.
    yield from run_menu(win, 1, 'REMOVE', 'remove',
                        add={'root/First': ['Only', 'There'], 'root/Second': ['Only', 'Here']},
                        remove={'Assets': ['Only', 'Shared', 'Here', 'There']},
                        repeat_token='Assets', native=True)
    yield from select(win, 'Cube', 'Nested')
    yield from run_menu(win, 5, 'ADD', 'nested', add={'Parts': ['Cube']})
    yield from select(win, 'LinkedObject')
    yield from run_menu(win, 2, 'ADD', 'linked-object', add={'Empty': ['library/LinkedObject']})
    yield from visibility(win)
    yield from retained_paths(win)
    yield from native_view(win)
    yield from protection(win)
    yield from roundtrip(win)

steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        print('AXISMELD_LAYER_EDIT_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0, persistent=True)
