# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reverse lookup checks for Outliner object rows and viewport selections."""
import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback
from types import SimpleNamespace as NS
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
MODULE = 'space_axismeld_outliner_sets'


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--background', action='store_true')
    parser.add_argument('--language', choices=('zh_HANS', 'en_US'), default='en_US')
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True, exist_ok=False)
    options = ['--background', '--factory-startup'] if args.background else [
        '--enable-event-simulate', '--window-border', '--window-geometry', '30', '30', '1620', '960']
    command = [str(binary), *options, '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(SCRIPT)]
    env = isolated_environment(root)
    env['AXISMELD_REVERSE_LANGUAGE'] = args.language
    log = root / 'events.log'
    if args.background:
        with log.open('xb') as stream:
            proc = subprocess.run(command, cwd=root, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=100)
        result = dict(returncode=proc.returncode)
    else:
        from axismeld_monitor_runner import run_private
        result = run_private(command, env, log, timeout=130)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    result.update(script=hashlib.sha256(SCRIPT.read_bytes()).hexdigest(), stageOnly=b'STAGE_ONLY' in data,
                  language=args.language, background=args.background)
    result['passed'] = (not result['returncode'] and b'OUTLINER_SETS_PASS' in data and
                        b'Traceback' not in data and b'Not freed memory blocks' not in data and
                        (args.background or (not result['foreground'] and bool(result['samples']))))
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import quick_sets as q, set_management as sets

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
scene = C.scene
active = C.object


def staged(name):
    path = SCRIPT.parents[2] / 'scripts/startup/bl_ui' / (name + '.py')
    spec = importlib.util.spec_from_file_location('bl_ui.' + name, path)
    module = importlib.util.module_from_spec(spec)
    if name == MODULE:
        sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


fallback = 'bl_ui.' + MODULE not in sys.modules
if fallback:
    assert bpy.app.background
    print('STAGE_ONLY loaded in isolated background process', flush=True)
    r = staged(MODULE)
    if not hasattr(r.editor, '_read_snapshot'):
        r.editor._read_snapshot = staged('space_axismeld_sets')._read_snapshot
    for cls in r.classes:
        bpy.utils.register_class(cls)
    r.register_props()
else:
    from bl_ui import space_axismeld_outliner_sets as r


def source_area():
    global area, region
    area = next(a for a in C.screen.areas if a.type == 'OUTLINER')
    region = next(x for x in area.regions if x.type == 'WINDOW')


def as_row(obj):
    return C.temp_override(window=C.window, area=area, region=region, id=obj)


def expect(reason, func, *args):
    try:
        func(*args)
    except sets.SetError as ex:
        assert str(ex) == reason, (reason, str(ex))
    else:
        raise AssertionError('accepted ' + reason)


class Layout:
    def __init__(self):
        self.actions = []

    def column(self):
        return self

    def separator(self):
        pass

    def context_string_set(self, key, value):
        setattr(self, key, value)

    def operator(self, name, **kwargs):
        props = NS(name=name, kwargs=kwargs)
        self.actions.append(props)
        return props


def fake_window_checks(ticket):
    source = json.loads(ticket)[-1]
    original = r.route._from_token(C, source, True)

    def check(window, screen):
        fake = NS(window_manager=NS(windows=[window]), window=window, scene=scene, screen=screen,
                  area=C.area, space_data=C.space_data, view_layer=C.view_layer, workspace=C.workspace,
                  mode='OBJECT', id=C.id, preferences=C.preferences)
        fake.window_manager.keyconfigs = C.window_manager.keyconfigs
        expect('MISSING', r.recheck, fake, ticket)
    w = C.window
    other = NS(as_pointer=lambda: w.as_pointer() + 1, scene=scene, screen=C.screen,
               view_layer=C.view_layer, parent=None)
    check(other, C.screen)
    stale = NS(as_pointer=C.screen.as_pointer, is_temporary=False, areas=[area])
    missing = NS(as_pointer=w.as_pointer, scene=scene, screen=stale, view_layer=C.view_layer, parent=None)
    check(missing, stale)
    pane = NS(type='WINDOW', width=3000, height=2000, x=0, y=0, as_pointer=lambda: 900)
    view2 = NS(as_pointer=lambda: original.area.as_pointer() + 1, type='VIEW_3D', width=3000,
               height=2000, x=0, y=0, regions=[pane])
    stale.areas.append(view2)
    check(missing, stale)
    stale.areas.append(original.area)
    fake = NS(window_manager=NS(windows=[missing]), window=missing, scene=scene, screen=stale, area=area, region=region)
    assert r.route.resolve_source(fake).area == view2
    assert r.route._from_token(fake, source, True).area == original.area
    print('MOCK two windows, missing view, larger pane and source pin OK', flush=True)


def fake_search(ticket, token, *, count, pending=False):
    prompts = []
    manager = NS(windows=C.window_manager.windows, keyconfigs=C.window_manager.keyconfigs,
                 invoke_search_popup=prompts.append)

    class Context:
        axismeld_reverse_origin = ticket
        window_manager = manager

        def __getattr__(self, key):
            return getattr(C, key)
    op = NS(selected=False, report=lambda *x: print('REPORT', x))
    ctx = Context()
    status = r.OBJECT_OT_axismeld_find_parents.invoke(op, ctx, None)
    if count == 1:
        assert status == {'FINISHED'} and not prompts
    elif count == 0:
        assert status == {'CANCELLED'} and not prompts
    else:
        assert status == {'INTERFACE'} and len(prompts) == 1
        # Native search only copies RNA properties, never the original Python instance.
        button = NS(request=op.request)
        with patch.object(q, '_candidates', side_effect=AssertionError('search rescan')):
            for _ in range(50):
                entries = r.OBJECT_OT_axismeld_find_parents.items(button, None)
                assert len(entries) == count and any((e[0] == token for e in entries))
        if pending:
            return button, entries
        execution = NS(request=button.request, choice=token)
        assert r.OBJECT_OT_axismeld_find_parents.execute(execution, ctx) == {'FINISHED'}
        assert not r.OBJECT_OT_axismeld_find_parents.items(button, None)


def check_scenes(expected):
    assert {item.name for item in bpy.data.scenes} == expected
    unused = [item.name for item in bpy.data.scenes if not item.library and item.users == 0]
    assert not unused, ('Unsafe to save local scenes without users', unused)


@contextmanager
def temporary_scene():
    # RNA Scene.copy() can produce a zero-user Scene, even after activation.
    before = {item.name for item in bpy.data.scenes}
    other = scene.copy()
    try:
        yield other
    finally:
        if C.window.scene == other:
            C.window.scene = scene
        bpy.data.scenes.remove(other)
        check_scenes(before)


def search_checks(target):
    from dataclasses import fields, is_dataclass

    def plain(value):
        if is_dataclass(value):
            return all(plain(getattr(value, f.name)) for f in fields(value))
        if isinstance(value, (tuple, list, frozenset)):
            return all(plain(part) for part in value)
        return type(value) in (int, bool, str, bytes)

    view = C.preferences.view
    view.language = 'zh_HANS'
    view.use_translate_interface = True
    labels = ['Cube', '立方体', 'Camera', '摄像机']
    labels += ['器' * 78 + f'{i:02d}' for i in range(18)]
    labels += ['𠀀' * 79 + suffix for suffix in ('甲', '乙')]
    keys = [q.edit(bpy.data, scene, 'CREATE', name=name, members=[target]) for name in labels]
    op = r.OBJECT_OT_axismeld_find_parents
    with as_row(target):
        ticket = r.origin(C)
        old, _ = fake_search(ticket, keys[0], count=len(keys), pending=True)
        button, entries = fake_search(ticket, keys[-1], count=len(keys), pending=True)
        assert not op.items(old, None) and plain(r._searches[button.request])
        prop = bpy.ops.object.axismeld_find_parents.get_rna_type().properties['choice']
        names = [bpy.app.translations.pgettext_iface(e[1], prop.translation_context) for e in entries]
        assert names[:4] == labels[:4], names[:4]
        assert len({name[:12] for name in names}) == len(labels)
        assert all(name.endswith(label) for name, label in zip(names, labels, strict=True))
        assert [e[0] for e in entries] == keys
        result = r._searches[button.request][1]
        source = r.recheck(C, ticket)[0]
        wrong = NS(window=NS(as_pointer=lambda: C.window.as_pointer() + 1))
        errors = []
        fake = NS(request=button.request, choice=keys[0], _error=lambda *a: errors.append(a) or {'CANCELLED'})
        assert op.execute(fake, wrong) == {'CANCELLED'} and errors and op.items(button, None)
    layer = C.window_manager.keyconfigs.addon.keymaps
    keymap = layer.new(name='AxisMeld Temporary Search Test')
    try:
        # A real OperatorProperties pointer, as used by the native search button.
        props = keymap.keymap_items.new('object.axismeld_find_parents', 'F16', 'PRESS').properties
        props.request = button.request
        for key in (keys[0], keys[-1], keys[10]):
            props.choice = key
            assert props.choice == key
        version, records = json.loads(scene.axismeld_quick_sets)
        scene.axismeld_quick_sets = json.dumps([version, records[::-1]])
        assert props.choice == keys[10]
        with as_row(target):
            assert op.execute(props, C) == {'FINISHED'}
        assert not op.items(button, None)
        with r.route._override(source):
            browser = r.editor.state(C)
            assert browser.token == keys[10] and browser.page == (len(keys) - 11) // r.editor._LIMIT
        with as_row(target):
            pending, _ = fake_search(ticket, keys[0], count=len(keys), pending=True)
        with temporary_scene() as alternate:
            C.window.scene = alternate
            with as_row(target):
                expect('MISSING', r.choose, C, result, keys[0])
    finally:
        layer.remove(keymap)
    path = ROOT / 'search-reset.blend'
    target_name, scene_name = target.name, scene.name
    check_scenes({scene_name})
    assert not path.exists() and op.items(pending, None)
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    assert path.stat().st_size and op.items(pending, None)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert Path(bpy.data.filepath).resolve() == path and C.scene.name == scene_name
    check_scenes({scene_name})
    assert not r._searches and not op.items(pending, None)
    restored = next(o for o in C.scene.objects if not o.library and o.name == target_name)
    matches, blocked = r.query(C.scene, (restored,))
    assert not blocked and [(m.token, m.label) for m in matches] == list(zip(keys, labels, strict=True))[::-1]
    print('No unused local scenes, saved and reopened 24 verified parents', flush=True)
    print('24 enum rows, untranslated labels, RNA order, wrong window, switch and reload OK', flush=True)


def case():
    objs = []
    for i in range(14):
        obj = bpy.data.objects.new('Obj%02d' % i, None)
        C.collection.objects.link(obj)
        objs.append(obj)
    C.view_layer.update()
    target = objs[-1]
    target.hide_set(True)
    target[q.TAGS] = 'ArtistTag'
    preserved = C.object
    with as_row(target):
        print('ROW', C.id, C.area.type, C.mode, flush=True)
        assert C.id == target and C.object == active and (active != target)
        expect('MISSING', r.origin, C)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    with as_row(target):
        expect('MISSING', r.origin, C)
    C.workspace['axismeld_maya_layout'] = 1
    with as_row(C.collection):
        expect('MISSING', r.origin, C)
    with as_row(target):
        assert r.lookup(C, r.origin(C), False).matches == ()
        fake_search(r.origin(C), None, count=0)
        assert r.editor.state(C) is None
        layout = Layout()
        with (patch.object(q, '_candidates', side_effect=AssertionError('scan while drawing')),
              patch.object(q, 'rows', side_effect=AssertionError('read while drawing'))):
            for _ in range(100):
                r.draw(NS(layout=layout), C)
        assert len(layout.actions) == 200
        assert not layout.actions[0].selected and layout.actions[1].selected
        ticket = layout.axismeld_reverse_origin
        assert all(action.name == 'object.axismeld_find_parents' for action in layout.actions)
        C.preferences.view.use_axismeld_blender_ui = True
        try:
            hidden = Layout()
            r.draw(NS(layout=hidden), C)
            assert not hidden.actions
        finally:
            C.preferences.view.use_axismeld_blender_ui = False
        expect('MISSING', r.recheck, C, 'broken')
        expect('MISSING', r.recheck, C, '[1]')
        assert r.draw in bpy.types.OUTLINER_MT_object.draw._draw_funcs
        assert len(bpy.types.OUTLINER_MT_object.draw._draw_funcs) >= 2
        fake_window_checks(ticket)
        print('100 menu draws, no provider reads', flush=True)

    def add(name, members):
        return q.edit(bpy.data, scene, 'CREATE', name=name, members=members)
    for i in range(8):
        add('Base %d' % i, [objs[0]])
    one = add('Joined Alpha', objs)
    two = add('Joined Beta', [active, target])
    add('Second Member', [objs[1]])
    objs[1].select_set(True)
    assert set(C.selected_objects) == {active, objs[1]}

    def state():
        return (scene.axismeld_quick_sets, C.object.session_uid, tuple(o.session_uid for o in C.selected_objects),
                [(o.session_uid, o.name, o.hide_get(), o.axismeld_quick_members) for o in scene.objects])
    baseline = state()
    with as_row(target):
        with patch.object(q, '_candidates', wraps=q._candidates) as scans:
            result = r.lookup(C, ticket, False)
            assert scans.call_count == 1
            assert [m.token for m in result.matches] == [one, two]
            assert not result.blocked
            assert len(scans.call_args.args[1]) == 2
        selected = r.lookup(C, ticket, True)
        assert [(m.label, m.hits) for m in selected.matches] == [
            ('Joined Alpha', 1), ('Joined Beta', 1), ('Second Member', 1)]
        assert not r.editor.state(C)
        fake_search(ticket, one, count=2)
        view = r.recheck(C, ticket)[0]
    with r.route._override(view):
        browser = r.editor.state(C)
        assert browser and browser.page == 1 and (browser.detail_page == 2) and (browser.token == one)
        rows, count, page = r.editor.page_rows(C, browser)
        assert page == 1 and one in {row[0] for row in rows}
        last = r.editor._snapshots[browser.name][3][-1]
        assert last[3] == 1 and last[4] == sets.member_key(target, 'OBJECT')
        browser.query = 'Joined'
        print('VIEW browser', browser.summary, browser.detail_page, flush=True)
    with as_row(target):
        r.choose(C, result, two)
        assert browser.query == 'Joined' and browser.page == 0 and (browser.detail_page == 0)
        browser.query = 'Base'
        r.choose(C, result, one)
        assert browser.query == '' and browser.detail_page == 2 and (browser.page == 1)
        expect('MISSING', r.choose, C, result, '0' * 32)
    assert state() == baseline and C.object == preserved and (target[q.TAGS] == 'ArtistTag')
    with as_row(objs[2]):
        expect('MISSING', r.choose, C, result, one)
        sole = r.lookup(C, r.origin(C), False)
        assert len(sole.matches) == 1
        fake_search(r.origin(C), one, count=1)
        assert browser.detail_page == 0
    objs[2].select_set(True)
    with as_row(target):
        assert [m.hits for m in r.lookup(C, ticket, True).matches] == [2, 1, 1]
        area.spaces.active.display_mode = 'SCENES'
        expect('MISSING', r.choose, C, result, one)
        area.spaces.active.display_mode = 'VIEW_LAYER'
    objs[2].select_set(False)
    objs[1].select_set(False)
    with as_row(target):
        expect('MISSING', r.choose, C, selected, one)
        C.workspace['axismeld_maya_layout'] = 0
        expect('MISSING', r.choose, C, result, one)
        C.workspace['axismeld_maya_layout'] = 1
    print('real row override, hidden non-active, selected ANY, compatible/conflicting filters OK', flush=True)
    duplicate = target.copy()
    C.collection.objects.link(duplicate)
    C.view_layer.update()
    with as_row(target):
        conflict = r.lookup(C, ticket, False)
        assert not conflict.matches and conflict.blocked == 2
        expect('AMBIGUOUS', r.choose, C, result, one)
    C.collection.objects.unlink(duplicate)
    C.view_layer.update()
    with temporary_scene() as other:
        updated = q.edit(bpy.data, scene, 'REMOVE', token=one, members=[target])
        assert [m.token for m in r.query(other, [target])[0]] == [one, two]
    with as_row(target):
        assert [m.token for m in r.lookup(C, ticket, False).matches] == [two]
        expect('MISSING', r.choose, C, result, one)
        q.edit(bpy.data, scene, 'RENAME', token=two, name='Changed')
        expect('MISSING', r.choose, C, result, two)
        current = r.lookup(C, ticket, False)
        r.invalidate()
        expect('MISSING', r.choose, C, current, two)
    assert updated != one
    path = ROOT / 'library.blend'
    bpy.data.libraries.write(str(path), {target})
    with bpy.data.libraries.load(str(path), link=True) as (_, data):
        data.objects = [target.name]
    linked = data.objects[0]
    C.collection.objects.link(linked)
    C.view_layer.update()
    assert linked.name == target.name and linked.library and linked.axismeld_quick_members
    with as_row(linked):
        expect('READ_ONLY', r.lookup, C, r.origin(C), False)
    assert [m.token for m in r.query(scene, [target])[0]] == [two]
    old_name = target.name
    target.name = 'Renamed'
    replacement = bpy.data.objects.new(old_name, None)
    C.collection.objects.link(replacement)
    C.view_layer.update()
    assert not r.query(scene, [replacement])[0]
    C.collection.objects.unlink(target)
    C.collection.objects.link(duplicate)
    C.view_layer.update()
    assert r.query(scene, [duplicate]) == ((), 1)
    valid = duplicate.axismeld_quick_members
    duplicate.axismeld_quick_members = two + ':invalid'
    expect('DATA', r.query, scene, [duplicate])
    duplicate.axismeld_quick_members = valid
    print('old token, alternate scene, duplicate, same-name link, replacement and epoch OK', flush=True)
    search_checks(replacement)


if bpy.app.background:
    source_area()
    try:
        case()
    finally:
        if fallback:
            r.unregister_props()
            for cls in reversed(r.classes):
                bpy.utils.unregister_class(cls)
            assert all(r.invalidate not in hook for hook in r._hooks())
    print('OUTLINER_SETS_PASS background', flush=True)


def settle(n=10):
    for _ in range(n):
        yield


def shot(label):
    path = ROOT / (label + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'} and path.stat().st_size


def outliner(**kwargs):
    return C.temp_override(window=win, area=area, region=region, **kwargs)


def event(key, point, text=''):
    for value in ('PRESS', 'RELEASE'):
        args = {'unicode': text} if text and value == 'PRESS' else {}
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], **args)


def native_row():
    # The focused Outliner row must come from native event handling, not an ID override.
    visited = []

    def observe(self, context):
        row = getattr(context, 'id', None)
        if row:
            visited.append(row.name)

    menu = bpy.types.OUTLINER_MT_object
    assert r.draw in menu.draw._draw_funcs and len(menu.draw._draw_funcs) >= 2
    menu.append(observe)
    try:
        scale = C.preferences.system.ui_scale
        for offset in (11, 31, 51, 71, 91):
            point = region.x + round(76 * scale), region.y + region.height - round(offset * scale)
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=point[0], y=point[1])
            yield from settle(4)
            event('RIGHTMOUSE', point)
            yield from settle()
            if visited and visited[-1] == 'Cube':
                shot('native-object-menu')
            event('ESC', point)
            yield from settle()
            with outliner():
                if visited and visited[-1] == 'Cube' and getattr(C, 'id', None) == scene.objects['Cube']:
                    print('NATIVE_ROW', point, visited, flush=True)
                    return point
        shot('row-not-found')
        raise AssertionError(('Outliner row unavailable', visited))
    finally:
        menu.remove(observe)


def invoke_row(point, label):
    # Exercise the native menu and its actual layout context. Python temp_override
    # represents a string as a sequence, so it cannot stand in for context_string_set.
    with outliner():
        assert C.id == scene.objects['Cube']
        assert bpy.types.OUTLINER_MT_object.draw._draw_funcs[-1] == r.draw
        status = bpy.ops.wm.call_menu(name='OUTLINER_MT_object')
        assert status in ({'INTERFACE'}, {'FINISHED'}, {'RUNNING_MODAL'}), status
    yield from settle()
    # Frame Selection is the final (disabled without sync) entry. The row
    # command is above both that entry and the viewport selection command.
    for key in ('END', 'UP_ARROW', 'UP_ARROW'):
        event(key, point)
        yield from settle(4)
    shot(label + '-command')
    event('RET', point)
    yield from settle(12)


def gui():
    global win
    win = C.window
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    language = os.environ['AXISMELD_REVERSE_LANGUAGE']
    C.preferences.view.language = language
    C.preferences.view.use_translate_interface = language == 'zh_HANS'
    yield from settle(16)
    source_area()
    space = area.spaces.active
    space.use_sync_select = False
    space.use_filter_collection = False
    space.filter_text = 'Cube'
    area.tag_redraw()
    yield from settle()
    point = yield from native_row()
    with outliner():
        ticket = r.origin(C)
        source, row = r.recheck(C, ticket)
        assert row == scene.objects['Cube']
    with r.route._override(source):
        for obj in C.selectable_objects:
            obj.select_set(obj.name == 'Camera')
        C.view_layer.objects.active = scene.objects['Camera']
        assert row != C.active_object
        first = q.edit(bpy.data, scene, 'CREATE', name='Anchor', members=[row])
        assert r.editor.state(C) is None
    yield from invoke_row(point, 'single')
    yield from settle(16)
    with r.route._override(source):
        browser = r.editor.state(C)
        assert browser and browser.token == first and r.editor.dock._current(C.area) == 'Sets'
        second = q.edit(bpy.data, scene, 'CREATE', name='Zircon', members=[row, C.active_object])
        browser.query = 'Anchor'
        baseline = scene.axismeld_quick_sets, C.active_object.name, sorted(o.name for o in C.selected_objects)
    for cancel in (True, False):
        yield from invoke_row(point, 'cancel' if cancel else 'multiple')
        if cancel:
            shot('search')
            event('ESC', point)
        else:
            for letter in 'zircon':
                event(letter.upper(), point, letter)
                yield from settle(2)
            yield from settle()
            shot('search-filter')
            event('RET', point)
        yield from settle(15)
        with r.route._override(source):
            browser = r.editor.state(C)
            assert browser.token == (first if cancel else second), (browser.token, first, second)
            assert browser.query == ('Anchor' if cancel else '')
            assert baseline == (scene.axismeld_quick_sets, C.active_object.name,
                                sorted(o.name for o in C.selected_objects))
    with r.route._override(source):
        shot('located')
        assert C.active_object.name == 'Camera'
        assert r.editor._snapshots[browser.name][3][0][-1] == sets.member_key(row, 'OBJECT')
    print('GUI_NATIVE_SEARCH', language, flush=True)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('OUTLINER_SETS_PASS gui', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if not bpy.app.background:
    steps = gui()
    bpy.app.timers.register(tick, first_interval=.9)
