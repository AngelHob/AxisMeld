# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit direct collection membership from the Maya workspace's Layer Editor."""

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty, StringProperty
from bpy.types import Menu, Operator

from axismeld import north_membership

from .space_axismeld_channel_host import is_common, is_host, source_area, source_view as _source_view, view_space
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


def _layer_host(context):
    return bool(is_maya_panel(context) and is_host(context) and
                context.area.spaces.active == context.space_data and
                context.window.scene == context.scene and context.window.view_layer == context.view_layer and
                view_space(context) is not None)


def _host_key(context):
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.scene.session_uid, context.view_layer.as_pointer())


def _source(context):
    key = _host_key(context)
    if context.area.type == 'VIEW_3D':
        return key
    area = source_area(context)
    return key + ((area.as_pointer(), area.spaces.active.as_pointer()) if area else (0, 0))


def _selected(context):
    with _source_view(context) as area:
        return tuple(context.selected_objects) if area else ()


def _members(context):
    view = view_space(context)
    if not view or view.local_view or view.use_local_collections:
        return ()
    layer = context.view_layer
    selected = tuple(obj for obj in layer.objects if obj.select_get(view_layer=layer))
    with _source_view(context) as area:
        if not area or not selected or not set(selected).issubset(context.selectable_objects):
            return ()
    # Reject even indirect instance chains rather than introducing another route to an ancestor.
    if any(obj.instance_collection or obj.library or obj.override_library or not obj.is_editable or
           obj.hide_select or not obj.visible_get(view_layer=layer, viewport=view) for obj in selected):
        return ()
    return selected


class OUTLINER_OT_axismeld_layer_create(Operator):
    bl_idname = 'outliner.axismeld_layer_create'
    bl_label = 'New Scene Collection'
    bl_options = {'INTERNAL', 'UNDO'}

    name: StringProperty(options={'SKIP_SAVE'})
    include_selected: BoolProperty(default=False, options={'SKIP_SAVE'})
    make_current: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        scene = context.scene
        return (_layer_host(context) and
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
            view = view_space(context)
            if view and (view.local_view or view.use_local_collections):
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


def _affected(objects):
    from hashlib import sha256
    return sha256(repr(sorted(obj.session_uid for obj in objects)).encode()).hexdigest()


class OUTLINER_OT_axismeld_layer_edit(Operator):
    bl_idname = 'outliner.axismeld_layer_edit'
    bl_label = 'Edit Collection Membership'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    row_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    affected: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=(('ADD', 'Add', ''), ('REMOVE', 'Remove', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _layer_host(context) and context.mode == 'OBJECT' and context.scene.is_editable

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
        objects = [obj for obj in _selected(context) if (obj in direct) != add]
        if not objects or (self.affected and self.affected != _affected(objects)):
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


_WIRE = '_axismeld_layer_wire_rgb'
_INDEX = 0x01000000
_CONFLICT = object()
_WIRE_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, ValueError, OverflowError, TypeError)
_SWATCHES = tuple(item for item in _COLOR_ITEMS if item[0] != 'NONE')
_WIRE_EN = (('OFF', 'Off', ''), ('INDEX', 'Index', ''), ('RGB', 'RGB', ''))
_WIRE_ZH = (('OFF', '关闭', ''), ('INDEX', '索引', ''), ('RGB', 'RGB', ''))


def _wire_modes(self, context):
    return _t(context, _WIRE_EN, _WIRE_ZH) if context else _WIRE_EN


def _wire_value(collection):
    if _WIRE not in collection:
        return None
    value = collection.get(_WIRE)
    return value if type(value) is int and 0 <= value < 2 * _INDEX else _CONFLICT


def _pack(rgb):
    r, g, b = (int(component * 255 + 0.5) for component in rgb)
    return (r << 16) | (g << 8) | b


def _palette(context):
    # Theme collection colors and the operator's RGB property are both COLOR_GAMMA.
    colors = context.preferences.themes[0].collection_color
    return {item[0]: _pack(color.color) for item, color in zip(_SWATCHES, colors)}


def _write_wire(collection, value):
    if _wire_value(collection) == value:
        return
    if value is None:
        del collection[_WIRE]
    else:
        collection[_WIRE] = value
    collection.update_tag()
    if _wire_value(collection) != value:
        raise RuntimeError('Could not set wireframe color')


def _redraw_views(context):
    for window in context.window_manager.windows:
        if window.screen:
            for area in window.screen.areas:
                if area.type == 'VIEW_3D' or is_common(area):
                    area.tag_redraw()


def _restore_properties(collection, name, tag, wire):
    try:
        if wire is not _CONFLICT:
            _write_wire(collection, wire)
    except _WIRE_ERRORS:
        pass
    for field, value in (('color_tag', tag), ('name', name)):
        try:
            if getattr(collection, field) != value:
                setattr(collection, field, value)
        except _WIRE_ERRORS:
            pass
    try:
        return (collection.name, collection.color_tag, _wire_value(collection)) == (name, tag, wire)
    except _WIRE_ERRORS:
        return False


class OUTLINER_OT_axismeld_layer_properties(Operator):
    bl_idname = 'outliner.axismeld_layer_properties'
    bl_label = 'Collection Name and Colors'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    row_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    rename_only: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    collection_name: StringProperty(options={'SKIP_SAVE'})
    color_tag: EnumProperty(items=_COLOR_ITEMS, options={'SKIP_SAVE'})
    wire_mode: EnumProperty(items=_wire_modes, options={'SKIP_SAVE'})
    wire_index: EnumProperty(items=(*_SWATCHES, ('KEEP', 'Keep', '', 'PINNED', 100)), options={'SKIP_SAVE'})
    wire_rgb: FloatVectorProperty(size=3, subtype='COLOR_GAMMA', min=0.0, max=1.0,
                                  default=(1.0, 1.0, 1.0), options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return OUTLINER_OT_axismeld_layer_edit.poll(context)

    def _snapshot(self, context):
        if not self.poll(context):
            return None
        collection = _target(context, self.token, self.row_request)
        if (not collection or not _writable(collection) or
                collection.is_property_readonly('name') or collection.is_property_readonly('color_tag')):
            return None
        return (_source(context), context.workspace.session_uid, collection.session_uid,
                collection.name, collection.color_tag, _wire_value(collection))

    def invoke(self, context, event):
        self._original = self._snapshot(context)
        if not self._original:
            return {'CANCELLED'}
        self.collection_name, self.color_tag, saved = self._original[-3:]
        if self.rename_only:
            return context.window_manager.invoke_props_dialog(
                self, width=260, title=_t(context, 'Rename Collection', '重命名集合'),
                confirm_text=_t(context, 'Rename', '重命名'))
        self.wire_mode = 'OFF'
        self._colors = _palette(context)
        self.wire_index = self.color_tag if self.color_tag in self._colors else next(iter(self._colors), 'KEEP')
        if type(saved) is int:
            rgb = saved & 0xffffff
            self.wire_rgb = tuple(((rgb >> shift) & 255) / 255 for shift in (16, 8, 0))
            if saved & _INDEX:
                self.wire_mode = 'INDEX'
                self.wire_index = next((key for key, value in self._colors.items() if value == rgb), 'KEEP')
            else:
                self.wire_mode = 'RGB'
        return context.window_manager.invoke_props_dialog(
            self, width=390, title=_t(context, 'Collection Name and Colors', '集合名称与颜色'),
            confirm_text=_t(context, 'Apply', '应用'))

    def draw(self, context):
        layout = self.layout
        layout.context_string_set('axismeld_pinned_attribute', '1')
        if self.rename_only:
            layout.activate_init = True
            layout.prop(self, 'collection_name', text='')
            return
        layout.prop(self, 'collection_name', text=_t(context, 'Name', '名称'), translate=False)
        layout.label(text=_t(context, 'Collection Color Tag', '集合颜色标签'), translate=False)
        layout.row(align=True).prop(self, 'color_tag', expand=True, icon_only=True)
        saved = self._original[-1]
        if saved is _CONFLICT:
            layout.label(text=_t(context, 'Wireframe color property in use. Value preserved',
                                 '线框颜色属性被占用，保留原值'), icon='LOCKED', translate=False)
        else:
            layout.prop(self, 'wire_mode', text=_t(context, 'Wireframe Color', '线框颜色'), translate=False)
            if self.wire_mode == 'INDEX':
                row = layout.row(align=True)
                for key in self._colors:
                    row.prop_enum(self, 'wire_index', key, text='', translate=False)
                if self.wire_index == 'KEEP' and saved is not None:
                    layout.label(text=_t(context, 'Keep saved color ', '保留已存颜色 ') +
                                 f'#{saved & 0xffffff:06X}', translate=False)
            elif self.wire_mode == 'RGB':
                layout.prop(self, 'wire_rgb', text='RGB', translate=False)
            layout.label(text=_t(context, 'Wireframe display only. Object colors stay unchanged',
                                 '仅影响线框显示，不改变物体颜色'), translate=False)
        layout.label(text=_t(context, 'Shared across all scenes using this collection', '所有引用此集合的场景会同步更新'),
                     translate=False, icon='INFO')

    def _desired(self, context, saved):
        if saved is _CONFLICT:
            return saved
        if self.wire_mode == 'OFF':
            return None
        if self.wire_mode == 'RGB':
            return _pack(self.wire_rgb)
        if self.wire_index == 'KEEP' and saved is not None and saved & _INDEX:
            return saved
        color = self._colors.get(self.wire_index)
        if color is None or _palette(context).get(self.wire_index) != color:
            raise ValueError(_t(context, 'Theme color changed. Reopen the dialog', '主题颜色已变化，请重新打开对话框'))
        return _INDEX | color

    def execute(self, context):
        state = self._snapshot(context)
        if not state or state != getattr(self, '_original', None):
            self.report({'WARNING'}, _t(context, 'Collection or view changed', '集合或视图已变化'))
            return {'CANCELLED'}
        old_name, old_tag, saved = state[-3:]
        name = old_name if self.collection_name == old_name else self.collection_name.strip()
        if not name or len(name.encode('utf-8')) > 255:
            self.report({'WARNING'}, _t(context, 'Enter a name of 1–255 UTF-8 bytes', '名称需占 1–255 个 UTF-8 字节'))
            return {'CANCELLED'}
        try:
            desired = saved if self.rename_only else self._desired(context, saved)
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        tag = old_tag if self.rename_only else self.color_tag
        if (name, tag, desired) == (old_name, old_tag, saved):
            return {'CANCELLED'}
        collection = _target(context, self.token, self.row_request)
        try:
            if name != old_name:
                # Preserve Blender's automatic collision suffix.
                collection.name = name
            if tag != old_tag:
                collection.color_tag = tag
                if collection.color_tag != tag:
                    raise RuntimeError
            if desired != saved:
                _write_wire(collection, desired)
        except _WIRE_ERRORS:
            restored = _restore_properties(collection, old_name, old_tag, saved)
            _redraw_views(context)
            if not restored:
                self.report({'ERROR'}, _t(context, 'Could not restore all layer properties. Undo this edit',
                                          '未能恢复全部层属性，请撤销本次编辑'))
                return {'FINISHED'}
            self.report({'ERROR'}, _t(context, 'Could not update layer properties', '无法更新层属性'))
            return {'CANCELLED'}
        _redraw_views(context)
        if collection.name != name:
            self.report({'INFO'}, _t(context, 'Assigned name: ', '实际名称为 ') + collection.name)
        return {'FINISHED'}


def _button_origin(context, layer):
    # Constant cost per drawn swatch. Capture the selection only when its menu opens.
    return repr((_source(context), context.workspace.session_uid, context.mode, layer.name))


class VIEW3D_MT_axismeld_layer_edit(Menu):
    bl_label = 'Edit Collection Membership'

    def draw(self, context):
        from . import space_axismeld_layer_bar as bar

        if not OUTLINER_OT_axismeld_layer_edit.poll(context):
            return
        token = getattr(context, 'axismeld_layer_token', '')
        request = getattr(context, 'axismeld_layer_edit_request', '')
        if request:
            # The Layers menu captured the one focused row before opening this submenu.
            state = bar._display(context)
            if len(state.selected) != 1 or state.row != request.partition('|')[0]:
                return
            layer = bar.requested_layer(context, token, request)
            if not layer:
                return
        else:
            # The swatch can belong to any row, independent of the current row selection.
            occurrence = getattr(context, 'axismeld_layer_edit_path', '')
            _, layer = bar._row(context, occurrence)
            if (not layer or token != str(layer.collection.session_uid) or
                    getattr(context, 'axismeld_layer_edit_origin', '') != _button_origin(context, layer)):
                return
            request = bar._request(context, layer)
        if _writable(layer.collection):
            draw_edit_actions(self.layout, context, layer.collection, request)


def draw_edit_actions(layout, context, collection, request=''):
    token = str(collection.session_uid)
    row = layout.row()
    row.operator_context = 'INVOKE_DEFAULT'
    props = row.operator('outliner.axismeld_layer_properties', icon='OUTLINER_COLLECTION', translate=False,
                         text=_t(context, 'Name and Colors...', '名称与颜色…'))
    props.token, props.row_request = token, request
    layout.separator()
    direct = set(collection.objects)
    selected = set(_selected(context))
    for action, label, icon, enabled in (
            ('ADD', _t(context, 'Add Selected Objects', '添加选中对象'), 'ADD', selected - direct),
            ('REMOVE', _t(context, 'Remove Selected Objects', '移除选中对象'), 'REMOVE', selected & direct)):
        row = layout.row()
        row.enabled = bool(enabled)
        op = row.operator('outliner.axismeld_layer_edit', text=label, translate=False, icon=icon)
        op.action = action
        op.token, op.row_request = token, request
        op.affected = _affected(enabled)
    layout.separator()
    layout.label(text=_t(context, 'May affect rendering in shared scenes', '可能影响使用该集合的场景渲染'),
                 translate=False, icon='INFO')


class OUTLINER_OT_axismeld_layer_color(Operator):
    """Edit a collection tag without changing object colors, selection or wireframe overrides."""
    bl_idname = 'outliner.axismeld_layer_color'
    bl_label = 'Collection Color'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    origin: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    tag: EnumProperty(items=_COLOR_ITEMS, options={'HIDDEN', 'SKIP_SAVE'})
    _icons = None
    _colors = {}

    @classmethod
    def unregister(cls):
        if cls._icons is not None:
            from bpy.utils import previews
            previews.remove(cls._icons)
            cls._icons = None
            cls._colors.clear()

    @classmethod
    def swatch(cls, context, key):
        # Reuse at most nine icons. The tag colors are user-theme data.
        if cls._icons is None:
            from bpy.utils import previews
            cls._icons = previews.new()
        rgb = ((.55, .55, .55) if key == 'NONE' else
               tuple(context.preferences.themes[0].collection_color[int(key[-2:]) - 1].color))
        if key not in cls._icons:
            cls._icons.new(key)
        icon = cls._icons[key]
        if cls._colors.get(key) != rgb:
            icon.icon_size = (32, 32)
            icon.icon_pixels_float = (*rgb, 1.0) * (32 * 32)
            cls._colors[key] = rgb
        return icon.icon_id

    def _collection(self, context):
        from .space_axismeld_layer_bar import _row
        if not is_common(context.area) or not _layer_host(context):
            return None
        _, layer = _row(context, self.token)
        if layer and _writable(layer.collection) and self.origin == _button_origin(context, layer):
            return layer.collection
        return None

    def invoke(self, context, event):
        if self._collection(context) is None:
            return {'CANCELLED'}
        return context.window_manager.invoke_popup(self, width=214)

    def draw(self, context):
        collection = self._collection(context)
        if collection is None:
            return
        self.layout.label(text=collection.name, translate=False)
        row = self.layout.row(align=True)
        row.operator_context = 'EXEC_DEFAULT'
        for key, *_ in _COLOR_ITEMS:
            icon = {'icon': 'X'} if key == 'NONE' else {'icon_value': self.swatch(context, key)}
            op = row.operator(self.bl_idname, text='', depress=collection.color_tag == key, **icon)
            op.token, op.origin, op.tag = self.token, self.origin, key

    def execute(self, context):
        collection = self._collection(context)
        if not collection or not self.properties.is_property_set('tag') or collection.color_tag == self.tag:
            return {'CANCELLED'}
        collection.color_tag = self.tag
        _redraw_views(context)
        return {'FINISHED'}


def _draw_swatch(layout, layer):
    from .space_axismeld_layer_bar import _identity
    button = layout.row(align=True)
    button.enabled = _writable(layer.collection)
    button.operator_context = 'INVOKE_DEFAULT'
    icon = OUTLINER_OT_axismeld_layer_color.swatch(bpy.context, layer.collection.color_tag)
    op = button.operator('outliner.axismeld_layer_color', text='', icon_value=icon, emboss=False)
    op.token, op.origin = _identity(layer), _button_origin(bpy.context, layer)


def common_row(layout, layer, *, width, draw_grip, prepare_row):
    # Panel and box insets consume 26 logical pixels. Keep the four display
    # buttons together. The title moves below them only in narrow regions.
    cell = 20
    display_width = 4 * cell
    tools_width = 2 * cell
    available = max(1, width - 26)
    narrow = width < 210
    prepare_row(layout, layer)
    box = layout.box().column(align=True)
    line = box.split(factor=min(.8, display_width / available), align=True)
    visibility = line.column(align=True).split(align=True)
    eye = visibility.row(align=True)
    render = visibility.row(align=True)
    render.enabled = _writable(layer.collection)
    render.prop(layer.collection, 'hide_render', text='', emboss=False)
    playback.draw_button(visibility, bpy.context, layer)
    layer_type.draw_button(visibility, bpy.context, layer)
    right = line.column(align=True)
    if narrow:
        controls = right.row(align=True)
        controls.alignment = 'RIGHT'
        title = box
    else:
        rest = right.split(factor=1.0 - tools_width / (available - display_width), align=True)
        title = rest.column(align=True)
        controls = rest.column(align=True).split(align=True)
    _draw_swatch(controls, layer)
    draw_grip(controls.row(align=True))
    name = title.row(align=True)
    name.alignment = 'LEFT'
    return name, eye


def draw_actions(row, layer):
    from .space_axismeld_layer_bar import _identity

    playback.draw_button(row, bpy.context, layer)
    layer_type.draw_button(row, bpy.context, layer)
    button = row.row(align=True)
    button.ui_units_x = 1.1
    button.enabled = _writable(layer.collection) and OUTLINER_OT_axismeld_layer_edit.poll(bpy.context)
    button.context_string_set('axismeld_layer_token', str(layer.collection.session_uid))
    button.context_string_set('axismeld_layer_edit_path', _identity(layer))
    button.context_string_set('axismeld_layer_edit_origin', _button_origin(bpy.context, layer))
    tag = layer.collection.color_tag
    icon = 'DOWNARROW_HLT' if tag == 'NONE' else 'COLLECTION_' + tag
    button.menu('VIEW3D_MT_axismeld_layer_edit', text='', icon=icon)


classes = (
    *north_membership.classes,
    *playback.classes,
    *layer_type.classes,
    OUTLINER_OT_axismeld_layer_create,
    OUTLINER_OT_axismeld_layer_edit,
    OUTLINER_OT_axismeld_layer_properties,
    OUTLINER_OT_axismeld_layer_color,
    VIEW3D_MT_axismeld_layer_edit,
)
