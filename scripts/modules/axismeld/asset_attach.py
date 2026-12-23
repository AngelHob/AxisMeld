# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Attach one external object to a published collection member, in either permitted direction."""

import bpy
from bpy.props import BoolProperty, StringProperty

from . import asset_nodes, context_view, layer_cleanup, menubar_runtime, parent_options as parent_ops
from .custom_axis import text


_STALE = ('挂点、来源、选择或变换已变化，请重新确认', 'Anchor, context, selection or transforms changed')
_EXTERNAL = ('请仅选中一个当前资产以外的活动物体', 'Select only one active object outside this asset')
_ROLE = ('需要当前资产中有效且方向匹配的挂点', 'Use a valid anchor of the current asset in this direction')
_STATIC = ('仅支持无父级、无动画、无修改器且未锁定的独立本地网格或空物体',
           'Use independent local root meshes or empties without animation, modifiers or locks')
_SHARED = ('跨场景、实例或子级依赖关系不安全', 'Shared scenes, instances or dependent children are protected')
_WORLD = ('无法保持原有世界变换', 'Cannot preserve the original world transform')
_ERRORS = asset_nodes._ERRORS + (ArithmeticError,)


def _ordinary(obj):
    if (not parent_ops._plain(obj) or obj.parent or obj.is_evaluated or obj.instance_collection or
            obj.is_property_readonly('matrix_parent_inverse')):
        return False
    if obj.type == 'MESH':
        data = obj.data
        return bool(data and data.users == 1 and data.is_editable and not data.library and
                    not data.override_library and not data.animation_data and not data.shape_keys and
                    not data.is_editmode)
    return obj.data is None


def _pair(context, collection, record, as_parent):
    view = context.space_data
    reason = layer_cleanup._reason(context, layer_cleanup.PATHS)
    if (reason or context.tool_settings.use_keyframe_insert_auto or
            context.tool_settings.use_transform_data_origin):
        raise ValueError('请在物体模式下退出隔离、自动插帧和仅原点变换',
                         reason or 'Disable Auto Keying and Affect Only Origins')
    if (not collection or collection != view.axismeld_current_asset() or not record or
            not record.valid or record.role not in ('SELECTION', 'PARENT' if as_parent else 'CHILD')):
        raise ValueError(*_ROLE)
    anchor = asset_nodes.resolve(collection, record.token, record.role)
    if not anchor or anchor != record.obj:
        raise ValueError(*_ROLE)
    external = context.view_layer.objects.active
    if (not external or context.active_object != external or tuple(context.selected_objects) != (external,) or
            external == anchor or external in set(collection.all_objects)):
        raise ValueError(*_EXTERNAL)
    hidden = context_view.pick_filter(context)
    for obj in (anchor, external):
        if (not _ordinary(obj) or (hidden and hidden(obj)) or
                not obj.visible_get(view_layer=context.view_layer, viewport=view)):
            raise ValueError(*_STATIC)
    return (anchor, external) if as_parent else (external, anchor)


def available(context, collection, record, as_parent):
    try:
        _pair(context, collection, record, as_parent)
        return True, ''
    except _ERRORS as exc:
        return False, exc.args[1] if isinstance(exc, ValueError) and len(exc.args) == 2 else _STALE[1]


def _channels(obj):
    return (obj.rotation_mode, tuple(tuple(getattr(obj, key)) for key, _ in parent_ops._channels(obj)))


def _state(obj):
    if (not parent_ops._representable(obj.matrix_world) or not parent_ops._representable(obj.matrix_basis) or
            not parent_ops._same(obj.matrix_basis, obj.matrix_world)):
        raise ValueError(*_WORLD)
    return (asset_nodes._identity(obj), asset_nodes._identity(obj.data), _channels(obj),
            parent_ops._rows(obj.matrix_parent_inverse), parent_ops._rows(obj.matrix_world))


def _plan(context, op):
    context.view_layer.update()
    collection = context.space_data.axismeld_current_asset()
    if not collection or str(collection.session_uid) != op.asset_uid:
        raise ValueError(*_STALE)
    record = next((r for r in asset_nodes.records(collection) if r.token == op.token), None)
    parent, child = _pair(context, collection, record, op.as_parent)
    pair = {parent, child}
    layer = context.view_layer
    if (not pair.issubset(context_view.selectable(context)) or
            {o for o in layer.objects if o.select_get(view_layer=layer)} != {context.active_object}):
        raise ValueError(*_EXTERNAL)
    # Both are free roots. An existing child of the new parent is harmless,
    # but never take a whole dependent hierarchy along with the new child.
    if layer_cleanup._shared(context, pair):
        raise ValueError(*_SHARED)
    for owner in bpy.data.user_map(subset={child})[child]:
        if owner == context.scene or (owner == collection and child == record.obj):
            continue
        if (not isinstance(owner, bpy.types.Collection) or child not in set(owner.objects) or
                owner.library or owner.override_library or owner.asset_data):
            raise ValueError(*_SHARED)
    stamp = (context.workspace.session_uid, context.scene.session_uid, layer.as_pointer(),
             context.space_data.as_pointer(), context.scene.frame_current, context.scene.frame_subframe,
             context.active_object.session_uid, asset_nodes.signature(collection), record.token,
             record.name, op.as_parent, _state(parent), _state(child))
    return stamp, parent, child


def _apply(op, context, parent, child):
    old = child.matrix_parent_inverse.copy()
    parent_world = parent.matrix_world.copy()
    child_world = child.matrix_world.copy()
    channels = _channels(child)
    inverse = parent_world.inverted()
    if not parent_ops._same(parent_world @ inverse @ child.matrix_basis, child_world):
        raise ValueError(*_WORLD)
    try:
        child.parent = parent
        if child.parent != parent:
            raise ValueError
        child.matrix_parent_inverse = inverse
        context.view_layer.update()
        if (child.parent != parent or child.parent_type != 'OBJECT' or _channels(child) != channels or
                not parent_ops._same(parent.matrix_world, parent_world) or
                not parent_ops._same(child.matrix_world, child_world)):
            raise ValueError
    except Exception:
        try:
            if child.parent == parent:
                child.parent = None
            if child.parent:
                raise ValueError
            child.matrix_parent_inverse = old
            context.view_layer.update()
            if (child.parent or not parent_ops._same(child.matrix_world, child_world) or
                    _channels(child) != channels or not parent_ops._same(child.matrix_parent_inverse, old)):
                raise ValueError
        except Exception:
            op.report({'ERROR'}, text(context, 'Incomplete rollback. Undo this operation.',
                                     '恢复不完整，请撤销本次操作。'))
            return {'FINISHED'}
        raise ValueError(*_WORLD) from None
    return {'FINISHED'}


def _reject(op, context, exc):
    zh, en = exc.args if isinstance(exc, ValueError) and len(exc.args) == 2 else _STALE
    op.report({'WARNING'}, text(context, en, zh))
    return {'CANCELLED'}


class OBJECT_OT_axismeld_asset_attach(bpy.types.Operator):
    bl_idname = 'object.axismeld_asset_attach'
    bl_label = 'Parent with Asset Anchor'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    asset_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    as_parent: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._stamp, parent, child = _plan(context, self)
            self._names = (context.space_data.axismeld_current_asset().name, self._stamp[8],
                           parent.name, child.name)
            return context.window_manager.invoke_props_dialog(
                self, width=440, title=text(context, self.bl_label, '通过资产挂点建立父子关系'),
                confirm_text=text(context, 'Parent', '建立父子关系'), translate=False)
        except _ERRORS as exc:
            return _reject(self, context, exc)

    def draw(self, context):
        ui = self.layout
        for label, name in zip((('Asset', '资产'), ('Published Name', '公开名称'),
                                ('Parent', '父级'), ('Child', '子级')), self._names):
            row = ui.split(factor=0.3)
            row.label(text=text(context, *label), translate=False)
            row.label(text=name, translate=False)
        ui.label(text=text(context, 'Keep world transforms. Collection membership stays unchanged.',
                           '保留世界变换，不改变集合归属。'), translate=False, icon='INFO')

    def execute(self, context):
        origin = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not origin or not hasattr(self, '_stamp'):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(origin):
                ctx = bpy.context
                stamp, parent, child = _plan(ctx, self)
                if stamp != self._stamp:
                    raise ValueError(*_STALE)
                return _apply(self, ctx, parent, child)
        except _ERRORS as exc:
            return _reject(self, context, exc)


classes = (OBJECT_OT_axismeld_asset_attach,)
