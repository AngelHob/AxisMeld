# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Move the current viewport selection one step through object parenting."""

import bpy
from bpy.props import EnumProperty

from . import context_view
from .interaction_keys import WALK as DIRECTIONS

_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _source(context, *, preflight=False):
    window = context.window
    if (not window or context.mode != 'OBJECT' or not context.area or context.area.type != 'VIEW_3D' or
            not context.region or context.region.type != 'WINDOW' or context.space_data != context.area.spaces.active or
            window.screen != context.screen or window.scene != context.scene or window.view_layer != context.view_layer):
        return None
    active = context.view_layer.objects.active
    if active and active == context.active_object and active.select_get(view_layer=context.view_layer):
        # screen_ctx_selectable_objects returns the view layer's Base order, filtered by BASE_SELECTABLE.
        ordered = context.selectable_objects
        if active not in ordered:
            return None
        view = context.space_data
        skip_images = (not getattr(view, 'axismeld_show_image_empties', True) or
                       not getattr(view, 'axismeld_pick_image_empties', True))
        hidden = context_view._camera_filter(context)
        if not skip_images and not hidden:
            return active, ordered

        def allowed(obj):
            if skip_images and obj.type == 'EMPTY' and obj.empty_display_type == 'IMAGE':
                return False
            return not (hidden and hidden(obj))

        # Poll only the source. At execution keep Base order for siblings and first child,
        # and exclude protected selections from the replacement delta as well.
        if not allowed(active):
            return None
        if not preflight:
            ordered = [obj for obj in ordered if allowed(obj)]
        return active, ordered
    return None


def available(context, key):
    if key not in DIRECTIONS:
        return False, 'Native operation is unavailable'
    try:
        if _source(context, preflight=True):
            return True, ''
    except _ERRORS:
        pass
    return False, 'Select an active, selectable object in this 3D View'


def _targets(ordered, selected, direction):
    if direction == 'UP':
        selectable = set(ordered)
        return {obj: obj.parent for obj in selected if obj.parent in selectable}
    if direction == 'DOWN':
        first = {}
        for obj in ordered:
            if obj.parent in selected:
                first.setdefault(obj.parent, obj)
        return first

    # Reverse traversal makes the last sibling seen the next sibling in layer order.
    previous = {}
    targets = {}
    for obj in reversed(ordered) if direction == 'RIGHT' else ordered:
        parent = obj.parent
        if obj in selected and parent in previous:
            targets[obj] = previous[parent]
        previous[parent] = obj
    return targets


class AXISMELD_OT_object_walk(bpy.types.Operator):
    bl_idname = 'axismeld.object_walk'
    bl_label = 'Walk Object Hierarchy'
    bl_options = {'INTERNAL', 'UNDO'}

    direction: EnumProperty(items=tuple((d, d.title(), '') for d in DIRECTIONS.values()),
                            options={'SKIP_SAVE'})

    def execute(self, context):
        source = _source(context)
        if not source:
            return {'CANCELLED'}
        active, ordered = source
        selected = set(context.selected_objects).intersection(ordered)
        targets = _targets(ordered, selected, self.direction)
        if active not in targets:
            return {'CANCELLED'}
        wanted = set(targets.values())
        layer = context.view_layer
        touched = []
        try:
            for objects, state in ((wanted - selected, True), (selected - wanted, False)):
                for obj in objects:
                    touched.append(obj)
                    obj.select_set(state, view_layer=layer)
                    if obj.select_get(view_layer=layer) != state:
                        raise RuntimeError('Object selection changed')
            layer.objects.active = targets[active]
            if layer.objects.active != targets[active]:
                raise RuntimeError('Active object changed')
        except _ERRORS as error:
            for obj in reversed(touched):
                obj.select_set(obj in selected, view_layer=layer)
            layer.objects.active = active
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, key):
    direction = DIRECTIONS.get(key)
    if not direction:
        return {'CANCELLED'}
    return bpy.ops.axismeld.object_walk('EXEC_DEFAULT', True, direction=direction)


classes = (AXISMELD_OT_object_walk,)
