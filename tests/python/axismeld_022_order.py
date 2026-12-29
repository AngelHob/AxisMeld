# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop, --enable-event-simulate. AXISMELD_022_ORDER_CASES selects comma-separated groups."""

import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_015_keys import ART, view, wait
from axismeld_022_picks import pick_vertices


C = bpy.context
OK = {'FINISHED'}
DOMAINS = ('VERT', 'EDGE', 'FACE')
CASES = ('vert', 'edge', 'face', 'batch', 'constraint', 'mode', 'undo', 'history', 'hud', 'connect', 'reorder', 'align',
         'topology', 'viewport')
POINTS = tuple((x, y, 0.) for y in (-.75, .75) for x in (-1.5, -.5, .5, 1.5))
FACES = tuple((i, i+1, i+5, i+4) for i in range(3))
FIRST, SECOND = (2, 0, 1), (0, 2, 1)
report = dict(completed=[], samples=[], current='startup')


def save():
    (ART / 'order022.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf8')


def site(domain, i):
    """Use vertex IDs for comparisons. Edge storage order can change on edit-mode reentry."""
    if domain == 'VERT':
        return (i,)
    if domain == 'EDGE':
        return (i, i+1)
    return tuple(sorted(FACES[i]))


def pixel(domain, index):
    from mathutils import Vector
    ids = site(domain, index)
    point = sum((Vector(POINTS[i]) for i in ids), Vector((0., 0., 0.))) / len(ids)
    region = C.region
    xy = location_3d_to_region_2d(region, C.region_data, C.edit_object.matrix_world @ point)
    assert xy is not None, (domain, ids)
    x, y = map(round, xy)
    assert 18 < x < region.width - 18 and 18 < y < region.height - 18, (domain, ids, x, y)
    return x, y


def sample(domain):
    obj = C.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    ids = {v: i for i, v in enumerate(bm.verts)}

    def key(element):
        if element is None:
            return None
        if isinstance(element, bmesh.types.BMVert):
            return (ids[element],)
        return tuple(sorted(ids[v] for v in element.verts))

    pool = (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]
    revision = C.space_data.axismeld_pick_revision(obj)
    ordered = picks.ordered_elements(C, obj, bm, domain=domain)
    token = picks.token(C, obj, bm)
    data = dict(domain=domain, mode=tuple(C.tool_settings.mesh_select_mode),
                selected=sorted(key(el) for el in pool if el.select),
                history=[key(el) for el in bm.select_history], active=key(bm.select_history.active),
                revision=revision, ordered=[key(el) for el in ordered], token_valid=token is not None,
                constraint=C.space_data.axismeld_selection_constraint)
    return data, token


def check(label, domain='VERT', *, order=None, selected=None, history=None):
    report['phase'] = label
    with view():
        data, token = sample(domain)
        row = dict(case=report['current'], phase=label, expected=order, input=report.get('input'), **data)
        report['samples'].append(row)
        assert data['mode'] == tuple(d == domain for d in DOMAINS), row
        if order is not None:
            selected = history = order
            expected = [site(domain, i) for i in order]
            assert data['revision'] > 0 and token is not None and data['ordered'] == expected, row
            assert data['active'] == expected[-1], row
            obj = C.edit_object
            bm = bmesh.from_edit_mesh(obj.data)
            assert picks.token(C, obj, bm) == token
            other = DOMAINS[(DOMAINS.index(domain) + 1) % 3]
            assert not picks.ordered_elements(C, obj, bm, domain=other), row
        else:
            assert data['revision'] == 0 and token is None and data['ordered'] == [], row
        if selected is not None:
            assert data['selected'] == sorted(site(domain, i) for i in selected), row
        if history is not None:
            assert data['history'] == [site(domain, i) for i in history], row
        return token


def seed(domain):
    report['phase'] = 'fixture'
    report.pop('input', None)
    with view():
        if C.edit_object:
            assert bpy.ops.object.mode_set(mode='OBJECT') == OK
        bpy.ops.object.select_all(action='DESELECT')
        for obj in list(C.visible_objects):
            obj.hide_set(True)
        mesh = bpy.data.meshes.new('Order022')
        mesh.from_pydata(POINTS, [], FACES)
        mesh.update()
        obj = bpy.data.objects.new('Order022', mesh)
        C.collection.objects.link(obj)
        obj.select_set(True)
        C.view_layer.objects.active = obj
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
        C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
        bpy.ops.mesh.select_all(action='DESELECT')
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == OK
        C.space_data.show_gizmo = False
        C.space_data.axismeld_selection_constraint = 'OFF'
        rv = C.region_data
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = (1., 0., 0., 0.)
        rv.view_distance = 8.
        rv.view_location = (0., 0., 0.)
        C.area.tag_redraw()
    yield from wait(10)
    with view():
        report['viewport'] = dict(window=C.window.as_pointer(), region=[C.region.width, C.region.height],
                                  workspace=C.workspace.name, keyconfig=C.window_manager.keyconfigs.active.name,
                                  tool=C.workspace.tools.from_space_view3d_mode(C.mode, create=False).idname)
        assert report['viewport']['tool'] == 'builtin.select_box'
        C.area.tag_redraw()
    yield from wait(4)
    check('empty', domain, selected=(), history=())


def click(domain, index, *, shift=False):
    """Let WM synthesize CLICK from press/release. No select operator or history writes here."""
    report['phase'] = 'mouse'
    with view():
        x, y = pixel(domain, index)
        xy = dict(x=C.region.x + x, y=C.region.y + y)
        win = C.window
        report['input'] = dict(method='event_simulate', domain=domain, index=index, shift=shift, **xy)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from wait(3)
    if shift:
        win.event_simulate(type='LEFT_SHIFT', value='PRESS', shift=True, **xy)
    win.event_simulate(type='LEFTMOUSE', value='PRESS', shift=shift, **xy)
    win.event_simulate(type='LEFTMOUSE', value='RELEASE', shift=shift, **xy)
    if shift:
        win.event_simulate(type='LEFT_SHIFT', value='RELEASE', shift=False, **xy)
    yield from wait(6)


def mouse_order(domain):
    previous = None
    sequences = []
    for order in (FIRST, SECOND):
        for rank, index in enumerate(order):
            yield from click(domain, index, shift=rank > 0)
            token = check('mouse add', domain, order=order[:rank+1])
            assert token != previous
            previous = token
        sequences.append(report['samples'][-1])
    first, second = sequences
    assert first['selected'] == second['selected'] and first['active'] == second['active']
    assert first['ordered'] != second['ordered'] and first['revision'] != second['revision']
    for order in ((0, 1), (0, 1, 2)):
        yield from click(domain, 2, shift=True)
        token = check('mouse toggle', domain, order=order)
        assert token != previous
        previous = token


def baseline(indices=FIRST):
    report['phase'] = 'coordinate pick'
    report['input'] = dict(method='view3d.select', indices=indices)
    with view():
        pick_vertices(C, C.edit_object, indices)
    return check('coordinate baseline', order=indices)


def batch():
    # ADD onto an already selected point. The operator can report CANCELLED for the
    # no-op even though native hit testing has invalidated the old evidence.
    methods = os.environ.get('AXISMELD_022_BATCH_METHODS', 'box,lasso,circle').split(',')
    assert methods and set(methods) <= {'box', 'lasso', 'circle'} and len(set(methods)) == len(methods)
    for kind in methods:
        baseline()
        report['phase'] = kind
        with view():
            x, y = pixel('VERT', 1)
            args = dict(box=dict(xmin=x-9, xmax=x+9, ymin=y-9, ymax=y+9),
                        lasso=dict(path=[dict(name='', loc=(x+dx, y+dy), time=i * .01) for i, (dx, dy) in
                                         enumerate(((-9, -9), (9, -9), (9, 9), (-9, 9), (-9, -9)))]),
                        circle=dict(x=x, y=y, radius=9, wait_for_input=False))[kind]
            report['input'] = dict(method='view3d.select_' + kind, mode='ADD', **args)
            result = getattr(bpy.ops.view3d, 'select_' + kind)('EXEC_DEFAULT', False, mode='ADD', **args)
            report['input']['result'] = sorted(result)
            assert result in (OK, {'CANCELLED'}), result
        check(kind + ' same members', selected=FIRST, history=FIRST)
        with view():
            report['input'] = dict(method='view3d.select', indices=(3,), extend=True)
            pick_vertices(C, C.edit_object, (3,), extend=True)
        check(kind + ' plus one', selected=(*FIRST, 3))
        yield from wait(2)


def constraint():
    baseline()
    with view():
        C.space_data.axismeld_selection_constraint = 'SHELL'
        assert C.space_data.axismeld_selection_constraint == 'SHELL'
    yield from wait(3)
    yield from click('VERT', 3)
    check('shell expansion', selected=tuple(range(len(POINTS))))
    with view():
        report['input'] = dict(method='constraint', value='OFF')
        C.space_data.axismeld_selection_constraint = 'OFF'
    check('constraint cleared', selected=tuple(range(len(POINTS))))


def mode():
    baseline()
    with view():
        report['input'] = dict(method='object.mode_set', modes=['OBJECT', 'EDIT'])
        assert bpy.ops.object.mode_set(mode='OBJECT') == OK
        assert C.space_data.axismeld_pick_revision(C.active_object) == 0
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
    yield from wait(6)
    check('object to edit', selected=FIRST, history=FIRST)
    baseline()
    for domain in ('EDGE', 'VERT'):
        with view():
            report['input'] = dict(method='mesh_select_mode', value=domain)
            C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
        yield from wait(3)
        check('switch to ' + domain, domain)


def undo():
    baseline(FIRST[:2])
    with view():
        assert bpy.ops.ed.undo_push(message='Order022 first two') == OK
    yield from click('VERT', FIRST[2], shift=True)
    check('before undo', order=FIRST)
    for action, expected in (('undo', FIRST[:2]), ('redo', FIRST)):
        report['phase'] = action
        report['input'] = dict(method='ed.' + action)
        with view():
            assert getattr(bpy.ops.ed, action)() == OK
        yield from wait(8)
        check(action, selected=expected, history=expected)


def history():
    for replacement in (FIRST, SECOND):
        baseline()
        report['input'] = dict(method='script history', indices=replacement)
        with view():
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            bm.verts.ensure_lookup_table()
            bm.select_history.clear()
            for i in replacement:
                bm.select_history.add(bm.verts[i])
        check('script rebuilt history', selected=FIRST, history=replacement)
        yield from wait(2)


def hud():
    from axismeld import viewport_hud as display

    command = 'display.hud_pick_order'
    baseline((3, 0, 2, 1))
    with view():
        view3d = C.space_data
        view3d.axismeld_viewport_hud = True
        view3d.overlay.show_overlays = view3d.overlay.show_text = True
        mask = view3d.axismeld_hud_readouts
        assert display.command_state(C, command) == ('checkbox', False)
        rv = C.region_data
        report['hud_pixels'] = [pixel('VERT', i) for i in (3, 0, 2, 1)]
        report['hud_area'] = (C.region.x, C.region.y, C.window.width, C.window.height)
        assert rv.view_perspective == 'ORTHO'
    for label in ('off', 'on'):
        if label == 'on':
            with view():
                assert display.run(C, command) == OK
                assert display.pick_numbers_visible(view3d)
                assert view3d.axismeld_hud_readouts == (mask | (1 << 14))
        yield from wait(10)
        with view():
            assert bpy.ops.screen.screenshot(filepath=str(ART / ('hud-' + label + '.png'))) == OK
    with view():
        assert display.run(C, command) == OK
        assert view3d.axismeld_hud_readouts == mask
    check('readout only', order=(3, 0, 2, 1))


def connect():
    from axismeld import connect_options

    for order in ((0, 5), (5, 0)):
        stamp = baseline(order)
        with view():
            before = connect_options._snapshot(C)
            plan = connect_options._vertex_plan(C, 'PATH')
            assert before and plan.revision == stamp and len(plan.lines) == 2, plan
            assert [label for _, label in plan.labels] == ['1', '2']
            assert [tuple(pt) for pt, _ in plan.labels] == [POINTS[i] for i in order]
            assert not connect_options._vertex_plan(C, 'PAIRS').labels
            # A new pick sequence can have the same members, order, history and coordinates.
            pick_vertices(C, C.edit_object, order)
            assert before != connect_options._snapshot(C)
        check('restarted path', order=order)
        yield from wait(2)


def reorder():
    from axismeld import reorder_vertices

    order = (5, 1, 0)
    stamp = baseline(order)
    with view():
        initial = reorder_vertices._read(C)
        assert initial[0][-2] == stamp and initial[-1] == order
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        bm.verts.ensure_lookup_table()
        bm.select_history.clear()
        for i in order:
            bm.select_history.add(bm.verts[i])
        native = reorder_vertices._read(C)
        assert native != initial and native[0][-2] is None and native[1:] == initial[1:]
    yield from wait(2)


def align():
    from axismeld import point_to_point

    with view():
        dst = C.edit_object
        assert bpy.ops.object.mode_set(mode='OBJECT') == OK
        src = bpy.data.objects.new('Source022', dst.data.copy())
        C.collection.objects.link(src)
        src.location.y = 1.2
        dst.location.y = -1.2
        src.select_set(True)
        C.view_layer.objects.active = dst
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
        bpy.ops.mesh.select_all(action='DESELECT')
        C.view_layer.update()
        C.area.tag_redraw()
    yield from wait(8)
    with view():
        source, target = (5, 1, 0), (0, 4, 5)
        for j in range(3):
            pick_vertices(C, src, (source[j],), extend=j > 0)
            pick_vertices(C, dst, (target[j],), extend=True)
            if not j:
                continue
            state = point_to_point._ordered_snapshot(C, j + 1)
            assert state and state[1] == (src, dst), state
            _, a, b = state[0]
            assert a[3] == source[:j + 1] and b[3] == target[:j + 1]
            assert a[-1] and b[-1] and a[-1] != b[-1]
            report['samples'].append(dict(case='align', source=a[3], target=b[3],
                                          source_revision=a[-1], target_revision=b[-1]))
        bm = bmesh.from_edit_mesh(src.data)
        bm.verts.ensure_lookup_table()
        bm.select_history.clear()
        for i in source:
            bm.select_history.add(bm.verts[i])
        fallback = point_to_point._ordered_snapshot(C, 3)
        assert fallback and fallback[0] != state[0]
        assert fallback[0][1][-1] is None and fallback[0][2] == b
        assert fallback[2] == state[2]
    yield from wait(2)


def topology():
    revision = baseline()
    with view():
        data = C.edit_object.data
        bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)
    assert check('coordinates only', order=FIRST) == revision
    with view():
        # Adding an unselected vertex leaves the original visible selection and history intact.
        data = C.edit_object.data
        bm = bmesh.from_edit_mesh(data)
        bm.verts.new((0., 1.75, 0.))
        bmesh.update_edit_mesh(data, loop_triangles=False, destructive=True)
    yield from wait(5)
    check('topology invalidation', selected=FIRST, history=FIRST)


def viewport():
    revision = baseline()
    with view():
        win, first, source_view = C.window, C.area, C.space_data
        other = next(a for a in win.screen.areas if a.type in {'DOPESHEET_EDITOR', 'PROPERTIES', 'OUTLINER'})
        assert first != other
        other.type = 'VIEW_3D'
    yield from wait(9)
    assert other.type == 'VIEW_3D'
    region = other.axismeld_active_view_region or next(r for r in other.regions if r.type == 'WINDOW')
    with C.temp_override(window=win, area=other, region=region):
        second = C.space_data
        obj = C.edit_object
        assert second != source_view
        assert not second.axismeld_pick_revision(obj) and not source_view.axismeld_pick_revision(obj)
        assert not picks.ordered_elements(C, obj, bmesh.from_edit_mesh(obj.data))
    with C.temp_override(window=win, area=first, region=first.axismeld_active_view_region or
                         next(r for r in first.regions if r.type == 'WINDOW')):
        assert C.space_data == source_view
        assert not second.axismeld_pick_revision(C.edit_object)
        assert sample('VERT')[1] == revision
    report['samples'].append(dict(case='viewport', source=revision, other=0, restored=revision))
    yield from wait(3)


def suite():
    global picks
    from axismeld import component_pick_order as picks

    names = [s.strip() for s in os.environ.get('AXISMELD_022_ORDER_CASES', ','.join(CASES)).split(',')]
    report['requested'] = names
    assert names and set(names) <= set(CASES) and len(set(names)) == len(names)
    assert '--enable-event-simulate' in sys.argv
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not C.window_manager.windows[0].workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)
    for name in names:
        report['current'] = name
        domain = name.upper() if name.upper() in DOMAINS else 'VERT'
        yield from seed(domain)
        if name.upper() in DOMAINS:
            yield from mouse_order(domain)
        else:
            cases = dict(batch=batch, constraint=constraint, mode=mode, undo=undo, history=history,
                         hud=hud, connect=connect, reorder=reorder, align=align,
                         topology=topology, viewport=viewport)
            yield from cases[name]()
        report['completed'].append(name)
        save()
        print('ORDER022_CASE_PASS', name, flush=True)
    print('AXISMELD_022_ORDER_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        report['failure'] = traceback.format_exc()
        try:
            with view():
                report['context'] = dict(mode=C.mode, edit_object=getattr(C.edit_object, 'name', None),
                                         operators=[op.bl_idname for op in C.window.modal_operators if op])
                if C.mode == 'EDIT_MESH':
                    active = tuple(C.tool_settings.mesh_select_mode)
                    if sum(active) == 1:
                        report['context']['sample'] = sample(DOMAINS[active.index(True)])[0]
        except Exception:
            report['context_error'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
