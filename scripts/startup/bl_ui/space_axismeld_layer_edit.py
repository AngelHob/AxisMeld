# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit direct collection membership from the Maya workspace's Layer Editor."""

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy.types import Menu, Operator

from axismeld import north_membership

from . import space_axismeld_layer_playback as playback
from . import space_axismeld_layer_display as layer_type
from .space_axismeld_layout import _t, is_maya_panel


def _writable(collection):
    # Match BKE_collection_is_content_editable. Library data itself stays read-only.
    return (collection.is_editable and not collection.library and not collection.override_library and
            not collection.importer)


def _target(context, token, request=''):
    if request:
        from .space_axismeld_layer_bar import requested_layer
        layer = requested_layer(context, token, request)
        return layer.collection if layer else None
    # Session IDs survive undo and distinguish a linked collection with the same name.
    pending = list(context.view_layer.layer_collection.children)
    while pending:
        layer = pending.pop()
        collection = layer.collection
        if not layer.exclude and not collection.hide_viewport and str(collection.session_uid) == token:
            return collection
        pending.extend(layer.children)
    return None


def _root_links(collection, objects):
    """Keep each object in every scene that otherwise loses its last direct link."""
    for scene in bpy.data.scenes:
        root = scene.collection
        children = root.children_recursive
        if collection not in children:
            continue
        missing = objects.difference(root.objects)
        for other in children:
            if not missing:
                break
            if other != collection:
                missing.difference_update(other.objects)
        if missing:
            if not scene.is_editable or not _writable(root):
                raise ValueError('read-only scene')
            for obj in missing:
                yield root, obj


def _would_cycle(collection, obj):
    # Also check indirect instances, e.g. B contains an instance of A.
    pending = [obj.instance_collection] if obj.instance_collection else []
    visited = set()
    while pending:
        child = pending.pop()
        if child == collection:
            return True
        if child not in visited:
            visited.add(child)
            pending.extend(child.children)
            pending.extend(o.instance_collection for o in child.objects if o.instance_collection)
    return False


def _apply(changes):
    done = []
    try:
        for collection, obj, link in changes:
            members = collection.objects
            (members.link if link else members.unlink)(obj)
            done.append((collection, obj, link))
    except RuntimeError:
        for collection, obj, link in reversed(done):
            members = collection.objects
            (members.unlink if link else members.link)(obj)
        raise


def _source(context):
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.scene.session_uid, context.view_layer.as_pointer())


def _members(context):
    view = context.space_data
    if view.local_view or view.use_local_collections:
        return ()
    layer = context.view_layer
    selected = tuple(obj for obj in layer.objects if obj.select_get(view_layer=layer))
    if not selected or not set(selected).issubset(context.selectable_objects):
        return ()
    # Reject even indirect instance chains rather than introducing another route to an ancestor.
    if any(obj.instance_collection or obj.library or obj.override_library or not obj.is_editable or
           obj.hide_select or not obj.visible_get(view_layer=layer, viewport=view) for obj in selected):
        return ()
    return selected


class AXISMELD_OT_layer_create(Operator):
    bl_idname = 'axismeld.layer_create'
    bl_label = 'New Scene Collection'
    bl_options = {'INTERNAL', 'UNDO'}

    name: StringProperty(options={'SKIP_SAVE'})
    include_selected: BoolProperty(default=False, options={'SKIP_SAVE'})
    make_current: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        scene = context.scene
        return (context.area and context.area.type == 'VIEW_3D' and is_maya_panel(context) and
                context.mode == 'OBJECT' and scene and scene.is_editable and not scene.library and
                not scene.override_library and _writable(scene.collection))

    @classmethod
    def description(cls, context, properties):
        if properties.include_selected:
            return _t(context, 'New scene collection from selected objects. Keep existing memberships',
                      '从选中物体新建场景集合，保留原集合归属')
        return _t(context, 'New empty scene collection or link selected objects',
                  '在场景中新建空集合，可同时链接选中物体')

    def invoke(self, context, event):
        self._source = _source(context)
        from .space_axismeld_layer_bar import _can_choose, _display, _identity
        self._members = frozenset(obj.session_uid for obj in _members(context))
        self._before = _identity(context.view_layer.active_layer_collection)
        self._can_choose = _can_choose(context)
        self.make_current = self._can_choose and _display(context).make_current
        self.name = _t(context, 'Collection', '集合')
        if self.include_selected and not self._members:
            self.report({'WARNING'}, _t(context, 'Select visible, selectable local objects without instances',
                                        '请选择可见、未锁定选择的本地物体，不含集合实例'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=_t(context, 'New Scene Collection', '新建场景集合'),
            confirm_text=_t(context, 'Create', '创建'))

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'name', text=_t(context, 'Name', '名称'), translate=False)
        row = layout.row()
        row.enabled = bool(self._members)
        row.prop(self, 'include_selected', translate=False,
                 text=_t(context, 'Link selected objects', '链接选中物体') + f' ({len(self._members)})')
        row = layout.row()
        row.enabled = self._can_choose
        row.prop(self, 'make_current', text=_t(context, 'Make Current Collection', '设为当前集合'),
                 translate=False)
        if self.make_current:
            layout.label(text=_t(context, 'New objects in this view layer will use this collection',
                                 '该视图层中新建的物体将默认加入此集合'), translate=False, icon='INFO')
        if not self._members:
            layout.label(text=_t(context, 'Select visible, selectable local objects without instances',
                                 '请选择可见、未锁定选择的本地物体，不含集合实例'), translate=False, icon='INFO')
            if context.space_data.local_view or context.space_data.use_local_collections:
                layout.label(text=_t(context, 'Leave local view and local collections to link objects',
                                     '链接物体需退出局部视图并关闭局部集合'), translate=False)
        elif self.include_selected:
            layout.label(text=_t(context, 'Keep existing memberships and visibility settings',
                                 '保留原有集合归属及显隐设置'), translate=False)
            layout.label(text=_t(context, 'A new path can change view layer visibility and rendering',
                                 '新增归属可能改变视图层可见性和渲染结果'), translate=False, icon='INFO')

    def execute(self, context):
        name = self.name.strip()
        if not name or not self.poll(context) or getattr(self, '_source', None) != _source(context):
            return {'CANCELLED'}
        if self.make_current:
            from .space_axismeld_layer_bar import _can_choose, _destination, _identity, _make_current
            if (not self._can_choose or not _can_choose(context) or
                    _identity(context.view_layer.active_layer_collection) != self._before):
                self.report({'WARNING'}, _t(context, 'Current collection or view changed. Reopen the dialog.',
                                            '当前集合或视图已变，请重新打开对话框。'))
                return {'CANCELLED'}
        items = _members(context) if self.include_selected else ()
        if self.include_selected and (not items or self._members != {obj.session_uid for obj in items}):
            self.report({'WARNING'}, _t(context, 'Selection changed or unavailable', '选择已变化或不可用'))
            return {'CANCELLED'}
        collection = None
        try:
            collection = bpy.data.collections.new(name)
            for obj in items:
                collection.objects.link(obj)
            context.scene.collection.children.link(collection)
        except (RuntimeError, ValueError, TypeError) as exc:
            if collection is not None:
                bpy.data.collections.remove(collection, do_unlink=True)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if self.make_current:
            # Collection creation already succeeded. Never roll it back for a failed UI activation.
            try:
                root = context.view_layer.layer_collection
                layer = next((child for child in root.children if child.collection == collection), None)
                target = _destination(context, _identity(layer)) if layer else None
                activated = target and (_make_current(context, target) or
                                        context.view_layer.active_layer_collection == target)
            except (ReferenceError, RuntimeError, TypeError, ValueError):
                activated = False
            if not activated:
                self.report({'WARNING'}, _t(context, 'Created the collection but could not make it current',
                                            '已创建集合，未能设为当前集合'))
        return {'FINISHED'}


class AXISMELD_OT_layer_edit(Operator):
    bl_idname = 'axismeld.layer_edit'
    bl_label = 'Edit Collection Membership'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    row_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=(('ADD', 'Add', ''), ('REMOVE', 'Remove', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (context.area and context.area.type == 'VIEW_3D' and context.mode == 'OBJECT' and
                context.scene.is_editable and is_maya_panel(context))

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'REMOVE':
            return _t(context,
                      'Unlink direct members. Keep the last scene link at the scene root. May affect rendering',
                      '只移除直属成员。失去最后一条归属时转到场景根集合。可能影响渲染')
        return _t(context,
                  'Link to this collection and keep other memberships. May affect rendering',
                  '添加到此集合，保留其他集合归属。可能影响渲染')

    def execute(self, context):
        collection = _target(context, self.token, self.row_request)
        if not collection or not _writable(collection):
            return {'CANCELLED'}
        add = self.action == 'ADD'
        direct = set(collection.objects)
        objects = [obj for obj in context.selected_objects if (obj in direct) != add]
        if not objects:
            return {'CANCELLED'}
        changes = []
        if add:
            if any(_would_cycle(collection, obj) for obj in objects):
                self.report({'WARNING'}, _t(context, 'Cannot create a collection instance cycle',
                                            '无法添加，操作会形成集合实例循环'))
                return {'CANCELLED'}
        else:
            try:
                changes.extend((root, obj, True) for root, obj in _root_links(collection, set(objects)))
            except ValueError:
                self.report({'WARNING'}, _t(context, 'Cannot preserve membership in a read-only scene',
                                            '无法保留只读场景中的对象归属'))
                return {'CANCELLED'}
        changes.extend((collection, obj, add) for obj in objects)
        try:
            _apply(changes)
        except RuntimeError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        if add:
            message = _t(context, 'Added {0} to {1}', '已向“{1}”添加 {0} 个对象')
        else:
            message = _t(context, 'Removed {0} from {1}', '已从“{1}”移除 {0} 个对象')
        message = message.format(len(objects), collection.name)
        restored = len(changes) - len(objects)
        if restored:
            message += _t(context, ' · Scene root links added: {0}', ' · 补回 {0} 条场景根集合链接').format(restored)
        self.report({'INFO'}, message)
        return {'FINISHED'}


_COLOR_ITEMS = tuple(
    (item.identifier, item.name, item.description, item.icon, item.value)
    for item in bpy.types.Collection.bl_rna.properties['color_tag'].enum_items
)


class AXISMELD_OT_layer_properties(Operator):
    bl_idname = 'axismeld.layer_properties'
    bl_label = 'Collection Name and Color Tag'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    row_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    collection_name: StringProperty(options={'SKIP_SAVE'})
    color_tag: EnumProperty(items=_COLOR_ITEMS, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return AXISMELD_OT_layer_edit.poll(context)

    def _snapshot(self, context):
        if not self.poll(context):
            return None
        collection = _target(context, self.token, self.row_request)
        if (not collection or not _writable(collection) or
                collection.is_property_readonly('name') or collection.is_property_readonly('color_tag')):
            return None
        return (_source(context), context.workspace.session_uid, collection.session_uid,
                collection.name, collection.color_tag)

    def invoke(self, context, event):
        self._original = self._snapshot(context)
        if not self._original:
            return {'CANCELLED'}
        self.collection_name, self.color_tag = self._original[-2:]
        return context.window_manager.invoke_props_dialog(
            self, width=390, title=_t(context, 'Collection Name and Color Tag', '集合名称与颜色标签'),
            confirm_text=_t(context, 'Apply', '应用'))

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'collection_name', text=_t(context, 'Name', '名称'), translate=False)
        layout.label(text=_t(context, 'Collection tag only, no object color change', '颜色标签仅用于集合，不改变物体颜色'),
                     translate=False)
        layout.row(align=True).prop(self, 'color_tag', expand=True, icon_only=True)
        layout.label(text=_t(context, 'Shared across all scenes using this collection', '所有引用此集合的场景会同步更新'),
                     translate=False, icon='INFO')

    def execute(self, context):
        state = self._snapshot(context)
        if not state or state != getattr(self, '_original', None):
            self.report({'WARNING'}, _t(context, 'Collection or view changed', '集合或视图已变化'))
            return {'CANCELLED'}
        old_name, old_tag = state[-2:]
        name = old_name if self.collection_name == old_name else self.collection_name.strip()
        if not name or len(name.encode('utf-8')) > 255:
            self.report({'WARNING'}, _t(context, 'Enter a name of 1–255 UTF-8 bytes', '名称需占 1–255 个 UTF-8 字节'))
            return {'CANCELLED'}
        if (name, self.color_tag) == (old_name, old_tag):
            return {'CANCELLED'}
        collection = _target(context, self.token, self.row_request)
        if name != old_name:
            # The native name setter resolves collisions without renaming the other ID.
            collection.name = name
        if self.color_tag != old_tag:
            collection.color_tag = self.color_tag
        if collection.name != name:
            self.report({'INFO'}, _t(context, 'Assigned name: ', '实际名称为 ') + collection.name)
        return {'FINISHED'}


class VIEW3D_MT_axismeld_layer_edit(Menu):
    bl_label = 'Edit Collection Membership'

    def draw(self, context):
        layout = self.layout
        token = getattr(context, 'axismeld_layer_token', '')
        collection = _target(context, token)
        if not collection or not _writable(collection):
            return
        draw_edit_actions(layout, context, collection)


def draw_edit_actions(layout, context, collection, request=''):
    token = str(collection.session_uid)
    row = layout.row()
    row.operator_context = 'INVOKE_DEFAULT'
    props = row.operator('axismeld.layer_properties', icon='OUTLINER_COLLECTION', translate=False,
                         text=_t(context, 'Name and Color Tag...', '名称与颜色标签…'))
    props.token, props.row_request = token, request
    layout.separator()
    direct = set(collection.objects)
    selected = set(context.selected_objects)
    for action, label, icon, enabled in (
            ('ADD', _t(context, 'Add Selected Objects', '添加选中对象'), 'ADD', selected - direct),
            ('REMOVE', _t(context, 'Remove Selected Objects', '移除选中对象'), 'REMOVE', selected & direct)):
        row = layout.row()
        row.enabled = bool(enabled)
        op = row.operator('axismeld.layer_edit', text=label, translate=False, icon=icon)
        op.action = action
        op.token, op.row_request = token, request
    layout.separator()
    layout.label(text=_t(context, 'May affect rendering in shared scenes', '可能影响使用该集合的场景渲染'),
                 translate=False, icon='INFO')


def draw_actions(row, layer):
    button = row.row(align=True)
    button.enabled = _writable(layer.collection) and AXISMELD_OT_layer_edit.poll(bpy.context)
    button.context_string_set('axismeld_layer_token', str(layer.collection.session_uid))
    tag = layer.collection.color_tag
    icon = 'DOWNARROW_HLT' if tag == 'NONE' else 'COLLECTION_' + tag
    button.menu('VIEW3D_MT_axismeld_layer_edit', text='', icon=icon)
    layer_type.draw_button(row, bpy.context, layer)
    playback.draw_button(row, bpy.context, layer)


classes = (
    *north_membership.classes,
    *playback.classes,
    *layer_type.classes,
    AXISMELD_OT_layer_create,
    AXISMELD_OT_layer_edit,
    AXISMELD_OT_layer_properties,
    VIEW3D_MT_axismeld_layer_edit,
)
