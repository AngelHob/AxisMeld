# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check tap, hold, set commands and native Space ownership in a real pose viewport."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--baseline', action='store_true', help='Check pre-integration native input priority')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Windows private desktop required')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True, exist_ok=False)
    command = [str(binary), '--enable-event-simulate', '--window-border', '--window-geometry',
               '30', '30', '1620', '960', '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    env = isolated_environment(root)
    env['AXISMELD_POSE_BASELINE'] = str(int(args.baseline))
    result = run_private(command, env, log, timeout=150)
    result['baseline'] = args.baseline
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    result['cases'] = [line for line in data.decode('utf8', 'replace').splitlines() if line.startswith('POSE_CASE ')]
    result['passed'] = (result['returncode'] == 0 and not result['foreground'] and result['samples'] > 0
                        and len(result['cases']) == (11 if args.baseline else 24) and b'POSE_HOTBOX_PASS' in data
                        and b'Traceback' not in data and b'Not freed memory blocks' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import blf
from axismeld import hotbox_runtime as runtime, hotbox_sets as sets, menubar_runtime

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_hotbox_geometry_fixture import primary_titles, native_fixture_surface, native_page

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
BASELINE = os.environ['AXISMELD_POSE_BASELINE'] == '1'
PRIVATE = 'RigSet_Private_71C9'
playback = []
received = []
dispatches = []
position = [0, 0]


def start(*_):
    playback.append('start')


def stop(*_):
    playback.append('stop')


class AXISMELD_TEST_OT_space(bpy.types.Operator):
    bl_idname = 'axismeld_test.pose_space'
    bl_label = 'Observe Space'
    bl_options = {'INTERNAL'}

    def execute(self, context):
        received.append(context.mode)
        return {'FINISHED'}


def passed(label):
    print('POSE_CASE', label, flush=True)


def settle(n=8):
    for _ in range(n):
        yield


def override():
    return C.temp_override(window=win, area=area, region=region)


def preset(name):
    path = next(Path(d) / (name + '.py') for d in bpy.utils.preset_paths('keyconfig')
                if (Path(d) / (name + '.py')).is_file())
    bpy.utils.keyconfig_set(str(path))
    C.window_manager.keyconfigs.update()
    yield from settle(16)
    assert C.window_manager.keyconfigs.active.name == name


def shot(label):
    with override():
        path = ROOT / (label + '.png')
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'} and path.stat().st_size


def event(kind, value='PRESS', **mods):
    win.event_simulate(type=kind, value=value, x=position[0], y=position[1], **mods)


def move(rect=None):
    x, y, w, h = rect or (region.x, region.y, region.width, region.height)
    position[:] = [int(x + w / 2), int(y + h / 2)]
    event('MOUSEMOVE', 'NOTHING')
    yield from settle()


def modal():
    return [op.bl_idname for op in win.modal_operators]


def active():
    return 'VIEW3D_OT_axismeld_hotbox' in modal()


def fixture():
    assert bpy.ops.object.armature_add(enter_editmode=True) == {'FINISHED'}
    arm = C.object
    arm.name = 'Primary'
    arm.data.edit_bones[0].name = 'Selected'
    bone = arm.data.edit_bones.new('Other')
    bone.head, bone.tail = (1, 0, 0), (1, 0, 1)
    bpy.ops.object.mode_set(mode='OBJECT')
    twin = arm.copy()
    twin.data = arm.data.copy()
    twin.name = 'Twin'
    C.collection.objects.link(twin)
    C.view_layer.update()
    twin.select_set(True)
    C.view_layer.objects.active = arm
    assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
    for obj, name in ((arm, 'Selected'), (twin, 'Other')):
        for pb in obj.pose.bones:
            pb.select = pb.name == name
        obj.data.bones.active = obj.data.bones[name]
        group = obj.selection_sets.add()
        group.name = PRIVATE
        group.bone_ids.add().name = name
        obj.active_selection_set = 0
    assert len(C.objects_in_mode) == 2 and len(C.selected_pose_bones) == 2


def snapshot():
    with override():
        assert C.mode == 'POSE' and C.object.name == 'Primary'
        objects = [C.scene.objects[name] for name in ('Primary', 'Twin')]
        tool = C.workspace.tools.from_space_view3d_mode('POSE', create=False)
        selected = tuple((obj.data.bones.active.name, tuple(b.name for b in obj.pose.bones if b.select))
                         for obj in objects)
        groups = tuple(tuple((g.name, tuple(g.bone_ids.keys())) for g in obj.selection_sets) for obj in objects)
        return (selected, tool.idname if tool else None, runtime.recent.items()), groups


def playback_pair(label, *, native=False, key='SPACE', reverse=False):
    assert not win.screen.is_animation_playing
    if not native:
        yield from move()
        for playing in (False, True):
            marker = len(playback)
            event('SPACE')
            yield from settle(1)
            assert active() and win.screen.is_animation_playing == playing
            event('SPACE', 'RELEASE')
            yield from settle()
            assert not active() and win.screen.is_animation_playing == playing and len(playback) == marker
            event('V', alt=True)
            event('V', 'RELEASE', alt=True)
            yield from settle()
            assert playback[marker:] == (['stop'] if playing else ['start'])
            assert win.screen.is_animation_playing != playing
        passed(label)
        return
    yield from move()
    marker = len(playback)
    if reverse:
        C.scene.frame_set(150)
    for step in (1, 2):
        event(key)
        yield from settle(20)
        assert win.screen.is_animation_playing == (step == 1) and not active(), (label, playback, modal())
        if step == 1 and reverse:
            assert 0 < C.scene.frame_current < 150, (label, C.scene.frame_current)
        event(key, 'RELEASE')
        yield from settle(12)
        assert win.screen.is_animation_playing == (step == 1), (label, step, playback, modal())
        assert playback[marker:] == ['start', 'stop'][:step] and not active(), (label, playback, modal())
    passed(label)


def hold(label):
    yield from move()
    marker = len(playback)
    event('SPACE')
    yield from settle(20)
    shot(label)
    print('HOLD', label, playback, modal(), flush=True)
    assert active() and not win.screen.is_animation_playing and len(playback) == marker


def escape(label):
    before = snapshot()
    marker = len(playback), len(dispatches)
    yield from hold(label)
    event('ESC')
    event('ESC', 'RELEASE')
    yield from settle()
    assert not active()
    event('SPACE', 'RELEASE')
    yield from settle()
    assert before == snapshot() and marker == (len(playback), len(dispatches))
    assert not win.screen.is_animation_playing and not modal()
    passed(label)


def menu(command):
    from axismeld import pose_sets
    label, top, group, leaf = {
        sets.EDITOR: ('editor', 'common.windows', 'maya.common.windows.relationship_editors',
                      'maya.common.windows.relationship_editors.sets'),
        sets.CREATE: ('create', 'common.create', 'maya.common.create.sets', 'maya.common.create.sets.quick_select_set'),
    }[command]
    before = snapshot()
    marker = len(playback)
    with override():
        payload = runtime.snapshot(C)
        assert PRIVATE not in payload and all(row[0] not in payload for row in pose_sets.rows(C))
    menus = json.loads(payload)['menus']
    common = next(node for node in menus if node['id'] == 'common')
    parent = next(item for item in common['children'] if item['id'] == top)
    scale = C.preferences.system.ui_scale
    blf.size(0, C.preferences.ui_styles[0].widget.points * scale)
    center = (region.x + region.width // 2, region.y + region.height // 2)
    anchor = primary_titles(menus, center, scale, lambda t: blf.dimensions(0, t)[0] / scale + 20)[parent['label']]
    native_fixture_surface(None)
    native_fixture_surface((0, 0, win.width, win.height))
    index = len(dispatches)
    yield from hold(label)
    yield from move(anchor)
    event('LEFTMOUSE')
    yield from settle()
    for target in (group, leaf):
        children = parent['children']
        widths = {}
        state = any(item.get('indicator') for item in children)
        for item in children:
            extra = 0 if item['kind'] == 'separator' else 20 + 20 * state
            if item['kind'] != 'menu' and item['children']:
                extra += 24
            text = item['label']
            widths[text] = max(widths.get(text, 0), blf.dimensions(0, text)[0] / scale + extra)
        page = native_page(anchor, [item['label'] for item in children], widths.__getitem__,
                           (region.x, region.y, region.width, region.height), scale,
                           submenu_indices=[i for i, item in enumerate(children) if item['kind'] == 'menu'])
        i = next(i for i, item in enumerate(children) if item['id'] == target)
        parent, anchor = children[i], page['items'][i]
        assert parent['enabled'], parent
        print('TARGET', target, anchor, flush=True)
        yield from move(anchor)
        yield from settle(12)
    assert parent['command'] == command
    shot(label + '-hover')
    event('LEFTMOUSE', 'RELEASE')
    yield from settle()
    event('SPACE', 'RELEASE')
    yield from settle(20)
    shot(label + '-result')
    assert dispatches[index:] == [(command, {'FINISHED'})], dispatches
    if command == sets.EDITOR:
        ui = next(r for r in area.regions if r.type == 'UI')
        assert area.spaces.active.show_region_ui and ui.width > 80 and ui.active_panel_category == 'Sets'
        assert before == snapshot()
        with override():
            assert bpy.ops.object.axismeld_set_editor(source=menubar_runtime.source_token(C),
                                              action='CLOSE') == {'FINISHED'}
        yield from settle(18)
        assert not area.spaces.active.show_region_ui or ui.active_panel_category != 'Sets'
    else:
        after = snapshot()
        assert before[0] == after[0] and after[1][1] == before[1][1]
        assert after[1][0][:-1] == before[1][0] and after[1][0][-1][1] == ('Selected',)
    assert len(playback) == marker and not modal()
    passed(label)


def binding(name):
    items = C.window_manager.keyconfigs.user.keymaps[name].keymap_items
    if name == 'Frames':
        item, = [i for i in items if i.idname == 'screen.animation_play' and i.value == 'PRESS'
                 and not (i.any or i.shift or i.ctrl or i.alt or i.oskey) and i.type in {'SPACE', 'F20'}]
    else:
        item, = [i for i in items if i.idname == 'wm.axismeld_command' and i.properties.command == 'hotbox.open']
    return item


def change(name, prop, value):
    configs = C.window_manager.keyconfigs
    if prop == 'reverse':
        binding(name).properties.reverse = value
    else:
        setattr(binding(name), prop, value)
    configs.update()
    yield from settle(12)
    item = binding(name)
    actual = item.properties.reverse if prop == 'reverse' else getattr(item, prop)
    assert actual == value, (name, prop, value, actual)
    print('BINDING', name, prop, actual, item.is_user_modified, flush=True)


def restore(name):
    configs = C.window_manager.keyconfigs
    configs.user.keymaps[name].restore_to_default()
    configs.update()
    yield from settle(12)
    item = binding(name)
    assert item.active == (BASELINE or name != 'Frames') and item.type == 'SPACE' and not item.is_user_modified
    if name == 'Frames':
        assert not item.properties.reverse and not item.properties.is_property_set('reverse')


def no_space_without_pose(label):
    yield from move()
    marker = len(playback)
    event('SPACE')
    yield from settle(1)
    event('SPACE', 'RELEASE')
    yield from settle()
    assert len(playback) == marker and not win.screen.is_animation_playing and not modal()
    passed(label)


def no_space(label):
    before = snapshot()
    marker = len(playback), len(dispatches), len(received)
    yield from move()
    event('SPACE')
    yield from settle(20)
    assert not active() and not win.screen.is_animation_playing, (label, playback, modal())
    event('SPACE', 'RELEASE')
    yield from settle()
    assert marker == (len(playback), len(dispatches), len(received)) and before == snapshot()
    passed(label)


def overrides():
    if not BASELINE:
        assert not binding('Frames').active
        yield from change('Frames', 'active', True)
        yield from playback_pair('Frames explicitly enabled', native=True)
        yield from change('Frames', 'type', 'F20')
        yield from playback_pair('Frames new key', native=True, key='F20')
        yield from restore('Frames')
        yield from change('Frames', 'active', True)
        try:
            yield from change('Frames', 'reverse', True)
            yield from playback_pair('Frames reversed', native=True, reverse=True)
        finally:
            binding('Frames').properties.property_unset('reverse')
        yield from restore('Frames')
        for prop, value in (('active', False), ('type', 'F20')):
            yield from change('AxisMeld Hotbox', prop, value)
            yield from no_space('hotbox override ' + prop)
            yield from restore('AxisMeld Hotbox')
        yield from escape('default Frames disabled')
        return
    yield from change('Frames', 'active', False)
    yield from no_space('Frames disabled')
    yield from restore('Frames')
    yield from change('Frames', 'type', 'F20')
    yield from no_space('Frames remapped')
    yield from playback_pair('Frames new key', native=True, key='F20')
    yield from restore('Frames')
    # Nested operator properties can change without creating a user keymap diff.
    # The whole-map restore is a no-op in that case. Undo the property write explicitly.
    assert not binding('Frames').properties.is_property_set('reverse')
    try:
        yield from change('Frames', 'reverse', True)
        assert binding('Frames').properties.is_property_set('reverse')
        yield from playback_pair('Frames reversed', native=True, reverse=True)
    finally:
        binding('Frames').properties.property_unset('reverse')
    yield from restore('Frames')
    for prop, value in (('active', False), ('type', 'F20')):
        yield from change('AxisMeld Hotbox', prop, value)
        yield from playback_pair('hotbox override ' + prop, native=True)
        yield from restore('AxisMeld Hotbox')


def lose_focus():
    yield from move()
    before = snapshot()
    marker = len(playback), len(dispatches)
    event('SPACE')
    yield from settle(2)
    assert active() and not win.screen.is_animation_playing
    event('WINDOW_DEACTIVATE', 'NOTHING')
    yield from settle(2)
    assert not active()
    event('SPACE', 'RELEASE')
    yield from settle(20)
    assert marker == (len(playback), len(dispatches)) and before == snapshot()
    assert not win.screen.is_animation_playing and not modal()
    passed('deactivate before tap release')


def probe(label):
    yield from move()
    before = snapshot()
    marker = len(received), len(playback)
    event('SPACE')
    yield from settle(20)
    print('CONFLICT', label, received, playback, modal(), flush=True)
    assert not active() and not win.screen.is_animation_playing
    event('SPACE', 'RELEASE')
    yield from settle()
    assert received[marker[0]:] == ['POSE'] and len(playback) == marker[1]
    assert before == snapshot()
    passed(label)


def conflict(addon, name='Pose'):
    configs = C.window_manager.keyconfigs
    config = configs.addon if addon else configs.user
    space = 'EMPTY' if name == 'Pose' else 'VIEW_3D'
    km = config.keymaps.new(name=name, space_type=space) if addon else config.keymaps[name]
    op = 'axismeld_test.pose_space'
    km.keymap_items.new(op, 'SPACE', 'PRESS', head=True)
    configs.update()
    yield from settle(15)
    assert any(i.idname == op and i.active for i in configs.user.keymaps[name].keymap_items)
    try:
        if name == '3D View':
            # This handler is registered AFTER Frames. A plugin does not move its entire map forward.
            marker = len(received)
            yield from move()
            event('SPACE')
            yield from settle(20)
            print('LATE_MAP', received, playback, modal(), flush=True)
            if active():
                assert not BASELINE and not win.screen.is_animation_playing
                event('ESC')
                event('ESC', 'RELEASE')
                yield from settle()
                event('SPACE', 'RELEASE')
            else:
                assert BASELINE and win.screen.is_animation_playing
                event('SPACE', 'RELEASE')
                yield from settle()
                event('SPACE')
                yield from settle(2)
                event('SPACE', 'RELEASE')
            yield from settle(15)
            assert marker == len(received) and not active() and not win.screen.is_animation_playing
            owner = 'Frames' if BASELINE else 'AxisMeld Hotbox'
            passed(owner + ' precedes 3D View')
            yield from change(owner, 'active', False)
            yield from probe('3D View after disabled ' + owner)
            yield from restore(owner)
        else:
            yield from probe('addon Pose' if addon else 'user Pose')
    finally:
        live = config.keymaps[name]
        item, = [i for i in live.keymap_items if i.idname == op]
        live.keymap_items.remove(item)
        configs.update()
    yield from settle(12)
    assert not any(i.idname == op for i in configs.user.keymaps[name].keymap_items)


def playback_interleaving():
    """Native playback can be controlled from another UI or by a timer during a tap."""
    yield from move()
    prefs = C.window_manager.keyconfigs.active.preferences
    threshold = prefs.hotbox_tap_seconds
    marker = len(playback)
    prefs.hotbox_tap_seconds = 1.
    try:
        for changes, playing in ((1, True), (2, True), (1, False)):
            event('SPACE')
            yield from settle(1)
            assert active()
            for _ in range(changes):
                with override():
                    assert bpy.ops.screen.animation_play() == {'FINISHED'}
                yield from settle(1)
            assert active() and win.screen.is_animation_playing == playing
            count = len(playback)
            event('SPACE', 'RELEASE')
            yield from settle()
            assert not modal() and len(playback) == count and win.screen.is_animation_playing == playing, (
                changes, playing, playback[marker:])
        assert playback[marker:] == ['start', 'stop'] * 2
    finally:
        prefs.hotbox_tap_seconds = threshold
    passed('do not reverse external playback changes')


def playback_boundaries():
    """Tap, hold and cancellation must never create playback callbacks."""
    yield from move()
    initial = snapshot()
    marker = len(playback)
    event('SPACE')
    yield from settle(1)
    assert active()
    with override():
        C.view_layer.objects.active = C.scene.objects['Twin']
    event('SPACE', 'RELEASE')
    yield from settle(10)
    with override():
        assert C.object.name == 'Twin'
        C.view_layer.objects.active = C.scene.objects['Primary']
    yield from settle()
    assert not modal() and initial == snapshot() and len(playback) == marker
    passed('switch armatures during tap')

    # A layout can carry the Maya keyconfig without opting into the AxisMeld UI.
    workspace = C.workspace
    key = 'axismeld_maya_layout'
    assert workspace.get(key) == 1
    workspace[key] = 0
    try:
        yield from no_space('untagged layout')
    finally:
        workspace[key] = 1
    yield from settle()
    yield from move()
    prefs = C.window_manager.keyconfigs.active.preferences
    old_threshold = prefs.hotbox_tap_seconds
    marker = len(playback)
    try:
        for threshold in (.1, 1.):
            prefs.hotbox_tap_seconds = threshold
            event('SPACE')
            yield from settle(8)
            assert active() and not win.screen.is_animation_playing and len(playback) == marker
            event('SPACE', 'RELEASE')
            yield from settle(8)
            assert not active() and not win.screen.is_animation_playing and len(playback) == marker
        passed('custom threshold on both sides of default')
        event('V', alt=True)
        event('V', 'RELEASE', alt=True)
        yield from settle()
        assert win.screen.is_animation_playing and playback[marker:] == ['start']
        event('SPACE')
        yield from settle(4)
        assert active() and win.screen.is_animation_playing
        event('ESC')
        event('ESC', 'RELEASE')
        event('SPACE', 'RELEASE')
        yield from settle(10)
        assert not modal() and win.screen.is_animation_playing and playback[marker:] == ['start']
        event('V', alt=True)
        event('V', 'RELEASE', alt=True)
        yield from settle()
        assert not modal() and not win.screen.is_animation_playing and playback[marker:] == ['start', 'stop']
        passed('playback survives cancelled hold')
    finally:
        prefs.hotbox_tap_seconds = old_threshold


def suite():
    global win, area, region
    win = C.window
    C.preferences.view.language = 'en_US'
    C.preferences.view.use_translate_interface = False
    yield from preset('AxisMeld_Maya_2026')
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with override():
        fixture()
    yield from settle(28)
    bpy.utils.register_class(AXISMELD_TEST_OT_space)
    handlers = bpy.app.handlers
    handlers.animation_playback_pre.append(start)
    handlers.animation_playback_post.append(stop)
    dispatch = runtime.dispatch

    def observe(context, command, **kwargs):
        result = dispatch(context, command, **kwargs)
        print('DISPATCH', command, result, flush=True)
        dispatches.append((command, result))
        return result

    runtime.dispatch = observe
    try:
        initial = snapshot()
        yield from playback_pair('pose tap', native=BASELINE)
        assert initial == snapshot()
        if not BASELINE:
            yield from escape('pose-escape')
            yield from menu(sets.EDITOR)
            with override():
                assert bpy.ops.ed.undo_push(message='Before pose hotbox creation') == {'FINISHED'}
            before = snapshot()
            yield from menu(sets.CREATE)
            after = snapshot()
            for op, expected in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
                with override():
                    assert op() == {'FINISHED'}
                yield from settle(10)
                assert snapshot() == expected, (op.idname(), snapshot(), expected)
            passed('single undo and redo after menu click')
        yield from conflict(True)
        yield from conflict(False)
        yield from conflict(True, '3D View')
        yield from overrides()
        if BASELINE:
            assert not dispatches
            return
        yield from lose_focus()
        yield from escape('bindings-restored')
        yield from playback_boundaries()
        yield from playback_interleaving()
        with override():
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'} and C.mode == 'EDIT_ARMATURE'
        yield from settle(28)
        yield from no_space_without_pose('edit armature')
        with override():
            assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'} and C.mode == 'POSE'
        yield from preset('Blender')
        yield from playback_pair('native pose', native=True)
        assert len(dispatches) == 2 and playback == ['start', 'stop'] * (len(playback) // 2), (dispatches, playback)
    finally:
        runtime.dispatch = dispatch
        handlers.animation_playback_pre.remove(start)
        handlers.animation_playback_post.remove(stop)
        bpy.utils.unregister_class(AXISMELD_TEST_OT_space)


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        print('POSE_HOTBOX_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=1)
