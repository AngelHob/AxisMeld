# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe the real UV cut overlay across an editor, a tear-off and its last close."""
import bmesh
import bpy

from axismeld import uv_editor
from axismeld.uv_editor import overlay


_WITH = 'show_uv_seams'
_WITHOUT = 'show_uv_seams_without_editor'


def _state(mesh):
    bm = bmesh.from_edit_mesh(mesh)
    layer = bm.loops.layers.uv.active
    return (
        tuple((tuple(v.co), v.select, v.hide) for v in bm.verts),
        tuple((tuple(tuple(v.co) for v in e.verts), e.seam, e.select, e.hide) for e in bm.edges),
        tuple((f.select, f.hide, tuple((tuple(l.vert.co), tuple(l[layer].uv) if layer else None)
                                      for l in f.loops)) for f in bm.faces),
        tuple(bm.loops.layers.uv.keys()),
    )


def _close(win, child):
    assert child.parent == win and child != win
    area, = child.screen.areas
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=child, area=area, region=region):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}


def _seams(api):
    ctx, win = bpy.context, api['win']
    wm = ctx.window_manager
    fields = wm.axismeld_uv_fields
    with api['view']():
        assert ctx.mode == 'OBJECT' and ctx.window == win and not tuple(uv_editor.visible_editors(ctx))
        main, space = ctx.area, ctx.space_data
        assert space.overlay.show_overlays and not space.local_view
        side = max((a for a in win.screen.areas if a.type in {'OUTLINER', 'DOPESHEET_EDITOR', 'PROPERTIES'}),
                   key=lambda a: a.width * a.height)
        old_area = side.ui_type
        old_selected, old_active = tuple(ctx.selected_objects), ctx.active_object
        old_fields = (fields.show_uv_seams, fields.show_uv_seams_without_editor)
        assert old_fields == (True, False), old_fields
        assert overlay._handle is not None

    mesh = bpy.data.meshes.new('Two UV islands')
    mesh.from_pydata([(-1, -1, 0), (0, -1, 0), (1, -1, 0), (-1, 1, 0), (0, 1, 0), (1, 1, 0)],
                     [], [(0, 1, 4, 3), (1, 2, 5, 4)])
    # Deliberately mark an unrelated outer edge only. The drawn edge must instead be 1--4.
    next(e for e in mesh.edges if set(e.vertices) == {0, 1}).use_seam = True
    obj = bpy.data.objects.new(mesh.name, mesh)
    original = overlay._batch
    calls, frames = [], []
    child = handle = None

    def observing_batch(target, scope):
        result = original(target, scope)
        if ctx.window == win and ctx.area == main and target == obj:
            calls.append((scope, result is not None))
        return result

    def observe_frame():
        if ctx.window == win and ctx.area == main:
            frames.append((uv_editor.seam_field(ctx), len(calls)))

    def step(name, editors, prefs, draw, *, automatic=False):
        # Never fake the timer or redraw the source to help the last window close.
        calls.clear()
        frames.clear()
        if not automatic:
            main.tag_redraw()
        yield from api['wait'](22 if automatic else 12)
        with api['view']():
            expected = _WITH if editors else _WITHOUT
            visible = tuple(uv_editor.visible_editors(ctx))
            actual = fields.show_uv_seams, fields.show_uv_seams_without_editor
            api['log']('UV_SEAMS', name, actual, len(visible), len(frames), len(calls), frames[-1:])
            assert ctx.area == main and ctx.edit_object == obj and ctx.mode == 'EDIT_MESH', name
            assert len(visible) == editors and actual == prefs and uv_editor.seam_field(ctx) == expected, name
            assert frames and frames[-1] == (expected, len(calls)), (name, frames)
            assert overlay._view_fields.get(overlay._key(space)) == expected, name
            assert bool(calls) == draw and all(hit == (None, True) for hit in calls), (name, calls)
            assert _state(mesh) == baseline, name

    try:
        with api['view']():
            for old in old_selected:
                old.select_set(False)
            ctx.collection.objects.link(obj)
            ctx.view_layer.update()
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            baseline = _state(mesh)
            assert not baseline[-1] and not overlay._points(mesh, None)
            overlay._batch = observing_batch
            handle = bpy.types.SpaceView3D.draw_handler_add(observe_frame, (), 'WINDOW', 'POST_PIXEL')
            side.ui_type = 'UV'
        yield from step('no-map', 1, old_fields, False)

        with api['view']():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            uv = mesh.uv_layers.new(name='Islands', do_init=False)
            for i, corner in enumerate(uv.uv):
                corner.vector = ((0, 0), (.4, 0), (.4, 1), (0, 1), (.6, 0), (1, 0), (1, 1), (.6, 1))[i]
            mesh.update()
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            baseline = _state(mesh)
            assert sorted(overlay._points(mesh, None)) == [(0, -1, 0), (0, 1, 0)]
            side.spaces.active.mode = 'VIEW'
        yield from step('ordinary-image', 0, old_fields, False)
        assert side.type == 'IMAGE_EDITOR' and side.spaces.active.mode == 'VIEW'
        side.ui_type = 'UV'
        yield from step('uv-area', 1, old_fields, True)

        windows = set(wm.windows)
        region = next(r for r in side.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=win, area=side, region=region):
            assert bpy.ops.screen.area_dupli('INVOKE_DEFAULT', False) == {'FINISHED'}
        yield from api['wait'](8)
        child, = set(wm.windows) - windows
        assert child.parent == win and child.workspace == win.workspace and not child.screen.is_temporary
        with api['view']():
            assert {w for w, _ in uv_editor.visible_editors(ctx)} == {win, child}
        side.spaces.active.mode = 'VIEW'
        yield from step('floating-only', 1, old_fields, True)
        with api['view']():
            assert next(uv_editor.visible_editors(ctx))[0] == child
        _close(win, child)
        child = None
        yield from step('last-close', 0, old_fields, False, automatic=True)
        assert set(wm.windows) == windows

        # Change each preference from its real context. Closing must restore the user's other choice.
        with api['view']():
            setattr(fields, uv_editor.seam_field(ctx), True)
        yield from step('standalone-on', 0, (True, True), True, automatic=True)
        side.ui_type = 'UV'
        yield from api['wait'](6)
        with api['view']():
            assert uv_editor.seam_field(ctx) == _WITH
            setattr(fields, uv_editor.seam_field(ctx), False)
        yield from step('editor-off', 1, (False, True), False, automatic=True)
        side.ui_type = old_area
        yield from step('standalone-restored', 0, (False, True), True, automatic=True)
    finally:
        overlay._batch = original
        if handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        if child is not None and child in tuple(wm.windows):
            _close(win, child)
        with api['view']():
            if ctx.edit_object == obj:
                bpy.ops.object.mode_set(mode='OBJECT')
            if side.ui_type != old_area:
                side.ui_type = old_area
            fields.show_uv_seams, fields.show_uv_seams_without_editor = old_fields
            bpy.data.objects.remove(obj, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh)
            for old in old_selected:
                old.select_set(True)
            ctx.view_layer.objects.active = old_active
    yield from api['wait'](12)


def cases():
    return [('uv_seam_context', _seams)]
