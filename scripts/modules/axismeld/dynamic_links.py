# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Review native spring components by their two selected rigid body endpoints."""

import bpy
from bpy.props import BoolProperty, BoolVectorProperty, IntProperty

from . import context_view, menubar_runtime, rigid_cleanup as rigid, rigid_view
from .cleanup_selection import _text
from .simulation_view import _reset
from .translations import iface

KEY = 'edit.clear_pair_springs'
COMMANDS = frozenset((KEY,))
_PICK = 'Select exactly two visible selectable bodies in the current rigid body world'
_NONE = 'No visible selectable enabled spring constraints connect the selected bodies'
_LIMIT = 32
_PAGE = 6
_AXES = ('x', 'y', 'z', 'ang_x', 'ang_y', 'ang_z')


def _pair(ctx, command):
    if command != KEY:
        raise ValueError(_PICK)
    world = rigid._world(ctx, rigid.LAYER_CONSTRAINTS)
    if (ctx.screen.is_scrubbing or ctx.tool_settings.use_keyframe_insert_auto or
            bpy.app.is_job_running('OBJECT_BAKE')):
        raise ValueError(rigid_view._BUSY)
    if ctx.scene.frame_current_final > world.point_cache.frame_start:
        raise ValueError(rigid_view._START)
    pair = tuple(ctx.selected_objects)
    if (not world.collection or len(pair) != 2 or ctx.active_object not in pair or
            getattr(ctx.space_data, 'axismeld_hidden_roles', 0) & 4 or
            any(not o.rigid_body or o.rigid_body_constraint or o.hide_select or
                world.collection.objects.get(o.name) != o or context_view.camera_hidden(ctx, o)
                for o in pair)):
        raise ValueError(_PICK)
    return world, tuple(sorted(pair, key=lambda o: o.session_uid))


def available(context, command=KEY):
    try:
        world, pair = _pair(context, command)
        endpoints = set(pair)
        hidden = context_view.pick_filter(context)
        if not any(_match(o, endpoints) and not o.hide_select and not (hidden and hidden(o)) and
                   o.visible_get(view_layer=context.view_layer, viewport=context.space_data)
                   for o in world.constraints.objects):
            raise ValueError(_NONE)
        return True, ''
    except rigid._ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _PICK


def _axes(con):
    return tuple(axis for axis in _AXES if getattr(con, 'use_spring_' + axis))


def _match(obj, endpoints):
    con = obj.rigid_body_constraint
    return (con and con.enabled and con.type == 'GENERIC_SPRING' and
            {con.object1, con.object2} == endpoints and _axes(con))


def _scope(ctx, command):
    world, pair = _pair(ctx, command)
    endpoints = set(pair)
    selectable = context_view.selectable(ctx)
    if (not endpoints.issubset(selectable) or
            endpoints != {o for o in ctx.view_layer.objects if o.select_get(view_layer=ctx.view_layer)}):
        raise ValueError(_PICK)
    objects = []
    for obj in world.constraints.objects:
        if (_match(obj, endpoints) and obj in selectable and
                obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data)):
            objects.append(obj)
    if not objects:
        raise ValueError(_NONE)
    if len(objects) > _LIMIT:
        raise ValueError('Review up to 32 spring constraints between two bodies at once')
    objects.sort(key=lambda o: (o.name.casefold(), o.name, o.session_uid))
    origin = menubar_runtime.source_token(ctx)
    if not origin:
        raise ValueError(rigid._STALE)
    cache = world.point_cache
    stamp = (origin, ctx.scene.session_uid, ctx.scene.name, ctx.workspace.session_uid,
             ctx.view_layer.as_pointer(), ctx.scene.frame_current_final, ctx.active_object.session_uid,
             world.as_pointer(), world.enabled, cache.as_pointer(), cache.frame_start, cache.frame_end,
             cache.frame_step, cache.is_outdated, cache.is_frame_skip,
             tuple((g.session_uid, tuple(o.session_uid for o in g.objects))
                   for g in (world.collection, world.constraints)),
             tuple((o.session_uid, o.name, rigid._settings(o.rigid_body)) for o in pair),
             tuple((o.session_uid, o.name, rigid._settings(o.rigid_body_constraint)) for o in objects))
    return stamp, objects, world


def target(context, command=KEY):
    try:
        return _scope(context, command)[0]
    except rigid._ERRORS:
        return None


def _plan(ctx):
    stamp, objects, world = _scope(ctx, KEY)
    rigid_view._guard(ctx, world, ())
    rigid._protect(ctx, objects, world, True)
    for obj in objects:
        rigid._invoke_native(ctx, [obj], True, False)
    return stamp, objects


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_remove_pair_springs('INVOKE_DEFAULT', True)


def _row(obj):
    con = obj.rigid_body_constraint
    axes = ' '.join(axis.replace('ang_', 'r').upper() for axis in _axes(con))
    limits = any(getattr(con, 'use_limit_' + kind + '_' + axis)
                 for kind in ('lin', 'ang') for axis in 'xyz')
    return obj.name, axes, limits


class OBJECT_OT_axismeld_remove_pair_springs(bpy.types.Operator):
    bl_idname = 'object.axismeld_remove_pair_springs'
    bl_label = 'Remove Spring Constraints Between Selected Bodies'
    bl_options = {'INTERNAL', 'UNDO'}

    flags: BoolVectorProperty(size=_LIMIT, options={'SKIP_SAVE'}, update=_reset)
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, objects = _plan(context)
            self._rows = tuple(_row(o) for o in objects)
        except rigid._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else rigid._STALE))
            return {'CANCELLED'}
        self.flags = (False,) * _LIMIT
        self.page, self.confirmed = 1, False
        self._pages = (len(self._rows) + _PAGE - 1) // _PAGE
        return context.window_manager.invoke_props_dialog(
            self, width=560, title=_text(context, self.bl_label, '移除所选两刚体之间的弹簧约束'),
            confirm_text=_text(context, 'Remove', '移除'), translate=False)

    def check(self, context):
        self.page = min(self.page, self._pages)
        return True

    def draw(self, context):
        layout = self.layout
        for _, name, _ in self._stamp[-2]:
            layout.label(text=name, icon='RIGID_BODY', translate=False)
        layout.label(text=_text(context, 'Visible selectable enabled springs. R denotes rotation.',
                                '仅列可见可选且已启用的弹簧，R 表示旋转轴。'), translate=False)
        if self._pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页') + f' / {self._pages}', translate=False)
        start = (min(self.page, self._pages) - 1) * _PAGE
        box = layout.box()
        for i in range(start, min(start + _PAGE, len(self._rows))):
            name, axes, limits = self._rows[i]
            row = box.row()
            row.prop(self, 'flags', index=i, text=name, translate=False)
            if limits:
                axes += _text(context, ' + limits', ' + 限位')
            row.label(text=axes, translate=False)
        layout.label(text=_text(context, 'Remove entire checked components, including limits and collision rules.',
                                '移除勾选的整个约束组件，包括限位和碰撞规则。'), icon='ERROR', translate=False)
        layout.label(text=_text(context, 'Keep both bodies and controllers. The whole world must resimulate.',
                                '保留两端刚体和控制物体，整个刚体世界需重新模拟。'), translate=False)
        layout.label(text=_text(context, 'Motion and rendering can change in every view layer.',
                                '可能改变本场景所有视图层的运动及渲染。'), translate=False)
        count = sum(self.flags)
        row = layout.row()
        row.enabled = count > 0
        row.prop(self, 'confirmed', text=_text(context, 'Remove checked constraints', '移除勾选的约束') +
                 f' ({count}/{len(self._rows)})', translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or not self.confirmed or not any(self.flags) or any(tuple(self.flags)[len(self._rows):]):
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, stamp[0], True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                try:
                    current, objects = _plan(ctx)
                except rigid._ERRORS as exc:
                    self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else rigid._STALE))
                    return {'CANCELLED'}
                if current == stamp:
                    batch = [o for i, o in enumerate(objects) if self.flags[i]]
                    return rigid._remove(self, ctx, batch, [[o] for o in batch], True)
        self.report({'WARNING'}, iface(rigid._STALE))
        return {'CANCELLED'}


COMMAND_POLLS = {KEY: lambda context: available(context)[0]}
classes = (OBJECT_OT_axismeld_remove_pair_springs,)
