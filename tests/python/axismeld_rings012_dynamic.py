# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Dynamic mesh pages. Called only by the private 017 layers replay."""
from axismeld import component_sets
import bpy
import json

# Each sequence changes a real tool property. Never count a no-op as a selection.
CASES = {
    'segments': ('bevel', 'N', 'segments', 1, [('N', 2), ('SE', 3), ('SW', 2), ('E', 3), ('S', 4), ('W', 1)]),
    'miter': ('bevel', 'S', 'miter_outer', 'SHARP', [('E', 'ARC'), ('S', 'PATCH'), ('W', 'SHARP')]),
    'uv': ('axismeld_append', 'N', 'uv_mode', 'NONE', [('W', 'UNITIZE'), ('N', 'NORMALIZE'), ('E', 'NONE')]),
    'divisions': ('axismeld_append', 'W', 'divisions', 1, [('N', 2), ('E', 3), ('S', 4), ('W', 1)]),
    'limit': ('axismeld_append', 'E', 'corners', 0, [('W', 3), ('NW', 4), ('N', 5), ('NE', 6), ('E', 0)]),
    'count': ('loop_cut', 'SE', 'number_cuts', 1, [('E', 2), ('W', 1)]),
    'amount': ('offset_edge_loop_cut', 'SE', 'axismeld_offset_factor', .5,
               [('W', .1), ('NW', .25), ('N', .5), ('NE', .75), ('E', .9)]),
    'sets': ('axismeld_crease', 'N', 'created', 0, [('N', 1)]),
    'dialogs': ('axismeld_crease', 'N', 'selected', 0, [('E', 'NAMED'), ('S', 'RECALL')]),
}
OFFSETS = {'N': (0, 55), 'E': (96, 0), 'S': (0, -55), 'W': (-96, 0),
           'NE': (88, 29), 'NW': (-88, 29), 'SE': (88, -29), 'SW': (-88, -29)}


def replay(request, art, view, win, move, send, wait, offset, center, capture, coverage):
    ctx = bpy.context
    selected = request.split(',') if request != 'all' else list(CASES)
    assert set(selected) <= CASES.keys()
    with view():
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_mode(type='EDGE') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    yield from wait()
    report = {}
    for page in selected:
        tool_id, first, field, initial, sequence = CASES[page]

        def props():
            tool = win.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
            assert tool.idname == 'builtin.' + tool_id
            if page == 'count':
                return tool.operator_properties('mesh.loopcut_slide').MESH_OT_loopcut
            if page == 'amount':
                return tool.operator_properties('mesh.offset_edge_loops_slide').MESH_OT_offset_edge_loops
            if tool_id == 'axismeld_append':
                return tool.operator_properties('mesh.axismeld_append_polygon')
            return tool.operator_properties('mesh.bevel')

        def value():
            with view():
                if page == 'dialogs':
                    return ctx.edit_object.data.total_edge_sel
                if page == 'sets':
                    rows = component_sets.rows(ctx)
                    assert all(row[2] == 'EDGE' for row in rows)
                    return len(rows)
                if page == 'limit' and not props().limit_points:
                    return 0
                val = getattr(props(), field)
                return round(val, 4) if isinstance(val, float) else val

        with view():
            assert bpy.ops.wm.tool_set_by_id(name='builtin.' + tool_id) == {'FINISHED'}
            if tool_id == 'bevel':
                props().affect = 'EDGES'
            if page in ('count', 'amount'):
                props().axismeld_position = 'RELATIVE'
            if page == 'dialogs':
                if not component_sets.rows(ctx):
                    assert bpy.ops.mesh.axismeld_crease_quick_set('INVOKE_DEFAULT', False, action='CREATE') == {'FINISHED'}
                assert len(component_sets.rows(ctx)) == 1
                initial = value()
                assert initial == 12
            elif page == 'limit':
                props().limit_points = False
            elif page != 'sets':
                setattr(props(), field, initial)
        yield from wait(8)
        before = initial
        report[page] = []
        for slot, expected in sequence:
            print('DYNAMIC012', page, slot, before, expected, flush=True)
            turn = offset(center, *OFFSETS[first])
            target = offset(turn, *OFFSETS[slot])
            move(center)
            yield from wait(2)
            send('LEFT_CTRL', ctrl=True)
            send('LEFT_SHIFT', ctrl=True, shift=True)
            send('RIGHTMOUSE', ctrl=True, shift=True)
            yield from wait(8)
            move(turn, ctrl=True, shift=True)
            yield from wait(12)
            send('LEFT_SHIFT', 'RELEASE', turn, ctrl=True)
            send('LEFT_CTRL', 'RELEASE', turn)
            move(target)
            yield from wait(5)
            frame = capture(page + '-' + slot)
            if page == 'dialogs':
                from axismeld import crease_sets
                previous = set(crease_sets._menus)
            assert value() == before and before != expected, (page, value(), before)
            send('RIGHTMOUSE', 'RELEASE', target)
            yield from wait(8)
            if page == 'dialogs':
                if expected == 'NAMED':
                    assert len(set(crease_sets._menus) - previous) == 1
                    send('ESC', pt=target)
                    yield from wait(3)
                    send('ESC', 'RELEASE', target)
                    yield from wait(6)
                    assert set(crease_sets._menus) == previous
                    expected = initial
                    with view():
                        assert len(component_sets.rows(ctx)) == 1
                else:
                    for _ in range(2):
                        send('RET', pt=target)
                        yield from wait(3)
                        send('RET', 'RELEASE', target)
                        yield from wait(5)
                    expected = initial
            assert not win.modal_operators and value() == expected, (page, slot, value(), expected)
            report[page].append(dict(direction=slot, before=before, after=value(),
                                     coverage=coverage(frame, [center, turn, target])))
            before = expected
            if page == 'dialogs' and slot == 'E':
                with view():
                    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
                yield from wait()
                before = 0
            (art / 'dynamic.json').write_text(json.dumps(report, indent=2), 'utf8')
    print('RINGS012_DYNAMIC_PASS', selected, flush=True)
