# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private, offline, event-enabled window. Select groups with AXISMELD_019_MERGE_CASES."""

import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld import hotbox_runtime, menubar_runtime as menu, merge_options as merge, modeling_adapter as adapter
from bl_ui import space_axismeld_shelf as shelf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_015_keys import ART, view, wait

C = bpy.context
CMD = merge.COMMAND
DONE = {'FINISHED'}
SAVED = dict(threshold=.125, use_centroid=True)
CASES = ('apply', 'menu', 'hotbox', 'shelf', 'empty', 'changed', 'multiple')
report = dict(completed=[], passed=False)


def state():
    return {obj.name: sorted((tuple(v.co), v.select) for v in bmesh.from_edit_mesh(obj.data).verts)
            for obj in C.objects_in_mode_unique_data}


def seed(multiple=False):
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    if C.selected_objects:
        assert bpy.ops.object.select_all(action='DESELECT') == DONE
    assert C.mode == 'OBJECT' and not C.selected_objects
    for i in range(2 if multiple else 1):
        mesh = bpy.data.meshes.new('Weld')
        # Mesh-local locations coincide across objects. Only the first has a pair within .125.
        mesh.from_pydata([(0, 0, 0), (.0625 if not i else 1, 0, 0), (4, 0, 0), (.03125, 1, 0)], [], [])
        mesh.update()
        obj = bpy.data.objects.new('Far' if i else 'Close', mesh)
        C.collection.objects.link(obj)
        obj.select_set(True)
        if not i:
            C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    C.tool_settings.mesh_select_mode = (True, False, False)
    bpy.ops.mesh.select_all(action='SELECT')
    for obj in C.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.verts[3].select_set(False)
        bmesh.update_edit_mesh(obj.data, destructive=False)
    assert bpy.ops.ed.undo_push(message='Before merge') == DONE
    return state()


def popup(operation, *, escape=False, change=False, via_menu=False, **values):
    with view():
        pt = dict(x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', **pt)
    yield from wait(3)
    with view():
        initial = state()
        if via_menu:
            result = menu.run(C, 'command', CMD + '.options', menu.source_token(C))
        else:
            result = bpy.ops.mesh.axismeld_merge_options('INVOKE_DEFAULT', True, operation=operation, **values)
        assert result == {'RUNNING_MODAL'}, result
    yield from wait(6)
    with view():
        assert state() == initial
        if change:
            mesh = C.edit_object.data
            bm = bmesh.from_edit_mesh(mesh)
            next(iter(bm.verts)).co.x += .015625
            bmesh.update_edit_mesh(mesh, destructive=False)
            del bm, mesh
        for phase in ('PRESS', 'RELEASE'):
            C.window.event_simulate(type='ESC' if escape else 'RET', value=phase, **pt)
    yield from wait(10)


def walk(items):
    for item in items:
        yield item
        yield from walk(item.get('children', ()))


def dispatch(route):
    token = menu.source_token(C)
    if route == 'menu':
        return menu.run(C, 'command', CMD, token)
    if route == 'hotbox':
        tree = json.loads(hotbox_runtime.snapshot(C, include_workflows=False, direct_root='context.modeling_vertex'))
        rows = {r['id']: r for r in walk(tree['menus'])}
        for suffix in ('', '.options'):
            row = rows['context.modeling_vertex.merge.distance' + suffix]
            assert row['command'] == CMD + suffix and row['enabled'], row
        return hotbox_runtime.dispatch(C, CMD)
    if route == 'shelf':
        key = '#maya.modeling.edit_mesh.merge'
        row = shelf._COMMANDS[key]
        assert row['command'] == CMD and row['options']['command'] == CMD + '.options'
        tab = shelf.active(C)
        pages = shelf.pages()
        old = pages[tab]
        try:
            pages[tab] = [*old, key]
            return bpy.ops.wm.axismeld_menubar_execute(
                'EXEC_DEFAULT', True, kind=row['kind'], key=CMD, token=token, reason=row.get('reason', ''),
                axismeld_shelf_key=key, axismeld_shelf_index=len(old), axismeld_shelf_revision=shelf._drag_token(tab))
        finally:
            pages[tab] = old
    return bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command=CMD)


def case(group):
    merge._settings.reset()
    with view():
        before = seed(group == 'multiple')
        active = C.edit_object.name
        assert dict(adapter.resolve(C, CMD).kwargs) == {'threshold': .0001}
    if group == 'changed':
        yield from popup('APPLY', escape=True, **SAVED)
        with view():
            assert state() == before and merge._settings.values is None
        yield from popup('APPLY', change=True, **SAVED)
        with view():
            assert len(state()[active]) == 4 and merge._settings.values is None
        return
    if group == 'apply':
        yield from popup('APPLY', threshold=.125, use_centroid=False)
    else:
        yield from popup('SAVE', **SAVED)
        with view():
            assert state() == before and dict(adapter.resolve(C, CMD).kwargs) == SAVED
            assert dict(adapter.resolve(C, 'mesh.merge_center').kwargs) == dict(type='CENTER')
        if group == 'menu':
            yield from popup('APPLY', via_menu=True)
        else:
            with view():
                assert dispatch(group) == DONE
    with view():
        after = state()
        values = dict(SAVED, use_centroid=group != 'apply')
        assert merge._settings.values == values, merge._settings.values
        points = after[active]
        assert len(points) == 3 and ((.03125, 1., 0.), False) in points, points
        assert (points[0][0][0] in (0., .0625) if group == 'apply' else points[0][0][0] == .03125), points
        for name in before.keys() - {active}:
            assert before[name] == after[name]
    if group == 'empty':
        yield from popup('APPLY', threshold=.5, use_centroid=False)
        with view():
            assert merge._settings.values == values and state() == after
            assert dispatch('shortcut') == {'CANCELLED'}
        yield from popup('RESET')
        with view():
            values = None
            assert merge._settings.values is None and state() == after
            assert dict(adapter.resolve(C, CMD).kwargs) == {'threshold': .0001}
    for step, expected in (('undo', before), ('redo', after)):
        with view():
            assert getattr(bpy.ops.ed, step)() == DONE
        yield from wait(8)
        with view():
            assert state() == expected, (step, state(), expected)
            assert merge._settings.values == values


def save():
    (ART / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


def suite():
    selected = os.environ.get('AXISMELD_019_MERGE_CASES', ','.join(CASES)).split(',')
    assert selected and set(selected) <= set(CASES) and '--enable-event-simulate' in sys.argv
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not C.window_manager.windows[0].workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from wait(24)
    for name in selected:
        print('MERGE019', name, flush=True)
        report['current'] = name
        yield from case(name)
        report['completed'].append(name)
        save()
    report['passed'] = True
    save()
    print('AXISMELD_019_MERGE_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        report['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
