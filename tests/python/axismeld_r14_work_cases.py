# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fresh private R3 window. Never render or load a file to exercise this preset."""

import bpy
from axismeld.modeling_common import BAR_BITS
from bl_ui import space_axismeld_workspaces as ws


def _render_expert(api):
    ctx, win = bpy.context, api['win']

    def identity():
        return (win.scene.session_uid, win.view_layer.name, ctx.mode, ctx.active_object,
                frozenset(o.session_uid for o in ctx.selected_objects), win.scene.render.engine,
                win.scene.camera, win.scene.frame_current, frozenset(i.session_uid for i in bpy.data.images))

    def viewer():
        pages = [s for area in win.screen.areas for s in area.spaces if s.type == 'IMAGE_EDITOR']
        assert len(pages) == 1 and pages[0].mode == 'VIEW'
        return pages[0]

    def switch(key):
        assert api['dispatch']('workspace.' + key) == {'FINISHED'}
        yield from api['wait'](22)
        with api['view']():
            assert not ws._pending and ws._checked_preset(ctx) == key.upper()
            assert not bpy.app.is_job_running('RENDER') and identity() == before

    with api['view']():
        assert ws._checked_preset(ctx) == 'GENERAL'
        assert ws._instance('RENDERING_EXPERT', win) is None
        source = win.workspace, win.screen
        render = bpy.data.images.get('Render Result')
        expected = render if render and render.source == 'VIEWER' and render.type == 'RENDER_RESULT' else None
        # Without a viewer, a generated image with exactly its name must not be picked.
        manual = bpy.data.images.new('Render Result' if render is None else 'Manual image', 8, 8)
        before = identity()
    yield from switch('rendering_expert')
    with api['view']():
        layout = win.workspace, win.screen
        assert ctx.window_manager.axismeld_viewport_menus == 'RENDERING'
        assert ctx.window_manager.axismeld_shelf == 'Poly Modeling'
        assert win.workspace['axismeld_hidden_bars'] == sum(BAR_BITS[k] for k in ('SHELF', 'RANGE', 'COMMAND', 'HELP'))
        assert not ctx.space_data.show_region_toolbar
        assert ctx.space_data.shading.type not in {'RENDERED', 'MATERIAL'}
        assert {'VIEW_3D', 'OUTLINER', 'IMAGE_EDITOR', 'TEXT_EDITOR', 'PROPERTIES', 'DOPESHEET_EDITOR'} <= {
            space.type for area in win.screen.areas for space in area.spaces}
        assert viewer().image == expected
        viewer().image = manual
    yield from switch('general')
    assert (win.workspace, win.screen) == source
    yield from switch('rendering_expert')
    with api['view']():
        assert (win.workspace, win.screen) == layout and viewer().image == manual
        viewer().image = expected
    yield from switch('general')
    assert (win.workspace, win.screen) == source
    bpy.data.images.remove(manual)


def cases():
    return [('render_expert_workspace', _render_expert)]
