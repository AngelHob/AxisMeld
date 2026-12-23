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


@persistent
def _clear(_unused):
    _owned.clear()


def _signature(obj, mod, *, level=None):
    # The UID alone can repeat when a user replaces a modifier of the same type.
    return (obj.data.session_uid, mod.name, mod.persistent_uid, mod.subdivision_type,
            mod.levels if level is None else level, mod.render_levels, mod.quality, mod.show_render, mod.show_in_editmode,
            mod.show_only_control_edges, mod.use_creases, mod.use_limit_surface,
            mod.use_custom_normals, mod.use_adaptive_subdivision, mod.boundary_smooth,
            getattr(mod, 'axismeld_preview', False))


def _owns(obj, mod):
    # Levels Viewport is user-editable. Snapshot consumers still use the full signature.
    return (mod.type == 'SUBSURF' and obj.session_uid in _owned and
            _signature(obj, mod, level=0) == _owned[obj.session_uid])


def _member(context, obj):
    """Check ownership independently of selection for callers that draw the original cage."""
    from . import context_view

    view = context.space_data
    if (context.mode not in {'OBJECT', 'EDIT_MESH'} or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or not context.scene or not context.scene.is_editable or
            not obj or obj.type != 'MESH' or obj.library or obj.override_library or obj.is_evaluated or
            not obj.is_editable or not obj.data.is_editable or obj.data.users != 1 or
            obj.data.library or obj.data.override_library or obj.animation_data or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            context_view.camera_hidden(context, obj)):
        return None
    if not obj.modifiers:
        return obj, None
    if len(obj.modifiers) == 1:
        mod = obj.modifiers[0]
        if _owns(obj, mod):
            return obj, mod
    return None


def _members(context):
    if context.mode not in {'OBJECT', 'EDIT_MESH'}:
        return ()
    objects = tuple(context.selected_objects if context.mode == 'OBJECT' else context.objects_in_mode)
    if not objects or context.active_object not in objects:
        return ()
    result = []
    for obj in objects:
        target = _member(context, obj)
        if not target:
            return ()
        result.append(target)
    return tuple(result)


def _target(context):
    """Single-target entry for tools explicitly bound to the active mesh."""
    if context.mode not in {'OBJECT', 'EDIT_MESH'}:
        return None
    obj = context.active_object
    objects = context.selected_objects if context.mode == 'OBJECT' else context.objects_in_mode
    return _member(context, obj) if tuple(objects) == (obj,) else None


def _can_show_cage(context, obj):
    view = context.space_data
    if not view.overlay.show_overlays:
        return False
    if context.mode == 'EDIT_MESH':
        return True
    from . import polygon_display
    return (polygon_display.in_maya(context) and polygon_display.can_draw(context) and
            view.shading.type != 'RENDERED' and context.region_data and not context.region_data.use_clip_planes and
            obj.display_type != 'BOUNDS' and not obj.data.shape_keys)


def _allowed(context, mode, target, *, check_size=True):
    if target is None:
        return False
    obj, mod = target
    if mode == 'BASE':
        return mod is not None and mod.show_viewport
    if mode == 'BOTH' and not _can_show_cage(context, obj):
        return False
    render = context.scene.render
    if render.use_simplify and render.simplify_subdivision == 0:
        return False
    if check_size and context.mode == 'OBJECT' and not _fits(obj.data, mod.levels if mod else 2):
        return False
    return not mod or not mod.show_viewport or mod.show_on_cage != (mode == 'SMOOTH')


def _limit(level):
    # Four quads per input corner at level two, sixteen at level three.
    return 250_000 // (4 ** max(0, level - 2)) if level > 0 else 0


def _fits(mesh, level=2):
    return (0 < len(mesh.loops) <= _limit(level) and len(mesh.vertices) <= 250_000 and
            len(mesh.edges) <= 300_000)


def _fits_edit(mesh, level=2):
    bm = bmesh.from_edit_mesh(mesh)
    if not (0 < len(bm.faces) <= 83_333 and len(bm.verts) <= 250_000 and len(bm.edges) <= 300_000):
        return False
    return sum(len(face.verts) for face in bm.faces) <= _limit(level)


def _fits_batch(targets, *, edit):
    # Count output patches at a common level-two cost. Keep the original tighter
    # per-mesh caps as well. This is deliberately skipped when hiding previews.
    vertices = edges = corners = 0
    for obj, level in targets:
        mesh = obj.data
        if edit:
            bm = bmesh.from_edit_mesh(mesh)
            if not 0 < len(bm.faces) <= 83_333:
                return False
            vertices += len(bm.verts)
            edges += len(bm.edges)
            size = sum(len(face.verts) for face in bm.faces)
        else:
            vertices += len(mesh.vertices)
            edges += len(mesh.edges)
            size = len(mesh.loops)
        if not 0 < size <= _limit(level):
            return False
        corners += size * (4 ** max(0, level - 2))
        if vertices > 250_000 or edges > 300_000 or corners > 250_000:
            return False
    return True


def _busy(context):
    return (context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            bpy.app.is_job_running('RENDER') or bpy.app.is_job_running('OBJECT_BAKE'))


def _changes(context, mode):
    """Reject unsupported members before filtering out those already at the requested display."""
    if _busy(context):
        return ()
    changes = []
    for obj, mod in _members(context):
        if mode == 'BASE':
            if mod and mod.show_viewport:
                changes.append((obj, mod))
            continue
        if mode == 'BOTH' and not _can_show_cage(context, obj):
            return ()
        if mod and mod.show_viewport and mod.show_on_cage == (mode == 'SMOOTH'):
            continue
        if not _allowed(context, mode, (obj, mod), check_size=False):
            return ()
        changes.append((obj, mod))
    # Let existing previews reach execute for an explicit budget diagnostic after manual edits.
    if (mode != 'BASE' and context.mode == 'OBJECT' and not any(mod for _, mod in changes) and
            not _fits_batch(((obj, 2) for obj, _ in changes), edit=False)):
        return ()
    return tuple(changes)


def _one_scene(context, members):
    # Object.users_scene traverses every scene for every object. Do that at most once.
    objects = {obj for obj, _ in members}
    return all(not any(obj in objects for obj in scene.objects)
               for scene in bpy.data.scenes if scene != context.scene)


def _switch(obj, mod, mode):
    if mod is None:
        mod = obj.modifiers.new('AxisMeld Preview ' + token_hex(6), 'SUBSURF')
        try:
            mod.show_render = False
            if hasattr(mod, 'axismeld_preview'):
                mod.axismeld_preview = True
            mod.levels = 2
            mod.show_in_editmode = True
            mod.show_on_cage = mode == 'SMOOTH'
            mod.show_viewport = True
            if (mod.show_render or mod.levels != 2 or not mod.show_in_editmode or
                    not mod.show_viewport or mod.show_on_cage != (mode == 'SMOOTH')):
                raise ValueError
            _owned[obj.session_uid] = _signature(obj, mod, level=0)
        except Exception:
            obj.modifiers.remove(mod)
            raise
        return mod

    previous = mod.show_viewport, mod.show_on_cage
    try:
        if mode == 'BASE':
            mod.show_viewport = False
        else:
            mod.show_on_cage = mode == 'SMOOTH'
            mod.show_viewport = True
        if mod.show_viewport != (mode != 'BASE') or (mode != 'BASE' and mod.show_on_cage != (mode == 'SMOOTH')):
            raise ValueError('Unexpected subdivision preview settings')
    except Exception:
        mod.show_viewport, mod.show_on_cage = previous
        raise
    return mod


def _restore_batch(touched):
    restored = True
    for obj, mod, previous, registration in reversed(touched):
        try:
            if previous is None:
                # This exact RNA handle was created in the current operation.
                obj.modifiers.remove(mod)
                if registration is None:
                    _owned.pop(obj.session_uid, None)
                else:
                    _owned[obj.session_uid] = registration
            else:
                mod.show_viewport, mod.show_on_cage = previous
                restored &= (mod.show_viewport, mod.show_on_cage) == previous
        except (AttributeError, ReferenceError, TypeError, ValueError, RuntimeError):
            restored = False
    return restored


def _apply_batch(operator, context, changes):
    if not changes:
        return {'CANCELLED'}
    if not _one_scene(context, changes):
        operator.report({'WARNING'}, 'Use a preview in a single scene')
        return {'CANCELLED'}
    mode = operator.mode
    if mode != 'BASE':
        levels = [(obj, mod.levels if mod else 2) for obj, mod in changes]
        if any(level == 0 for _, level in levels):
            operator.report({'WARNING'}, 'Set Levels Viewport to at least 1 to show subdivision')
            return {'CANCELLED'}
        if not _fits_batch(levels, edit=context.mode == 'EDIT_MESH'):
            operator.report({'WARNING'}, 'Preview exceeds the mesh budget or has no faces. Lower Levels Viewport')
            return {'CANCELLED'}
    touched = []
    try:
        for obj, mod in changes:
            previous = (mod.show_viewport, mod.show_on_cage) if mod else None
            registration = _owned.get(obj.session_uid)
            actual = _switch(obj, mod, mode)
            touched.append((obj, actual, previous, registration))
        if mode == 'BOTH':
            from . import subdiv_components
            subdiv_components.watch_cages(tuple(obj for obj, _ in changes))
    except (AttributeError, RuntimeError, ReferenceError, TypeError, ValueError, OverflowError, MemoryError):
        if not _restore_batch(touched):
            operator.report({'ERROR'}, 'Incomplete rollback. Undo this operation.')
            return {'FINISHED'}
        operator.report({'WARNING'}, 'Could not change the viewport subdivision preview')
        return {'CANCELLED'}
    return {'FINISHED'}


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
    button = row.operator('view3d.axismeld_smooth_display', icon='MOD_SUBSURF', translate=False,
                          text=_t(context, 'Show Cage and Smooth Mesh', '显示笼与平滑结果'))
    button.mode = 'BOTH'
    button.knife_source = stamp or '-'


class VIEW3D_OT_axismeld_smooth_display(Operator):
    bl_idname = 'view3d.axismeld_smooth_display'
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
            return _apply_batch(self, context, _changes(context, self.mode))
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
            if not _allowed(bpy.context, self.mode, target):
                return {'CANCELLED'}
            return _apply_batch(self, bpy.context, (target,))


COMMAND_POLLS = {
    key: (lambda context, mode=mode: bool(_changes(context, mode)))
    for key, (mode, _label, _hint) in SMOOTH_DISPLAY.items()
}
