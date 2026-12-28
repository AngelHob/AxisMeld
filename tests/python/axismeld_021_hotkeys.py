# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A real Preferences window and one deliberately armed press on a private desktop."""

import json
import os
from pathlib import Path
import sys
import time
import traceback

import bpy
from _bpy import axismeld_hotkey_probe
from axismeld import hotkey_diagnostics, hotkey_keyboard as keys, hotkey_probe

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_015_keys import ART, C, wait

DONE = {'FINISHED'}
PLAIN = (0, 0, 0)
report = {'cases': {}, 'dispatch': {}, 'passed': False}
calls = []


def signature():
    return tuple((km.name, item.id, item.active, item.idname, item.type, item.value, item.to_string())
                 for km in C.window_manager.keyconfigs.user.keymaps for item in km.keymap_items)


def editor(kind):
    win, area = next((win, area) for win in C.window_manager.windows
                     for area in win.screen.areas if area.type == kind)
    r = (area.axismeld_active_view_region if kind == 'VIEW_3D' else None)
    r = r or next(region for region in area.regions if region.type == 'WINDOW')
    return C.temp_override(window=win, area=area, region=r)


def arm(key, modifiers=PLAIN):
    with editor('PREFERENCES'):
        keys._active(C).hotkey_keyboard = True
        for event in ('clear', *(k for k, value in zip(keys._MODS, modifiers) if value), key):
            assert bpy.ops.wm.axismeld_hotkey_lookup(event=event) == DONE
        assert keys.selected(C.space_data) == (key, modifiers)
        assert bpy.ops.wm.axismeld_hotkey_probe() == DONE
        assert hotkey_probe._trial and hotkey_probe._trial.result is None
    yield from wait(6)


def send(kind, key, modifiers=PLAIN):
    with editor(kind):
        point = dict(x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
        for value in ('PRESS', 'RELEASE'):
            C.window.event_simulate(type=key, value=value, **dict(zip(keys._MODS, map(bool, modifiers))), **point)
    yield from wait(10)


def result(name, *, matched=True):
    trial = hotkey_probe._trial
    assert trial is not None, 'lost owner'
    event = trial.result
    assert isinstance(event, hotkey_probe.Dispatch), (name, event, trial.owner)
    report['dispatch'][name] = event._asdict()
    print('DISPATCH', name, event, flush=True)
    assert axismeld_hotkey_probe() is None
    with editor('PREFERENCES'):
        assert hotkey_probe._current(C) is trial
        key, mods = keys.selected(C.space_data)
        if matched:
            rows = hotkey_diagnostics.inspect(C, key, mods)
            index = hotkey_probe.matching_index(C, rows)
            assert index is not None, (event, [hotkey_probe._row_key(row) for row in rows])
            assert hotkey_probe._row_key(rows[index])[:2] == (event.keymap, event.item_id)
    return event


def focus():
    snapshot = signature()
    yield from arm('F')
    # A press in preferences and an unrelated modifier do not satisfy the request.
    yield from send('PREFERENCES', 'F')
    assert hotkey_probe._trial.result is None
    yield from send('VIEW_3D', 'F', (0, 1, 0))
    assert hotkey_probe._trial.result is None
    yield from send('VIEW_3D', 'F')
    event = result('F_3D')
    assert event.editor == '3D' and event.keymap == '3D View' and not event.modal
    assert event.outcome in {'FINISHED', 'RUNNING', 'HANDLED'}, event
    assert event.idname in {'wm.axismeld_command', 'view3d.view_selected'}
    with editor('PREFERENCES'):
        assert bpy.ops.screen.screenshot(filepath=str(ART / 'probe.png')) == DONE
    yield from send('VIEW_3D', 'F')
    assert hotkey_probe._trial.result is event
    assert snapshot == signature()


def modal():
    yield from arm('X')
    with editor('VIEW_3D'):
        assert bpy.ops.transform.translate('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
    yield from wait(5)
    yield from send('VIEW_3D', 'X')
    event = result('X_transform')
    assert event.editor == '3D' and event.modal and event.action == 'AXIS_X'
    assert event.idname == 'transform.translate' and event.outcome == 'RUNNING'
    yield from send('VIEW_3D', 'ESC')


def snap():
    yield from arm('X')
    yield from send('VIEW_3D', 'X')
    event = result('X_held', matched=False)
    assert not event.modal and not event.action and event.snap_hint, event


def cancel():
    with editor('PREFERENCES'):
        for key in ('LEFTMOUSE', 'LEFT_SHIFT', 'NOT_A_KEY'):
            try:
                axismeld_hotkey_probe(key, 0, 0, 0)
            except ValueError:
                continue
            raise AssertionError(key)
        for k in ('clear', 'LEFTMOUSE'):
            assert bpy.ops.wm.axismeld_hotkey_lookup(event=k) == DONE
        assert not bpy.ops.wm.axismeld_hotkey_probe.poll()
    yield from arm('F')
    with editor('PREFERENCES'):
        assert bpy.ops.wm.axismeld_hotkey_probe() == DONE
        assert hotkey_probe._trial is None and axismeld_hotkey_probe() is None
    yield from arm('F')
    with editor('PREFERENCES'):
        C.space_data.filter_text = '=X'
    yield from wait(10)
    assert hotkey_probe._trial is None and axismeld_hotkey_probe() is None
    assert not bpy.app.timers.is_registered(hotkey_probe._poll)


class WM_OT_probe_poll_reject(bpy.types.Operator):
    bl_idname = 'wm.probe_poll_reject'
    bl_label = 'Rejected for test'

    @classmethod
    def poll(cls, context):
        return False

    def execute(self, context):
        raise AssertionError('poll refused this operator')


class WM_OT_probe_pass(bpy.types.Operator):
    bl_idname = 'wm.probe_pass'
    bl_label = 'Pass through for test'

    def execute(self, context):
        calls.append('pass')
        return {'PASS_THROUGH'}


class WM_OT_probe_finish(bpy.types.Operator):
    bl_idname = 'wm.probe_finish'
    bl_label = 'Finish for test'

    def execute(self, context):
        calls.append('finish')
        return DONE


def routing():
    configs = C.window_manager.keyconfigs
    operators = (WM_OT_probe_poll_reject, WM_OT_probe_pass, WM_OT_probe_finish)
    registered = []
    mods = (1, 1, 1)

    def add(cls):
        bpy.utils.register_class(cls)
        registered.append(cls)
        items = configs.user.keymaps['3D View'].keymap_items
        items.new(cls.bl_idname, 'K', 'PRESS', ctrl=True, shift=True, alt=True)
        configs.update()

    try:
        add(operators[0])
        yield from wait(5)
        yield from arm('K', mods)
        yield from send('VIEW_3D', 'K', mods)
        assert result('poll_reject', matched=False).outcome == 'NONE'
        for i, cls in enumerate(operators[1:]):
            add(cls)
            yield from wait(5)
            calls.clear()
            yield from arm('K', mods)
            yield from send('VIEW_3D', 'K', mods)
            event = result(('pass', 'finish')[i])
            assert event.idname == cls.bl_idname and event.outcome == ('PASS', 'FINISHED')[i]
            assert calls == ['pass', 'finish'][:i+1]
    finally:
        # Updating user keymaps invalidates RNA references to the old keymap items.
        names = {cls.bl_idname for cls in registered}
        items = configs.user.keymaps['3D View'].keymap_items
        for item in tuple(items):
            if item.idname in names:
                items.remove(item)
        for cls in reversed(registered):
            bpy.utils.unregister_class(cls)
        configs.update()


def uv():
    with editor('VIEW_3D'):
        assert bpy.ops.object.mode_set(mode='EDIT') == DONE
        assert bpy.ops.mesh.select_all(action='SELECT') == DONE
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from wait(18)
    with editor('IMAGE_EDITOR'):
        assert C.area.ui_type == 'UV'
        assert bpy.ops.uv.select_all(action='SELECT') == DONE
    yield from arm('F')
    yield from send('IMAGE_EDITOR', 'F')
    event = result('F_UV')
    assert event.editor == 'UV' and event.keymap in {'UV Editor', 'Image'}
    assert event.outcome in {'FINISHED', 'RUNNING', 'HANDLED'}
    assert event.idname in {'uv.axismeld_uv_shortcut', 'image.view_selected'}
    with editor('VIEW_3D'):
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    yield from wait(6)


def timeout():
    yield from arm('F')
    start = time.monotonic()
    while hotkey_probe._trial.result is None and time.monotonic() - start < 23:
        yield
    assert hotkey_probe._trial.result == 'EXPIRED'
    assert not bpy.app.timers.is_registered(hotkey_probe._poll)
    assert axismeld_hotkey_probe() is None


def closed():
    yield from arm('F')
    with editor('PREFERENCES'):
        assert bpy.ops.wm.window_close() == DONE
    yield from wait(13)
    assert hotkey_probe._trial is None and axismeld_hotkey_probe() is None


def save():
    (ART / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')


def suite():
    assert '--enable-event-simulate' in sys.argv
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    win, = C.window_manager.windows
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from wait(24)
    with editor('VIEW_3D'):
        assert bpy.ops.mesh.primitive_cube_add(size=1) == DONE
        assert bpy.ops.screen.userpref_show(section='KEYMAP') == DONE
    yield from wait(14)
    groups = (focus, modal, snap, cancel, routing, uv, timeout, closed)
    choices = {test.__name__: test for test in groups}
    selected = os.environ.get('AXISMELD_021_KEY_CASES', ','.join(choices)).split(',')
    assert selected and len(set(selected)) == len(selected) and set(selected) <= choices.keys()
    for name in selected:
        report['current'] = name
        print('AXISMELD_021_KEY', name, flush=True)
        yield from choices[name]()
        report['cases'][name] = True
        save()
    report['passed'] = True
    save()


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_021_HOTKEYS_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except Exception:
        report['error'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.)
