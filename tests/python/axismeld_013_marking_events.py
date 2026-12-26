# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in a disposable GUI with --enable-event-simulate and AM_MARKING_ROOT."""

import os
from pathlib import Path
import sys
import tempfile
import traceback

import bpy
from axismeld import hotbox_runtime, marking_templates
from axismeld.marking_profile import CUSTOM

C = bpy.context
root = Path(os.environ['AM_MARKING_ROOT']).resolve()
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
art = Path(tempfile.mkdtemp(prefix='preview-', dir=root))
C.preferences.use_preferences_save = C.preferences.view.show_splash = False


def wait(n=10):
    for _ in range(n):
        yield


def suite():
    window = C.window
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def view():
        return C.temp_override(window=window, area=area, region=region)

    def send(key, value):
        window.event_simulate(type=key, value=value, x=x, y=y)

    send('MOUSEMOVE', 'NOTHING')
    yield from wait()
    base = hotbox_runtime.marking_settings()
    path = art / 'example.axmtemplate'
    with view():
        assert bpy.ops.wm.axismeld_marking_template_export(
            filepath=str(path), slot=CUSTOM[0], template_name='双语 ' + art.name) == {'FINISHED'}
    menu, revision = marking_templates.read(path)
    assert menu['label'] == '双语 ' + art.name
    expected = marking_templates.place(base, menu, CUSTOM[2])
    for language, key in (('zh_HANS', 'ESC'), ('en_US', 'RET')):
        C.preferences.view.language = language
        C.preferences.view.use_translate_interface = True
        yield from wait()
        with view():
            assert bpy.ops.wm.axismeld_marking_template_preview(
                'INVOKE_DEFAULT', filepath=str(path), slot=CUSTOM[2]) == {'RUNNING_MODAL'}
        yield from wait()
        with view():
            assert bpy.ops.screen.screenshot(filepath=str(art / (language + '.png'))) == {'FINISHED'}
        assert hotbox_runtime.marking_settings() == base
        send(key, 'PRESS')
        yield from wait(3)
        send(key, 'RELEASE')
        yield from wait()
        assert hotbox_runtime.marking_settings() == (base if key == 'ESC' else expected)
        assert marking_templates.read(path) == (menu, revision)
    with view():
        hotbox_runtime.apply_marking(C, expected, base)
    assert hotbox_runtime.marking_settings() == base
    print('AXISMELD_013_MARKING_PASS', art, flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
