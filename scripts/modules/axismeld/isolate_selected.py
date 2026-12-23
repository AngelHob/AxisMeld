# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Load selection into this Maya view, or leave isolation on empty selection."""

KEY = 'display.isolate_selected'


def available(context, key):
    from bl_ui.space_axismeld_layout import is_maya_panel
    from .commands import PRESET_NAME

    window = context.window
    area = context.area
    view = context.space_data
    if (key != KEY or not window or not area or area.type != 'VIEW_3D' or
            not context.region or context.region.type != 'WINDOW' or
            view != area.spaces.active or window.workspace != context.workspace or
            window.scene != context.scene or window.view_layer != context.view_layer or
            not is_maya_panel(context) or context.window_manager.keyconfigs.active.name != PRESET_NAME):
        return False, 'Requires a Maya 3D viewport'
    if context.mode == 'OBJECT':
        # Zero includes ordinary Blender Local View and stale window/layer ownership.
        # An explicit -1 (auto-load new objects off) is still a valid Maya panel.
        if view.local_view is not None and not (
                view.axismeld_isolate_session and view.axismeld_isolate_new_override):
            return False, 'Requires an active Maya object isolation session'
        return True, ''
    if context.mode == 'EDIT_MESH' and tuple(context.tool_settings.mesh_select_mode) == (False, False, True):
        from . import face_isolation
        if face_isolation.supported(context) and (
                view.local_view is None or view.axismeld_isolate_counts()):
            return True, ''
    return False, 'Requires Object Mode or face selection on one supported mesh'


def _toggle():
    import bpy
    op = bpy.ops.view3d.localview
    if not op.poll():
        return {'CANCELLED'}
    return op('EXEC_DEFAULT', False, frame_selected=False, allow_empty=True)


def _objects(context):
    import bpy
    layer = context.view_layer
    local = context.space_data.local_view is not None
    if not local and context.selected_objects:
        return _toggle()
    # Selection outside Local View (for example via the Outliner) also counts.
    if not any(obj.select_get(view_layer=layer) for obj in layer.objects):
        return _toggle() if local else {'FINISHED'}
    load = bpy.ops.view3d.axismeld_isolate_members
    if not local or not load.poll():
        return {'CANCELLED'}
    return load('EXEC_DEFAULT', False, action='LOAD')


def _faces(context):
    import bmesh
    from . import view_isolation

    view = context.space_data
    mesh = context.edit_object.data
    if not mesh.total_face_sel:
        if mesh.total_vert_sel or mesh.total_edge_sel:
            return {'CANCELLED'}
        return _toggle() if view.local_view is not None else {'FINISHED'}

    # Match native face ordinals without mutating dirty element indices.
    bm = bmesh.from_edit_mesh(mesh)
    faces = tuple(i for i, face in enumerate(bm.faces) if face.select and not face.hide)
    if len(faces) != mesh.total_face_sel:
        return {'CANCELLED'}
    with view_isolation.changing_faces(context):
        if not view.axismeld_restore_faces(faces):
            raise view_isolation.IsolationError('FACE_MEMBERS')
    return {'FINISHED'}


def run(context, key):
    try:
        if not available(context, key)[0] or context.window.modal_operators:
            return {'CANCELLED'}
        return _objects(context) if context.mode == 'OBJECT' else _faces(context)
    except (ReferenceError, RuntimeError, ValueError, TypeError):
        return {'CANCELLED'}
