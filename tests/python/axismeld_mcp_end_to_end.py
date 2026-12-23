# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""On a private desktop, compare the packaged MCP endpoint with the same binary's bpy."""
from pathlib import Path
import json
import os
import subprocess
import sys
import time
import traceback

import bpy
from axismeld import mcp_ui

C = bpy.context
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and not bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert OUT.is_relative_to(ROOT) and Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
SDK = Path(os.environ['AM_MCP_PYTHON']).resolve(strict=True)
CLIENT = Path(__file__).with_name('axismeld_mcp_client.py').resolve(strict=True)
SERVER = Path(mcp_ui.__file__).with_name('mcp_stdio.py').resolve(strict=True)
assert SERVER.is_relative_to(Path(bpy.app.binary_path).parent)
OK = {'FINISHED'}


def wait(count=5):
    for _ in range(count):
        yield


def snapshot(obj):
    return [sum(e.use_edge_sharp for e in obj.data.edges), sum(f.use_smooth for f in obj.data.polygons)]


def selected():
    return [dict(name=o.name, type=o.type, mode=o.mode, vertices=len(o.data.vertices),
                 edges=len(o.data.edges), faces=len(o.data.polygons)) for o in C.selected_objects]


def public(s):
    return s.isidentifier() and not s.startswith('_')


def direct(access):
    assert bpy.ops.mesh.primitive_cube_add(location=(5, 0, 0)) == OK
    other = C.active_object
    other.name = 'Other-' + access
    for e in other.data.edges:
        e.use_edge_sharp = True
    other.data.update()
    assert bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0)) == OK
    obj = C.active_object
    obj.name = '目标对象-' + access
    names = obj.name, other.name
    for e in obj.data.edges:
        e.use_edge_sharp = True
    obj.data.update()
    C.view_layer.update()
    expected = dict(version=bpy.app.axismeld_version, selected=selected(), active=obj.name, before=snapshot(obj))
    assert expected['before'] == [12, 0] and len(expected['selected']) == 1
    if access == 'READ':
        expected['operators'] = sorted('bpy.ops.' + module + '.' + op for module in dir(bpy.ops)
                                       if public(module) for op in dir(getattr(bpy.ops, module)) if public(op))
        expected['types'] = sorted({'bpy.types.' + name for name in dir(bpy.types) if public(name)
                                    and getattr(getattr(getattr(bpy.types, name), 'bl_rna', None),
                                                'identifier', '') == name})
    if access == 'EDIT':
        assert bpy.ops.ed.undo_push(message='Before direct edits') == OK
        state = bpy.ops.object.axismeld_object_modeling_action(
            'EXEC_DEFAULT', True, command='object.modeling_soften_edges')
        expected['soften'] = dict(state=sorted(state), counts=snapshot(obj))
        assert state == OK and expected['soften']['counts'] == [0, 6], expected['soften']
        assert snapshot(other) == [12, 0]
        assert bpy.ops.ed.undo() == OK
        assert snapshot(C.active_object) == [12, 0]
        assert bpy.ops.ed.undo_push(message='Before native edits') == OK
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
        assert bpy.ops.mesh.select_all(action='SELECT') == OK
        state = bpy.ops.mesh.subdivide(number_cuts=1)
        assert state == OK
        assert bpy.ops.object.mode_set(mode='OBJECT') == OK
        expected['native'] = dict(state=sorted(state), counts={**selected()[0], 'mode': 'EDIT'})
        assert expected['native']['counts']['faces'] == 24
        assert bpy.ops.ed.undo_push(message='After native edits') == OK
        assert bpy.ops.ed.undo() == OK
        assert selected() == expected['selected'], selected()
        assert snapshot(C.active_object) == [12, 0]
        assert bpy.ops.ed.undo_push(message='Before remote edit') == OK
    if access == 'FULL':
        expected['method'] = list(C.scene.axismeld_scaled_key_times([1, 1, 3, 1], 1, 2))
    (OUT / ('bpy-' + access + '.json')).write_text(json.dumps(expected), encoding='utf8')
    return names


def suite():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(6)
    if not win.workspace.get('axismeld_maya_layout'):
        with C.temp_override(window=win):
            assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(14)
    assert mcp_ui._current is None and not bpy.app.timers.is_registered(mcp_ui._timer)
    assert bpy.ops.wm.axismeld_mcp_start('EXEC_DEFAULT', full=True, accept_risk=True) == {'CANCELLED'}
    assert mcp_ui._current is None
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    for level in os.environ.get('AM_MCP_LEVELS', 'READ,EDIT,FULL').split(','):
        assert level in ('READ', 'EDIT', 'FULL')
        with C.temp_override(window=win, area=area, region=region):
            names = direct(level)
        yield from wait(5)
        with C.temp_override(window=win, area=area, region=region):
            host = mcp_ui._start(C, level)
            ticket = host.bridge.ticket
            assert ticket.is_file() and ticket.is_relative_to(ROOT)
        print('MCP_START', level, flush=True)
        args = [str(SDK), '-I', '-B', str(CLIENT), str(OUT), str(SERVER), str(ticket), level]
        with (OUT / ('client-' + level + '.log')).open('wb') as log:
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            deadline = time.monotonic() + 65
            while proc.poll() is None:
                if time.monotonic() > deadline:
                    proc.kill()
                    proc.wait()
                    raise TimeoutError('MCP client did not finish ' + level)
                yield
        assert proc.returncode == 0, (level, proc.returncode)
        report = json.loads((OUT / ('sdk-' + level + '.json')).read_bytes())
        assert report['pass']
        with C.temp_override(window=win, area=area, region=region):
            assert C.active_object.name == names[0] and snapshot(C.scene.objects[names[1]]) == [12, 0]
            if level == 'EDIT':
                assert len(C.active_object.data.polygons) == 24
            else:
                assert snapshot(C.active_object) == [12, 0]
            assert bpy.ops.wm.axismeld_mcp_stop() == OK
        assert not ticket.exists() and not ticket.parent.exists() and mcp_ui._current is None
        assert not bpy.app.timers.is_registered(mcp_ui._timer)
        print('MCP_OK', level, len(report['calls']), flush=True)
    print('AXISMELD_MCP_END_TO_END_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return 0.03
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        mcp_ui._stop()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
