# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A guided entry to Blender armatures and the existing guarded bind menu."""

from math import isfinite

import bpy
from bpy.props import EnumProperty, StringProperty
from mathutils import Vector

from . import context_view, menubar_runtime, paint_return, set_management
from .cleanup_selection import _text
from .translations import iface


KEY = 'window.quick_rig'
_RIGIFY = 'ARMATURE_MT_rigify_metarigs'
_BUSY = 'Use Object Mode in an editable Maya viewport with Undo enabled'
_STALE = 'Rigging source or selection changed. Reopen Quick Rig.'
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def target(context, key=KEY):
    try:
        win, scene, layer = context.window, context.scene, context.view_layer
        prefs = context.preferences.edit
        if (key != KEY or not paint_return._maya(context) or not context.region_data or
                win.workspace != context.workspace or win.screen != context.screen or
                win.scene != scene or win.view_layer != layer or context.mode != 'OBJECT' or
                not set_management.writable(scene) or not prefs.use_global_undo or not prefs.undo_steps or
                context.screen.is_animation_playing or context.window_manager.is_interface_locked or
                context.space_data.local_view or context.space_data.use_local_collections):
            return None
        active = layer.objects.active
        rows = tuple(sorted((ob.session_uid, ob.data.session_uid if ob.data else 0, ob.type, ob.name)
                            for ob in context.selected_objects))
        return (win.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
                context.area.as_pointer(), context.space_data.as_pointer(), context.region.as_pointer(),
                scene.session_uid, layer.as_pointer(), layer.active_layer_collection.as_pointer(),
                context.collection.session_uid, active.session_uid if active else 0, rows)
    except _ERRORS:
        return None


def available(context, key=KEY):
    return (True, '') if target(context, key) else (False, _BUSY)


def _visible(ctx, obj):
    return (not obj.hide_select and not obj.is_evaluated and obj.mode == 'OBJECT' and
            obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) and
            not context_view.camera_hidden(ctx, obj))


def _can_add(ctx):
    view = ctx.space_data
    layer = ctx.view_layer.active_layer_collection
    col = layer.collection
    return (view.show_object_viewport_armature and view.show_object_select_armature and
            view.overlay.show_overlays and view.overlay.show_bones and layer.is_visible and
            not layer.exclude and col == ctx.collection and set_management.writable(col) and
            not col.hide_select and not col.hide_viewport and bpy.ops.object.armature_add.poll())


def _fit(ctx):
    obj = ctx.active_object
    if (not obj or obj.type != 'MESH' or tuple(ctx.selected_objects) != (obj,) or
            obj != ctx.view_layer.objects.active or not _visible(ctx, obj)):
        return None
    graph = ctx.view_layer.depsgraph
    frame = ctx.scene.frame_current_final
    if not graph or graph.mode != 'VIEWPORT' or graph.scene_eval.frame_current_final != frame:
        return None
    evaluated = obj.evaluated_get(graph)
    if (not evaluated or not evaluated.is_evaluated or evaluated.original != obj or
            not evaluated.data or not evaluated.data.vertices):
        return None
    corners = [evaluated.matrix_world @ Vector(p) for p in evaluated.bound_box]
    if not all(isfinite(v) for p in corners for v in p):
        return None
    axes = tuple(zip(*corners))
    center = tuple((min(axis) + max(axis)) * .5 for axis in axes)
    length = max(max(axis) - min(axis) for axis in axes) * .25
    if not 1e-4 <= length <= 1e6:
        return None
    return frame, center, length


def _armature(ctx):
    obj = ctx.active_object
    if (obj and obj.type == 'ARMATURE' and obj == ctx.view_layer.objects.active and
            obj.select_get(view_layer=ctx.view_layer) and _visible(ctx, obj) and
            obj.data.users - int(obj.data.use_fake_user) == 1 and
            set_management.writable(obj) and set_management.writable(obj.data) and
            obj.users_scene == (ctx.scene,)):
        return obj
    return None


def _bind_menu(ctx, armature):
    from bl_ui.space_axismeld_native_rigging import resolve_entry

    if not armature or not armature.pose or not any(b.use_deform for b in armature.data.bones):
        return None
    if any(getattr(b, 'rigify_type', '') for b in armature.pose.bones):
        return None
    menu, errors = resolve_entry(ctx, 'skin.bind')
    if errors or not menu or not hasattr(bpy.types, menu):
        return None
    for obj in ctx.selected_objects:
        if obj == armature:
            continue
        if (obj.type != 'MESH' or not _visible(ctx, obj) or obj.data.users != 1 or
                obj.users_scene != (ctx.scene,) or obj.data.shape_keys or not obj.data.polygons or
                obj.parent or obj.constraints or obj.vertex_groups or obj.modifiers or
                obj.animation_data or obj.data.animation_data or obj.instance_type != 'NONE' or
                not set_management.writable(obj) or not set_management.writable(obj.data)):
            return None
    return menu


class POSE_OT_axismeld_quick_rig_action(bpy.types.Operator):
    bl_idname = 'pose.axismeld_quick_rig_action'
    bl_label = 'Quick Rig Step'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=(('FIT', 'Single Bone at Mesh Center', ''),
                                ('CURSOR', 'Single Bone at Cursor', ''),
                                ('RIGIFY', 'Rigify Meta-Rigs', ''),
                                ('EDIT', 'Edit Bones', ''),
                                ('BIND', 'Armature Deform', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        source = menubar_runtime._from_token(context, self.source, True)
        if source and self.properties.is_property_set('action'):
            with menubar_runtime._override(source):
                ctx = bpy.context
                state = target(ctx)
                if state and self.stamp == repr((state, _placement(ctx, self.action))):
                    return self._step(ctx)
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}

    def _step(self, ctx):
        if self.action == 'EDIT':
            armature = _armature(ctx)
            if (armature and tuple(ctx.selected_objects) == (armature,) and
                    bpy.ops.object.mode_set.poll()):
                return bpy.ops.object.mode_set('EXEC_DEFAULT', True, mode='EDIT', toggle=False)
            return {'CANCELLED'}

        if self.action == 'BIND':
            menu = _bind_menu(ctx, _armature(ctx))
        elif not _can_add(ctx):
            return {'CANCELLED'}
        elif self.action == 'RIGIFY':
            menu = _RIGIFY if hasattr(bpy.types, _RIGIFY) else None
        elif self.action == 'CURSOR':
            return bpy.ops.object.armature_add('EXEC_DEFAULT', True, enter_editmode=False,
                                               location=tuple(ctx.scene.cursor.location))
        else:
            fit = _fit(ctx)
            if not fit:
                return {'CANCELLED'}
            _, location, length = fit
            return bpy.ops.object.armature_add('EXEC_DEFAULT', True, enter_editmode=False,
                                               location=location, radius=length, align='WORLD',
                                               rotation=(0.0, 0.0, 0.0))
        # Do not invoke parent_set or generate a Rigify rig here.
        if not menu or not bpy.ops.wm.call_menu.poll():
            return {'CANCELLED'}
        result = bpy.ops.wm.call_menu('INVOKE_DEFAULT', False, name=menu)
        return {'FINISHED'} if 'INTERFACE' in result else result


def _placement(ctx, action):
    if action == 'FIT':
        return _fit(ctx)
    if action in {'CURSOR', 'RIGIFY'}:
        return tuple(ctx.scene.cursor.location)
    return None


class POSE_OT_axismeld_quick_rig(bpy.types.Operator):
    bl_idname = 'pose.axismeld_quick_rig'
    bl_label = 'Quick Rig'
    bl_options = {'INTERNAL'}

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._state = target(context)
        if not self._state or not self._source:
            return {'CANCELLED'}
        scale = max(.5, context.preferences.system.ui_scale)
        return context.window_manager.invoke_popup(
            self, width=max(300, min(490, int(context.window.width / scale) - 48)))

    def execute(self, _context):
        return {'FINISHED'}

    def draw(self, context):
        source = menubar_runtime._from_token(context, self._source, True)
        if source:
            with menubar_runtime._override(source):
                if self._state == target(bpy.context):
                    self._draw_source(bpy.context)
                    return
        self.layout.label(text=iface(_STALE), icon='ERROR', translate=False)

    def _draw_source(self, ctx):
        def step(layout, action, en, zh, icon, enabled=True):
            row = layout.row()
            row.enabled = enabled
            op = row.operator('pose.axismeld_quick_rig_action', text=_text(ctx, en, zh), icon=icon, translate=False)
            op.source = self._source
            op.action = action
            op.stamp = repr((self._state, _placement(ctx, action)))

        def note(en, zh):
            self.layout.label(text=_text(ctx, en, zh), translate=False)

        layout = self.layout
        layout.operator_context = 'EXEC_REGION_WIN'
        add = _can_add(ctx)
        layout.label(text=_text(ctx, '1  Add an Armature', '1  添加骨架'), icon='ARMATURE_DATA', translate=False)
        if not add:
            note('Use a visible editable collection and show selectable bones.',
                 '请使用可见可编辑集合，并显示可选的骨架和骨骼。')
        fit = _fit(ctx)
        if fit:
            layout.label(text=ctx.active_object.name, icon='MESH_DATA', translate=False)
        else:
            note('Select one visible mesh to place a bone at its bounds center.',
                 '单选可见网格可将单骨放到包围盒中心。')
        row = layout.row(align=True)
        step(row, 'FIT', 'Bone at Mesh Center', '网格中心单骨', 'BONE_DATA', add and bool(fit))
        step(row, 'CURSOR', 'Bone at Cursor', '游标处单骨', 'PIVOT_CURSOR', add)
        rigify = hasattr(bpy.types, _RIGIFY)
        if rigify:
            step(layout, 'RIGIFY', 'Rigify Meta-Rigs at Cursor…', '游标处添加 Rigify 元骨架…',
                 'OUTLINER_OB_ARMATURE', add)
        else:
            note('Rigify meta-rigs unavailable. Native bones work independently.',
                 'Rigify 元骨架不可用，仍可使用原生骨骼。')

        layout.separator()
        armature = _armature(ctx)
        step(layout, 'EDIT', '2  Edit Bones', '2  编辑骨骼', 'EDITMODE_HLT',
             bool(armature and tuple(ctx.selected_objects) == (armature,)))
        note('Select only the armature. Fit bones, then return to Object Mode.',
             '单选骨架，调整骨位后回到物体模式。')
        if rigify:
            note('For Rigify, generate the final rig before binding.',
                 '使用 Rigify 时请先生成最终骨架，再绑定。')

        layout.separator()
        menu = _bind_menu(ctx, armature)
        step(layout, 'BIND', '3  Armature Deform…', '3  骨架变形…', 'MOD_ARMATURE', bool(menu))
        if not menu:
            note('Select unbound meshes without modifiers or groups, then the armature.',
                 '先选无修改器、无顶点组的未绑定网格，再选骨架。')
        else:
            layout.label(text=armature.name, icon='ARMATURE_DATA', translate=False)
        note('Automatic weights change parenting, modifiers and vertex groups.',
             '自动权重会更改父级、修改器和顶点组。')
        note('If bone heat weighting fails, undo before retrying.',
             '若骨骼热权重求解失败，请先撤销再重试。')


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.pose.axismeld_quick_rig('INVOKE_DEFAULT', False)


classes = (POSE_OT_axismeld_quick_rig_action, POSE_OT_axismeld_quick_rig)
