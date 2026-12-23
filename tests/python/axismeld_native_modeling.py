# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run selected native modeling paths together in a disposable Windows session."""
import argparse
from pathlib import Path
import os
import sys

CASES = ('components', 'shells', 'loft', 'direction', 'brushes', 'normal', 'weld', 'weld_select', 'transfer', 'fillet',
         'cleanup', 'seam', 'surface_seam', 'special', 'rename', 'recent', 'similar', 'tool_entry', 'edge_weld', 'curve_convert',
         'curve_span', 'weight_identity', 'connect', 'polygon', 'planar', 'planar_profiles', 'even')


def launch():
    from axismeld_monitor_runner import run_private, isolated_environment

    p = argparse.ArgumentParser()
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--only', choices=CASES, nargs='+', default=CASES)
    p.add_argument('--brush', nargs='+', help='Limit the native brushes case to historical brush test IDs')
    opt = p.parse_args()
    if opt.brush and 'brushes' not in opt.only:
        p.error('--brush requires the brushes case')
    root = opt.output.resolve()
    root.mkdir(parents=True)
    env = isolated_environment(root)
    env['AXISMELD_MODEL_CASES'] = ' '.join(dict.fromkeys(opt.only))
    env['AXISMELD_MODEL_BRUSHES'] = ' '.join(dict.fromkeys(opt.brush or ()))
    cmd = [str(opt.blender.resolve(strict=True)), '--factory-startup', '--offline-mode',
           '--disable-autoexec', '--enable-event-simulate', '--python-exit-code', '1',
           '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    status = run_private(cmd, env, log)
    data = log.read_text(encoding='utf8', errors='replace')
    for line in data.splitlines():
        if line.startswith(('MODEL_', 'NATIVE_COMPONENTS_', 'Error:', 'Traceback', 'AssertionError')):
            print(line)
    if (status['returncode'] or status['foreground'] or not status['samples'] or 'Traceback' in data or
            not data.rstrip().endswith('Blender quit') or 'MODEL_PASS '+env['AXISMELD_MODEL_CASES'] not in data.splitlines()):
        raise SystemExit('Check ' + str(log))


if 'bpy' not in sys.modules:
    if not __debug__:
        raise SystemExit('Assertions required')
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    launch()
    raise SystemExit

import bpy
import runpy
import traceback
from mathutils import Vector
from axismeld import modeling_adapter as adapter
sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_native_brush_fixture import activate, check_retirement

# Keep existing --brush selectors usable without dispatching old commands.
BRUSHES = {
    'sculpt.sculpt': 'Draw', 'sculpt.smooth': 'Smooth', 'sculpt.relax': 'Relax Slide',
    'sculpt.grab': 'Grab', 'sculpt.pinch': 'Pinch/Magnify', 'sculpt.flatten': 'Flatten/Contrast',
    'sculpt.foamy': 'Clay', 'sculpt.scrape': 'Scrape/Fill', 'sculpt.wax': 'Clay Strips',
    'sculpt.knife': 'Draw Sharp', 'sculpt.smear': 'Nudge', 'sculpt.bulge': 'Inflate/Deflate',
    'sculpt.freeze': 'Mask', 'sculpt.fill': 'Fill/Deepen',
}

assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and not bpy.data.filepath
ctx = bpy.context
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False


def select(*objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    ctx.view_layer.objects.active = objects[0]
    ctx.view_layer.update()


def run(key):
    assert adapter.available(ctx, key)[0], (key, adapter.available(ctx, key))
    result = adapter.run(ctx, key)
    assert result == {'FINISHED'}, (key, result)


def shells():
    mesh = bpy.data.meshes.new('Two triangles')
    mesh.from_pydata([(0, 0, z) for z in (0, 2)] + [(x, y, z) for z in (0, 2)
                      for x, y in [(1, 0), (0, 1)]], [], [(0, 2, 3), (1, 4, 5)])
    obj = bpy.data.objects.new('Shells', mesh)
    ctx.collection.objects.link(obj)
    select(obj)
    before = len(ctx.scene.objects)
    key = 'mesh.separate_shells'
    run(key)
    assert len(ctx.scene.objects) == before + 1
    assert len(ctx.selected_objects) == 2
    assert sorted(tuple(sorted(v.co.z for v in ob.data.vertices)) for ob in ctx.selected_objects) == [(0, 0, 0), (2, 2, 2)]
    assert not adapter.available(ctx, key)[0]


def loft():
    profiles = []
    original = []
    for z in (0, 2):
        data = bpy.data.curves.new('Profile', 'CURVE')
        data.dimensions = '3D'
        row = data.splines.new('NURBS')
        row.points.add(3)
        row.order_u, row.use_endpoint_u = 4, True
        for i, p in enumerate(row.points):
            p.co[:3] = (i, (0, 1, -1, 0)[i], 0)
            p.weight = (1, .8, .8, 1)[i]
        ob = bpy.data.objects.new('Profile', data)
        ctx.collection.objects.link(ob)
        ob.location.z = z
        profiles.append(ob)
        original.append(tuple((tuple(p.co[:3]), p.weight) for p in row.points))
    select(*profiles)
    expected = tuple((tuple(o.matrix_world @ Vector(p.co[:3])), p.weight) for o in profiles for p in o.data.splines[0].points)
    names = [o.name for o in profiles]
    key = 'surface.loft_linear'
    assert bpy.ops.ed.undo_push(message='Profiles') == {'FINISHED'}
    run(key)
    result = ctx.active_object
    assert result.type == 'SURFACE' and result.mode == 'OBJECT'
    surface, = result.data.splines
    assert (surface.point_count_u, surface.point_count_v, surface.order_v) == (4, 2, 2)
    assert tuple((tuple(p.co[:3]), p.weight) for p in surface.points) == expected
    assert all(tuple((tuple(p.co[:3]), p.weight) for p in o.data.splines[0].points) == snapshot
               for o, snapshot in zip(profiles, original))
    name = result.name
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert bpy.data.objects.get(name) is None and all(n in bpy.data.objects for n in names), 'loft undo'


def brushes():
    ob = bpy.data.objects['Cube']
    select(ob)
    from axismeld.hotbox_runtime import snapshot
    check_retirement()
    keys = os.environ.get('AXISMELD_MODEL_BRUSHES', '').split() or list(BRUSHES)
    assert keys and set(keys) <= BRUSHES.keys(), keys
    assert '"mesh.separate_shells"' in snapshot(ctx)
    assert bpy.ops.object.mode_set(mode='SCULPT') == {'FINISHED'}
    before = [tuple(v.co) for v in ob.data.vertices]
    try:
        for key in keys:
            activate(ctx, BRUSHES[key])
        tree = snapshot(ctx)
        assert 'maya.modeling.mesh_tools.sculpting_tools' not in tree
        assert all('"' + key + '"' not in tree for key in keys)
        print('MODEL_BRUSHES', *keys, flush=True)
        assert [tuple(v.co) for v in ob.data.vertices] == before
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')


def direction(win, area, region):
    bpy.ops.surface.primitive_nurbs_surface_surface_add()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.curve.select_all(action='SELECT')
    key = 'surface.choose_open_close'
    assert adapter.available(ctx, key)[0]
    assert adapter.run(ctx, key, invoke=False) == {'CANCELLED'}
    result = adapter.run(ctx, key)
    assert result in ({'INTERFACE'}, {'RUNNING_MODAL'}), result
    yield
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='ESC', value=value, x=region.x + region.width//2, y=region.y + region.height//2)
        yield
    spline = ctx.active_object.data.splines[0]
    assert not spline.use_cyclic_u and not spline.use_cyclic_v
    bpy.ops.object.mode_set(mode='OBJECT')


def _point_xyz(point, co):
    point.co = (*co, *point.co[3:])


def _edit_fixture(name, verts, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (20, 0, 0)
    ctx.collection.objects.link(obj)
    select(obj)
    ctx.tool_settings.mesh_select_mode = (True, False, False)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_all(action='DESELECT')
    return obj


def _press(win, where, key):
    for state in ('PRESS', 'RELEASE'):
        win.event_simulate(type=key, value=state, x=where[0], y=where[1])
        yield


def normal(win, area, region):
    import bmesh
    obj = _edit_fixture('Normals', [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)],
                        [(0, 1, 2), (1, 0, 3)])
    bm = bmesh.from_edit_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    vert = bm.verts[0]
    vert.select_set(True)
    bm.edges.get((vert, bm.verts[1])).smooth = False
    bmesh.update_edit_mesh(obj.data)
    key = 'normals.set_vector'
    assert adapter.available(ctx, key)[0], adapter.available(ctx, key)
    set_normal = bpy.ops.mesh.axismeld_set_vertex_normal
    ctx.tool_settings.normal_vector = (-.25, .5, .125)
    saved = tuple(ctx.tool_settings.normal_vector)
    assert adapter.run(ctx, key) in ({'RUNNING_MODAL'}, {'INTERFACE'})
    yield
    yield from _press(win, (region.x+region.width//2, region.y+region.height//2), 'ESC')
    assert set_normal(direction=(0, 0, 0)) == {'CANCELLED'}
    vert.link_faces[0].hide = True
    assert set_normal(direction=(1, 2, 3)) == {'CANCELLED'}
    vert.link_faces[0].hide = False
    assert obj.update_from_editmode()
    assert not obj.data.has_custom_normals
    before = [n.vector.copy() for n in obj.data.corner_normals]
    sharp = [e.use_edge_sharp for e in obj.data.edges]
    assert bpy.ops.ed.undo_push(message='Before Set Vertex Normal') == {'FINISHED'}
    assert set_normal('EXEC_DEFAULT', True, direction=(0, 3, 4)) == {'FINISHED'}
    assert tuple(ctx.tool_settings.normal_vector) == saved
    assert obj.update_from_editmode()
    mesh = obj.data
    assert mesh.has_custom_normals and [e.use_edge_sharp for e in mesh.edges] == sharp
    assert [v.index for v in mesh.vertices if v.select] == [0]
    assert len(before) == len(mesh.corner_normals) == 6
    for i, n in enumerate(mesh.corner_normals):
        expected = before[i] if mesh.loops[i].vertex_index else Vector((0, .6, .8))
        assert (n.vector - expected).length < .001, (i, tuple(n.vector), tuple(expected))
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert ctx.edit_object.update_from_editmode() and not ctx.edit_object.data.has_custom_normals
    bpy.ops.object.mode_set(mode='OBJECT')


def weld(win, area, region, *, blank_drag=False):
    import bmesh
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    preset = next(Path(p)/'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p)/'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    win.workspace['axismeld_maya_layout'] = 1
    yield
    points = [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)]
    obj = _edit_fixture('Weld', points, [(0, 1, 2, 3)])
    bm = bmesh.from_edit_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    marker = bm.verts.layers.int.new('point_id')
    for n, vert in enumerate(bm.verts):
        vert[marker] = 10 + n
    bm.verts[3].select_set(True)
    bmesh.update_edit_mesh(obj.data)
    key = 'tool.mesh_target_weld'
    view = ctx.space_data
    view.shading.type = 'SOLID'
    view.shading.show_xray = True
    assert not adapter.available(ctx, key)[0]
    view.shading.show_xray = False
    rv = view.region_3d
    rv.view_distance = 6
    rv.view_location = obj.location
    rv.view_rotation = (1, 0, 0, 0)
    rv.view_perspective = 'ORTHO'
    rv.update()
    area.tag_redraw()
    yield
    assert bpy.ops.ed.undo_push(message='Before Target Weld') == {'FINISHED'}
    run(key)
    yield
    tool_id = 'builtin.axismeld_target_weld'

    def active():
        return ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname

    def coord(point):
        local = location_3d_to_region_2d(region, rv, obj.matrix_world @ Vector(point))
        assert local and 0 < local.x < region.width and 0 < local.y < region.height
        return int(local.x)+region.x, int(local.y)+region.y

    def vertices():
        mesh = bmesh.from_edit_mesh(ctx.edit_object.data)
        layer = mesh.verts.layers.int.get('point_id')
        return {v[layer]: (tuple(v.co), v.select) for v in mesh.verts}

    assert active() == tool_id, active()
    keymap = ctx.window_manager.keyconfigs.user.keymaps['3D View Tool: Edit Mesh, Target Weld']
    bindings = [(k.idname, k.type, k.value) for k in keymap.keymap_items if k.active]
    assert bindings == [('mesh.axismeld_target_weld', 'LEFTMOUSE', 'CLICK_DRAG')], bindings
    a, b, c = map(coord, points[:3])
    empty = coord((0, 0, 0))
    before = vertices()
    assert len(before) == 4

    if blank_drag:
        tool = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH')
        state = ctx.tool_settings.workspace_tool_type, tool.idname_fallback
        assert state == ('FALLBACK', 'builtin.select_box'), state
        far = coord((-1.25, -1.25, 0))
        for typ, value, where in (('MOUSEMOVE', 'NOTHING', empty), ('LEFTMOUSE', 'PRESS', empty),
                                  ('MOUSEMOVE', 'NOTHING', a), ('MOUSEMOVE', 'NOTHING', far),
                                  ('LEFTMOUSE', 'RELEASE', far)):
            win.event_simulate(type=typ, value=value, x=where[0], y=where[1])
            yield
        result = vertices()
        assert result == {i: (point, i == 10) for i, (point, _) in before.items()}, result
        assert active() == tool_id
        bpy.ops.object.mode_set(mode='OBJECT')
        return

    def drag(end, abort=None):
        for typ, value, where in (('MOUSEMOVE', 'NOTHING', a), ('LEFTMOUSE', 'PRESS', a),
                                  ('MOUSEMOVE', 'NOTHING', empty), ('MOUSEMOVE', 'NOTHING', end)):
            win.event_simulate(type=typ, value=value, x=where[0], y=where[1])
            yield
        if abort:
            yield from _press(win, end, abort)
        win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=end[0], y=end[1])
        yield

    yield from drag(empty)
    assert vertices() == before, 'empty destination'
    yield from drag(c)
    assert vertices() == before, ('quad diagonal', vertices())
    yield from drag(b, 'Q')
    assert vertices() == before and active() != tool_id, ('handoff', active(), vertices())
    run(key)
    yield
    yield from drag(b)
    assert vertices() == {i: v for i, v in before.items() if i != 10}, ('weld', active(), vertices())
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert vertices() == before, 'undo'
    bpy.ops.object.mode_set(mode='OBJECT')


def weld_select(win, area, region):
    yield from weld(win, area, region, blank_drag=True)


def _confirm(win, region, key, cls, prop, value):
    return _popup(win, region, key, cls, lambda op: setattr(op, prop, value))


def transfer(win, area, region):
    from axismeld.transfer_attributes import MESH_OT_axismeld_transfer_attributes as op
    key = 'mesh.transfer_attributes'
    for domain, kind, prop in [('POINT', 'FLOAT_COLOR', 'color'), ('CORNER', 'BYTE_COLOR', 'color_srgb')]:
        def build(name, red, active):
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2), (0, 2, 3)])
            obj = bpy.data.objects.new(name, mesh)
            ctx.collection.objects.link(obj)
            for label in ('Ink', 'Keep'):
                attr = mesh.color_attributes.new(name=label, type=kind, domain=domain)
                for i, cell in enumerate(attr.data):
                    setattr(cell, prop, (red, i / 10, 0.5, 1))
            mesh.color_attributes.active_color_index = active
            mesh.color_attributes.render_color_index = active
            return obj

        def read(obj):
            return {attr.name: [tuple(getattr(c, prop)) for c in attr.data] for attr in obj.data.color_attributes}

        src, dst = build('Source', .75, 0), build('Destination', .25, 1)
        select(src, dst)
        name = dst.name
        src_before, dst_before = read(src), read(dst)
        assert adapter.run(ctx, key, invoke=False) == {'CANCELLED'}
        assert bpy.ops.ed.undo_push(message='Before Transfer') == {'FINISHED'}
        yield from _confirm(win, region, key, op, 'confirm_color', True)
        assert read(src) == src_before
        assert read(dst) == dict(dst_before, Ink=src_before['Ink']), (kind, read(dst)['Ink'][0])
        assert dst.data.color_attributes.active_color_name == 'Keep'
        assert dst.data.color_attributes.default_color_name == 'Keep'
        assert bpy.ops.ed.undo() == {'FINISHED'}
        assert read(bpy.data.objects[name]) == dst_before
        yield


def fillet(win, area, region):
    from axismeld.curve_fillet import CURVE_OT_axismeld_curve_fillet_segments as op
    key = 'curve.fillet_segments'

    def build(name, end):
        data = bpy.data.curves.new(name, 'CURVE')
        data.dimensions = '3D'
        row = data.splines.new('POLY')
        row.points.add(1)
        _point_xyz(row.points[0], (0, 0, 0))
        _point_xyz(row.points[1], end)
        obj = bpy.data.objects.new(name, data)
        obj.location = (1, 2, 3)
        ctx.collection.objects.link(obj)
        return obj

    def counts():
        return len(bpy.data.node_groups), len(bpy.data.curves), len(bpy.data.objects)

    a, b = build('Line X', (1, 0, 0)), build('Line Y', (0, 1, 0))
    def originals():
        return tuple((tuple(p.co[:3]), p.weight) for obj in (a, b) for p in obj.data.splines[0].points)
    initial = originals()
    select(a, b)
    before = counts()
    assert adapter.available(ctx, key)[0], adapter.available(ctx, key)
    assert bpy.ops.curve.axismeld_curve_fillet_segments(radius=2) == {'CANCELLED'}
    assert counts() == before and ctx.active_object == a
    assert bpy.ops.ed.undo_push(message='Before Fillet') == {'FINISHED'}
    yield from _confirm(win, region, key, op, 'radius', .25)
    arc = ctx.active_object
    assert arc not in (a, b) and tuple(arc.location) == (1, 2, 3) and not arc.modifiers, arc
    assert counts() == (before[0], before[1]+1, before[2]+1)
    points = arc.data.splines[0].bezier_points
    assert len(points) == 2
    for i, axis in enumerate((Vector((1, 0, 0)), Vector((0, 1, 0)))):
        co = points[i].co
        handle = points[i].handle_left if i else points[i].handle_right
        assert (co - axis*.25).length < 1e-5 and (co-handle).normalized().dot(axis) > .9999, (co, handle)
        assert tuple((a, b)[i].data.splines[0].points[1].co[:3]) == tuple(axis)
    assert originals() == initial
    assert bpy.ops.ed.undo() == {'FINISHED'} and counts() == before


def cleanup(win, area, region):
    import bmesh
    from axismeld.cleanup_selection import MESH_OT_axismeld_cleanup_selection
    obj = _edit_fixture('Polygon Checks',
                        [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
                         (2, 0, 0), (2.5, .5, 0), (2, 1, 0)],
                        [(0, 1, 2, 3), (1, 4, 5, 6, 2)])
    bpy.ops.mesh.select_mode(type='FACE')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bm.faces[0].select_set(True)
    bmesh.update_edit_mesh(obj.data, destructive=False)

    def selected():
        current = bmesh.from_edit_mesh(ctx.edit_object.data)
        assert (len(current.verts), len(current.edges), len(current.faces)) == (7, 8, 2)
        return [len(f.verts) for f in current.faces if f.select]

    assert bpy.ops.mesh.axismeld_cleanup_selection(issue='LOOSE') == {'CANCELLED'}
    assert selected() == [4]
    assert bpy.ops.ed.undo_push(message='Before Problem Selection') == {'FINISHED'}
    yield from _confirm(win, region, 'mesh.cleanup_selection', MESH_OT_axismeld_cleanup_selection, 'issue', 'NGON')
    assert selected() == [5], selected()
    assert bpy.ops.ed.undo() == {'FINISHED'} and selected() == [4]
    bpy.ops.object.mode_set(mode='OBJECT')


def surface_seam():
    key = 'surface.move_seam'
    for axis in ('u', 'v'):
        assert bpy.ops.surface.primitive_nurbs_surface_surface_add() == {'FINISHED'}
        spline = ctx.active_object.data.splines[0]
        u, v = spline.point_count_u, spline.point_count_v
        assert min(u, v) >= 3
        setattr(spline, 'use_endpoint_' + axis, False)
        setattr(spline, 'use_bezier_' + axis, False)
        setattr(spline, 'use_cyclic_' + axis, True)
        for i, p in enumerate(spline.points):
            p.weight = 1.0 + i / 32
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.curve.select_all(action='DESELECT')
        points = ctx.edit_object.data.splines[0].points
        indices = list(range(1, u*v, u) if axis == 'u' else range(2*u, 3*u))
        points[indices[0]].select = True
        assert not adapter.available(ctx, key)[0]
        for i in indices[1:]:
            points[i].select = True

        def snapshot():
            patch, = ctx.edit_object.data.splines
            assert (patch.use_cyclic_u, patch.use_cyclic_v) == (axis == 'u', axis == 'v')
            return [(tuple(p.co), p.weight, p.select) for p in patch.points]

        before = snapshot()
        after = [before[y*u + (x+1) % u if axis == 'u' else ((y+2) % v)*u + x]
                 for y in range(v) for x in range(u)]
        assert bpy.ops.ed.undo_push(message='Before Surface Seam') == {'FINISHED'}
        run(key)
        assert snapshot() == after and not adapter.available(ctx, key)[0]
        assert bpy.ops.ed.undo() == {'FINISHED'} and snapshot() == before
        assert bpy.ops.ed.redo() == {'FINISHED'} and snapshot() == after
        bpy.ops.object.mode_set(mode='OBJECT')


def seam():
    key = 'curve.move_seam'
    for kind in ('POLY', 'BEZIER'):
        data = bpy.data.curves.new('Check Seam', 'CURVE')
        data.dimensions = '3D'
        data.use_path = False
        obj = bpy.data.objects.new('Check Seam', data)
        ctx.collection.objects.link(obj)
        select(obj)
        ring = data.splines.new(kind)
        bez = kind == 'BEZIER'

        def points(spline):
            return spline.bezier_points if bez else spline.points

        points(ring).add(3)
        for i, p in enumerate(points(ring)):
            if bez:
                p.handle_left_type = p.handle_right_type = 'FREE'
                p.co = (i, i*i, 0)
                p.handle_left = (i-.3, i*i, -.25)
                p.handle_right = (i+.4, i*i, .125)
            else:
                _point_xyz(p, (i, i*i, 0))
            p.tilt, p.radius = i*.125, 1+i*.5
        ring.use_cyclic_u = True
        other = data.splines.new('POLY')
        other.points.add(1)
        _point_xyz(other.points[0], (8, 0, 0))
        _point_xyz(other.points[1], (9, 0, 0))
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.curve.select_all(action='DESELECT')

        def snapshot():
            a, b = ctx.edit_object.data.splines
            assert a.use_cyclic_u and not b.use_cyclic_u and [p.co.x for p in b.points] == [8., 9.]
            return [(tuple(p.co), p.tilt, p.radius,
                     (tuple(p.handle_left), tuple(p.handle_right), p.select_control_point)
                     if bez else p.select) for p in points(a)]

        anchor = points(ctx.edit_object.data.splines[0])[2]
        if bez:
            anchor.select_control_point = True
        else:
            anchor.select = True
        before = snapshot()
        assert data.offset == 0.0
        data.offset = .125
        assert not adapter.available(ctx, key)[0] and snapshot() == before
        data.offset = 0.0
        if not bez:
            other_obj = bpy.data.objects.new('External Reference', None)
            ctx.collection.objects.link(other_obj)
            variable = other_obj.driver_add('location', 0).driver.variables.new()
            variable.targets[0].id = obj
            variable.targets[0].data_path = 'data.splines[0].points[0].co[0]'
            assert adapter.run(ctx, key) == {'CANCELLED'} and snapshot() == before
            other_obj.animation_data_clear()
        assert bpy.ops.ed.undo_push(message='Before Seam') == {'FINISHED'}
        run(key)
        assert snapshot() == before[2:] + before[:2], (kind, before, snapshot())
        assert not adapter.available(ctx, key)[0]
        assert bpy.ops.ed.undo() == {'FINISHED'} and snapshot() == before
        assert bpy.ops.ed.redo() == {'FINISHED'} and snapshot() == before[2:] + before[:2]
        bpy.ops.object.mode_set(mode='OBJECT')


def _popup(win, region, key, cls, configure, *, accept=True):
    opened = []
    invoke = cls.invoke

    def capture(op, context, event):
        opened.append(op)
        return invoke(op, context, event)

    cls.invoke = capture
    try:
        assert adapter.available(ctx, key)[0], (key, adapter.available(ctx, key))
        result = adapter.run(ctx, key)
        assert result in ({'INTERFACE'}, {'RUNNING_MODAL'}) and len(opened) == 1, (key, result)
        yield
        configure(opened[0])
        yield
        yield from _press(win, (region.x+region.width//2, region.y+region.height//2), 'RET' if accept else 'ESC')
    finally:
        cls.invoke = invoke


def special(win, area, region):
    from axismeld import duplicate_special as special
    from axismeld import hotbox_runtime
    op = bpy.ops.object.axismeld_m3_duplicate_special
    bpy.ops.mesh.primitive_cube_add(location=(3, 2, 1))
    original = ctx.object.name
    before = (len(bpy.data.objects), len(bpy.data.meshes))
    base = 'edit.duplicate_special'

    def configure(dialog):
        assert dialog.geometry == 'COPY' and dialog.count == 1
        dialog.count = 3
        dialog.offset = (2, 0, 0)
        dialog.factor = (-1, 2, 1)
        dialog.rotation = (0, 0, .5)

    def counts():
        return len(bpy.data.objects), len(bpy.data.meshes)

    def verify():
        assert counts() == (before[0]+3, before[1]+3), counts()
        assert len(ctx.selected_objects) == 1 and ctx.object.data != bpy.data.objects[original].data
        assert tuple(ctx.object.location) == (9., 2., 1.)
        assert tuple(ctx.object.scale) == (-1., 8., 1.) and abs(ctx.object.rotation_euler.z - 1.5) < 1e-5

    assert bpy.ops.ed.undo_push(message='Source') == {'FINISHED'}
    yield from _popup(win, region, base+'.options', special.OBJECT_OT_axismeld_m3_duplicate_special, configure)
    verify()
    assert bpy.ops.ed.undo() == {'FINISHED'} and counts() == before and ctx.object.name == original
    assert hotbox_runtime.dispatch(ctx, base) == {'FINISHED'}
    verify()
    assert bpy.ops.ed.undo() == {'FINISHED'} and counts() == before
    assert op('EXEC_DEFAULT', True, geometry='INSTANCE', count=3) == {'FINISHED'}
    assert counts() == (before[0]+3, before[1]) and ctx.object.data == bpy.data.objects[original].data
    assert bpy.ops.ed.undo() == {'FINISHED'} and counts() == before
    previous = special._last
    assert op(factor=(0, 1, 1)) == {'CANCELLED'}
    publish = special._publish

    def stop(*_):
        raise RuntimeError('Injected pre-publication failure')

    try:
        special._publish = stop
        assert op(count=3) == {'CANCELLED'}
    finally:
        special._publish = publish
    assert counts() == before and ctx.object.name == original and tuple(ctx.selected_objects) == (ctx.object,)
    assert special._last == previous and base not in hotbox_runtime.recent.items()


def rename(win, area, region):
    from bl_operators.wm import WM_OT_batch_rename
    bpy.ops.mesh.primitive_cube_add()
    ctx.object.name = 'BX_Unselected'
    bpy.ops.mesh.primitive_cube_add()
    ctx.object.name = 'BX_Target'
    key = 'modify.search_replace_names'

    def set_rule(op):
        assert (op.data_type, op.data_source, len(op.actions)) == ('OBJECT', 'SELECT', 1)
        action = op.actions[0]
        assert action.type == 'REPLACE' and not action.replace_src and not action.replace_dst
        action.replace_src, action.replace_dst = 'BX_', 'Done_'

    assert adapter.run(ctx, key, invoke=False) == {'CANCELLED'}
    assert bpy.ops.ed.undo_push(message='Before Rename') == {'FINISHED'}
    yield from _popup(win, region, key, WM_OT_batch_rename, set_rule)
    assert ctx.object.name == 'Done_Target' and 'BX_Unselected' in bpy.data.objects, ctx.object.name
    assert bpy.ops.ed.undo() == {'FINISHED'} and ctx.object.name == 'BX_Target'


def recent(win, area, region):
    import json
    from axismeld import hotbox_runtime as runtime, menubar_runtime as menu
    from bl_ui import space_axismeld_menubar as bar
    pos = region.x+region.width//2, region.y+region.height//2
    token = menu.source_token(ctx)
    assert bar.AXISMELD_MT_recent_commands.poll(ctx)
    assert runtime.dispatch(ctx, 'selection.select_all') == {'FINISHED'}
    assert runtime.dispatch(ctx, 'selection.clear') == {'FINISHED'}
    assert not ctx.selected_objects
    assert bpy.ops.wm.axismeld_recent_command(slot=0, command='selection.select_all', token=token) == {'CANCELLED'}

    def rows(nodes):
        for node in nodes:
            yield node
            yield from rows(node['children'])

    tree = {n['id']: n for n in rows(json.loads(runtime.snapshot(ctx))['menus'])}
    for name in ('center.recent', 'maya.common.edit.recent_commands_list'):
        assert [n['command'] for n in tree[name]['children']][:2] == ['selection.clear', 'selection.select_all']
    assert bpy.ops.wm.axismeld_recent_command(slot=1, command='selection.select_all', token=token) == {'FINISHED'}
    assert ctx.selected_objects and runtime.recent.items()[0] == 'selection.select_all'
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=pos[0], y=pos[1])
    yield
    bpy.ops.wm.call_menu('INVOKE_DEFAULT', name='AXISMELD_MT_recent_commands')
    yield
    yield from _press(win, pos, 'ESC')
    assert ctx.selected_objects


def similar(win, area, region):
    import bmesh
    from axismeld import hotbox_runtime as runtime
    key = 'selection.similar'
    pos = region.x+region.width//2, region.y+region.height//2
    bpy.ops.mesh.primitive_cube_add()
    # The first native face criterion is Material. Empty slots are deliberately ignored.
    for name in ('Body', 'Cap'):
        ctx.object.data.materials.append(bpy.data.materials.new(name))
    ctx.object.data.polygons[5].material_index = 1
    origin = ctx.object.name
    bpy.ops.mesh.primitive_plane_add(location=(3, 0, 0))
    reference = ctx.object.name
    assert {obj.name for obj in ctx.selected_objects} == {reference}
    assert adapter.available(ctx, key)[0]
    assert bpy.ops.ed.undo_push(message='Before Object Similar') == {'FINISHED'}
    assert runtime.dispatch(ctx, key) == {'FINISHED'}
    assert origin in {obj.name for obj in ctx.selected_objects}
    assert ctx.object.name == reference and all(obj.type == 'MESH' for obj in ctx.selected_objects)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert {obj.name for obj in ctx.selected_objects} == {reference} and ctx.object.name == reference
    ctx.object.select_set(False)
    ctx.view_layer.objects.active = bpy.data.objects[origin]
    ctx.object.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    assert not adapter.available(ctx, key)[0]
    bm = bmesh.from_edit_mesh(ctx.object.data)
    bm.faces.ensure_lookup_table()
    bm.faces[1].select_set(True)
    bmesh.update_edit_mesh(ctx.object.data, destructive=False)
    assert adapter.run(ctx, key, invoke=False) == {'CANCELLED'}
    assert bpy.ops.ed.undo_push(message='Before Similar') == {'FINISHED'}
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=pos[0], y=pos[1])
    yield
    result = runtime.dispatch(ctx, key)
    assert 'CANCELLED' not in result, result
    yield
    yield from _press(win, pos, 'HOME')
    yield from _press(win, pos, 'RET')
    selected = [f.index for f in bmesh.from_edit_mesh(ctx.object.data).faces if f.select]
    assert selected == list(range(5)), (selected, result)
    assert key not in runtime.recent.items()
    assert bpy.ops.ed.undo() == {'FINISHED'} and ctx.object.data.total_face_sel == 1
    bpy.ops.object.mode_set(mode='OBJECT')


def tool_entry(win, area, region):
    import bmesh
    from axismeld import object_modeling_ops as routing
    if ctx.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add(location=(20, 0, 0))
    obj = ctx.active_object
    ctx.tool_settings.mesh_select_mode = (True, False, False)
    ctx.space_data.shading.type = 'SOLID'
    ctx.space_data.shading.show_xray = False
    yield
    run('tool.mesh_knife')
    assert ctx.mode == 'EDIT_MESH' and routing._tool(ctx, 'EDIT_MESH') == 'builtin.knife'
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    key = 'tool.mesh_target_weld'
    tool = 'builtin.axismeld_target_weld'
    run(key)
    assert ctx.mode == 'EDIT_MESH' and routing._tool(ctx, 'EDIT_MESH') == tool
    routing._set_tool(ctx, 'builtin.select_box')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bm.faces.active = bm.faces[1]
    bm.faces.active.select_set(True)
    bm.select_history.add(bm.faces.active)
    bmesh.update_edit_mesh(obj.data)
    state = routing._selection(obj.data)
    original = routing._set_tool

    def reject(context, ident):
        original(context, ident)
        if ident == tool:
            raise RuntimeError('Test after active slot changed')

    try:
        routing._set_tool = reject
        assert adapter.run(ctx, key) == {'CANCELLED'}
    finally:
        routing._set_tool = original
    assert tuple(ctx.tool_settings.mesh_select_mode) == (False, False, True)
    assert routing._tool(ctx, 'EDIT_MESH') == 'builtin.select_box'
    assert routing._selection(obj.data) == state
    run(key)
    assert tuple(ctx.tool_settings.mesh_select_mode) == (True, False, False)
    assert routing._tool(ctx, 'EDIT_MESH') == tool
    assert len(bmesh.from_edit_mesh(obj.data).verts) == 8
    bpy.ops.object.mode_set(mode='OBJECT')


def edge_weld(win, area, region):
    import bmesh
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    points = [(x, y, 0) for a, b in ((-2, -0.5), (0.5, 2))
              for x, y in ((a, -1), (b, -1), (b, 1), (a, 1))]
    obj = _edit_fixture('WeldEdges', points, [(0, 1, 2, 3), (4, 5, 6, 7)])
    obj.location = (40, 0, 0)
    bpy.ops.mesh.select_mode(type='EDGE')
    bm = bmesh.from_edit_mesh(obj.data)
    for edge in bm.edges:
        if all(abs(v.co.x) == 0.5 for v in edge.verts):
            edge.select_set(True)
    bmesh.update_edit_mesh(obj.data)
    view = ctx.space_data
    view.shading.type = 'SOLID'
    view.shading.show_xray = False
    rv = view.region_3d
    rv.view_distance = 7
    rv.view_location = obj.location
    rv.view_rotation = (1, 0, 0, 0)
    rv.view_perspective = 'ORTHO'
    rv.update()
    area.tag_redraw()
    yield

    def check(x=None):
        mesh = bmesh.from_edit_mesh(ctx.edit_object.data)
        topology = len(mesh.verts), len(mesh.edges), len(mesh.faces)
        if x is None:
            assert topology == (8, 8, 2) and sorted(tuple(v.co) for v in mesh.verts) == sorted(points)
            return
        assert topology == (6, 7, 2), topology
        seams = [e for e in mesh.edges if e.is_manifold]
        assert len(seams) == 1 and all(v.co.x == x for v in seams[0].verts)
        assert all(f.normal.z > 0.99 for f in mesh.faces)

    assert bpy.ops.ed.undo_push(message='Two borders') == {'FINISHED'}
    run('mesh.merge_border_edges')
    check(0)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    check()
    run('tool.mesh_target_weld')
    assert tuple(ctx.tool_settings.mesh_select_mode) == (False, True, False)
    yield

    def coord(x):
        point = ctx.edit_object.matrix_world @ Vector((x, 0, 0))
        local = location_3d_to_region_2d(region, ctx.space_data.region_3d, point)
        assert local and 0 < local.x < region.width and 0 < local.y < region.height
        return int(local.x)+region.x, int(local.y)+region.y

    a, middle, b = map(coord, (-0.5, 0, 0.5))

    def selected_edges():
        mesh = bmesh.from_edit_mesh(ctx.edit_object.data)
        return sorted(tuple(sorted(v.co.x for v in e.verts)) for e in mesh.edges if e.select)

    def drag():
        for typ, value, where in (('MOUSEMOVE', 'NOTHING', a), ('LEFTMOUSE', 'PRESS', a),
                                  ('MOUSEMOVE', 'NOTHING', middle), ('MOUSEMOVE', 'NOTHING', b)):
            win.event_simulate(type=typ, value=value, x=where[0], y=where[1])
            yield
        operators = [op.bl_idname for op in win.modal_operators]
        tool = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname
        print('MODEL_EDGE_DRAG', a, b, selected_edges(), tool, operators, flush=True)
        assert tool == 'builtin.axismeld_target_weld' and 'MESH_OT_axismeld_target_weld' in operators
        win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=b[0], y=b[1])
        yield

    # Undo restored both edges for Merge Borders. A selected source chain
    # must not weld to its own selection or silently downgrade to one edge.
    both = [(-0.5, -0.5), (0.5, 0.5)]
    assert selected_edges() == both, selected_edges()
    yield from drag()
    check()
    assert selected_edges() == both, selected_edges()

    # The single-edge workflow needs an unselected target.
    bm = bmesh.from_edit_mesh(ctx.edit_object.data)
    for edge in bm.edges:
        if edge.select and all(v.co.x == 0.5 for v in edge.verts):
            edge.select_set(False)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ctx.edit_object.data, loop_triangles=False, destructive=False)
    assert selected_edges() == both[:1], selected_edges()
    yield
    yield from drag()
    check(0.5)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    check()
    bpy.ops.object.mode_set(mode='OBJECT')


def curve_convert(win, area, region):
    curve = bpy.data.curves.new('Triple', 'CURVE')
    curve.dimensions = '3D'
    curve.use_path = False
    obj = bpy.data.objects.new('Triple', curve)
    ctx.collection.objects.link(obj)
    select(obj)
    row = curve.splines.new('BEZIER')
    row.bezier_points.add(2)

    def handles(spline):
        return [tuple(v) for p in spline.bezier_points for v in (p.handle_left, p.co, p.handle_right)]

    for i, point in enumerate(row.bezier_points):
        point.handle_left_type = point.handle_right_type = 'FREE'
        point.co = (2*i, i % 2, i)
        point.handle_left = (2*i-0.5, 0.25, i-0.25)
        point.handle_right = (2*i+0.5, -0.5, i+0.5)
        point.radius = 1
    original = handles(row)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.curve.select_all(action='SELECT')
    yield
    row = ctx.edit_object.data.splines[0]
    row.bezier_points[0].select_left_handle = False
    assert not adapter.available(ctx, 'curve.bezier_to_nurbs')[0]
    row.bezier_points[0].select_left_handle = True
    row.bezier_points[1].hide = True
    assert not adapter.available(ctx, 'curve.bezier_to_nurbs')[0]
    row.bezier_points[1].hide = False
    bpy.ops.curve.select_all(action='SELECT')
    run('curve.bezier_to_nurbs')
    row = ctx.edit_object.data.splines[0]
    assert row.type == 'NURBS' and row.order_u == 4 and row.use_bezier_u
    assert [tuple(p.co[:3]) for p in row.points] == original
    row.use_endpoint_u = True
    assert not adapter.available(ctx, 'curve.nurbs_to_bezier')[0]
    row.use_endpoint_u = False
    row.points[1].weight = 0.75
    assert not adapter.available(ctx, 'curve.nurbs_to_bezier')[0]
    row.points[1].weight = 1.0
    assert bpy.ops.ed.undo_push(message='Triple controls') == {'FINISHED'}
    run('curve.nurbs_to_bezier')
    row = ctx.edit_object.data.splines[0]
    assert row.type == 'BEZIER' and handles(row) == original
    assert all(p.handle_left_type == p.handle_right_type == 'FREE' and p.select_control_point
               and p.select_left_handle and p.select_right_handle for p in row.bezier_points)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert ctx.edit_object.data.splines[0].type == 'NURBS'
    bpy.ops.object.mode_set(mode='OBJECT')


def weight_identity(win, area, region):
    from types import SimpleNamespace as NS
    from axismeld import curve_smoothing, cluster_curve, point_on_curve, modeling_shapes_ops

    data = bpy.data.curves.new('Weight identity', 'CURVE')
    data.dimensions = '3D'
    row = data.splines.new('NURBS')
    row.points.add(3)
    row.use_endpoint_u = True
    for i, point in enumerate(row.points):
        _point_xyz(point, (i, i % 2, 0))
        point.weight = 1.
    obj = bpy.data.objects.new('Weight identity', data)
    ctx.collection.objects.link(obj)
    select(obj)
    yield
    assert cluster_curve._curve(ctx) == obj
    start = point_on_curve._identity(ctx, obj)
    fit = modeling_shapes_ops._fit_target(ctx)
    hooks = cluster_curve._state(ctx, obj)
    row.points[1].weight = .25
    assert hooks and cluster_curve._state(ctx, obj) != hooks
    assert fit and modeling_shapes_ops._fit_target(ctx) != fit
    row.points[0].weight = .5
    assert start and point_on_curve._identity(ctx, obj) != start
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.curve.select_all(action='SELECT')
    yield
    span = curve_smoothing._span(ctx, False)
    saved = curve_smoothing._snapshot(ctx, span)
    span[0][1].weight = .75
    assert curve_smoothing._snapshot(ctx, span) != saved
    # Separate weights even when the host exposes only XYZ.
    points = [NS(co=tuple(point.co[:3]), weight=point.weight) for point in span[0]]
    xyz = points, 0, len(points)
    saved = curve_smoothing._snapshot(ctx, xyz)
    points[1].weight = .125
    assert curve_smoothing._snapshot(ctx, xyz) != saved
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def curve_span(win, area, region):
    for key, coords, expected in (
        ('curve.smooth_span', [(0, 0, 0), (1, 1, 0), (2, 0, 0)], [(0, 0, 0), (1, .01024, 0), (2, 0, 0)]),
        ('curve.straighten', [(0, 0, 0), (2, 0, 0), (2, 3, 0), (2, 3, 4)],
         [(0, 0, 0), (2, 0, 0), (5, 0, 0), (9, 0, 0)]),
    ):
        curve = bpy.data.curves.new('Control span', 'CURVE')
        curve.dimensions = '3D'
        row = curve.splines.new('NURBS')
        row.points.add(len(coords)-1)
        weights = [.5 + i * .25 for i in range(len(coords))]
        for point, co, weight in zip(row.points, coords, weights):
            _point_xyz(point, co)
            point.weight = weight
        obj = bpy.data.objects.new('Control span', curve)
        ctx.collection.objects.link(obj)
        select(obj)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.curve.select_all(action='SELECT')
        yield
        points = ctx.edit_object.data.splines[0].points
        points[-1].select = False
        assert not adapter.available(ctx, key)[0]
        points[-1].select = True
        assert bpy.ops.ed.undo_push(message='Original span') == {'FINISHED'}
        run(key)
        points = ctx.edit_object.data.splines[0].points
        assert [p.weight for p in points] == weights
        assert all((p.co.xyz - Vector(x)).length < 1e-5 for p, x in zip(points, expected)), [p.co[:] for p in points]
        assert bpy.ops.ed.undo() == {'FINISHED'}
        assert [p.co[:3] for p in ctx.edit_object.data.splines[0].points] == coords
        assert adapter.available(ctx, 'curve.smooth')[0]
        bpy.ops.object.mode_set(mode='OBJECT')
        yield


def connect(win, area, region):
    import bmesh
    from axismeld.connect_edges import MESH_OT_axismeld_connect_edges as op, _strip
    obj = _edit_fixture('Connect', [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0)], [(0, 1, 2, 3)])
    bpy.ops.mesh.select_mode(type='EDGE')

    def dimensions():
        bm = bmesh.from_edit_mesh(ctx.edit_object.data)
        return len(bm.verts), len(bm.edges), len(bm.faces)

    def choose(adjacent=False):
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(obj.data)
        for e in bm.edges:
            a, b = (v.co for v in e.verts)
            selected = (a.x == b.x == 0 or a.y == b.y == 0) if adjacent else a.x == b.x
            if selected:
                e.select_set(True)
        bmesh.update_edit_mesh(obj.data)

    choose(True)
    assert _strip(ctx) is None
    choose()
    yield
    assert _strip(ctx) is not None
    assert bpy.ops.ed.undo_push(message='Opposite edges') == {'FINISHED'}
    yield from _confirm(win, region, 'mesh.connect_edges', op, 'cuts', 2)
    assert dimensions() == (8, 10, 3), dimensions()
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert dimensions() == (4, 4, 1), dimensions()
    bpy.ops.object.mode_set(mode='OBJECT')


def polygon(win, area, region):
    from axismeld import hotbox_runtime
    bpy.ops.object.select_all(action='DESELECT')
    ctx.view_layer.objects.active = None
    ctx.scene.cursor.location = (0, 0, 0)
    x, y = region.x + region.width//2, region.y + region.height//2
    a, b, c, d = (x-140, y-95), (x+140, y-95), (x+140, y+95), (x-140, y+95)

    def counts():
        return len(bpy.data.objects), len(bpy.data.meshes)

    def draw(points, key):
        result = hotbox_runtime.dispatch(ctx, 'mesh.create_polygon')
        assert result == {'RUNNING_MODAL'}, result
        yield
        for pixel in points:
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=pixel[0], y=pixel[1])
            yield
            yield from _press(win, pixel, 'LEFTMOUSE')
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield
        yield from _press(win, (x, y), key)
        yield

    def tool():
        return ctx.workspace.tools.from_space_view3d_mode('OBJECT').idname

    before = counts()
    assert bpy.ops.ed.undo_push(message='No polygon') == {'FINISHED'}
    yield from draw((a, b, c), 'ESC')
    assert counts() == before, ('cancel', counts())
    yield from draw((a, c, b, d), 'RET')
    assert counts() == before, ('self-intersection', counts())
    yield from draw((a, b, c, d), 'RET')
    assert counts() == tuple(x+1 for x in before), ('four clicks', counts(), before)
    mesh = ctx.object.data
    assert (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)) == (4, 4, 1)
    assert bpy.ops.ed.undo() == {'FINISHED'} and counts() == before
    yield
    key = 'Q' if tool() == 'builtin.move' else 'W'
    yield from draw((a, b, c), key)
    assert counts() == tuple(x+1 for x in before), ('tool handoff', counts(), before)
    assert len(ctx.object.data.vertices) == 3 and len(ctx.object.data.polygons) == 1
    assert (tool() == 'builtin.move') == (key == 'W'), (key, tool())
    assert bpy.ops.ed.undo() == {'FINISHED'} and counts() == before


def planar(win, area, region):
    key = 'surface.planar_polygon'

    def counts():
        return (len(bpy.data.curves), len(bpy.data.meshes), len(bpy.data.objects))

    def outline(name, points, closed=True):
        data = bpy.data.curves.new(name, 'CURVE')
        data.dimensions = '3D'
        row = data.splines.new('POLY')
        row.points.add(len(points)-1)
        for p, v in zip(row.points, points):
            _point_xyz(p, v)
        row.use_cyclic_u = closed
        obj = bpy.data.objects.new(name, data)
        ctx.collection.objects.link(obj)
        select(obj)
        return obj

    profile = [(0, 0, 0), (4, 0, 0), (4, 3, 0), (2, 1, 0), (0, 3, 0)]
    source = outline('Concave', profile, False)
    assert not adapter.available(ctx, key)[0]
    source.data.splines[0].use_cyclic_u = True
    source.data.dimensions = '2D'
    source.data.fill_mode = 'BOTH'
    source.rotation_euler = (.3, -.4, .2)
    source.scale = (-2, .5, 1)
    source.location = (2, 3, 7)
    ctx.view_layer.update()
    yield
    before = counts()
    world = [source.matrix_world @ Vector(co) for co in profile]
    assert bpy.ops.ed.undo_push(message='Before planar') == {'FINISHED'}
    run(key)
    new = ctx.active_object
    assert new.type == 'MESH' and set(ctx.selected_objects) == {new}
    assert counts() == (before[0], before[1]+1, before[2]+1), counts()
    assert len(new.data.vertices) == 5 and len(new.data.polygons) == 3
    assert abs(sum(p.area for p in new.data.polygons)-8) < 1e-4
    assert all((new.matrix_world @ p.co - v).length < 1e-5 for p, v in zip(new.data.vertices, world))
    assert source.data.fill_mode == 'BOTH' and source.data.splines[0].use_cyclic_u
    assert [p.co[:3] for p in source.data.splines[0].points] == profile
    assert bpy.ops.ed.undo() == {'FINISHED'}
    yield
    assert counts() == before and ctx.object.type == 'CURVE' and ctx.object.select_get()
    for name, points in [('Bent', profile[:3] + [(2, 1, 1), profile[-1]]),
                         ('Crossing', [profile[i] for i in (0, 2, 4, 1)])]:
        src = outline(name, points)
        yield
        before = counts()
        assert adapter.run(ctx, key) == {'CANCELLED'}
        assert before == counts() and ctx.object == src and set(ctx.selected_objects) == {src}


def planar_profiles(win, area, region):
    for add in (bpy.ops.curve.primitive_nurbs_circle_add, bpy.ops.curve.primitive_bezier_circle_add):
        assert add(enter_editmode=False) == {'FINISHED'}
        source = ctx.object
        row = source.data.splines[0]
        row.resolution_u = 6
        if row.type == 'NURBS':
            row.points[0].weight = 1.25
        original = [(p.co[:3], p.weight) for p in row.points]
        controls = len(row.bezier_points) + len(row.points)
        yield
        run('surface.planar_polygon')
        mesh = ctx.object.data
        assert len(mesh.vertices) > controls and len(mesh.polygons) == len(mesh.vertices) - 2
        assert [(p.co[:3], p.weight) for p in source.data.splines[0].points] == original
        assert source.data.splines[0].use_cyclic_u
        assert all(len(p.vertices) == 3 and p.area > 0 for p in mesh.polygons)
        print('PLANAR_PROFILE_OK', row.type, controls, len(mesh.vertices), flush=True)


def even(win, area, region):
    key = 'curve.even_anchor_tangents'
    for kind, source_left, lh, rh, goal in (
        ('FREE', False, (0, -2, 0), (3, 4, 0), (0, -5, 0)),
        ('ALIGNED', True, (-2, 0, 0), (1, 0, 0), (2, 0, 0)),
    ):
        curve = bpy.data.curves.new('Tangent pair', 'CURVE')
        curve.dimensions = '3D'
        row = curve.splines.new('BEZIER')
        row.bezier_points.add(2)
        for i, point in enumerate(row.bezier_points):
            point.handle_left_type = point.handle_right_type = 'FREE'
            point.co = (10*(i-1), 0, 0)
            point.handle_left = (10*(i-1)-1, -1, 0)
            point.handle_right = (10*(i-1)+1, 1, 0)
        point = row.bezier_points[1]
        point.handle_left = lh
        point.handle_right = rh
        point.handle_left_type = point.handle_right_type = kind
        obj = bpy.data.objects.new('Tangent pair', curve)
        ctx.collection.objects.link(obj)
        select(obj)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.curve.select_all(action='DESELECT')
        yield

        def coords():
            pts = ctx.edit_object.data.splines[0].bezier_points
            return [tuple(v) for p in pts for v in (p.handle_left, p.co, p.handle_right)]

        point = ctx.edit_object.data.splines[0].bezier_points[1]
        point.select_left_handle = point.select_right_handle = True
        assert not adapter.available(ctx, key)[0]
        point.select_left_handle = source_left
        point.select_right_handle = not source_left
        original = coords()
        assert original[3] == lh and original[5] == rh, original
        assert bpy.ops.ed.undo_push(message='Unequal handles') == {'FINISHED'}
        run(key)
        expected = original.copy()
        expected[5 if source_left else 3] = goal
        assert coords() == expected, (kind, coords(), expected)
        assert not adapter.available(ctx, key)[0]
        assert bpy.ops.ed.undo() == {'FINISHED'}
        assert coords() == original
        bpy.ops.object.mode_set(mode='OBJECT')
        print('MODEL_EVEN_OK', kind, flush=True)


def suite():
    for case in os.environ['AXISMELD_MODEL_CASES'].split():
        print('MODEL_BEGIN', case, flush=True)
        win = ctx.window_manager.windows[0]
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        if case in {'special', 'rename', 'recent', 'similar', 'tool_entry', 'edge_weld', 'curve_convert',
                    'curve_span', 'weight_identity', 'connect', 'polygon', 'planar', 'planar_profiles', 'even'}:
            preset = 'AxisMeld_Maya_2026.py'
            if ctx.window_manager.keyconfigs.active.name != preset[:-3]:
                path = next(Path(root)/preset for root in bpy.utils.preset_paths('keyconfig')
                            if (Path(root)/preset).exists())
                assert bpy.utils.keyconfig_set(str(path))
            win.workspace['axismeld_maya_layout'] = 1
            yield
        interactive = {'direction': direction, 'normal': normal, 'weld': weld,
                       'tool_entry': tool_entry, 'edge_weld': edge_weld, 'curve_convert': curve_convert,
                       'curve_span': curve_span, 'weight_identity': weight_identity,
                       'connect': connect, 'polygon': polygon, 'planar': planar,
                       'planar_profiles': planar_profiles, 'even': even,
                       'special': special, 'rename': rename, 'recent': recent, 'similar': similar,
                       'weld_select': weld_select, 'transfer': transfer, 'fillet': fillet, 'cleanup': cleanup}
        if case in interactive:
            events = interactive[case](win, area, region)
            while True:
                try:
                    with ctx.temp_override(window=win, area=area, region=region):
                        next(events)
                except StopIteration:
                    break
                yield
        elif case == 'components':
            runpy.run_path(str(Path(__file__).with_name('axismeld_native_components.py')))['check']()
        else:
            with ctx.temp_override(window=win, area=area, region=region):
                {'shells': shells, 'loft': loft, 'brushes': brushes, 'seam': seam,
                 'surface_seam': surface_seam}[case]()
        print('MODEL_OK', case, flush=True)
        yield
    print('MODEL_PASS', os.environ['AXISMELD_MODEL_CASES'], flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .15
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1.2)
