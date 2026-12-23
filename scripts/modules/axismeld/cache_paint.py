# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Paint the native Mesh Cache mask without editing external cache files."""

import bpy
from bpy.props import BoolProperty, StringProperty

from . import context_view, deformer_paint as deform, menubar_runtime
from . import mesh_cache_create as cache, paint_reduce_weights as paint
from .cleanup_selection import _text
from .transfer_attributes import _topology
from .translations import iface


KEY = 'cache.paint_weights'
_OPTIONS = KEY + '.options'
_CACHE = 'Select one static mesh with a single enabled Mesh Cache, a file path and positive influence'
_GROUP = 'Choose an unlocked Mesh Cache vertex group in Paint Cache Weights Options'
_STALE = 'Mesh Cache, selection or paint settings changed. Reopen the command.'


def _subject(context, key):
    if key not in {KEY, _OPTIONS}:
        raise ValueError(_CACHE)
    if cache._ACTIVE is not None:
        raise ValueError('PC2 file operation in progress')
    obj = deform._mesh(context)
    mesh = obj.data
    if (obj != context.view_layer.objects.active or obj.is_evaluated or mesh.shape_keys or
            context_view.camera_hidden(context, obj) or len(obj.modifiers) != 1):
        raise ValueError(_CACHE)
    mod = obj.modifiers[0]
    if (mod.type != 'MESH_CACHE' or not mod.show_viewport or not mod.filepath or
            not 0 < mod.factor <= 1 or mod.is_property_readonly('vertex_group')):
        raise ValueError(_CACHE)
    options = key == _OPTIONS
    if mod.vertex_group:
        deform._checked_group(context, obj, mod, options)
    elif not options:
        raise ValueError(_GROUP)
    else:
        # No group yet. Recheck with the shared guard once the new binding exists.
        ts = context.tool_settings
        if ((obj.vertex_groups and not obj.vertex_groups.active) or
                mesh.use_paint_mask or mesh.use_paint_mask_vertex or
                mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z or
                ts.use_lock_relative or (ts.weight_paint and ts.weight_paint.use_group_restrict)):
            raise ValueError(deform._MASK)
        if not paint._panel(context, False):
            raise ValueError('Tool Settings unavailable in this view')
    return obj, mod


def available(context, key=KEY):
    try:
        _subject(context, key)
        return True, ''
    except ValueError as exc:
        return False, str(exc)
    except paint._ERRORS:
        return False, _CACHE


def _stamp(context, key, obj, mod):
    active = obj.vertex_groups.active
    return (cache._source(context, key, obj, mod), cache._time(context.scene),
            mod.eval_frame, mod.eval_factor, mod.eval_time, mod.show_render,
            mod.vertex_group, mod.invert_vertex_group,
            paint._group_id(active) if active else None,
            tuple((paint._group_id(g), g.lock_weight) for g in obj.vertex_groups))


def target(context, key=KEY):
    try:
        return _stamp(context, key, *_subject(context, key))
    except paint._ERRORS:
        return None


def _snapshot(context, key):
    obj, mod = _subject(context, key)
    if (obj.users_scene != (context.scene,) or obj not in context_view.selectable(context) or
            not bpy.ops.paint.weight_paint_toggle.poll()):
        raise ValueError(deform._GEOMETRY)
    topology = _topology(obj.data)
    if topology is None:
        raise ValueError(deform._GEOMETRY)
    return obj, mod, (_stamp(context, key, obj, mod), topology)


def _new_name(obj):
    base = name = 'Cache Influence'
    number = 0
    while obj.vertex_groups.get(name) or obj.data.attributes.get(name):
        number += 1
        name = f'{base}.{number:03d}'
    return name


class OBJECT_OT_axismeld_cache_paint(bpy.types.Operator):
    bl_idname = 'object.axismeld_cache_paint'
    bl_label = 'Paint Mesh Cache Weights'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    group: StringProperty(options={'SKIP_SAVE'})
    create: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._key = _OPTIONS if self.show_options else KEY
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            obj, mod, self._state = _snapshot(context, self._key)
            self._info = obj.session_uid, obj.name, mod.name, mod.cache_format, mod.factor, mod.invert_vertex_group
            self.group = self._old = mod.vertex_group
            self.create = False
            self._new = _new_name(obj) if self.show_options else ''
        except paint._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _CACHE))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=_text(context, self.bl_label, '绘制网格缓存权重'),
            confirm_text=_text(context, 'Enter Weight Paint', '进入权重绘制'), translate=False)

    def draw(self, context):
        layout = self.layout
        uid, name, modifier, kind, factor, inverted = self._info
        layout.label(text=name, translate=False, icon='MESH_DATA')
        layout.label(text=f'{kind} · {modifier}', translate=False, icon='MODIFIER')
        label = _text(context, 'Current group', '当前组')
        layout.label(text=label + ' · ' + (self._old or _text(context, 'None', '无')), translate=False)
        if self.show_options:
            obj = context.active_object
            if not obj or obj.session_uid != uid:
                layout.label(text=iface(_STALE), icon='ERROR', translate=False)
                return
            layout.prop(self, 'create', text=_text(context, 'Create a separate group at weight 1',
                                                   '新建独立顶点组，初始权重为 1'), translate=False)
            if self.create:
                layout.label(text=self._new, icon='GROUP_VERTEX', translate=False)
            else:
                layout.prop_search(self, 'group', obj, 'vertex_groups',
                                   text=_text(context, 'Vertex Group', '顶点组'), translate=False)
                chosen = obj.vertex_groups.get(self.group)
                if not chosen or chosen.lock_weight:
                    layout.label(text=iface(_GROUP), icon='ERROR', translate=False)
            if self.create or self.group != self._old:
                layout.label(text=_text(context, 'Changes the modifier binding, not the cache file.',
                                        '将更换修改器绑定的组，不修改缓存文件。'), icon='INFO', translate=False)
        formula = _text(context, 'Cache influence', '缓存影响')
        weight = _text(context, 'Weight', '权重')
        term = f'(1 − {weight})' if inverted else weight
        layout.label(text=f'{formula} = {factor:g} × {term}', translate=False)
        if self.show_options and self.create and inverted:
            layout.label(text=_text(context, 'Inverted mask starts with zero cache influence.',
                                    '已反相，全 1 组初始缓存影响为零。'), icon='INFO', translate=False)
        elif not self.create:
            layout.label(text=_text(context, 'Brush strokes affect all uses of this group.',
                                    '笔触会影响其他使用该组的功能。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                try:
                    key = _OPTIONS if self.show_options else KEY
                    obj, mod, state = _snapshot(ctx, key)
                    if key == self._key and state == self._state:
                        return self._enter(ctx, obj, mod)
                except paint._ERRORS:
                    pass
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}

    def _enter(self, context, obj, mod):
        groups = obj.vertex_groups
        previous = paint._group_id(groups.active) if groups.active else None
        create = self.show_options and self.create
        if create:
            if groups.get(self._new) or obj.data.attributes.get(self._new):
                raise ValueError(_STALE)
        else:
            group = groups.get(self.group if self.show_options else self._old)
            if not group or group.lock_weight:
                self.report({'WARNING'}, iface(_GROUP))
                return {'CANCELLED'}

        added = None
        try:
            if create:
                added = group = groups.new(name=self._new)
                if group.name != self._new:
                    raise ValueError
                count = len(obj.data.vertices)
                for start in range(0, count, 32768):
                    group.add(list(range(start, min(start + 32768, count))), 1.0, 'REPLACE')
            if mod.vertex_group != group.name:
                mod.vertex_group = group.name
            if deform._checked_group(context, obj, mod, self.show_options) != group:
                raise ValueError
            desired = paint._group_id(group)
            # With no previous group, the newly created one is already active.
            result = paint._enter(context, self, (desired, previous or desired, self.show_options))
            if 'FINISHED' in result:
                # Includes the shared helper's incomplete rollback case; preserve Undo.
                return result
        except Exception:
            self.report({'WARNING'}, iface(_STALE))

        try:
            if obj.mode != 'OBJECT' or context.active_object != obj:
                raise RuntimeError
            if mod.vertex_group != self._old:
                mod.vertex_group = self._old
            if mod.vertex_group != self._old:
                raise RuntimeError
            if added is not None:
                groups.remove(added)
            if previous:
                groups.active_index = previous[1]
                if paint._group_id(groups.active) != previous:
                    raise RuntimeError
        except Exception:
            self.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.',
                                         '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        return {'CANCELLED'}


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_cache_paint('INVOKE_DEFAULT', True, show_options=key == _OPTIONS)


classes = (OBJECT_OT_axismeld_cache_paint,)
