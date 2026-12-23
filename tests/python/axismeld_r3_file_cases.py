# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Let the native OBJ selector receive three independent, cancellable requests."""

from functools import partial

import bpy

from axismeld import file_format_options as options
from axismeld import file_workflows


def _unchanged():
    return (bpy.data.filepath, bpy.data.is_dirty, sorted(obj.session_uid for obj in bpy.data.objects))


def _open(command, api):
    ctx = bpy.context
    win = api['win']
    selected = command == 'file.export_selection.options'
    importing = command == 'file.import.options'
    with api['view']():
        if not ctx.selected_objects:
            obj = next(ob for ob in ctx.visible_objects if ob.type == 'MESH')
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
        assert file_workflows.available(ctx, command)[0], command
        active = ctx.view_layer.objects.active
        before = _unchanged()
        formats = list(options._formats(ctx, command))
        names = [item[0][0] for item in formats]
        assert names[0] == 'OBJ' and len(names) == len(set(names)), names
        api['log'](command, names)
        for _, identifier, fields, preset in formats:
            assert fields and not {'filepath', 'directory', 'files'}.intersection(preset)
            if importing:
                assert not preset
            else:
                flags = [value for prop, value in preset.items()
                         if prop in {'selected', 'use_selection', 'selected_objects_only', 'export_selected_objects'}]
                assert flags == [selected] and preset['check_existing'] and not preset['collection'], identifier
        result = api['dispatch'](command) if importing else file_workflows.run(ctx, command)
        assert 'CANCELLED' not in result, result
    yield from api['wait'](10)
    assert len(ctx.window_manager.windows) == 1 and before == _unchanged()
    yield from api['tap']('RET', count=6)
    for _ in range(75):
        others = [w for w in ctx.window_manager.windows if w != win]
        if others:
            break
        yield
    assert len(others) == 1, (command, 'no file browser')
    receiver, = others
    area = next(a for a in receiver.screen.areas if a.type == 'FILE_BROWSER')
    yield from api['wait'](10)
    op = area.spaces.active.active_operator
    assert op.bl_idname == ('WM_OT_obj_import' if importing else 'WM_OT_obj_export'), op.bl_idname
    if not importing:
        assert op.properties.export_selected_objects == selected
        assert op.properties.check_existing
    region = next(r for r in area.regions if r.type == 'WINDOW')
    receiver.event_simulate(type='ESC', value='PRESS',
                            x=region.x + region.width // 2, y=region.y + region.height // 2)
    yield from api['wait'](15)
    assert list(ctx.window_manager.windows) == [win]
    assert before == _unchanged() and ctx.view_layer.objects.active == active


def _stale(api):
    ctx = bpy.context
    command = 'file.export_selection.options'
    with api['view']():
        obj = next(o for o in ctx.visible_objects if o.type == 'MESH')
        obj.select_set(True)
        ctx.view_layer.objects.active = obj
        assert file_workflows.run(ctx, command) == {'RUNNING_MODAL'}
    yield from api['wait'](6)
    with api['view']():
        for item in ctx.selected_objects:
            item.select_set(False)
        assert not file_workflows.available(ctx, command)[0]
        other = next(item for item in ctx.visible_objects if item != obj)
        other.select_set(True)
        ctx.view_layer.objects.active = other
    yield from api['tap']('RET', count=15)
    assert len(ctx.window_manager.windows) == 1
    with api['view']():
        assert set(ctx.selected_objects) == {other}
        other.select_set(False)
        obj.select_set(True)
        ctx.view_layer.objects.active = obj


def _with_objects(check, api):
    # The AxisMeld factory startup file may be completely empty.
    with api['view']():
        ctx = bpy.context
        active, selected = ctx.view_layer.objects.active, tuple(ctx.selected_objects)
        sample = bpy.data.objects.new('File test', bpy.data.meshes.new('File test'))
        other = bpy.data.objects.new('Selection change', None)
        ctx.scene.collection.objects.link(sample)
        ctx.scene.collection.objects.link(other)
        for obj in selected:
            obj.select_set(False)
        sample.select_set(True)
        ctx.view_layer.objects.active = sample
    try:
        yield from check(api)
    finally:
        with api['view']():
            for obj in ctx.selected_objects:
                obj.select_set(False)
            mesh = sample.data
            bpy.data.objects.remove(sample, do_unlink=True)
            bpy.data.objects.remove(other, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh)
            for obj in selected:
                obj.select_set(True)
            ctx.view_layer.objects.active = active


def cases():
    entries = [('import', partial(_open, 'file.import.options')),
               ('export', partial(_open, 'file.export.options')),
               ('selected', partial(_open, 'file.export_selection.options')),
               ('stale-export', _stale)]
    return [(key, partial(_with_objects, check)) for key, check in entries]
