# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise effective user/add-on bindings in an isolated, disposable GUI session."""
import os
from pathlib import Path
import sys
import traceback

import bpy

from axismeld import runtime
from axismeld.commands import PRESET_NAME
from axismeld.keymap import live_conflicts

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert not bpy.data.filepath and not bpy.app.background

calls = []


class AXMINPUT_OT_probe(bpy.types.Operator):
    bl_idname = 'axminput.probe'
    bl_label = 'Input priority probe'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        calls.append((context.mode, event.type))
        return {'FINISHED'}


def wait(n=5):
    for _ in range(n):
        yield


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    ctx = bpy.context
    prefs = ctx.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = False
    prefs.view.language = 'en_US'
    win = ctx.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    pos = [region.x + region.width // 2, region.y + region.height // 2]
    kc = ctx.window_manager.keyconfigs
    old = kc.active
    preset = next(Path(p) / (PRESET_NAME + '.py') for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / (PRESET_NAME + '.py')).is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    bpy.utils.register_class(AXMINPUT_OT_probe)

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', **mods):
        win.event_simulate(type=key, value=value, x=pos[0], y=pos[1], **mods)

    def tap(key, **mods):
        event(key, **mods)
        mods.pop('unicode', None)
        event(key, 'RELEASE', **mods)
        yield from wait()

    def tool():
        return win.workspace.tools.from_space_view3d_mode('OBJECT').idname

    def modals():
        return [op.bl_idname for op in win.modal_operators]

    def warnings():
        return [row for row in live_conflicts(kc) if row[3] == 'axminput.probe']

    def command(name, action):
        return next(k for k in kc.user.keymaps[name].keymap_items
                    if '.axismeld_' in k.idname and getattr(k.properties, 'command', None) == action)

    def plugin_key(key):
        return next(k for k in kc.user.keymaps['Object Mode'].keymap_items
                    if k.idname == 'axminput.probe' and k.type == key)

    yield from wait(10)
    event('MOUSEMOVE', 'NOTHING')
    yield from tap('ESC')
    assert not warnings()
    # The built-in Frames / Space fallback and this add-on use the same
    # operator. Only Ctrl+Space belongs to the add-on.
    frames = kc.addon.keymaps.new(name='Frames')
    extra = frames.keymap_items.new('screen.animation_play', 'SPACE', 'PRESS', ctrl=True)
    kc.update()
    yield from wait()
    assert [r[1] for r in live_conflicts(kc) if r[3] == 'screen.animation_play'] == ['view.focus_panel']
    frames.keymap_items.remove(extra)
    kc.update()
    yield from wait()
    assert not live_conflicts(kc)
    print('PASS add-on modifier leaves native Space fallback unreported', flush=True)

    # Register after preset load. These entries must precede the shared keymaps
    # but must never be modified by looking at the diagnostic panel.
    modes = {'Sculpt': 'SCULPT', 'Vertex Paint': 'VERTEX_PAINT',
             'Weight Paint': 'WEIGHT_PAINT', 'Image Paint': 'TEXTURE_PAINT'}
    entries = []
    for name in modes:
        km = kc.addon.keymaps.new(name=name)
        for key, shift in (('F3', False), ('SPACE', True), ('W', False)):
            entries.append((km, km.keymap_items.new('axminput.probe', key, 'PRESS', shift=shift)))
    km = kc.addon.keymaps.new(name='Object Mode')
    for key in ('W', 'F16'):
        entries.append((km, km.keymap_items.new('axminput.probe', key, 'PRESS')))
    km = kc.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    entries.append((km, km.keymap_items.new('transform.translate', 'F20', 'PRESS')))
    rename = km.keymap_items.new('wm.call_panel', 'F18', 'PRESS')
    rename.properties.name = 'TOPBAR_PT_name'
    rename.properties.keep_open = False
    entries.append((km, rename))
    kc.update()
    yield from wait()
    initial = [(i.idname, i.type, i.value, i.active, i.shift) for _, i in entries]
    overlaps = warnings()
    assert len(overlaps) == 9 and all(row[4] for row in overlaps), overlaps
    assert len([msg for msg in runtime.current_diagnostics(ctx) if 'axminput.probe' in msg]) == 9
    for name, mode in modes.items():
        assert {r[1] for r in overlaps if r[2] == name} == {'view.menu_set_rigging', 'view.maximize_panel'}
        with override():
            assert bpy.ops.object.mode_set(mode=mode) == {'FINISHED'}
        yield from wait()
        current_mode = ctx.mode
        count = len(calls)
        yield from tap('F3')
        yield from tap('SPACE', shift=True)
        assert calls[count:] == [(current_mode, 'F3'), (current_mode, 'SPACE')], (mode, calls)
        with override():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        yield from wait()
        print('PASS', name, 'plugin priority and shared-only warnings', flush=True)

    command('Object Mode', 'transform.move').type = 'F16'
    kc.update()
    yield from wait()
    assert [row[0] for row in warnings() if row[1] == 'transform.move'] == ['F16'], warnings()
    assert command('Mesh', 'transform.move').type == 'W'
    yield from tap('F16')
    assert calls[-1] == ('OBJECT', 'F16') and tool() != 'builtin.move'
    print('PASS late plugin and per-mode user remap change the live warning', flush=True)

    # A non-tool binding ahead of the remapped tool cannot confirm a running edit.
    yield from tap('F20')
    pos[0] += 58
    event('MOUSEMOVE', 'NOTHING')
    yield from wait()
    assert modals() == ['TRANSFORM_OT_translate']
    yield from tap('F16')
    assert modals() == ['TRANSFORM_OT_translate'] and tool() != 'builtin.move'
    yield from tap('ESC')
    assert not modals()
    print('PASS earlier plugin binding protects the native preview', flush=True)

    plugin_key('F16').active = False
    kc.update()
    yield from wait()
    assert not any(row[1] == 'transform.move' for row in warnings())
    assert bpy.ops.wm.axismeld_reload_profile() == {'FINISHED'}
    yield from wait()
    assert command('Object Mode', 'transform.move').type == 'F16' and not plugin_key('F16').active
    assert not any(row[1] == 'transform.move' for row in warnings())
    assert initial == [(i.idname, i.type, i.value, i.active, i.shift) for _, i in entries]
    yield from tap('F16')
    assert tool() == 'builtin.move' and not modals()
    print('PASS disabled override survives reload and the remapped tool wins', flush=True)

    # A held rebind may lose the release during application deactivation.
    yield from tap('Q')
    event('F16')
    yield from wait()
    assert tool() == 'builtin.move' and modals() == ['VIEW3D_OT_axismeld_hotbox'], modals()
    event('WINDOW_DEACTIVATE', 'NOTHING')
    yield from wait()
    assert not modals()
    yield from tap('Q')
    assert tool() == 'builtin.select_box'
    yield from tap('F16')
    assert tool() == 'builtin.move' and not modals()
    print('PASS focus loss retires held remapped key and next key works', flush=True)

    # The preset no longer assigns idle Return to rename. Exercise the original
    # text widget through an add-on shortcut, leaving Return for confirmation.
    assert not any(item.active and item.type == 'RET' and item.idname == 'wm.call_panel'
                   and item.properties.name == 'TOPBAR_PT_name'
                   for item in kc.user.keymaps['3D View'].keymap_items)
    cube = ctx.active_object
    yield from tap('F18')
    yield from tap('Q', unicode='q')
    yield from tap('RET')
    assert cube.name == 'q' and tool() == 'builtin.move' and not modals(), (cube.name, tool())
    yield from tap('F18')
    yield from tap('R', unicode='r')
    yield from tap('ESC')
    assert cube.name == 'q' and tool() == 'builtin.move' and not modals()
    yield from tap('Q')
    assert tool() == 'builtin.select_box'
    print('PASS text and Esc remain in the rename popup, next shortcut works', flush=True)

    # Check two real AxisMeld items assigned the same shortcut in Preferences.
    command('Object Mode', 'transform.rotate').type = 'F16'
    kc.update()
    yield from wait()
    assert any({row[1], row[3]} == {'transform.move', 'transform.rotate'} for row in live_conflicts(kc))
    command('Object Mode', 'transform.rotate').type = 'E'
    kc.update()
    yield from wait()
    assert not any({row[1], row[3]} == {'transform.move', 'transform.rotate'} for row in live_conflicts(kc))
    print('PASS colliding user shortcuts appear and disappear without a reload', flush=True)

    for km, item in entries:
        km.keymap_items.remove(item)
    kc.update()
    yield from wait()
    assert not warnings()
    kc.active = old
    yield from wait()
    assert not live_conflicts(kc)
    bpy.utils.unregister_class(AXMINPUT_OT_probe)
    print('PASS removal and preset switch clear plugin diagnostics', flush=True)
    print('AXISMELD_UNIFIED_INPUT_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .026
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
