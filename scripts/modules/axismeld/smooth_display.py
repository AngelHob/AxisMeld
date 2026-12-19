# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-scoped viewport subdivision. No inference from a pre-existing stack."""

from secrets import token_hex

import bmesh
import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, StringProperty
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


def _knife_source(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    from . import menubar_runtime

    if (context.mode != 'EDIT_MESH' or getattr(context.area, 'type', '') != 'VIEW_3D' or
            not is_maya_panel(context) or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != 'AxisMeld_Maya_2026'):
        return None
    tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    if not tool or tool.idname != 'builtin.knife':
        return None
    token = menubar_runtime.source_token(context)
    source = menubar_runtime._from_token(context, token, True)
    if source and source.area == context.area:
        return source, token
    return None


def _knife_stamp(context, token, target):
    if not target:
        return ''
    obj, mod = target
    preview = (_signature(obj, mod), mod.show_viewport, mod.show_on_cage) if mod else None
    return repr((token, context.workspace.session_uid, obj.session_uid, obj.data.session_uid, preview))


def draw_knife_preview(context, layout, tool):
    from bl_ui.space_axismeld_layout import _t
    from . import menubar_runtime

    request = _knife_source(context)
    if not request or tool.idname != 'builtin.knife':
        return
    source, token = request
    with menubar_runtime._override(source):
        target = _target(bpy.context)
        stamp = _knife_stamp(bpy.context, token, target)
        enabled = _allowed(bpy.context, 'BOTH', target)
    row = layout.row()
    row.operator_context = 'EXEC_DEFAULT'
    row.enabled = enabled
    button = row.operator('axismeld.smooth_display', icon='MOD_SUBSURF', translate=False,
                          text=_t(context, 'Show Cage and Smooth Mesh', '显示笼与平滑结果'))
    button.mode = 'BOTH'
    button.knife_source = stamp or '-'


class AXISMELD_OT_smooth_display(Operator):
    bl_idname = 'axismeld.smooth_display'
    bl_label = 'Smooth Mesh Preview'
    bl_options = {'INTERNAL', 'UNDO'}

    mode: EnumProperty(items=(('BASE', 'Original', ''), ('BOTH', 'Cage and Smooth', ''),
                              ('SMOOTH', 'Smooth', '')), options={'SKIP_SAVE'})
    knife_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if not properties.knife_source:
            return cls.bl_label
        from bl_ui.space_axismeld_layout import _t
        return _t(context,
                  'Show the edit cage and smooth mesh once. Requires overlays. Adds a managed '
                  'viewport subdivision modifier on first use, saved with the object across views. '
                  'The default 1 key hides the preview and keeps the modifier.',
                  '显示编辑笼与平滑结果，需开启叠加层。首次使用会添加受管的视窗细分修改器，'
                  '各视图共享并随物体保存。默认按 1 隐藏预览，保留修改器。')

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
        if not self.knife_source:
            return self._apply_preview(context, _target(context))
        from . import menubar_runtime
        request = _knife_source(context)
        if (self.mode != 'BOTH' or not request or
                any(op.bl_idname == 'MESH_OT_knife_tool' for op in context.window.modal_operators)):
            return {'CANCELLED'}
        source, token = request
        with menubar_runtime._override(source):
            target = _target(bpy.context)
            if self.knife_source != _knife_stamp(bpy.context, token, target):
                return {'CANCELLED'}
            return self._apply_preview(bpy.context, target)

    def _apply_preview(self, context, target):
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
