# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R4 viewport filter aliases and Chinese hotbox captures for the private R3 driver."""

import json

import bpy
from axismeld import hotbox_runtime


def _rows():
    def walk(nodes):
        for node in nodes:
            yield node['id'], node
            yield from walk(node['children'])

    return dict(walk(json.loads(hotbox_runtime.snapshot(bpy.context))['menus']))


def _exercise(api, peer, entries):
    space = bpy.context.space_data

    def flags(view):
        return tuple(getattr(view.overlay if overlay else view, prop) for _, _, prop, overlay in entries)

    initial = flags(space)
    control = flags(peer)
    for i, (suffix, command, prop, overlay) in enumerate(entries):
        # Standalone M3 rows normalize to m3.<command>. Reused Show aliases retain their own ID.
        ids = ['maya.pane.show.viewport.' + suffix] if suffix else []
        if suffix != 'pivots':
            ids.append('m3.' + command)
        try:
            for target in (initial[i], not initial[i], initial[i]):
                if flags(space)[i] != target:
                    assert hotbox_runtime.dispatch(bpy.context, command) == {'FINISHED'}, command
                assert flags(space) == initial[:i] + (target,) + initial[i + 1:], (command, flags(space))
                assert flags(peer) == control, (command, flags(peer))
                rows = _rows()
                for key in ids:
                    row = rows[key]
                    assert row['command'] == command and row['enabled'], row
                    assert row['indicator'] == 'checkbox' and row['checked'] == target, row
            api['log']('R4_FILTER', ids, command, initial[i], control[i])
        finally:
            setattr(space.overlay if overlay else space, prop, initial[i])


def _filters(api):
    win = api['win']
    ctx = bpy.context
    area, _ = api['loc']()
    original = area.as_pointer()
    others = {a.as_pointer() for a in win.screen.areas}
    lock = 'axismeld_layout_locked'
    workspace = win.workspace
    saved = workspace.get(lock)
    surface = None
    split = False

    def source():
        region = next(r for r in area.regions if r.type == 'WINDOW')
        return ctx.temp_override(window=win, area=area, region=region)

    try:
        with source():
            assert ctx.mode == 'OBJECT'
            selected, active = tuple(ctx.selected_objects), ctx.active_object
            workspace[lock] = 0
            assert bpy.ops.view3d.axismeld_side_by_side() == {'FINISHED'}
            split = True
        yield from api['wait'](9)
        copy, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.as_pointer() not in others)
        peer = copy.spaces.active
        with source():
            assert area.as_pointer() == original
            _exercise(api, peer, (
                ('', 'display.viewport_lattices', 'show_object_viewport_lattice', False),
                ('', 'display.viewport_strokes', 'show_object_viewport_grease_pencil', False),
                ('pivots', 'display.origins', 'show_object_origins', True),
            ))
            assert bpy.ops.surface.primitive_nurbs_surface_surface_add() == {'FINISHED'}
            surface = ctx.active_object
            if ctx.mode == 'OBJECT':
                assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        yield from api['wait'](6)
        with source():
            assert ctx.mode == 'EDIT_SURFACE' and ctx.active_object == surface
            _exercise(api, peer, (
                ('nurbs_cvs', 'display.surface_cvs', 'axismeld_surface_cvs', False),
                ('nurbs_hulls', 'display.surface_hulls', 'show_surface_hulls', True),
            ))
    finally:
        try:
            with source():
                if surface:
                    if ctx.mode == 'EDIT_SURFACE':
                        bpy.ops.object.mode_set(mode='OBJECT')
                    data = surface.data
                    bpy.data.objects.remove(surface, do_unlink=True)
                    if not data.users:
                        bpy.data.curves.remove(data)
                    for obj in selected:
                        obj.select_set(True)
                    ctx.view_layer.objects.active = active
                if split:
                    assert bpy.ops.view3d.axismeld_previous_arrangement() == {'FINISHED'}
        finally:
            if saved is not None:
                workspace[lock] = saved
            elif lock in workspace:
                del workspace[lock]
    yield from api['wait'](8)


def _chinese(api):
    prefs = bpy.context.preferences.view
    saved = prefs.language, prefs.use_translate_interface
    put, wait = api['put'], api['wait']
    try:
        prefs.language = 'zh_HANS'
        prefs.use_translate_interface = True
        yield from wait(8)
        for key, name, mods in (('SPACE', 'r4-space-zh', {}), ('Q', 'r4-component-zh', {'shift': True})):
            put('MOUSEMOVE', 'NOTHING')
            yield from wait(3)
            put(key, **mods)
            if mods:
                yield from wait(4)
                put('LEFTMOUSE', **mods)
            yield from wait(18)
            assert any(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in api['win'].modal_operators), name
            api['grab'](name)
            put('ESC', **mods)
            put('ESC', 'RELEASE', **mods)
            if mods:
                put('LEFTMOUSE', 'RELEASE', **mods)
            put(key, 'RELEASE', **mods)
            yield from wait(7)
            assert not api['win'].modal_operators, name
    finally:
        prefs.language, prefs.use_translate_interface = saved


def cases():
    return [('r4_filters', _filters), ('r4_hotbox_zh', _chinese)]
