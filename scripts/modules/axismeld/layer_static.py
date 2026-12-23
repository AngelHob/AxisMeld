# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Review exact constant XYZ channels in the current layer, independent of selection."""

from hashlib import blake2b

import bpy
from bpy.props import BoolProperty, IntProperty

from . import channel_cleanup, context_view, layer_cleanup as layer, menubar_runtime, static_channels


KEY = 'edit.clear_layer_static_channels'
COMMANDS = frozenset((KEY,))
_PAGE = 6
_PREFIX = {'location': 'T', 'rotation_euler': 'R', 'scale': 'S'}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError, IndexError)
_STALE = ('来源或通道已变化，请重新打开', 'Source or channels changed. Reopen the command.')


def available(context, command=KEY):
    if command != KEY:
        return False, 'Unknown channel cleanup command'
    return channel_cleanup.available(context, channel_cleanup.LAYER)


def target(context, command=KEY):
    # Only opening the review or committing it requires a complete pass over actions.
    try:
        if available(context, command)[0]:
            return (KEY, menubar_runtime.source_token(context), context.workspace.session_uid,
                    context.scene.session_uid, context.view_layer.name,
                    context.space_data.as_pointer(), context.region_data.as_pointer())
    except _ERRORS:
        pass
    return None


def _inspect(obj, owners, graph):
    if obj.type not in {'MESH', 'CURVE', 'EMPTY'} or obj.parent:
        return None, ('仅无父级网格、曲线和空物体', 'Only unparented meshes, curves and empties')
    data = obj.data
    if (obj.use_extra_user or obj.users - int(obj.use_fake_user) != 1 or
            (data and (data.library or data.override_library or data.asset_data or
                       not data.is_editable or data.use_extra_user or
                       data.users - int(data.use_fake_user) != 1))):
        return None, ('物体或数据共享、只读', 'Object or data is shared or read-only')
    action = obj.animation_data.action
    if owners[action] != {obj} or obj.user_of_id(action) != 1:
        return None, ('动作被其它位置引用', 'Action has additional references')
    _channels, reason = channel_cleanup._channels(obj)
    if reason:
        return None, reason
    bag = static_channels._bag(obj)
    if not bag:
        return None, ('动作或通道结构不受支持', 'Unsupported action or channels')
    result = static_channels._inspect(obj, bag, graph)
    if not result:
        return None, ('没有符合条件的恒定轴', 'No eligible constant axis')
    return result, ()


def _plan(context):
    source, objects = channel_cleanup._source(context, channel_cleanup.LAYER)
    if not source or not objects:
        return None, (), ()
    graph = context.evaluated_depsgraph_get()
    members = set(objects)
    shared = layer._shared(context, members)
    selectable = context_view.selectable(context)
    owners = bpy.data.user_map(subset=members | {obj.animation_data.action for obj in objects})
    details, rows, affected = [], [], []
    for obj in objects:
        # The path guard excludes external drivers, but permits the object's own action.
        skip = layer._skip(context, obj, layer.PATHS, selectable, shared, owners[obj])
        result = None
        if not skip:
            result, skip = _inspect(obj, owners, graph)
        axes = ()
        if result:
            record, entry = result
            # The existing inspection captures every key and both handles. Keep only a digest
            # across dialog events, never an RNA reference or a layer-sized keyframe array.
            details.append(blake2b(repr(record).encode('utf8', 'surrogatepass'), digest_size=24).digest())
            axes = tuple(_PREFIX[fc.data_path] + 'XYZ'[fc.array_index] for fc in entry[1])
            affected.append(entry)
        rows.append((obj.name_full, obj.animation_data.action.name_full,
                     obj.select_get(view_layer=context.view_layer), axes, skip))
    rows.sort(key=lambda item: (bool(item[4]), item[0].casefold(), item[0]))
    return (source, tuple(rows), tuple(details)), tuple(affected), tuple(rows)


class OUTLINER_OT_axismeld_layer_static(bpy.types.Operator):
    bl_idname = 'outliner.axismeld_layer_static'
    bl_label = 'Clear Static Transform Channels in View Layer'
    bl_options = {'INTERNAL', 'UNDO'}

    confirmed: BoolProperty(default=False, options={'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._source = menubar_runtime.source_token(context)
            if not menubar_runtime._from_token(context, self._source, True):
                return {'CANCELLED'}
            self._signature, affected, self._rows = _plan(context)
            if not self._rows:
                self.report({'INFO'}, layer._text(context, '本视图层没有当前物体动作',
                                                  'No active object actions in this view layer'))
                return {'CANCELLED'}
            self._layer_name = context.view_layer.name
            self._count = len(affected)
            self._curves = sum(len(curves) for _, curves, _ in affected)
            self._groups = sum(groups for _, _, groups in affected)
            self.confirmed = False
            self.page = 1
            return context.window_manager.invoke_props_dialog(
                self, width=635, translate=False,
                title=layer._text(context, '清除当前视图层恒定变换通道', self.bl_label),
                confirm_text=layer._text(context, '清除', 'Clear') if affected
                else layer._text(context, '关闭', 'Close'))
        except _ERRORS:
            self.report({'WARNING'}, layer._text(context, *_STALE))
            return {'CANCELLED'}

    def draw(self, context):
        layout = self.layout
        text = layer._text
        count, curves, groups = self._count, self._curves, self._groups
        skipped = len(self._rows) - count
        pages = (len(self._rows) + _PAGE - 1) // _PAGE
        layout.label(text=self._layer_name, translate=False, icon='RENDERLAYERS')
        layout.label(text=text(context, '包括未选物体。移除整条恒定曲线，自动动作范围可能缩短。',
                               'Includes unselected objects. Entire constant curves go. Auto range may shrink.'),
                     translate=False, icon='ERROR')
        layout.label(text=text(context, '保留当前值及非恒定曲线。T 位置   R 欧拉旋转   S 缩放',
                               'Keeps values and varying curves. T Location   R Euler Rotation   S Scale'),
                     translate=False)
        header = layout.row()
        header.label(text=text(context, f'{count} 个物体 · {curves} 条曲线 · {groups} 个空组 · 跳过 {skipped} 个',
                               f'{count} objects · {curves} curves · {groups} empty groups · {skipped} skipped'),
                     translate=False)
        if pages > 1:
            header.prop(self, 'page', text=text(context, f'页（共 {pages} 页）', f'Page of {pages}'),
                        translate=False)
        if self.page > pages:
            layout.label(text=text(context, '请选择有效页码', 'Choose a valid page'), icon='ERROR',
                         translate=False)
            return
        box = layout.box()
        for obj, action, selected, axes, skip in self._rows[(self.page - 1) * _PAGE:self.page * _PAGE]:
            row = box.split(factor=0.5)
            row.label(text=obj, icon='RESTRICT_SELECT_OFF' if selected else 'OBJECT_DATA', translate=False)
            row.label(text=action, icon='ACTION', translate=False)
            status = text(context, '已选', 'Selected') if selected else text(context, '未选', 'Unselected')
            detail = text(context, *skip) if skip else '  '.join(axes)
            box.label(text=f'{status} · {detail}', icon='CANCEL' if skip else 'CHECKMARK', translate=False)
        if count:
            layout.prop(self, 'confirmed', text=text(context, '确认移除所有页列出的恒定轴曲线及产生的空组',
                                                     'Remove listed curves and resulting empty groups on all pages'),
                        translate=False)

    def execute(self, context):
        signature = getattr(self, '_signature', None)
        self._signature = None
        if not signature or not self._count:
            return {'CANCELLED'}
        if not self.confirmed or (self.page - 1) * _PAGE >= len(self._rows):
            self.report({'WARNING'}, layer._text(context, '未确认有效清单', 'List was not confirmed'))
            return {'CANCELLED'}
        try:
            source = menubar_runtime._from_token(context, self._source, True)
            if source:
                with menubar_runtime._override(source):
                    current, affected, _rows = _plan(bpy.context)
                    if affected and current == signature:
                        # static_channels.clear retains the outer undo on partial native removal.
                        return static_channels.clear(self, affected)
        except _ERRORS:
            pass
        self.report({'WARNING'}, layer._text(context, *_STALE))
        return {'CANCELLED'}


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.outliner.axismeld_layer_static('INVOKE_DEFAULT', True)


classes = (OUTLINER_OT_axismeld_layer_static,)
