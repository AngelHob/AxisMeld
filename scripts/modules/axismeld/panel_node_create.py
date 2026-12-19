# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open Blender's Add menu for one explicitly chosen node tree in a panel."""

import bpy


CHOICE = 'CREATE_NODE_CHOICES'
TYPES = ('ShaderNodeTree', 'GeometryNodeTree', 'CompositorNodeTree')
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def identify(context, kind):
    """Return native owner and tree IDs only. Never create or assign a node tree."""
    if kind not in TYPES or not context.scene or context.window_manager.is_interface_locked:
        return None
    obj = context.view_layer.objects.active
    try:
        if kind == 'ShaderNodeTree':
            material = getattr(obj, 'active_material', None)
            if not material or not material.is_editable:
                return None
            owner, tree = (obj.session_uid, material.session_uid), material.node_tree
        elif kind == 'GeometryNodeTree':
            modifier = obj.modifiers.active if obj else None
            if not modifier or modifier.type != 'NODES' or not obj.is_editable:
                return None
            owner, tree = (obj.session_uid, modifier.as_pointer()), modifier.node_group
        else:
            effect = context.scene.compositor_effects.active
            if not effect or not context.scene.is_editable:
                return None
            owner, tree = (context.scene.session_uid, effect.as_pointer()), effect.node_group
        if not tree or not tree.is_editable or tree.bl_idname != kind:
            return None
        return owner, tree.session_uid, tree.name, tree.as_pointer()
    except _ERRORS:
        return None


def target(context, kind):
    result = identify(context, kind)
    if not result:
        return None
    for page in context.area.spaces:
        if page.type != 'NODE_EDITOR':
            continue
        if page.tree_type != kind or page.pin or len(page.path) > 1:
            return None
        if ((kind == 'ShaderNodeTree' and page.shader_type != 'OBJECT') or
                (kind == 'GeometryNodeTree' and page.node_tree_sub_type != 'MODIFIER') or
                (kind == 'CompositorNodeTree' and page.node_tree_sub_type != 'SCENE')):
            return None
        if page.node_tree and page.node_tree.as_pointer() != result[3]:
            return None
    return result


def targets(context):
    available = tuple((kind, result) for kind in TYPES if (result := target(context, kind)))
    return available or None


def _location(context, area):
    return (context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
            context.scene.session_uid, context.view_layer.as_pointer(), area.as_pointer(),
            area.spaces.active.as_pointer())


def show_after_switch(context, area, kind, expected):
    # ED_area_newspace needs a refresh to give SpaceNode its edit_tree. Retain
    # identifiers only, including the actual editor page in case the area is reused.
    from time import monotonic
    location = _location(context, area)
    until = monotonic() + 0.6

    def on_ready():
        ctx = bpy.context
        try:
            if (monotonic() >= until or not ctx.window or ctx.window.as_pointer() != location[0] or
                    ctx.window.modal_operators or ctx.window_manager.is_interface_locked):
                return None
            current = next((a for a in ctx.screen.areas if a.as_pointer() == location[5]), None)
            if (not current or current.ui_type != kind or _location(ctx, current) != location or
                    identify(ctx, kind) != expected):
                return None
            page = current.spaces.active
            if page.pin or len(page.path) > 1:
                return None
            region = next((r for r in current.regions if r.type == 'WINDOW'), None)
            if not region or region.width <= 1 or not page.edit_tree:
                return 0.04
            if page.edit_tree.as_pointer() != expected[3]:
                return None
            with ctx.temp_override(window=ctx.window, area=current, region=region):
                bpy.ops.wm.call_menu('INVOKE_REGION_WIN', False, name='NODE_MT_add')
        except _ERRORS:
            pass
        return None

    bpy.app.timers.register(on_ready, first_interval=0.04)
