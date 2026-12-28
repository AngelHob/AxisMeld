# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native viewport HUD switches shared by the menu bar and the space hotbox."""
import sys
from types import MappingProxyType


# Captured label, visible scope, native semantics. Neither the captured Maya
# script nor a user-defined RNA path is an executable part of this mapping.
COMMANDS = MappingProxyType({
    'display.hud_animation_details': (
        'Animation Details', 'Playback Range + Target FPS',
        'Show the effective playback range and scene frame rate in this viewport.'),
    'display.hud_focal_length': (
        'Focal Length', 'Focal Length',
        'Show the viewport or camera lens, or indicate an orthographic projection.'),
    'display.hud_scene_timecode': (
        'Scene Timecode', 'Scene Timecode',
        'Show Blender timecode for the current scene frame.'),
    'display.hud_pick_order': (
        'Component Pick Order', 'Component Pick Order',
        'Number individual vertex, edge or face picks on the active edit mesh in this view (up to 128).'),
    'display.hud_select_details': (
        'Select Details', 'Select Details (Proportional Editing)',
        'Show proportional editing and radius for object or edit mode.'),
    'display.hud_symmetry': (
        'Symmetry', 'Symmetry (Mesh Axes)',
        'Show the symmetry axes of the active mesh.'),
    'display.hud_viewport_renderer': (
        'Viewport Renderer', 'Viewport Renderer',
        'Show the renderer used by the current viewport shading mode.'),
    'display.hud_particle_count': (
        'Particle Count', 'Particle Count (Active System)',
        'Show allocated parent and child particles of the active particle system, including inactive particles.'),
    'display.hud_caps_lock': (
        'Caps Lock', 'Caps Lock (Windows)',
        'Show Caps Lock status when the viewport redraws on Windows.'),
    'display.hud_hik_details': (
        'HIK Details', 'Armature Details (Active Object)',
        'Show the active armature bone count and selected visible bones in Pose Mode.'),
    'display.hud_xgen_info': (
        'XGen Info', 'Hair Curves (Active Object)',
        'Show curve and control point counts on the active Curves object before modifiers.'),
    'display.hud_material_loading': (
        'Material Loading Details', 'Material Loading Details (EEVEE)',
        'EEVEE preview only. Show texture requests in the last sync and pending shader work with engine messages.'),
    'display.hud_cache': (
        'Cache', 'Point Cache (Active Object)',
        'Show point cache frame marks for the active object. Exclude unknown or outdated indexes from the marked count.'),
    'display.hud_current_asset': (
        'Current Asset', 'Current Asset',
        'Show the active object asset and the current collection asset when explicitly set.'),
    'display.hud_camera_names': (
        'Camera Names', 'Camera Names (Camera Data)',
        'Show the camera name inside its view. This edits camera data shared by its users.'),
    'display.hud_current_frame': (
        'Current Frame', 'Current Frame + Object (Global)',
        'Global preference for the current frame and active object name. Requires text overlays.'),
    'display.hud_evaluation': (
        'Evaluation', 'Evaluation Timings',
        'Show evaluation, synchronization and total times in this viewport.'),
    'display.hud_frame_rate': (
        'Frame Rate', 'Playback FPS (Global)',
        'Global preference for measured playback FPS on the current frame line. Visible during playback.'),
    'display.hud_object_details': (
        'Object Details', 'Object Details (Text Overlay)',
        'Toggle general text in this viewport, including object details, frame and view information.'),
    'display.hud_origin_axis': (
        'Origin Axis', 'Origin Axis',
        'Toggle the world axes in this viewport. Restore its previous axis combination when available.'),
    'display.hud_poly_count': (
        'Poly Count', 'Poly Count',
        'Show Blender statistics in this viewport, including selected and total mesh counts.'),
    'display.hud_view_axis': (
        'View Axis', 'View Axis (Global)',
        'Global preference for simple viewport axes. Replaces interactive navigation when enabled.'),
    'display.hud_viewcube': (
        'ViewCube', 'ViewCube Navigation (Global)',
        'Global preference for the Blender navigation gizmo. Replaces simple axes when enabled.'),
    'display.hud_in_view_messages': (
        'In-view Messages', 'In-view Messages (Window Tips)',
        'Briefly show supported snap, handle, X-ray and clipboard tips from this window in this viewport.'),
    'display.hud_in_view_editors': (
        'In-View Editors', 'In-View Editors (Last Operation)',
        'Show Adjust Last Operation in this viewport. With no default tool, T expands supported mesh primitives.'),
})

# Editor runtime bits from ED_axismeld_layout.hh, never data-block properties.
_READOUTS = {
    'display.hud_animation_details': 1 << 0,
    'display.hud_focal_length': 1 << 1,
    'display.hud_scene_timecode': 1 << 2,
    'display.hud_select_details': 1 << 3,
    'display.hud_symmetry': 1 << 4,
    'display.hud_viewport_renderer': 1 << 5,
    'display.hud_particle_count': 1 << 6,
    'display.hud_caps_lock': 1 << 7,
    'display.hud_current_asset': 1 << 8,
    'display.hud_in_view_messages': 1 << 9,
    'display.hud_cache': 1 << 10,
    'display.hud_material_loading': 1 << 11,
    'display.hud_hik_details': 1 << 12,
    'display.hud_xgen_info': 1 << 13,
    'display.hud_pick_order': 1 << 14,
}
_OVERLAYS = {
    'display.hud_evaluation': 'show_performance',
    'display.hud_object_details': 'show_text',
    'display.hud_poly_count': 'show_stats',
}
_PREFERENCES = {
    'display.hud_current_frame': 'show_object_info',
    'display.hud_frame_rate': 'show_playback_fps',
}
_NAVIGATION = {'display.hud_view_axis': 'MINIMAL', 'display.hud_viewcube': 'GIZMO'}
_AXES = ('show_axis_x', 'show_axis_y', 'show_axis_z')
_axis_masks = {}


def _camera_path(view):
    return 'space_data.camera' if view.use_local_camera else 'scene.camera'


def _target(context, command):
    view = getattr(context, 'space_data', None)
    if (command not in COMMANDS or getattr(view, 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'area', None), 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'region', None), 'type', None) != 'WINDOW'):
        return None, ()
    if command == 'display.hud_caps_lock' and sys.platform != 'win32':
        return None, ()
    if command in _READOUTS and _READOUTS[command] >= (1 << 6):
        # Older hosts can clamp new bits to their maximum, enabling unrelated readouts.
        properties = getattr(getattr(view, 'bl_rna', None), 'properties', {})
        required = (_READOUTS[command] << 1) - 1  # Include every lower bit already enabled.
        if getattr(properties.get('axismeld_hud_readouts'), 'hard_max', 0) < required:
            return None, ()
    if command in _READOUTS:
        return view, ('axismeld_hud_readouts',)
    if command in _OVERLAYS:
        return view.overlay, (_OVERLAYS[command],)
    if command in _PREFERENCES:
        return context.preferences.view, (_PREFERENCES[command],)
    if command in _NAVIGATION:
        return context.preferences.view, ('mini_axis_type',)
    if command == 'display.hud_origin_axis':
        return view.overlay, _AXES
    if command == 'display.hud_camera_names':
        camera = (view if view.use_local_camera else context.scene).camera
        data = camera.data if getattr(camera, 'type', None) == 'CAMERA' else None
        return data, ('show_name',)
    return view, ('show_region_hud',)


def command_state(context, command):
    """Read the actual stored setting, including when a parent hides its effect."""
    owner, props = _target(context, command)
    if owner is None or not all(hasattr(owner, p) for p in props):
        return None
    if command in _READOUTS:
        return 'checkbox', bool(owner.axismeld_hud_readouts & _READOUTS[command])
    if command in _NAVIGATION:
        return 'checkbox', owner.mini_axis_type == _NAVIGATION[command]
    return 'checkbox', any(getattr(owner, p) for p in props)


def available(context, command):
    if command == 'display.hud_caps_lock' and sys.platform != 'win32':
        return False, 'Caps Lock status requires Windows'
    if command_state(context, command) is None:
        return False, ('An active camera is required' if command == 'display.hud_camera_names'
                       else 'This HUD setting requires a supported 3D viewport')
    view = context.space_data
    if command == 'display.hud_in_view_editors':
        # Blender creates this region lazily. Until it exists the native getter
        # returns True but the setter cannot change any flag.
        if not any(region.type == 'HUD' for region in context.area.regions):
            return False, 'Run an adjustable operation in this viewport first'
        return True, ''
    if command in _NAVIGATION:
        # Always allow the active global style to be turned off, even when a
        # local view is currently hiding its navigation gizmos.
        if (not (view.show_gizmo and view.show_gizmo_navigate) and
                context.preferences.view.mini_axis_type != _NAVIGATION[command]):
            return False, 'Enable gizmos and navigation in this viewport first'
        return True, ''
    if command in _READOUTS and view.axismeld_hud_readouts & _READOUTS[command]:
        return True, ''
    if not view.overlay.show_overlays:
        return False, 'Enable overlays in this viewport first'
    if command in _READOUTS or command in _PREFERENCES or command == 'display.hud_camera_names':
        if not view.overlay.show_text:
            return False, 'Enable general text in this viewport first'
    if command == 'display.hud_frame_rate' and not context.preferences.view.show_object_info:
        return False, 'Enable Current Frame + Object first'
    if command == 'display.hud_camera_names':
        data, _ = _target(context, command)
        if not data.is_editable or data.is_property_readonly('show_name'):
            return False, 'Camera data is read-only'
    return True, ''


def _toggle_axes(view):
    # Store only numeric identities, never RNA objects. A fresh screen has a
    # new session UID; no custom properties or saved profile values are needed.
    key = (view.id_data.session_uid, view.as_pointer())
    before = tuple(getattr(view.overlay, prop) for prop in _AXES)
    if any(before):
        if len(_axis_masks) >= 128:
            _axis_masks.pop(next(iter(_axis_masks)))
        _axis_masks[key] = before
        target = (False, False, False)
    else:
        target = _axis_masks.pop(key, (True, True, True))
    for prop, value in zip(_AXES, target):
        setattr(view.overlay, prop, value)


def pick_numbers_visible(view):
    """Avoid drawing the same labels again in a temporary vertex preview."""
    return (view.axismeld_hud_readouts & _READOUTS['display.hud_pick_order'] and
            view.axismeld_viewport_hud and view.overlay.show_overlays and view.overlay.show_text)


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    view = context.space_data
    owner, props = _target(context, command)
    if command == 'display.hud_camera_names':
        # Blender's context operator owns the camera datablock undo step.
        import bpy
        return bpy.ops.wm.context_toggle('EXEC_DEFAULT', True, data_path=_camera_path(view) + '.data.show_name')
    if command == 'display.hud_origin_axis':
        _toggle_axes(view)
    elif command in _READOUTS:
        view.axismeld_hud_readouts ^= _READOUTS[command]
    elif command in _NAVIGATION:
        mode = _NAVIGATION[command]
        owner.mini_axis_type = 'NONE' if owner.mini_axis_type == mode else mode
    else:
        setattr(owner, props[0], not getattr(owner, props[0]))
    context.area.tag_redraw()
    return {'FINISHED'}
