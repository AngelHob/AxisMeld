# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-scoped viewport subdivision. No inference from a pre-existing stack."""

from secrets import token_hex

import bmesh
import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty
from bpy.types import Operator

from .modeling_mesh import SMOOTH_DISPLAY

_owned = {}
_issued = {}


@persistent
def _clear(_unused):
    _owned.clear()
    _issued.clear()


def _signature(obj, mod, *, level=None):
    # The UID alone can repeat when a user replaces a modifier of the same type.
    return (obj.data.session_uid, mod.name, mod.persistent_uid, mod.subdivision_type,
            mod.levels if level is None else level, mod.render_levels, mod.quality, mod.show_render, mod.show_in_editmode,
            mod.show_only_control_edges, mod.use_creases, mod.use_limit_surface,
            mod.use_custom_normals, mod.use_adaptive_subdivision, mod.boundary_smooth)


def _target(context):
    obj = context.active_object
    view = context.space_data
    if (context.mode not in {'OBJECT', 'EDIT_MESH'} or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or not context.scene or not context.scene.is_editable or
            not obj or obj.type != 'MESH' or obj.library or obj.override_library or
            not obj.is_editable or not obj.data.is_editable or obj.data.users != 1 or
            obj.data.library or obj.data.override_library or obj.animation_data or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    if context.mode == 'OBJECT':
        if tuple(context.selected_objects) != (obj,):
            return None
    elif tuple(context.objects_in_mode) != (obj,):
        return None
    if not obj.modifiers:
        return obj, None
    if len(obj.modifiers) == 1:
        mod = obj.modifiers[0]
        if mod.type == 'SUBSURF' and obj.session_uid in _owned:
            signature = _signature(obj, mod)
            if signature == _owned[obj.session_uid] or signature in _issued.get(obj.session_uid, ()):
                return obj, mod
    return None


def _allowed(context, mode, target):
    if target is None:
        return False
    obj, mod = target
    if mode == 'BASE':
        return mod is not None and mod.show_viewport
    if mode == 'BOTH' and (context.mode != 'EDIT_MESH' or not context.space_data.overlay.show_overlays):
        return False
    render = context.scene.render
    if render.use_simplify and render.simplify_subdivision == 0:
        return False
    if context.mode == 'OBJECT' and not _fits(obj.data, mod.levels if mod else 2):
        return False
    return not mod or not mod.show_viewport or mod.show_on_cage != (mode == 'SMOOTH')


def _limit(level):
    # Four quads per input corner at level two, sixteen at level three.
    return 62_500 if level == 3 else 250_000


def _fits(mesh, level=2):
    return (0 < len(mesh.loops) <= _limit(level) and len(mesh.vertices) <= 250_000 and
            len(mesh.edges) <= 300_000)


def _fits_edit(mesh, level=2):
    bm = bmesh.from_edit_mesh(mesh)
    if not (0 < len(bm.faces) <= 83_333 and len(bm.verts) <= 250_000 and len(bm.edges) <= 300_000):
        return False
    return sum(len(face.verts) for face in bm.faces) <= _limit(level)


def _switch(obj, mod, mode):
    if mod is None:
        mod = obj.modifiers.new('AxisMeld Preview ' + token_hex(6), 'SUBSURF')
        try:
            mod.show_render = False
            mod.levels = 2
            mod.show_in_editmode = True
            mod.show_on_cage = mode == 'SMOOTH'
            mod.show_viewport = True
            if (mod.show_render or mod.levels != 2 or not mod.show_in_editmode or
                    not mod.show_viewport or mod.show_on_cage != (mode == 'SMOOTH')):
                raise ValueError
            _owned[obj.session_uid] = _signature(obj, mod)
            _issued.pop(obj.session_uid, None)
        except Exception:
            obj.modifiers.remove(mod)
            raise
        return

    previous = mod.show_viewport, mod.show_on_cage
    try:
        if mode == 'BASE':
            mod.show_viewport = False
        else:
            mod.show_on_cage = mode == 'SMOOTH'
            mod.show_viewport = True
    except Exception:
        mod.show_viewport, mod.show_on_cage = previous
        raise


class AXISMELD_OT_smooth_display(Operator):
    bl_idname = 'axismeld.smooth_display'
    bl_label = 'Smooth Mesh Preview'
    bl_options = {'INTERNAL', 'UNDO'}

    mode: EnumProperty(items=(('BASE', 'Original', ''), ('BOTH', 'Cage and Smooth', ''),
                              ('SMOOTH', 'Smooth', '')), options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        if _clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(_clear)

    @classmethod
    def unregister(cls):
        _clear(None)
        if _clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(_clear)

    def execute(self, context):
        target = _target(context)
        if not _allowed(context, self.mode, target):
            return {'CANCELLED'}
        obj, mod = target
        if tuple(obj.users_scene) != (context.scene,):
            return {'CANCELLED'}
        level = mod.levels if mod else 2
        if self.mode != 'BASE' and context.mode == 'EDIT_MESH' and not _fits_edit(obj.data, level):
            self.report({'WARNING'}, 'Fine preview requires faces and at most 62,500 mesh corners'
                        if level == 3 else 'Preview requires faces and at most 250,000 mesh corners')
            return {'CANCELLED'}
        try:
            _switch(obj, mod, self.mode)
        except (RuntimeError, TypeError, AttributeError, ValueError):
            self.report({'WARNING'}, 'Could not change the viewport subdivision preview')
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {
    key: (lambda context, mode=mode: _allowed(context, mode, _target(context)))
    for key, (mode, _label, _hint) in SMOOTH_DISPLAY.items()
}
