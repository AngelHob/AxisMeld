# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private-window case for the scene-light radio pair, without rendering a frame."""
import json

import bpy
from axismeld import hotbox_runtime


def _lights_off(api):
    with api['view']():
        ctx = bpy.context
        shading = ctx.space_data.shading
        on, off = 'view.scene_lights', 'view.no_scene_lights'
        original = shading.type, shading.use_scene_lights, shading.use_scene_lights_render

        def protected():
            return (ctx.scene.render.engine, ctx.scene.world, shading.use_scene_world,
                    shading.use_scene_world_render, tuple((lamp.session_uid, lamp.energy) for lamp in bpy.data.lights))

        def rows():
            menu = json.loads(hotbox_runtime.snapshot(ctx))['menus']
            lighting = next(n for g in menu for n in g['children'] if n['id'] == 'pane.lighting')
            return {n['command']: n for n in lighting['children'] if n.get('command') in {on, off}}

        initial = protected()
        try:
            shading.type = 'SOLID'
            assert hotbox_runtime.dispatch(ctx, off) == {'CANCELLED'}
            for mode, prop, other in (
                    ('MATERIAL', 'use_scene_lights', 'use_scene_lights_render'),
                    ('RENDERED', 'use_scene_lights_render', 'use_scene_lights')):
                if mode == 'RENDERED' and ctx.engine not in {'BLENDER_EEVEE', 'CYCLES'}:
                    api['log']('No native rendered scene-light switch', ctx.engine)
                    continue
                shading.type = mode
                sibling = getattr(shading, other)
                setattr(shading, prop, True)
                for command in (off, off, on):
                    status = hotbox_runtime.dispatch(ctx, command)
                    assert status == {'FINISHED'}, (mode, command, status)
                    assert shading.type == mode and getattr(shading, prop) == (command == on)
                    assert getattr(shading, other) == sibling and protected() == initial
                    pair = rows()
                    for key in (on, off):
                        row = pair[key]
                        assert row['enabled'] and row['indicator'] == 'radio' and row['checked'] == (command == key), row
                api['log']('SCENE_LIGHT_PAIR', mode, prop)
        finally:
            shading.type, shading.use_scene_lights, shading.use_scene_lights_render = original
    yield from api['wait'](5)


def cases():
    return [('lights_off', _lights_off)]
