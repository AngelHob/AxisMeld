# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Review the exact displayed rows before emptying or removing a collection."""

from contextlib import contextmanager
from hashlib import sha256

import bpy
from bpy.props import CollectionProperty, EnumProperty, IntProperty, StringProperty

from axismeld import layer_empty
from .space_axismeld_layout import _t

_SKIP = {'HIDDEN', 'SKIP_SAVE'}
_ACTIONS = {
    'EMPTY': ('Empty Selected Layers…', '清空所选层…', 'UNLINKED'),
    'DELETE': ('Delete Selected Layers…', '删除所选层…', 'TRASH'),
    'UNUSED': ('Delete Unused Layers…', '删除未使用的层…', 'ORPHAN_DATA'),
}
_FAILURES = (AttributeError, KeyError, IndexError, ReferenceError, RuntimeError, TypeError, OverflowError)


def _allowed(context):
    from .space_axismeld_layer_bar import _can_choose
    from .space_axismeld_layer_edit import _layer_host
    return _layer_host(context) and _can_choose(context)


def _native():
    try:
        bpy.ops.outliner.axismeld_delete_layers.get_rna_type()
    except (AttributeError, KeyError, RuntimeError):
        return False
    return True


def _source(context, action, token=''):
    from .space_axismeld_layer_bar import _display
    from .space_axismeld_layer_edit import _source as layer_source
    state = _display(context)
    choice = token or ('UNUSED' if action == 'UNUSED' else
                       (state.row, state.revision, tuple(sorted(state.selected))))
    return sha256(repr((layer_source(context), context.workspace.session_uid,
                        action, choice)).encode('utf-8')).hexdigest()


def _stale(context):
    return ValueError(_t(context, 'The layers changed. Reopen the layer menu.',
                         '显示层已变化，请重新打开层菜单。'))


def _targets(context, op):
    from .space_axismeld_layer_bar import _display, _identity, _listed, _request, _row
    if (not _allowed(context) or _source(context, op.action, op.token) != op.source or
            (op.action != 'EMPTY' and not _native())):
        raise _stale(context)
    if op.token:
        _, layer = _row(context, op.token)
        if op.action == 'UNUSED' or not layer or _request(context, layer) != op.request:
            raise _stale(context)
        return (layer.collection,), (op.token,)
    state = _display(context)
    unused = op.action == 'UNUSED'
    wanted = dict(_listed(context, state, empty_only=unused))
    if not unused:
        if not state.selected or not state.selected.issubset(wanted):
            raise _stale(context)
        wanted = {row: parent for row, parent in wanted.items() if row in state.selected}
    if not wanted:
        raise ValueError(_t(context, 'No unused layer rows', '列表中没有空层'))
    targets = {}
    pending = [context.view_layer.layer_collection]
    while pending:
        parent = pending.pop()
        for child in parent.children:
            token = _identity(child)
            if token in wanted and _identity(parent) == wanted[token]:
                targets[token] = child.collection
            if child.children:
                pending.append(child)
    if len(targets) != len(wanted):
        raise _stale(context)
    # Multiple links to the same collection are a single edit.
    return tuple(dict.fromkeys(targets[k] for k in wanted)), tuple(wanted.items())


@contextmanager
def _delete_view(context):
    # Resolve choices on the host first. Only the native deletion plan and
    # commit belong to the live viewport (which can be in a parent window).
    from .space_axismeld_channel_host import source_view
    scene, layer = context.scene, context.view_layer
    with source_view(context) as area:
        if not area or context.scene != scene or context.view_layer != layer:
            raise _stale(context)
        yield


def _plan(context, op):
    collections, paths = _targets(context, op)
    if op.action == 'EMPTY':
        plan = layer_empty.plan(context, collections)
        if not plan.links:
            raise ValueError(_t(context, 'No direct members to remove', '没有可移除的直属成员'))
        names = tuple(item.name for item in collections if item.objects)
    else:
        from axismeld import layer_delete
        with _delete_view(context):
            plan = layer_delete.plan(context, collections, op.action == 'UNUSED')
        names = plan.names
        if not names:
            raise ValueError(_t(context, 'No removable local leaf collections', '没有可以删除的本地末级集合'))
    return collections, paths, plan, names


class AXISMELD_PG_affected_layer(bpy.types.PropertyGroup):
    name: StringProperty(options={'SKIP_SAVE'})


class AXISMELD_UL_affected_layers(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layout.label(text=item.name, icon='OUTLINER_COLLECTION', translate=False)


class OUTLINER_OT_axismeld_review_layers(bpy.types.Operator):
    bl_idname = 'outliner.axismeld_review_layers'
    bl_label = 'Review Layer Changes'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((k, en, '') for k, (en, _, _) in _ACTIONS.items()), options=_SKIP)
    token: StringProperty(options=_SKIP)
    request: StringProperty(options=_SKIP)
    source: StringProperty(options=_SKIP)
    layers: CollectionProperty(type=AXISMELD_PG_affected_layer, options=_SKIP)
    index: IntProperty(default=0, options=_SKIP)

    @classmethod
    def poll(cls, context):
        return _allowed(context)

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'EMPTY':
            return _t(context, 'Remove direct members only. Keep objects, child collections and other memberships',
                      '只移除直属成员，保留物体、子集合和其他集合归属')
        return _t(context, 'Review local leaf collections. Keep their objects under the parent collection',
                  '查看待删除的本地末级集合，集合中的物体会移到上级')

    def invoke(self, context, event):
        try:
            _, paths, plan, names = _plan(context, self)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        except _FAILURES:
            self.report({'WARNING'}, str(_stale(context)))
            return {'CANCELLED'}
        self._confirmed = (self.action, self.source, paths, plan, names)
        self.layers.clear()
        for name in names:
            self.layers.add().name = name
        if self.action == 'EMPTY':
            title, confirm = _t(context, 'Empty Layers', '清空层'), _t(context, 'Unlink Members', '移除成员')
        else:
            title = _t(context, *_ACTIONS[self.action][:2]).rstrip('…')
            confirm = _t(context, 'Delete Layers', '删除层')
        return context.window_manager.invoke_props_dialog(
            self, width=408, title=title, confirm_text=confirm)

    def draw(self, context):
        action, _, _, plan, names = self._confirmed
        layout = self.layout
        label = _t(context, '{0} layers · {1} objects', '{0} 个层 · {1} 个物体')
        layout.label(text=label.format(len(names), plan.objects), translate=False)
        if len(names) > 4:
            layout.template_list('AXISMELD_UL_affected_layers', '', self, 'layers', self, 'index',
                                 rows=min(7, len(names)))
        else:
            for name in names:
                layout.label(text=name, icon='OUTLINER_COLLECTION', translate=False)
        info = layout.column(align=True)
        if action == 'EMPTY':
            message = _t(context, 'Remove {0} links in {1} scenes. Keep all objects and child layers.',
                         '在 {1} 个场景解除 {0} 条归属。保留全部物体及子层。')
            info.label(text=message.format(plan.links, plan.scenes), translate=False)
            if plan.roots:
                info.label(text=_t(context, 'Add {0} links to scene roots to keep objects in scenes.',
                                   '另补 {0} 条根集合归属，避免物体移出场景。').format(plan.roots), translate=False)
        else:
            info.label(text=_t(context, 'Only these layers are deleted. Their objects move to the parent.',
                               '仅删除列出的层，保留物体并移到上级。'), translate=False)
            if plan.skipped:
                info.label(text=_t(context, 'Skipped {0} protected layers.',
                                   '已跳过 {0} 个受保护的层。').format(plan.skipped), translate=False)
        info.label(text=_t(context, 'Selection, visibility and rendering may change.',
                           '选择、可见性和渲染结果可能变化。'), icon='INFO', translate=False)

    def execute(self, context):
        try:
            if not getattr(self, '_confirmed', None):
                return {'CANCELLED'}
            collections, paths, plan, names = _plan(context, self)
            if (self.action, self.source, paths, plan, names) != self._confirmed:
                raise _stale(context)
            if self.action == 'EMPTY':
                changed = layer_empty.apply(context, collections, plan.stamp)
            else:
                from axismeld import layer_delete
                with _delete_view(context):
                    changed = layer_delete.apply(context, collections, self.action == 'UNUSED', plan.stamp)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'FINISHED'} if getattr(error, 'rollback_incomplete', False) else {'CANCELLED'}
        except _FAILURES:
            self.report({'WARNING'}, str(_stale(context)))
            return {'CANCELLED'}
        if not changed:
            return {'CANCELLED'}
        if self.action != 'EMPTY':
            # A native collection sync may have rebuilt every occurrence pointer.
            from .space_axismeld_layer_bar import _display
            _display(context).row = ''
        context.area.tag_redraw()
        return {'FINISHED'}


def draw(layout, context, *, layer=None, request=''):
    from .space_axismeld_layer_bar import _display, _identity
    if not _allowed(context):
        from .space_axismeld_channel_host import is_common, view_space
        if is_common(context.area):
            view = view_space(context)
            if context.mode != 'OBJECT':
                reason = _t(context, 'Delete layers in Object Mode', '请在物体模式删除层')
            elif context.screen.is_animation_playing:
                reason = _t(context, 'Stop playback to delete layers', '请停止播放后删除层')
            elif view and view.use_local_collections:
                reason = _t(context, 'Disable Local Collections to delete layers', '请关闭局部集合后删除层')
            elif view and view.local_view:
                reason = _t(context, 'Exit Local View to delete layers', '请退出局部视图后删除层')
            else:
                reason = _t(context, 'Deleting layers requires an editable local scene', '删除层需要可编辑的本地场景')
            layout.label(text=reason, translate=False, icon='INFO')
        return
    token = _identity(layer) if layer else ''
    selected = bool(_display(context).selected)
    layout.separator()
    for action, (en, zh, icon) in _ACTIONS.items():
        if action != 'EMPTY' and not _native():
            continue
        if layer:
            if action == 'UNUSED':
                continue
            if action == 'EMPTY':
                en, zh = 'Empty Layer…', '清空此层…'
            else:
                en, zh = 'Delete Layer…', '删除此层…'
        row = layout.row()
        row.operator_context = 'INVOKE_DEFAULT'
        row.enabled = bool(token or selected or action == 'UNUSED')
        if layer:
            if action == 'EMPTY':
                row.enabled = bool(layer.collection.objects)
        op = row.operator('outliner.axismeld_review_layers', text=_t(context, en, zh), translate=False, icon=icon)
        op.action, op.source = action, _source(context, action, token)
        op.token, op.request = token, request


classes = (AXISMELD_PG_affected_layer, AXISMELD_UL_affected_layers, OUTLINER_OT_axismeld_review_layers)
