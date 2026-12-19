# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Windows animation commands in the private axismeld_r3_window runner."""

from contextlib import contextmanager
import json

import bpy

from axismeld import hotbox_runtime, menubar_actions as actions, menubar_runtime, window_layers
from bl_ui import space_axismeld_dock as dock, space_axismeld_menubar as bar


_LAYERS = 'window.animation_layers'


def _layout(ctx):
    return (ctx.workspace.session_uid, ctx.screen.session_uid, ctx.area.as_pointer(),
            ctx.space_data.show_region_ui, dock._current(ctx.area),
            dock._attribute_view(ctx) in dock._anim_views, ctx.area.axismeld_channel_detached,
            ctx.workspace.get('axismeld_layout_locked'))


def _windows(ctx):
    menus = json.loads(hotbox_runtime.snapshot(ctx))['menus']
    windows = next(n for group in menus for n in group['children'] if n['id'] == 'common.windows')
    return {node['id']: node['children'] for node in windows['children']}


@contextmanager
def _locked(ctx):
    workspace = ctx.workspace
    key = 'axismeld_layout_locked'
    previous = workspace.get(key)
    workspace[key] = 1
    try:
        yield
    finally:
        if previous is None:
            del workspace[key]
        else:
            workspace[key] = previous


def _tracks(api):
    ctx = bpy.context
    draws = []

    def drawn(_panel, context):
        draws.append(context.active_object.session_uid)

    with api['view']():
        assert ctx.mode == 'OBJECT'
        previous, active = tuple(ctx.selected_objects), ctx.active_object
        assert bpy.ops.object.empty_add() == {'FINISHED'}
        source = ctx.active_object
        other = bpy.data.objects.new('R5 Other', None)
        ctx.collection.objects.link(other)
        ctx.view_layer.update()
        other.select_set(True)
        data = source.animation_data_create()
        track = data.nla_tracks.new()
        track.name, track.mute, track.lock = 'R5 Track', True, True
        panel = window_layers.VIEW3D_PT_axismeld_animation_layers
        panel.append(drawn)
    try:
        with _locked(ctx):
            with api['view']():
                start = _layout(ctx)
                row = 'maya.common.windows.relationship_editors.animation_layers'
                assert bar._NODES[row]['action_key'] == _LAYERS
                item = next(n for n in _windows(ctx)[row.rpartition('.')[0]] if n['id'] == row)
                assert item['command'] == _LAYERS and item['enabled'], item
                assert api['dispatch'](_LAYERS) == {'FINISHED'}
                assert not draws
                ctx.view_layer.objects.active = other
            yield from api['wait'](10)
            assert not draws and other.animation_data is None, 'stale active target'
            with api['view']():
                ctx.view_layer.objects.active = source
                assert api['dispatch'](_LAYERS) == {'FINISHED'}
                assert not draws, 'popover opened during dispatch'
            yield from api['wait'](12)
            assert draws and set(draws) == {source.session_uid}, draws
            api['grab']('animation-layers')
            yield from api['tap']('ESC', count=8)
            with api['view']():
                assert _layout(ctx) == start and ctx.active_object == source
                assert len(ctx.window_manager.windows) == 1
                assert len(data.nla_tracks) == 1 and track.mute and track.lock and not track.strips
                assert data.action is None
    finally:
        panel.remove(drawn)
        with api['view']():
            for obj in (other, source):
                bpy.data.objects.remove(obj, do_unlink=True)
            for obj in previous:
                obj.select_set(True)
            ctx.view_layer.objects.active = active


def _clips(api):
    ctx = bpy.context
    with _locked(ctx):
        with api['view']():
            start = _layout(ctx)
            parent = 'maya.common.windows.animation_editors'
            time, trax = parent + '.time_editor', parent + '.trax_editor'
            assert bar._NODES[time]['action_key'] == 'editor.nla'
            assert bar._NODES[trax]['action_key'] == 'editor.trax'
            for rows, field in ((bar._menu_nodes(ctx, parent), 'action_key'), (_windows(ctx)[parent], 'command')):
                shown, = [n for n in rows if n['id'] in {time, trax}]
                assert shown['id'] == time and shown[field] == 'editor.nla' and 'Trax' in shown['label']
            assert len(ctx.window_manager.windows) == 1
            token = menubar_runtime.source_token(ctx)
            assert menubar_runtime.run(ctx, 'action', 'editor.trax', token) == {'FINISHED'}
        yield from api['wait'](10)
        child, = [w for w in ctx.window_manager.windows if w != api['win']]
        area, = child.screen.areas
        assert area.type == 'NLA_EDITOR' and child.screen != api['win'].screen
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=child, area=area, region=region):
            assert bpy.ops.wm.window_close() == {'FINISHED'}
        yield from api['wait'](10)
        with api['view']():
            assert list(ctx.window_manager.windows) == [api['win']] and _layout(ctx) == start


def cases():
    return [('animation-layers', _tracks), ('animation-clips', _clips)]
