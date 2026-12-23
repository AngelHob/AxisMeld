# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Installed preset and merged user keyboard audit. Private offline factory desktop only."""

from collections import Counter
import json
import os
from pathlib import Path
import sys
import traceback

import bpy
from axismeld import keymap, runtime
from axismeld.commands import PRESET_NAME, baseline_bindings
from axismeld.maya_shortcuts import keyboard_chord


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and OUT.is_relative_to(ROOT)
OK = {'FINISHED'}
MODS = ('ctrl', 'alt', 'shift', 'oskey', 'hyper')
TIME = 'anim.axismeld_virtual_time'
CALLS = []


def wait(n=5):
    for _ in range(n):
        yield


def export(kc):
    # Keep keys_probe.py consumers compatible, including boolean and tristate fields.
    def items(km):
        return [[i.idname, i.type, i.value, i.key_modifier, i.map_type, i.active,
                 i.is_user_defined, i.is_user_modified, i.propvalue, i.ctrl, i.alt, i.shift, i.any]
                for i in km.keymap_items]

    data = {k: [(m.name, m.space_type, m.region_type, m.is_modal, items(m)) for m in getattr(kc, k).keymaps]
            for k in ('default', 'active', 'user', 'addon')}
    (OUT / 'maps.json').write_text(json.dumps(data), encoding='utf-8')
    print('KEYMAP', kc.active.name, {k: len(v) for k, v in data.items()}, flush=True)


def freeze(value):
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, set):
        return tuple(sorted(value))
    return tuple(value)


def declared(props):
    return tuple(sorted((name, declared(value) if isinstance(value, list) else freeze(value))
                        for name, value in props))


# Read-only context queries in bl_operators/{axismeld,wm}.py. These are
# evaluated even on unset properties and are not stored keymap parameters.
QUERY_FIELDS = {
    'wm.axismeld_command': ('axismeld_tool_target', 'axismeld_tool_menu'),
    'wm.tool_set_by_id': ('axismeld_tool_target',),
}


def actual(props, operator=None):
    if props is None:
        return ()
    values = []
    for name in props.bl_rna.properties.keys():
        if name == 'rna_type':
            continue
        if name in QUERY_FIELDS.get(operator, ()):
            prop = props.bl_rna.properties[name]
            assert prop.type == 'BOOLEAN' and prop.is_hidden and prop.is_skip_save
            if C.area is None:
                assert getattr(props, name) is False, (operator, name)
            continue
        value = getattr(props, name)
        if isinstance(value, bpy.types.OperatorProperties):
            nested = actual(value)
            if nested:
                values.append((name, nested))
        elif props.is_property_set(name):
            values.append((name, freeze(value)))
    return tuple(sorted(values))


def expected():
    path = Path(runtime.__file__).resolve().parents[2] / 'presets/keyconfig/keymap_data/industry_compatible_data.py'
    industry = bpy.utils.execfile(str(path))
    base = industry.generate_keymaps(industry.Params(
        use_mouse_emulate_3_button=C.preferences.inputs.use_mouse_emulate_3_button))
    rows = Counter()
    for name, args, content in keymap.preset_keymaps(base, baseline_bindings()):
        if args.get('modal'):
            continue
        scope = name, args.get('space_type', 'EMPTY'), args.get('region_type', 'WINDOW')
        for op, event, options in content['items']:
            # WM_keymap_item_map_type_get reports these non-key events as KEYBOARD.
            if not (keyboard_chord(event) or event['type'].startswith('ACTIONZONE_')
                    or event['type'] == 'MOUSESMARTZOOM'):
                continue
            opts = options or {}
            any_mod = event.get('any', False)
            mods = tuple(-1 if any_mod else int(event.get(k, 0)) for k in MODS)
            rows[(*scope, op, event['type'], event['value'], event.get('key_modifier', 'NONE'),
                  event.get('direction', 'ANY'), any_mod, mods, event.get('repeat', False),
                  opts.get('active', True), declared(opts.get('properties', ())))] += 1
    return rows


def read(config):
    return Counter((km.name, km.space_type, km.region_type, i.idname, i.type, i.value, i.key_modifier,
                    i.direction, i.any, tuple(getattr(i, k) for k in MODS), i.repeat, i.active, actual(i.properties, i.idname))
                   for km in config.keymaps if not km.is_modal for i in km.keymap_items
                   if i.map_type == 'KEYBOARD' or i.key_modifier != 'NONE')


def audit(kc, reference, default, stage, remap=False):
    assert kc.active.name == PRESET_NAME
    active, user, addon = (read(config) for config in (kc.active, kc.user, kc.addon))
    merged = reference + addon
    if remap:
        original, = [row for row in reference.elements() if row[0] == 'Mesh' and row[3] == TIME]
        assert original[4] == 'K'
        merged[original] -= 1
        merged[(*original[:4], 'F19', *original[5:])] += 1
    report = {}
    for label, target, found in (('active', reference, active), ('user', merged, user),
                                 ('default', default, read(kc.default))):
        report[label] = dict(total=found.total(), missing=list((target - found).elements()),
                             extra=list((found - target).elements()))
        print('CHECK', stage, label, found.total(), 'missing', report[label]['missing'][:2],
              'extra', report[label]['extra'][:2], flush=True)
    if stage == 'initial':
        report['rows'] = {name: list(rows.elements()) for name, rows in
                          (('expected', reference), ('active', active), ('addon', addon), ('user', user))}
        print('KEYBOARD_OR_PREFIX', sum(keyboard_chord(dict(type=r[4], key_modifier=r[6]))
                                        for r in active.elements()), 'WM_TOTAL', active.total(), flush=True)
    (OUT / (stage + '.json')).write_text(json.dumps(report, indent=1), encoding='utf-8')
    assert active == reference and user == merged and default == read(kc.default), stage


class AMKEYTEST_OT_probe(bpy.types.Operator):
    bl_idname = 'amkeytest.probe'
    bl_label = 'Temporary input test'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        CALLS.append((context.mode, event.type))
        return OK


def suite():
    win, = C.window_manager.windows
    kc = C.window_manager.keyconfigs
    group = os.environ.get('AM_LIVE_KEYS', 'all')
    assert group in {'all', 'maps', 'gestures', 'overrides'}
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
    preset = bpy.utils.preset_find(PRESET_NAME, 'keyconfig')
    default = read(kc.default)
    assert bpy.utils.keyconfig_set(preset)
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    region = area.axismeld_active_view_region
    scene = win.scene
    export(kc)
    reference = expected()
    audit(kc, reference, default, 'initial')
    assert bpy.utils.keyconfig_set(preset)
    yield from wait(10)
    audit(kc, reference, default, 'reloaded')

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def mid():
        return region.x + region.width // 2, region.y + region.height // 2

    def put(key, value='PRESS', pos=None):
        x, y = pos or mid()
        win.event_simulate(type=key, value=value, x=x, y=y)

    def tool(mode):
        return win.workspace.tools.from_space_view3d_mode(mode, create=False).idname

    def tap(key):
        put(key)
        yield from wait(2)
        put(key, 'RELEASE')
        yield from wait()

    def no_annotation(mode, stage):
        active = tool(mode)
        modals = [op.bl_idname for op in win.modal_operators]
        assert scene.annotation is None and not bpy.data.annotations, (mode, stage, 'annotation')
        assert active == 'builtin.move' and not any('annotat' in op.lower() for op in modals), (
            mode, stage, active, modals)

    def empty(mode):
        with view():
            assert C.mode == mode
            if mode == 'OBJECT':
                assert bpy.ops.object.select_all(action='DESELECT') == OK
                assert not C.selected_objects
            else:
                assert bpy.ops.mesh.select_all(action='DESELECT') == OK
                assert not C.object.data.total_vert_sel
            assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == OK
        yield from wait()
        # A clear corner avoids selecting the fixture on a legitimate pass-through.
        pos = region.x + region.width // 4, region.y + region.height // 4
        end = pos[0] + 35, pos[1] + 20
        put('MOUSEMOVE', 'NOTHING', pos)
        yield from wait()
        for case in ('tap', 'hold', 'drag'):
            no_annotation(mode, case)
            put('D', 'PRESS', pos)
            yield from wait(18 if case == 'hold' else 2)
            no_annotation(mode, 'pressed')
            if case == 'drag':
                put('LEFTMOUSE', 'PRESS', pos)
                yield from wait(2)
                put('MOUSEMOVE', 'NOTHING', end)
                yield from wait()
                no_annotation(mode, 'dragging')
                put('LEFTMOUSE', 'RELEASE', end)
                yield from wait(2)
            put('D', 'RELEASE', end if case == 'drag' else pos)
            yield from wait()
            no_annotation(mode, 'released')
            print('D', mode, case, tool(mode), flush=True)

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from axismeld_r4_virtual_cases import _stroke
    finally:
        sys.path.pop(0)
    api = dict(put=put, wait=wait, win=win, mid=mid, loc=lambda: (area, region),
               log=lambda *args: print(*args, flush=True))

    with view():
        assert bpy.ops.mesh.primitive_cube_add() == OK
        cube = C.object
    yield from wait()
    if group in ('all', 'gestures'):
        yield from empty('OBJECT')

    def edit():
        with view():
            bpy.ops.object.select_all(action='DESELECT')
            cube.select_set(True)
            C.view_layer.objects.active = cube
            assert bpy.ops.object.mode_set(mode='EDIT') == OK
        yield from wait()

    def leave():
        with view():
            assert bpy.ops.object.mode_set(mode='OBJECT') == OK
        yield from wait()

    yield from edit()
    if group in ('all', 'gestures'):
        yield from empty('EDIT_MESH')
        with view():
            assert bpy.ops.mesh.select_all(action='SELECT') == OK
            assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == OK
        scene.frame_set(10, subframe=.25)
        put('MOUSEMOVE', 'NOTHING')
        yield from wait()
        yield from tap('K')
        assert tool('EDIT_MESH') == 'builtin.select_box' and not win.modal_operators
        assert (scene.frame_current, scene.frame_subframe) == (10, .25)
        yield from _stroke(api, 'K', cancel=True)
        yield from _stroke(api, 'K', release_key_first=True)
        assert tool('EDIT_MESH') == 'builtin.select_box' and cube.data.total_vert_sel == 8
    yield from leave()
    audit(kc, reference, default, 'roundtrip')
    if group not in ('all', 'overrides'):
        return

    def slider():
        item, = [i for i in kc.user.keymaps['Mesh'].keymap_items if i.idname == TIME and i.active]
        return item

    def warnings():
        return [m for m in runtime.current_diagnostics(C) if AMKEYTEST_OT_probe.bl_idname in m]

    put('MOUSEMOVE', 'NOTHING')
    yield from wait()
    assert slider().type == 'K' and not warnings()
    bpy.utils.register_class(AMKEYTEST_OT_probe)
    plugin = None
    existed = kc.addon.keymaps.get('Object Mode') is not None
    try:
        slider().type = 'F19'
        kc.update()
        km = kc.addon.keymaps.new(name='Object Mode')
        plugin = km.keymap_items.new(AMKEYTEST_OT_probe.bl_idname, 'K', 'PRESS')
        kc.update()
        yield from wait()
        assert slider().type == 'F19' and slider().is_user_modified
        assert bpy.utils.keyconfig_set(preset)
        yield from wait(10)
        audit(kc, reference, default, 'overrides', remap=True)
        assert slider().type == 'F19' and slider().is_user_modified
        conflicts = [row for row in keymap.live_conflicts(kc) if row[3] == AMKEYTEST_OT_probe.bl_idname]
        print('DIAGNOSTIC', conflicts, warnings(), flush=True)
        assert len(conflicts) == 1 and conflicts[0][1:3] == ('time.virtual_slider', 'Object Mode')
        assert conflicts[0][4] and len(warnings()) == 1
        yield from tap('K')
        assert CALLS == [('OBJECT', 'K')], CALLS
        yield from edit()
        yield from _stroke(api, 'F19')
        assert CALLS == [('OBJECT', 'K')]
        yield from leave()
    finally:
        try:
            if plugin is not None:
                km.keymap_items.remove(plugin)
                if not existed and not km.keymap_items:
                    kc.addon.keymaps.remove(km)
            kc.update()
            if slider().type == 'F19':
                kc.user.keymaps['Mesh'].restore_item_to_default(slider())
                kc.update()
        finally:
            bpy.utils.unregister_class(AMKEYTEST_OT_probe)
    yield from wait(8)
    assert not warnings() and slider().type == 'K'
    audit(kc, reference, default, 'restored')


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_KEYMAP_017_EVENTS_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
