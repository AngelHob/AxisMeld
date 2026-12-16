# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit direct collection membership from the Maya workspace's Layer Editor."""

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Menu, Operator

from .space_axismeld_layout import _t, is_maya_panel


def _writable(collection):
    # Match BKE_collection_is_content_editable. Library data itself stays read-only.
    return (collection.is_editable and not collection.library and not collection.override_library and
            not collection.importer)


def _target(context, token):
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


class AXISMELD_OT_layer_edit(Operator):
    bl_idname = 'axismeld.layer_edit'
    bl_label = 'Edit Collection Membership'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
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
        collection = _target(context, self.token)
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


class VIEW3D_MT_axismeld_layer_edit(Menu):
    bl_label = 'Edit Collection Membership'

    def draw(self, context):
        layout = self.layout
        token = getattr(context, 'axismeld_layer_token', '')
        collection = _target(context, token)
        if not collection or not _writable(collection):
            return
        direct = set(collection.objects)
        selected = set(context.selected_objects)
        for action, label, icon, enabled in (
                ('ADD', _t(context, 'Add Selected Objects', '添加选中对象'), 'ADD', selected - direct),
                ('REMOVE', _t(context, 'Remove Selected Objects', '移除选中对象'), 'REMOVE', selected & direct)):
            row = layout.row()
            row.enabled = bool(enabled)
            op = row.operator('axismeld.layer_edit', text=label, translate=False, icon=icon)
            op.action = action
            op.token = token
        layout.separator()
        layout.label(text=_t(context, 'May affect rendering in shared scenes', '可能影响使用该集合的场景渲染'),
                     translate=False, icon='INFO')


def draw_actions(row, layer):
    button = row.row(align=True)
    button.enabled = _writable(layer.collection) and AXISMELD_OT_layer_edit.poll(bpy.context)
    button.context_string_set('axismeld_layer_token', str(layer.collection.session_uid))
    button.menu('VIEW3D_MT_axismeld_layer_edit', text='', icon='DOWNARROW_HLT')


classes = (
    AXISMELD_OT_layer_edit,
    VIEW3D_MT_axismeld_layer_edit,
)
