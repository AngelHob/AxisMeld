# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cycle Pose Mode bone overlays in the invoking viewport."""

KEY = 'view.cycle_rig_display'

# (show_bones, show_xray_bone). Native hidden states are never claimed on first use.
_XRAY = (True, True)
_NORMAL = (True, False)
_HIDDEN = (False, False)
_expected = {}


def _clear(_filepath):
    _expected.clear()


def _identity(context):
    view = context.space_data
    return (context.workspace.session_uid, context.screen.session_uid, context.area.as_pointer(),
            view.as_pointer(), view.region_3d.as_pointer())


def _actual(overlay):
    return overlay.show_bones, overlay.show_xray_bone


def available(context, key=KEY):
    view = getattr(context, 'space_data', None)
    if (key != KEY or getattr(view, 'type', None) != 'VIEW_3D' or
            not context.area or context.area.spaces.active != view or not view.region_3d or
            not context.workspace or not context.screen or context.mode != 'POSE'):
        return False, "Use Pose Mode in a 3D Viewport"
    overlay = view.overlay
    identity = _identity(context)
    if _expected.get(identity) != _actual(overlay):
        # A manual change supersedes this viewport's previous step.
        _expected.pop(identity, None)
    if not overlay.show_bones and identity not in _expected:
        return False, "Show Bones before cycling bone display"
    if (not overlay.show_overlays or not view.show_object_viewport_armature or
            not view.show_object_select_armature):
        return False, "Enable overlays and allow armature display and selection"
    obj = context.pose_object
    if (not obj or obj != context.active_object or obj.type != 'ARMATURE' or obj.hide_select or
            obj.display_type == 'BOUNDS' or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return False, "Use a visible, selectable active armature"
    if overlay.is_property_readonly('show_bones') or overlay.is_property_readonly('show_xray_bone'):
        return False, "Bone overlays are read-only"
    return True, ""


def _apply(overlay, flags):
    bones, xray = flags
    if overlay.show_bones != bones:
        overlay.show_bones = bones
    if overlay.show_xray_bone != xray:
        overlay.show_xray_bone = xray


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}

    import bpy

    identity = _identity(context)
    overlay = context.space_data.overlay
    before = _actual(overlay)
    if before == _XRAY:
        target = _NORMAL
    elif _expected.get(identity) == _NORMAL:
        target = _HIDDEN
    else:
        target = _XRAY
    try:
        _apply(overlay, target)
    except (AttributeError, TypeError, RuntimeError, ValueError):
        _apply(overlay, before)
        return {'CANCELLED'}

    handlers = bpy.app.handlers.load_pre
    if target == _XRAY:
        _expected.pop(identity, None)
        if not _expected and _clear in handlers:
            handlers.remove(_clear)
    else:
        _expected[identity] = target
        if _clear not in handlers:
            handlers.append(_clear)
    return {'FINISHED'}
