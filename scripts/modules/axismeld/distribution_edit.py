# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Access the inputs of a native instance distribution and parent its root safely."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty
from mathutils import Matrix, Vector

from . import instance_distribution as distribution, menubar_runtime, set_management
from .cleanup_selection import _text
from .distribution_menu import EDIT, EDIT_KEYS, OUTPUT, PIVOT
from .translations import iface

_SELECT = 'Select one visible local instance distribution in Object Mode'
_STATIC = 'Use an unanimated distribution with writable output switches in a single scene'
_FREE = 'Use a free, unlocked distribution root and show selectable Empty objects'
_CHANGED = 'The distribution or frame changed. Reopen the command.'
_ERRORS = distribution._ERRORS + (ArithmeticError,)
_KINDS = (('INSTANCES', 'Instances', ''), ('MESH', 'Realized Mesh', ''), ('POINTS', 'Mesh Vertices Only', ''))


def _binding(ctx, key):
    obj = ctx.active_object
    view = ctx.space_data
    if (key not in EDIT_KEYS or ctx.mode != 'OBJECT' or not obj or obj.mode != 'OBJECT' or obj.type != 'MESH' or
            view.type != 'VIEW_3D' or ctx.view_layer.objects.active != obj or obj.is_evaluated or
            ctx.screen.is_animation_playing or ctx.window_manager.is_interface_locked or
            obj.hide_select or tuple(ctx.selected_objects) != (obj,) or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=view) or
            not all(set_management.writable(d) for d in (ctx.scene, obj, obj.data))):
        raise ValueError(_SELECT)
    mod, ids = distribution.inputs(obj)
    props = {k: getattr(mod.properties.inputs, uid) for k, uid in ids.items()}
    source = props['source'].value
    if not source or source == obj or source.type != 'MESH' or source.is_evaluated:
        raise ValueError(_SELECT)
    if key != EDIT:
        undo = ctx.preferences.edit
        if (obj.animation_data or not undo.use_global_undo or not undo.undo_steps or
                ctx.tool_settings.use_keyframe_insert_auto or len(obj.users_scene) != 1 or
                any(props[k].is_property_readonly('value') for k in ('realize', 'points_only'))):
            raise ValueError(_STATIC)
    if key == PIVOT and (
            obj.parent or obj.constraints or obj.rigid_body or obj.rigid_body_constraint or
            obj.instance_type != 'NONE' or any(obj.lock_location) or any(obj.lock_rotation) or
            any(obj.lock_scale) or obj.lock_rotation_w or
            any(obj.delta_location) or any(obj.delta_rotation_euler) or
            tuple(obj.delta_rotation_quaternion) != (1.0, 0.0, 0.0, 0.0) or
            tuple(obj.delta_scale) != (1.0, 1.0, 1.0) or
            view.local_view or view.use_local_collections or not view.show_object_viewport_empty or
            not view.show_object_select_empty or not view.overlay.show_overlays or not view.overlay.show_extras):
        raise ValueError(_FREE)
    return obj, mod, props


def _mode(props):
    if props['points_only'].value:
        return 'POINTS'
    return 'MESH' if props['realize'].value else 'INSTANCES'


def _stamp(ctx, key, obj, mod, props):
    proto = props['source'].value
    return (key, ctx.scene.session_uid, ctx.view_layer.as_pointer(), ctx.scene.frame_current_final,
            obj.session_uid, obj.data.session_uid, mod.persistent_uid, mod.node_group.session_uid,
            proto.session_uid, tuple(p.value for k, p in props.items() if k != 'source'),
            tuple(v for row in obj.matrix_world for v in row))


def available(context, key):
    try:
        _binding(context, key)
        return True, ''
    except ValueError as error:
        return False, str(error)
    except _ERRORS:
        return False, _SELECT


def target(context, key):
    try:
        return _stamp(context, key, *_binding(context, key))
    except _ERRORS:
        return None


def _output_cost(ctx, props):
    source = props['source'].value
    evaluated = source.evaluated_get(ctx.view_layer.depsgraph)
    if not evaluated.is_evaluated or evaluated.original != source or not evaluated.data.vertices:
        raise ValueError(_SELECT)
    mesh = evaluated.data
    count = props['columns'].value * props['rows'].value
    return (len(mesh.vertices) + len(mesh.edges) + len(mesh.loops)) * count


class VIEW3D_PT_axismeld_distribution(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Instance Distribution Editor'
    bl_ui_units_x = 19

    @classmethod
    def poll(cls, context):
        return available(context, EDIT)[0]

    def draw(self, context):
        layout = self.layout
        try:
            obj, mod, props = _binding(context, EDIT)
            layout.label(text=obj.name, icon='MOD_INSTANCE', translate=False)
            layout.label(text=props['source'].value.name, icon='MESH_DATA', translate=False)
            layout.separator()
            for a, b in (('columns', 'rows'), ('spacing_x', 'spacing_y')):
                row = layout.row(align=True)
                for k in (a, b):
                    cell = row.row(align=True)
                    cell.active = k != 'spacing_y' or props['rows'].value > 1
                    cell.prop(props[k], 'value', text=iface(distribution._FIELDS[k][0]), translate=False)
            count = props['columns'].value * props['rows'].value
            label = iface(dict((k, name) for k, name, _ in _KINDS)[_mode(props)])
            layout.label(text=f'{label}  ×  {count}', translate=False)
            if _mode(props) == 'MESH' and _output_cost(context, props) > distribution._BUDGET:
                layout.label(text=_text(context, 'Over budget. Output stays instanced.',
                                        '超过预算，输出仍为实例。'), icon='INFO', translate=False)
            if not mod.show_viewport:
                layout.label(text=_text(context, 'Modifier hidden in viewport', '修改器在视窗中已隐藏'),
                             icon='HIDE_ON', translate=False)
            row = layout.row()
            row.enabled = available(context, OUTPUT)[0]
            row.operator_context = 'INVOKE_REGION_WIN'
            row.operator('object.axismeld_distribution_edit', text=iface('Switch Distribution Output…'),
                         icon='RESTRICT_INSTANCED_OFF', translate=False).pivot = False
        except _ERRORS:
            layout.label(text=iface(_SELECT), icon='INFO', translate=False)


class _Incomplete(RuntimeError):
    pass


def _set_output(ctx, obj, props, mode):
    if mode == 'MESH' and _output_cost(ctx, props) > distribution._BUDGET:
        raise ValueError(distribution._LIMIT)
    # Change the realization bit before re-enabling the geometry branch.
    before = [(props[k], props[k].value) for k in ('realize', 'points_only')]
    try:
        for (prop, old), value in zip(before, (mode == 'MESH', mode == 'POINTS')):
            if old != value:
                prop.value = value
                if prop.value != value:
                    raise ValueError(_CHANGED)
        obj.update_tag()
    except _ERRORS:
        try:
            for prop, old in reversed(before):
                if prop.value != old:
                    prop.value = old
            obj.update_tag()
        except _ERRORS as exc:
            raise _Incomplete from exc
        raise


def _pivot(ctx, obj, point):
    if not all(map(isfinite, point)):
        raise ValueError(_FREE)
    prior = obj.matrix_parent_inverse.copy()
    world = obj.matrix_world.copy()
    ctrl = bpy.data.objects.new('Distribution Pivot', None)
    try:
        ctrl.empty_display_type = 'PLAIN_AXES'
        ctrl.location = point
        ctx.scene.collection.objects.link(ctrl)
        obj.parent = ctrl
        obj.matrix_parent_inverse = Matrix.Translation(-point)
        ctx.view_layer.update()
        if (obj.parent != ctrl or ctrl not in ctx.selectable_objects or
                not ctrl.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or
                any(abs(x - y) > 1e-5 * max(1, abs(y)) for a, b in zip(obj.matrix_world, world)
                    for x, y in zip(a, b))):
            raise ValueError(_FREE)
    except _ERRORS:
        try:
            obj.parent = None
            obj.matrix_parent_inverse = prior
            bpy.data.objects.remove(ctrl, do_unlink=True)
        except _ERRORS as exc:
            raise _Incomplete from exc
        raise


class OBJECT_OT_axismeld_distribution_edit(bpy.types.Operator):
    bl_idname = 'object.axismeld_distribution_edit'
    bl_label = 'Edit Instance Distribution'
    bl_options = {'INTERNAL', 'UNDO'}

    pivot: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    use_cursor: BoolProperty(options={'SKIP_SAVE'})
    output: EnumProperty(items=_KINDS, options={'SKIP_SAVE'})

    def _read(self, ctx):
        key = PIVOT if self.pivot else OUTPUT
        obj, mod, props = _binding(ctx, key)
        points = distribution.positions(obj)
        cost = _output_cost(ctx, props)
        stamp = (_stamp(ctx, key, obj, mod, props), cost, tuple(ctx.scene.cursor.location) if self.pivot else ())
        return stamp, obj, props, points

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._snapshot, obj, props, points = self._read(context)
            self._label = obj.name
            self._count = len(points)
            self.output = _mode(props)
        except _ERRORS:
            self.report({'WARNING'}, iface(_CHANGED))
            return {'CANCELLED'}
        title = 'Create Distribution Pivot…' if self.pivot else 'Switch Distribution Output…'
        return context.window_manager.invoke_props_dialog(
            self, width=405, title=iface(title), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=f'{self._label}   ×  {self._count}', icon='MOD_INSTANCE', translate=False)
        if self.pivot:
            layout.prop(self, 'use_cursor', text=_text(context, 'Use 3D Cursor', '使用 3D 游标'), translate=False)
            layout.label(text=_text(context, 'Keep the source independent and the layout in place.',
                                    '保留原型独立，分布位置不变。'), translate=False)
        else:
            layout.prop(self, 'output', text=_text(context, 'Output', '输出'), translate=False)
            if self.output == 'MESH' and self._snapshot[1] > distribution._BUDGET:
                layout.label(text=iface(distribution._LIMIT), icon='ERROR', translate=False)
            layout.label(text=_text(context, 'Affects viewports and renders.', '影响视窗和渲染。'),
                         icon='INFO', translate=False)

    def execute(self, context):
        origin = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not origin:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(origin):
                ctx = bpy.context
                stamp, obj, props, points = self._read(ctx)
                if stamp != self._snapshot:
                    raise ValueError(_CHANGED)
                if self.pivot:
                    center = obj.matrix_world @ ((Vector(points[0]) + Vector(points[-1])) * 0.5)
                    _pivot(ctx, obj, ctx.scene.cursor.location.copy() if self.use_cursor else center)
                else:
                    if _mode(props) == self.output:
                        return {'CANCELLED'}
                    _set_output(ctx, obj, props, self.output)
        except _Incomplete:
            self.report({'ERROR'}, _text(context, 'Incomplete edit. Undo this operation.',
                                         '修改未完整完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _CHANGED))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    if key == EDIT:
        result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False,
                                       name=VIEW3D_PT_axismeld_distribution.__name__, keep_open=True)
        return {'FINISHED'} if 'INTERFACE' in result else result
    return bpy.ops.object.axismeld_distribution_edit('INVOKE_DEFAULT', True, pivot=key == PIVOT)


classes = (OBJECT_OT_axismeld_distribution_edit, VIEW3D_PT_axismeld_distribution)
