# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""View and session gesture switches. Geometric eligibility belongs to the native operator."""

DUPLICATE = 'transform.shift_duplicate'
EXTRUDE = 'transform.shift_extrude'
TWEAK = 'transform.tweak'
TRACKBALL = 'transform.free_rotate'
POSITIVE = 'transform.positive_drag'
PRESERVE_UV = 'transform.preserve_uv'
UV_ROWS = {f'tools.{tool}_menu.preserve_uv': f'tools.{tool}_menu' for tool in ('move', 'rotate', 'scale')}
COMMANDS = {
    PRESERVE_UV: ('Preserve UVs',
                  'Preserve UVs during W/E/R mesh drags in this view. Other face attributes are unchanged.'),
    EXTRUDE: ('Shift Extrude',
                'Shift-drag an axis to extrude one flat triangle or quad. Rotate clear of the face or inset without collapsing sides.'),
    TWEAK: ('Tweak Mode',
                'Hide transform handles and middle-drag the selection. Hold backtick temporarily over a mesh or empty space.'),
    TRACKBALL: ('Free Rotate',
                'Allow free rotation by dragging the blank center of the Rotate manipulator in this view.'),
    POSITIVE: ('Prevent Flip While Scaling',
                'Drag across the center without flipping. A zero scale or explicit negative input is still possible.'),
    DUPLICATE: ('Shift Duplicate',
                'Shift-drag a transform axis to duplicate a single static mesh. Materials remain shared.'),
}
_FIELDS = {
    PRESERVE_UV: ('space_data', 'axismeld_preserve_uv'),
    EXTRUDE: ('window_manager', 'axismeld_shift_extrude'),
    TWEAK: ('window_manager', 'axismeld_tweak'),
    TRACKBALL: ('space_data', 'axismeld_free_rotate'),
    POSITIVE: ('space_data', 'axismeld_prevent_negative_scale'),
    DUPLICATE: ('window_manager', 'axismeld_shift_duplicate'),
}


def _owner(context, command):
    scope, field = _FIELDS[command]
    return getattr(context, scope, None), field


def _scene_corrects(context):
    return bool(getattr(getattr(context, 'tool_settings', None), 'use_transform_correct_face_attributes', False))


def _uv_available(context, enabled):
    from bl_ui.space_axismeld_layout import is_maya_panel

    if getattr(context.region, 'type', None) != 'WINDOW' or not is_maya_panel(context):
        return False, 'Preserve UVs requires a Maya 3D View.'
    if _scene_corrects(context):
        return False, 'Scene Correct Face Attributes is on. It also corrects non-UV attributes. Change it in the native transform options.'
    if enabled:
        return True, ''
    if context.mode == 'EDIT_MESH':
        import bmesh
        for obj in context.objects_in_mode_unique_data:
            mesh = obj.data
            if (obj.type != 'MESH' or not mesh.is_editable or not mesh.is_editmode or
                    obj.active_shape_key_index > 0 or any(mod.type == 'MULTIRES' for mod in obj.modifiers)):
                continue
            # Edit-mode counts and layer metadata only. Do not verify/create a UV layer.
            bm = bmesh.from_edit_mesh(mesh)
            if len(bm.faces) and any(name and not name.startswith('.') for name in bm.loops.layers.uv.keys()):
                return True, ''
    return False, 'Edit the basis shape of a mesh with faces, a visible UV map and no Multiresolution modifier.'


def available(context, command):
    if command not in _FIELDS or getattr(getattr(context, 'space_data', None), 'type', None) != 'VIEW_3D':
        return False, 'Requires a 3D View.'
    owner, field = _owner(context, command)
    if not hasattr(owner, field):
        return False, 'This gesture requires the matching AxisMeld interaction build.'
    if command == PRESERVE_UV:
        return _uv_available(context, getattr(owner, field))
    return True, ''


def state(context, command):
    owner, field = _owner(context, command)
    if command == PRESERVE_UV and _scene_corrects(context):
        return 'checkbox', True
    return 'checkbox', bool(getattr(owner, field, False))


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    owner, field = _owner(context, command)
    setattr(owner, field, not getattr(owner, field))
    context.area.tag_redraw()
    return {'FINISHED'}
