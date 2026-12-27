# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run only on a guarded offline desktop with simulated events."""

import json
import os
import sys
import traceback

import bpy
from axismeld_015_keys import ART, C, view, wait


def send_key(key, *, ctrl=False, shift=False):
    with view():
        point = dict(x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
        for phase in ('PRESS', 'RELEASE'):
            C.window.event_simulate(type=key, value=phase, ctrl=ctrl, shift=shift, **point)


def mouse_in_view():
    with view():
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING',
                                x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
    yield from wait(4)


def run_cases(title, groups, *, reopen=False):
    prefix = 'AXISMELD_019_' + title.upper()
    selected = os.environ.get(prefix + '_CASES', ','.join(groups)).split(',')
    assert ('--enable-event-simulate' in sys.argv) != reopen
    assert selected and set(selected) <= groups.keys() and len(selected) == len(set(selected))
    report = dict(selected=selected, completed=[], passed=False)

    def save():
        (ART / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')

    def suite():
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
        yield from wait(10)
        if not C.window_manager.windows[0].workspace.get('axismeld_maya_layout'):
            assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
            yield from wait(24)
        for name in selected:
            report['current'] = name
            print(prefix, name, flush=True)
            yield from groups[name](report)
            report['completed'].append(name)
            save()
        report['passed'] = True
        save()

    steps = suite()

    def tick():
        try:
            next(steps)
            return .025
        except StopIteration:
            print(prefix + '_PASS', flush=True)
            bpy.ops.wm.quit_blender()
        except Exception:
            report['error'] = traceback.format_exc()
            save()
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)

    bpy.app.timers.register(tick, first_interval=1., persistent=reopen)
