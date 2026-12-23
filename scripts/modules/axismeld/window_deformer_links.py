# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit one existing modifier's native weight mask without editing any weights."""

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import context_view, menubar_runtime, popup_choices
from .commands import PRESET_NAME
from .custom_axis import text
from .deformer_members import _MASKS

KEY = 'window.deformer_links'
_TYPES = _MASKS - {'CORRECTIVE_SMOOTH', 'MESH_DEFORM', 'SURFACE_DEFORM'}
_FIELDS = ('vertex_group', 'invert_vertex_group')
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, IndexError, KeyError)
_MESH = 'Select a visible editable local mesh with vertex groups in Object Mode'
_NO_MASK = 'Use a mesh with an existing deformation modifier that supports a vertex group mask'
_CHANGED = 'The mesh or modifier links changed. Reopen the editor.'


def target(context, key):
    obj = context.active_object
    if (key != KEY or context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or
            obj != context.view_layer.objects.active or obj.mode != 'OBJECT' or obj.is_evaluated or
            not obj.select_get(view_layer=context.view_layer) or not obj.vertex_groups or
            any(not item.is_editable or item.library or item.override_library
                for item in (context.scene, obj, obj.data))):
        return None
    return context.scene.session_uid, context.view_layer.as_pointer(), obj.session_uid, obj.data.session_uid


def _supported(mod):
    return mod.type in _TYPES and all(hasattr(mod, name) for name in _FIELDS)


def available(context, key):
    from bl_ui.space_axismeld_layout import is_maya_panel
    try:
        window, wm = context.window, context.window_manager
        if (not window or window.screen != context.screen or window.workspace != context.workspace or
                window.scene != context.scene or window.view_layer != context.view_layer or
                context.area.type != 'VIEW_3D' or context.area.spaces.active != context.space_data or
                context.region.type != 'WINDOW' or wm.keyconfigs.active.name != PRESET_NAME or
                not is_maya_panel(context)):
            return False, 'Source window is unavailable'
        edit = context.preferences.edit
        if (wm.is_interface_locked or context.screen.is_animation_playing or bpy.app.is_job_running('RENDER')
                or not edit.use_global_undo or not edit.undo_steps):
            return False, 'Stop playback and rendering and enable global undo'
        obj = context.active_object
        if (not target(context, key) or context_view.camera_hidden(context, obj) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            return False, _MESH
        if not any(_supported(mod) for mod in obj.modifiers):
            return False, _NO_MASK
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


def _animated(obj):
    data = obj.animation_data
    if not data:
        return set()
    if data.nla_tracks or data.use_tweak_mode or (data.action and not data.action_slot):
        return None
    paths = {curve.data_path for curve in data.drivers}
    if data.action:
        for layer in data.action.layers:
            for strip in layer.strips:
                if strip.type != 'KEYFRAME':
                    return None
                bag = strip.channelbag(data.action_slot)
                if bag:
                    paths.update(curve.data_path for curve in bag.fcurves)
    return paths


def _capture(context):
    obj = context.active_object
    if not available(context, KEY)[0] or obj.users_scene != (context.scene,):
        return None
    paths = _animated(obj)
    groups = tuple((g.as_pointer(), g.index, g.name, g.lock_weight) for g in obj.vertex_groups)
    stack = []
    for index, mod in enumerate(obj.modifiers):
        if not _supported(mod):
            continue
        writable = paths is not None and all(
            not mod.is_property_readonly(name) and mod.path_from_id(name) not in paths for name in _FIELDS)
        stack.append((index, mod.persistent_uid, mod.as_pointer(), mod.name, mod.type, mod.vertex_group,
                      mod.invert_vertex_group, writable, mod.show_viewport, mod.show_render))
    return (target(context, KEY), context.workspace.session_uid, context.space_data.as_pointer(),
            obj.name, groups, tuple(stack))


def _write(mod, values):
    for field, value in zip(_FIELDS, values):
        if getattr(mod, field) != value:
            setattr(mod, field, value)
    return (mod.vertex_group, mod.invert_vertex_group) == values


class OBJECT_OT_axismeld_deformer_links(bpy.types.Operator):
    bl_idname = 'object.axismeld_deformer_links'
    bl_label = 'Modifiers and Vertex Groups'
    bl_options = {'INTERNAL', 'UNDO'}

    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    modifier: EnumProperty(items=popup_choices.items('modifier'), options={'SKIP_SAVE'})
    group: EnumProperty(items=popup_choices.items('group'), options={'SKIP_SAVE'})
    invert: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        try:
            self._before = _capture(context)
        except _ERRORS:
            self._before = None
        if not self._source or not self._before:
            self.report({'WARNING'}, text(context, 'Use a local mesh object in one scene only',
                                         '请使用仅属于一个场景的本地网格物体'))
            return {'CANCELLED'}
        groups, stack = self._before[-2:]
        self._rows = {str(row[0]): row for row in stack}
        self._groups = {str(index): (name, locked) for _, index, name, locked in groups}
        self._ids = {name: key for key, (name, _) in self._groups.items()}
        clear = text(context, 'No group · unrestricted', '无顶点组 · 不限制范围')
        modifiers = [(key, f'{row[0] + 1}. {row[3]}  /  {row[5] or clear}', row[4])
                     for key, row in self._rows.items()]
        choices = [('CLEAR', clear, '')]
        locked_label = text(context, ' (Locked)', '（锁定）')
        choices.extend((key, name + (locked_label if locked else ''), name)
                       for key, (name, locked) in self._groups.items())
        popup_choices.bind(self, modifier=modifiers, group=choices)
        self.modifier = next(iter(self._rows))
        self._load()
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=text(context, self.bl_label, '修改器与顶点组'),
            confirm_text=text(context, 'Apply Link', '应用关联'), translate=False)

    def _load(self):
        self._loaded = self.modifier
        row = self._rows[self.modifier]
        self.group = self._ids.get(row[5], 'CLEAR')
        self.invert = row[6]

    def check(self, context):
        if self.modifier != self._loaded and self.modifier in self._rows:
            self._load()
        return True

    def _blocked(self, context, row):
        if not row[7]:
            return text(context, 'Read-only, animated, driven or NLA-controlled mask',
                        '遮罩只读、含动画或驱动，或物体使用非线性动画')
        if row[5] and row[5] not in self._ids:
            return text(context, 'Missing original group. Repair it in Properties.',
                        '原顶点组缺失，请在属性编辑器中修复。')
        for key in (self._ids.get(row[5]), self.group):
            if key in self._groups and self._groups[key][1]:
                return text(context, 'The original or chosen vertex group is locked', '原顶点组或所选顶点组已锁定')
        return ''

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._before[3], icon='MESH_DATA', translate=False)
        layout.prop(self, 'modifier', text=text(context, 'Modifier / Current Group', '修改器 / 当前组'), translate=False)
        row = self._rows.get(self.modifier)
        if not row:
            return
        layout.prop(self, 'group', text=text(context, 'Vertex Group', '顶点组'), translate=False)
        blocked = self._blocked(context, row)
        line = layout.row()
        line.enabled = not blocked and self.group != 'CLEAR'
        line.prop(self, 'invert', text=text(context, 'Invert Group Weights', '反转顶点组影响'), translate=False)
        if blocked:
            layout.label(text=blocked, icon='ERROR', translate=False)
        elif self.group == 'CLEAR':
            layout.label(text=text(context, 'Removing the mask can affect the entire mesh.',
                                   '取消顶点组限制后，修改器可能影响整个网格。'), icon='INFO', translate=False)
        else:
            layout.label(text=text(context, 'Uses existing weights, even if the group has no vertices.',
                                   '仅引用现有权重，空组不会自动添加顶点。'), icon='INFO', translate=False)
        if not row[8] or not row[9]:
            layout.label(text=text(context, 'Modifier disabled in viewport or render.',
                                   '此修改器在视区或渲染中已禁用。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source and self.modifier == self._loaded and self.modifier in self._rows:
            try:
                with menubar_runtime._override(source):
                    if _capture(bpy.context) == self._before:
                        return self._apply(bpy.context)
            except _ERRORS:
                pass
        self.report({'WARNING'}, text(context, _CHANGED, '网格或修改器关联已变化，请重新打开编辑器。'))
        return {'CANCELLED'}

    def _apply(self, context):
        row = self._rows[self.modifier]
        reason = self._blocked(context, row)
        if reason:
            self.report({'WARNING'}, reason)
            return {'CANCELLED'}
        before = row[5:7]
        if self.group == 'CLEAR':
            after = '', before[1]
        elif self.group in self._groups:
            after = self._groups[self.group][0], self.invert
        else:
            return {'CANCELLED'}
        if before == after:
            return {'CANCELLED'}
        mod = context.active_object.modifiers[row[0]]
        try:
            if _write(mod, after):
                return {'FINISHED'}
        except _ERRORS:
            pass
        try:
            restored = _write(mod, before)
        except _ERRORS:
            restored = False
        if not restored:
            self.report({'WARNING'}, text(context, 'Could not restore the mask. Use Undo.',
                                          '未能完整恢复遮罩，请撤销。'))
            return {'FINISHED'}
        self.report({'WARNING'}, text(context, 'Could not update the modifier mask', '无法更新修改器遮罩'))
        return {'CANCELLED'}


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_deformer_links('INVOKE_DEFAULT')


classes = (OBJECT_OT_axismeld_deformer_links,)
