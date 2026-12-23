# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""GUI groups for axismeld_object_modeling_events.py, selected by AM_POLY_016."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import bpy
from axismeld import hotbox_runtime, menubar_runtime as menu, shelf_config
from bl_ui import space_axismeld_layout as ui, space_axismeld_menubar as bar, space_axismeld_shelf as shelf


CUBE = ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
        (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1))
FACES = ((0, 3, 2, 1), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7))
TOOLS = {
    'tool.mesh_edge_slide': 'builtin.edge_slide',
    'tool.mesh_vertex_slide': 'builtin.vertex_slide',
    'tool.mesh_spin': 'builtin.spin',
    'tool.mesh_bisect': 'builtin.bisect',
    'tool.mesh_extrude': 'builtin.extrude_region',
    'tool.mesh_extrude_manifold': 'builtin.extrude_manifold',
    'tool.mesh_extrude_normals': 'builtin.extrude_along_normals',
    'tool.mesh_extrude_individual': 'builtin.extrude_individual',
    'tool.mesh_bevel': 'builtin.bevel',
    'tool.mesh_inset': 'builtin.inset_faces',
    'tool.mesh_target_weld': 'builtin.axismeld_target_weld',
    'tool.mesh_append': 'builtin.axismeld_append',
    'tool.mesh_loopcut': 'builtin.loop_cut',
    'tool.mesh_knife': 'builtin.knife',
    'tool.mesh_offset_loop': 'builtin.offset_edge_loop_cut',
    'tool.mesh_connect': 'builtin.axismeld_connect',
    'tool.mesh_crease': 'builtin.axismeld_crease',
    'tool.mesh_poly_build': 'builtin.axismeld_quad_draw',
}
PAGE = 'Poly Modeling'


class Button:
    """Capture the registered draw function's actual button and invoke its operator."""
    enabled = True

    def row(self, **_kwargs):
        return self

    def context_string_set(self, *_args):
        pass

    def context_pointer_set(self, *_args):
        pass

    def operator(self, name, **kwargs):
        self.name = name
        self.props = SimpleNamespace()
        self.depressed = kwargs.get('depress', False)
        return self.props


def run(group, override, seed, nodes, action, activated, topology, baseline, undo_to, settle, event, artifacts):
    ctx = bpy.context
    ctx.window_manager.axismeld_shelf = PAGE
    keys = tuple(map(shelf_config.action, shelf.pages()[PAGE]))
    roots = ('modeling.mesh', 'modeling.edit_mesh', 'modeling.mesh_tools', 'modeling.mesh_display')
    pending = [item for item in bar._CATALOG['menus'] if item['id'] in roots]
    assert len(pending) == len(roots)
    rows = {}
    while pending:
        item = pending.pop()
        pending.extend(item.get('children', ()))
        if item.get('options'):
            pending.append(item['options'])
        if item['kind'] not in {'menu', 'separator'}:
            rows[item['id']] = item
    commands = {item.get('command') for item in rows.values() if item['kind'] == 'command'}
    print('POLYGON_CASES_SHA256', hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), flush=True)
    records = []
    path = artifacts / ('polygon-' + group + '.json')

    def record(**row):
        records.append(row)
        if group != 'inventory':
            print('POLYGON_CHECK', row, flush=True)
            path.write_text(json.dumps(records, indent=2), encoding='utf8')

    def capture(key, index=None):
        index = keys.index(key) if index is None else index
        cell = Button()
        if key.startswith('#'):
            node = shelf._COMMANDS[key]
            kind = node['kind']
            command = node.get('command') or node.get('action_key')
            token = menu.source_token(ctx)
            cell.enabled, reason = menu.available(ctx, kind, command, token)
            props = cell.operator('wm.axismeld_menubar_execute')
            props.kind, props.key, props.token, props.reason = kind, command, token, reason or node.get('reason', '')
            props.axismeld_shelf_key, props.axismeld_shelf_index = key, index
            props.axismeld_shelf_revision = shelf._drag_token(PAGE)
        else:
            ui._button(cell, ctx, ui._source(ctx), key, index=index)
        return cell

    def dispatch(source, command):
        with override():
            if source == 'menu':
                assert command in commands, command
                token = menu.source_token(ctx)
                valid, reason = menu.available(ctx, 'command', command, token)
                assert valid, (command, reason)
                return menu.run(ctx, 'command', command, token)
            if source == 'shelf':
                cell = capture(command)
                assert cell.enabled, (command, vars(cell.props))
                if command.startswith('#'):
                    assert cell.name == 'wm.axismeld_menubar_execute'
                    return bpy.ops.wm.axismeld_menubar_execute('EXEC_DEFAULT', True, **vars(cell.props))
                assert cell.name == 'wm.axismeld_shelf_action'
                return bpy.ops.wm.axismeld_shelf_action('EXEC_DEFAULT', True, **vars(cell.props))
            assert source == 'companion'
            matches = [item for key, item in nodes().items() if key.startswith('context.modeling_object_menu.')
                       and item.get('command') == command]
            assert any(item['enabled'] for item in matches), (command, matches)
            return hotbox_runtime.dispatch(ctx, command)

    def fixture(kind):
        if kind == 'patch':
            return seed()
        if kind == 'triangles':
            return seed(faces=((0, 1, 2), (0, 2, 3)))
        if kind == 'shells':
            return seed(coordinates=CUBE, faces=(FACES[0], FACES[-1]))
        name = seed(coordinates=CUBE, faces=FACES[:-1] if kind == 'opening' else FACES)
        if kind == 'subdivided':
            bpy.data.objects[name].modifiers.new('Test subdivision', 'SUBSURF').levels = 2
        if kind == 'pair':
            other = bpy.data.objects.new('Cutter', bpy.data.objects[name].data.copy())
            ctx.collection.objects.link(other)
            other.location = (.75, .45, .25)
            other.select_set(True)
        return name

    if group == 'edit_dialogs':
        from axismeld_edit_dialog_cases import run as edit_dialogs
        yield from edit_dialogs(override, seed, nodes, dispatch, baseline, undo_to, settle, event, record)
        return

    if group == 'inventory':
        for scene in ('opening', 'pair', 'edit'):
            fixture(scene)
            if scene == 'edit':
                with override():
                    bpy.ops.object.mode_set(mode='EDIT')
                    bpy.ops.mesh.select_all(action='SELECT')
            yield from settle()
            with override():
                token = menu.source_token(ctx)
                for key, item in rows.items():
                    kind = item['kind']
                    command = item.get('command') or item.get('action_key', '')
                    enabled, reason = (menu.available(ctx, kind, command, token)
                                       if command and kind in {'command', 'action'} else (None, kind))
                    record(scene=scene, source='menu', row=key, command=command, enabled=enabled, reason=reason)
                for i, key in enumerate(keys):
                    if key != '|':
                        cell = capture(key, i)
                        record(scene=scene, source='shelf', row=i, command=key, enabled=cell.enabled,
                               reason=getattr(cell.props, 'axismeld_shelf_unavailable',
                                              getattr(cell.props, 'reason', '')))
            for key, item in nodes().items():
                if key.startswith('context.modeling_') and item['kind'] not in {'separator', 'menu'}:
                    record(scene=scene, source='hotbox', row=key, command=item.get('command', ''),
                           enabled=item['enabled'], reason=item.get('reason', ''), direction=item.get('direction', ''))
        assert all(any(r['source'] == source for r in records) for source in ('menu', 'shelf', 'hotbox'))
        path.write_text(json.dumps(records, indent=2), encoding='utf8')
        print('POLYGON_INVENTORY', len(records), path, flush=True)
        return

    tools = []
    operations = []
    if group == 'menu':
        tools = [('menu', key, tool) for key, tool in TOOLS.items()]
        tools.extend(('companion', key, tool) for key, tool in (
            ('tool.mesh_connect', TOOLS['tool.mesh_connect']), ('tool.mesh_crease', TOOLS['tool.mesh_crease']),
            ('tool.object_mesh_offset_loop', TOOLS['tool.mesh_offset_loop']),
            ('tool.object_mesh_poly_build', TOOLS['tool.mesh_poly_build'])))
    elif group == 'shelf':
        for key in ('extrude_region', 'inset_faces', 'bevel', 'loop_cut', 'knife', 'poly_build',
                    'edge_slide', 'vertex_slide', 'spin', 'bisect'):
            tools.append(('shelf', key, 'builtin.' + ('axismeld_quad_draw' if key == 'poly_build' else key)))
    elif group == 'radial':
        tools = [('radial', direction, TOOLS['tool.mesh_' + key])
                 for direction, key in (('N', 'target_weld'), ('E', 'append'), ('SW', 'loopcut'), ('W', 'knife'))]
        operations = [('radial', 'NE', 'opening', 'fill'), ('radial', 'S', 'patch', 'extrude')]
    elif group == 'actions':
        for source, prefix in (('companion', 'object.modeling_'), ('menu', 'mesh.')):
            for hotbox, top, expected in (('smooth', 'subdivision_modifier', 'SUBSURF'),
                                          ('mirror', 'mirror_geometry', 'MIRROR'),
                                          ('reduce', 'reduce_modifier', 'DECIMATE'),
                                          ('remesh', 'remesh_modifier', 'REMESH')):
                operations.append((source, prefix + (top if source == 'menu' else hotbox), 'cube', expected))
            operations.extend(((source, prefix + 'triangulate', 'patch', 'triangles'),
                               (source, prefix + 'quadrangulate', 'triangles', 'quad'),
                               (source, 'mesh.separate_shells', 'shells', 'separate'),
                               (source, 'mesh.combine_objects', 'pair', 'combine')))
        operations.extend((('menu', 'mesh.fill_holes', 'opening', 'fill'),
                           ('menu', 'mesh.extrude_region', 'patch', 'extrude'),
                           ('menu', 'mesh.remesh_surface', 'cube', 'remesh_copy')))
    elif group == 'options':
        for key, expected in TOOLS.items():
            if key + '.options' in commands:
                tools.append(('menu', key + '.options', expected))
        for key in ('tool.mesh_offset_loop', 'tool.mesh_crease', 'tool.mesh_connect', 'tool.mesh_poly_build'):
            tools.append(('companion', key + '.options', TOOLS[key]))
        for source in ('companion', 'menu'):
            for modifier, top, expected in (('smooth', 'subdivision_modifier', 'SUBSURF'),
                                             ('mirror', 'mirror_geometry', 'MIRROR'),
                                             ('reduce', 'reduce_modifier', 'DECIMATE'),
                                             ('remesh', 'remesh_surface', 'REMESH')):
                if source == 'companion':
                    key = 'object.modeling_' + modifier + '_options'
                else:
                    key = 'mesh.' + top + '.options'
                    if modifier == 'remesh':
                        expected = 'remesh_copy'
                operations.append((source, key, 'cube', expected))
            quad = 'mesh.quadrangulate.options' if source == 'menu' else 'object.modeling_quadrangulate_options'
            operations.extend(((source, quad, 'triangles', 'quad'),
                               (source, 'mesh.combine_objects.options', 'pair', 'combine'),
                               (source, 'mesh.smooth_proxy', 'cube', 'preview'),
                               (source, 'mesh.smooth_proxy.options', 'cube', 'preview'),
                               (source, 'mesh.object_unsmooth', 'subdivided', 'unsmooth'),
                               (source, 'mesh.object_unsmooth.options', 'subdivided', 'unsmooth')))
            for op in ('union', 'difference', 'difference_reverse', 'intersection',
                       'slice', 'hole_punch', 'cut_out', 'split_edges'):
                operations.append((source, 'mesh.boolean_' + op + '.options', 'pair', op))
    elif group == 'booleans':
        for source in ('companion', 'menu'):
            for op in ('union', 'difference', 'difference_reverse', 'intersection',
                       'slice', 'hole_punch', 'cut_out', 'split_edges'):
                operations.append((source, 'mesh.boolean_' + op, 'pair', op))
    else:
        raise ValueError(group)

    for source, command, expected in tools:
        name = fixture('patch')
        yield from settle()
        before = baseline(command)
        print('POLYGON_START', source, command, flush=True)
        import os
        if source == 'radial' and command == 'SW' and os.getenv('AM_POLY_SW_CENTER') != '1':
            # A long translated label can extend into the adjacent direction. Use the
            # actual SW stroke from the press, independent of the menu's fitted center.
            with override():
                r = ctx.region
                x, y = r.x + r.width // 2, r.y + r.height // 2
            event('MOUSEMOVE', 'NOTHING', (x, y))
            yield from settle()
            event('LEFT_SHIFT', shift=True)
            event('RIGHTMOUSE', shift=True)
            yield from settle(7)
            assert sum(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in ctx.window.modal_operators) == 1
            event('MOUSEMOVE', 'NOTHING', (x - 85, y - 85), shift=True)
            yield from settle()
            event('RIGHTMOUSE', 'RELEASE', shift=True)
            yield from settle(3)
            event('LEFT_SHIFT', 'RELEASE')
        elif source == 'radial':
            yield from action(command)
        else:
            result = dispatch(source, command)
            assert result == {'FINISHED'}, (command, result)
        yield from settle()
        with override():
            actual = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH')
            print('POLYGON_TOOL', expected, actual.idname if actual else None, flush=True)
            activated(expected, [name])
            assert topology(name) == (4, 4, 1), command
            if expected.removeprefix('builtin.') in {'extrude_region', 'extrude_manifold', 'extrude_along_normals',
                                                      'extrude_individual', 'inset_faces', 'bevel', 'edge_slide',
                                                      'vertex_slide', 'spin', 'bisect'}:
                assert not ctx.edit_object.data.total_vert_sel, command
            if source == 'shelf':
                assert capture(command).depressed, command
            # Object undo preserves ToolSettings (scene_undo_preserve). The mesh flags,
            # selection, geometry and Object mode must still round-trip exactly.
            mode = before[1]
            if expected in {'builtin.bevel', 'builtin.edge_slide', 'builtin.spin'} or (
                    expected == 'builtin.axismeld_crease' and mode[2]):
                mode = (False, True, False)
            elif expected in {'builtin.vertex_slide', 'builtin.axismeld_target_weld'} and (
                    expected == 'builtin.vertex_slide' or mode[2]):
                mode = (True, False, False)
            elif expected in {'builtin.inset_faces', 'builtin.bisect'} or expected.startswith('builtin.extrude_'):
                mode = (False, False, True)
            assert tuple(ctx.tool_settings.mesh_select_mode) == mode, (command, mode)
            print('POLYGON_DOMAIN', before[1], mode, flush=True)
        yield from undo_to((before[0], mode, *before[2:]), command)
        record(source=source, command=command, scene='patch', enabled=True, activated=expected,
               domain=mode, undo=True)

    if group == 'shelf':
        for key in ('sphere', 'cube', 'cylinder', 'cone', 'torus', 'plane', 'circle', 'ico', 'grid', 'text',
                    'measure', 'annotate'):
            name = fixture('patch')
            yield from settle()
            before = baseline(key)
            print('POLYGON_START', group, key, flush=True)
            result = dispatch('shelf', key)
            assert result == {'FINISHED'}, (key, result)
            yield from settle()
            if key in {'measure', 'annotate'}:
                tool = ctx.workspace.tools.from_space_view3d_mode('OBJECT').idname
                assert tool == 'builtin.' + key and len(ctx.scene.objects) == 1, (key, tool)
                record(source='shelf', command=key, scene='patch', enabled=True, activated=tool, undo='no stroke')
            else:
                assert len(ctx.scene.objects) == 2 and ctx.active_object.name != name, key
                assert ctx.active_object.type == ('FONT' if key == 'text' else 'MESH')
                if key != 'text':
                    assert ctx.active_object.data.vertices, key
                yield from undo_to(before, key)
                record(source='shelf', command=key, scene='patch', enabled=True, result='created', undo=True)

        def sharp_flags(name):
            return tuple(e.use_edge_sharp for e in bpy.data.objects[name].data.edges)

        for command in ('soften_edge', 'harden_edge', 'soften_harden_edges'):
            key = '#maya.modeling.mesh_display.' + command
            assert keys.count(key) == 1, key
            sharp = command != 'soften_edge'
            name = fixture('cube')
            mesh = bpy.data.objects[name].data
            for edge in mesh.edges:
                edge.use_edge_sharp = not sharp
            mesh.update()
            yield from settle()
            flags = sharp_flags(name)
            assert set(flags) == {not sharp}
            before = baseline(key)
            result = dispatch('shelf', key)
            assert result == {'FINISHED'}, (key, result)
            yield from settle()
            assert ctx.mode == 'OBJECT' and ctx.active_object.name == name
            assert set(sharp_flags(name)) == {sharp}, (key, sharp_flags(name))
            yield from undo_to(before, key)
            assert sharp_flags(name) == flags
            record(source='shelf', command=key, scene='cube', enabled=True, result='sharp' if sharp else 'smooth', undo=True)

    for source, command, scene, expected in operations:
        name = fixture(scene)
        dialog = command.endswith(('.options', '_options')) or expected in {'extrude', 'remesh_copy', 'unsmooth'}
        yield from settle()
        before = baseline(command)
        print('POLYGON_START', source, command, flush=True)
        if source == 'radial':
            yield from action(command)
        else:
            result = dispatch(source, command)
            if dialog:
                assert result in ({'RUNNING_MODAL'}, {'INTERFACE'}), result
            else:
                assert result == {'FINISHED'}, (command, result)
        if dialog:
            yield from settle()
            assert len(bpy.data.objects[name].data.vertices) == (4 if scene in {'patch', 'triangles'} else 8)
            assert len(ctx.scene.objects) == (2 if scene == 'pair' else 1)
            event('RET')
            event('RET', 'RELEASE')
        yield from settle(8)
        assert ctx.mode == 'OBJECT', command
        obj = bpy.data.objects[name]
        objects = tuple(ctx.scene.objects)
        if expected in {'MIRROR', 'SUBSURF', 'DECIMATE', 'REMESH'}:
            mod, = obj.modifiers
            assert mod.type == expected and obj.select_get() and ctx.active_object == obj
            with override():
                assert obj.evaluated_get(ctx.evaluated_depsgraph_get()).data.polygons
        elif expected in {'union', 'difference', 'difference_reverse', 'intersection'}:
            assert len(objects) == 2
            target, cutter = obj, bpy.data.objects['Cutter']
            if expected == 'difference_reverse':
                target, cutter = cutter, target
            mod, = target.modifiers
            operation = {'union': 'UNION', 'intersection': 'INTERSECT'}.get(expected, 'DIFFERENCE')
            assert mod.type == 'BOOLEAN' and mod.operation == operation and mod.object == cutter
            assert not cutter.modifiers
        elif expected in {'slice', 'hole_punch', 'cut_out', 'split_edges'}:
            assert len(objects) == 3
            copy, = [o for o in objects if o.name not in {name, 'Cutter'}]
            assert copy.display_type == 'WIRE' and copy.data.polygons
            assert len(obj.data.vertices) == 8 and len(bpy.data.objects['Cutter'].data.vertices) == 8
        elif expected == 'preview':
            copy, = [o for o in objects if o != obj]
            assert copy.display_type == 'WIRE' and copy.hide_render and copy.parent == obj
            assert {m.type for m in copy.modifiers} >= {'NODES', 'SUBSURF'}
        elif expected == 'unsmooth':
            assert obj.modifiers[0].levels == 1
        elif expected == 'remesh_copy':
            copy, = [o for o in objects if o != obj]
            assert copy.display_type == 'WIRE' and copy.hide_render and copy.data.polygons
            assert len(obj.data.vertices) == 8 and obj.select_get()
        elif expected == 'combine':
            assert len(objects) == 1 and len(obj.data.vertices) == 16
        elif expected == 'separate':
            assert len(objects) == 2 and all(len(o.data.vertices) == 4 for o in objects)
        elif expected == 'extrude':
            assert len(obj.data.vertices) >= 8 and len(obj.data.polygons) >= 5
        else:
            sizes = sorted(len(f.vertices) for f in obj.data.polygons)
            assert sizes == {'fill': [4] * 6, 'triangles': [3, 3], 'quad': [4]}[expected], (command, sizes)
        yield from undo_to(before, command)
        if scene == 'subdivided':
            assert bpy.data.objects[name].modifiers[0].levels == 2
        else:
            assert not any(o.modifiers for o in ctx.scene.objects), command
        record(source=source, command=command, scene=scene, enabled=True, result=expected, undo=True)
