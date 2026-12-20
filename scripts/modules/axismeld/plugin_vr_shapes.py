# SPDX-FileCopyrightText: 2021-2023 Blender Foundation
# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Snapshot registered VR Scene Inspection custom landmarks as plain world-space lines."""

from math import isfinite, pi

import bpy
from mathutils import Euler, Vector


_COLOR = (0.2, 1.0, 0.6)
_MAX_LINES = 512
_UNAVAILABLE = 'Show VR landmarks, overlays and gizmos in the source 3D Viewport'
_EMPTY = 'Add a Custom Pose VR landmark without an object reference'
_DYNAMIC = 'Animated VR landmarks cannot be captured as static lines'
_LIMIT = 'At most 64 static VR landmarks can be captured'
_INVALID = 'Invalid VR landmark geometry or unavailable source view'
_ERRORS = (AttributeError, IndexError, KeyError, ArithmeticError, ReferenceError, RuntimeError, TypeError)


def _registered():
    # The add-on can be enabled on a build with only the informational panel.
    group = bpy.types.GizmoGroup.bl_rna_get_subclass_py('VIEW3D_GGT_vr_landmarks')
    cone = bpy.types.Gizmo.bl_rna_get_subclass_py('VIEW_3D_GT_vr_camera_cone')
    return (group is not None and cone is not None and
            group.__module__ == cone.__module__ == 'viewport_vr_preview.operators' and
            bpy.types.Scene.bl_rna.properties['vr_landmarks'].fixed_type.identifier == 'VRLandmark' and
            hasattr(bpy.types.View3DShading, 'vr_show_landmarks'))


_GUIDES = (
    ('VIEW3D_GGT_vr_viewer_pose', 'vr_show_virtual_camera'),
    ('VIEW3D_GGT_vr_controller_poses', 'vr_show_controllers'),
    ('VIEW3D_GGT_vr_landmarks', 'vr_show_landmarks'),
    ('VIEW3D_GGT_vr_captures', 'vr_show_captures'),
)
FILTERS = ('PLUGINS', 'PLUGIN_SHAPES')


def _switches(view, action):
    if action not in FILTERS or not view or view.type != 'VIEW_3D' or not _registered():
        return ()
    shading = view.shading
    fields = []
    for group_id, prop in _GUIDES:
        group = bpy.types.GizmoGroup.bl_rna_get_subclass_py(group_id)
        if (group is None or group.__module__ != 'viewport_vr_preview.operators' or
                not isinstance(getattr(shading, prop, None), bool) or shading.is_property_readonly(prop)):
            return ()
        fields.append((shading, prop))
    if action == 'PLUGINS':
        fields.append((view.overlay, 'show_annotation'))
    return fields


def can_toggle(context):
    try:
        return bool(_switches(context.space_data, 'PLUGIN_SHAPES'))
    except (*_ERRORS, ValueError):
        return False


def checked(view, action):
    try:
        switches = _switches(view, action)
        return bool(switches) and all(getattr(owner, key) for owner, key in switches)
    except (*_ERRORS, ValueError):
        return False


def toggle(view, action):
    changes = []
    try:
        snapshot = [(owner, key, getattr(owner, key)) for owner, key in _switches(view, action)]
        if not snapshot:
            return False
        show = not all(value for _owner, _key, value in snapshot)
        for owner, key, value in snapshot:
            if value != show:
                changes.append((owner, key, value))
                setattr(owner, key, show)
        return True
    except (*_ERRORS, ValueError):
        for owner, key, value in reversed(changes):
            try:
                setattr(owner, key, value)
            except (*_ERRORS, ValueError):
                pass
        return False


def _source(context):
    view = context.space_data
    if (not context.window or not context.area or context.area.type != 'VIEW_3D' or
            not view or view.type != 'VIEW_3D' or context.area.spaces.active != view or
            context.window.scene != context.scene or context.window.screen != context.screen or
            not any(area == context.area for area in context.screen.areas) or
            not view.show_gizmo or not view.overlay.show_overlays or
            not _registered() or not view.shading.vr_show_landmarks):
        raise ValueError(_UNAVAILABLE)
    return context.scene


def _custom(scene):
    for item in scene.vr_landmarks:
        if item.type == 'CUSTOM' and item.base_pose_object is None:
            yield item


def available(context):
    """Cheap menu gate. Only an explicit export reads animation data and coordinates."""
    try:
        return next(_custom(_source(context)), None) is not None
    except (*_ERRORS, ValueError):
        return False


def _animated(scene):
    data = scene.animation_data
    if not data:
        return False

    def touches(curves):
        return any(fc.data_path.startswith(('vr_landmarks[', '["vr_landmarks"]')) for fc in curves)

    if touches(data.drivers):
        return True
    # A scene may have unrelated render or audio animation. Inspect only assigned slots.
    actions = set()
    if data.action:
        actions.add((data.action, data.action_slot_handle))
    pending = [strip for track in data.nla_tracks for strip in track.strips]
    while pending:
        strip = pending.pop()
        if strip.type == 'META':
            pending.extend(strip.strips)
        elif strip.type == 'CLIP' and strip.action:
            actions.add((strip.action, strip.action_slot_handle))
    for action, slot in actions:
        for layer in action.layers:
            for strip in layer.strips:
                if strip.type != 'KEYFRAME':
                    return True
                if any((not slot or bag.slot_handle == slot) and touches(bag.fcurves)
                       for bag in strip.channelbags):
                    return True
    return False


def segments(context):
    """Return all eligible cones or raise ValueError without publishing a partial snapshot."""
    try:
        scene = _source(context)
        if _animated(scene):
            raise ValueError(_DYNAMIC)
        prefs = context.preferences
        # VIEW3D_GT_vr_camera_cone divides by the preference. Its SCALE group then
        # multiplies by UI_SCALE_FAC (wm_gizmo_calculate_scale), independent of depth.
        size = prefs.system.ui_scale / prefs.view.ui_scale
        if not isfinite(size) or size <= 0:
            raise ValueError(_INVALID)
        corners = tuple(Vector((x * size / 3, y * size / 4, -size))
                        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
        result = []
        for landmark in _custom(scene):
            if len(result) + 8 > _MAX_LINES:
                raise ValueError(_LIMIT)
            origin = tuple(landmark.base_pose_location)
            angle = landmark.base_pose_angle
            if not all(map(isfinite, (*origin, angle))):
                raise ValueError(_INVALID)
            # Same basis as viewport_vr_preview/operators.py, VIEW3D_GGT_vr_landmarks.
            rotation = Euler((pi / 2, 0.0, angle), 'XYZ').to_matrix()
            offset = Vector(origin)
            frame = tuple(tuple(offset + rotation @ v) for v in corners)
            if (not all(isfinite(x) for p in frame for x in p) or
                    len(set(frame)) != 4 or origin in frame):
                raise ValueError(_INVALID)
            result.extend(a + b + _COLOR for a, b in zip(frame, frame[1:] + frame[:1]))
            result.extend(origin + point + _COLOR for point in frame)
        if not result:
            raise ValueError(_EMPTY)
        return tuple(result)
    except _ERRORS as exc:
        raise ValueError(_INVALID) from exc
