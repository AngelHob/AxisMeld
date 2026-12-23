# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window runner: active object NLA controls and stale row rejection."""

import bpy
from bl_ui import space_axismeld_dock as dock


def _tracks(api):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        layer = ctx.view_layer
        previous = layer.objects.active
        created = []
        action = None
        try:
            for name in ('R13 Tracks', 'R13 Peer'):
                obj = bpy.data.objects.new(name, None)
                created.append(obj)
                ctx.collection.objects.link(obj)
            layer.update()
            for obj in created:
                obj.select_set(True, view_layer=layer)
            source, peer = created
            layer.objects.active = source
            run = bpy.ops.anim.axismeld_animation_track
            token = dock._animation_track_source(ctx)
            assert token and source.animation_data is None
            layer.objects.active = peer
            assert run(token=token) == {'CANCELLED'} and peer.animation_data is None
            layer.objects.active = source
            assert run(token=token) == {'FINISHED'}
            assert run(token=token) == {'CANCELLED'}
            data = source.animation_data
            first, = data.nla_tracks
            assert first.active and first.select and not first.strips and data.action is None
            action = bpy.data.actions.new('R13 Current')
            data.action = action
            data.use_nla = False
            first.name, first.mute, first.lock = 'R13 Preserved', True, True
            assert run(token=dock._animation_track_source(ctx)) == {'FINISHED'}
            tracks = data.nla_tracks
            assert len(tracks) == 2 and tracks.active == tracks[1]
            owner = dock._animation_track_source(ctx)
            old = dock._animation_track_token(owner, 0, first)
            first.name = 'R13 Renamed'
            assert run(token=old, index=0) == {'CANCELLED'} and tracks.active == tracks[1]
            first.select = False
            token = dock._animation_track_token(owner, 0, first)
            assert run(token=token, index=0) == {'FINISHED'}
            assert tracks.active == first and first.select and tracks[1].select
            assert first.name == 'R13 Renamed' and first.mute and first.lock
            assert not data.use_nla and data.action == action and not any(t.strips for t in tracks)
            assert peer.animation_data is None and layer.objects.active == source
            api['log']('R13_TRACKS', [t.name for t in tracks], tracks.active.name)
        finally:
            layer.objects.active = previous
            for obj in created:
                bpy.data.objects.remove(obj, do_unlink=True)
            if action and not action.users:
                bpy.data.actions.remove(action)
    yield from api['wait'](5)


def cases():
    return [('animation_tracks', _tracks)]
