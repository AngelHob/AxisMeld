# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two viewport rows, backed by the active area's native SpaceView3D."""
from functools import lru_cache
from pathlib import Path

import bpy
from bpy.types import Menu, Operator
from axismeld import sequence_view, view_bookmarks as views
from axismeld import view_isolation as isolation
from axismeld import component_sets, face_isolation, set_management
from axismeld import viewport_presets as presets
from axismeld import viewport_actions, viewport_fog
from axismeld import panel_repeat as repeat
from axismeld.modeling_common import (
    ADAPTED_VIEWPORT_FILTERS, ISOLATE_ACTIONS, VIEWPORT_FILTERS, VIEWPORT_ROLES, VIEWPORT_SETTINGS,
)
from axismeld.translations_maya import MENU_CONTEXT
from axismeld.modeling_common_ops import viewport_filter_checked, viewport_grid_property
from .space_axismeld_layout import is_maya_panel, _source, _t
from . import space_axismeld_panel_bar as panel_bar
from . import space_axismeld_cad as cad


def compact(context):
    # Hiding one row must not turn the other into the compatibility interface.
    return is_maya_panel(context)


class VIEW3D_OT_axismeld_view_header(Operator):
    bl_idname = 'view3d.axismeld_view_header'
    bl_label = 'Restore Maya Viewport Bars'
    bl_options = {'INTERNAL'}

    token: bpy.props.StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return is_maya_panel(context)

    def execute(self, context):
        from .space_axismeld_dock import _panel_token
        area = context.area
        if self.token:
            area = next((a for a in context.screen.areas if _panel_token(context, a) == self.token), None)
        if not area or area.type != 'VIEW_3D':
            return {'CANCELLED'}
        with context.temp_override(area=area):
            view = area.spaces.active
            view.show_region_header = True
            view.show_region_tool_header = True
            area.tag_redraw()
        return {'FINISHED'}


def header_choice(layout, context):
    from .space_axismeld_dock import _panel_token
    source = _source(context)
    if source:
        view = source.area.spaces.active
        if not view.show_region_header or not view.show_region_tool_header:
            label = _t(context, 'Restore Maya Viewport Bars', '恢复 Maya 视图栏')
            layout.operator('view3d.axismeld_view_header', text=label, icon='WORKSPACE',
                            translate=False).token = _panel_token(context, source.area)


def _can_isolate(context):
    return (context.area is not None and context.area.type == 'VIEW_3D' and context.mode == 'OBJECT'
            and context.space_data.local_view is not None)


def _face_role(operator):
    return getattr(operator, 'kind', 'ISOLATE') == face_isolation.KIND


def _bookmark_kind():
    return bpy.props.EnumProperty(items=[('ISOLATE', 'Objects', ''), ('FACE_BOOKMARK', 'Faces', '')],
                                  default='ISOLATE', options={'HIDDEN', 'SKIP_SAVE'})


def _bookmark_rows(context, faces):
    return face_isolation.rows(context) if faces else isolation.bookmarks(context.scene)


def _can_save_bookmark(context, faces):
    return bool(face_isolation.visible(context)) if faces else _can_isolate(context)


def _isolation_panel(context):
    # A header and its WINDOW region share one SpaceView3D and one Local View.
    from .space_axismeld_dock import _panel_token
    try:
        window, area, view = context.window, context.area, context.space_data
        if (window.screen != context.screen or window.scene != context.scene or
                window.view_layer != context.view_layer or area.type != 'VIEW_3D' or
                area.spaces.active != view):
            return ''
        panel = (f'{_panel_token(context, area)}:{context.screen.session_uid}:{context.scene.session_uid}:'
                 f'{context.view_layer.as_pointer()}:{isolation.session(context)}')
        if context.mode == 'OBJECT':
            return panel
        origin = face_isolation.origin(context)
        return f'{panel}:{origin}' if origin else ''
    except (AttributeError, ReferenceError, RuntimeError):
        return ''


def _isolation_source(panel, token='', name=''):
    # Never turn an invalid button source into the unbound script-call default.
    return f'{panel}:{token}:{name}' if panel else 'INVALID'


def _check_isolation(operator, context, rows=None):
    # Unbound EXEC_DEFAULT scripts still act on the current context. A dialog
    # must pin its source before yielding, even when opened directly by script.
    if _face_role(operator) != (context.mode == 'EDIT_MESH'):
        raise isolation.IsolationError('CHANGED')
    if not operator.source and rows is None:
        return
    panel = _isolation_panel(context)
    if not panel:
        raise isolation.IsolationError('CHANGED')
    token = getattr(operator, 'token', '')
    name = ''
    if token:
        entries = _bookmark_rows(context, _face_role(operator)) if rows is None else rows
        name = next((label for key, label, _ in entries if key == token), '')
        if not name:
            raise isolation.IsolationError('MISSING')
    current = _isolation_source(panel, token, name)
    if operator.source and operator.source != current:
        raise isolation.IsolationError('CHANGED')
    if rows is not None:
        operator.source = current
    return name


_ISOLATE_ERRORS = {
    'FACE_CONTEXT': ('Edit a single unshared mesh in solid view', '请在实体视图编辑单个未共享网格'),
    'FACE_MEMBERS': ('Check face visibility, topology and viewport settings', '请检查面可见性、拓扑和视窗设置'),
    'CHANGED': ('View or bookmark changed. Reopen the menu', '视窗或书签已更改，请重新打开菜单'),
    'AUTO': ('Turn off Auto Load Selected Objects first', '请先关闭自动加载选定对象'),
    'PARTIAL': ('Some bookmark objects are unavailable in this view layer', '部分书签对象在当前视图层不可用'),
    'NAME': ('Enter a name of 1–80 printable characters', '请输入 1 至 80 个可显示的字符'),
    'DUPLICATE': ('A bookmark with this name already exists', '已存在同名书签'),
    'DATA': ('Cannot read the isolation bookmarks', '无法读取独立显示书签'),
    'READ_ONLY': ('Cannot save bookmarks on linked or read-only data', '无法在链接、库覆盖或只读数据上保存书签'),
    'MISSING': ('The isolation set is no longer available', '该组隔离对象已不可用'),
    'EMPTY': ('No saved objects remain in this view layer', '当前视图层中已没有该组对象'),
    'SELECTION': ('Select at least one object', '请先选择对象'),
}


def _isolation_error(operator, context, error):
    if isinstance(error, (isolation.IsolationError, set_management.SetError)):
        operator.report({'WARNING'}, _t(context, *_ISOLATE_ERRORS.get(str(error), _ISOLATE_ERRORS['FACE_MEMBERS'])))
    else:
        operator.report({'WARNING'}, _t(context, 'Cannot change isolation', '无法更改独立显示') + ' — ' + str(error))
    return {'CANCELLED'}


def _change_isolation(operator, context, action, token=''):
    try:
        _check_isolation(operator, context)
        if getattr(operator, 'toggle', False):
            proof = getattr(operator, 'proof', '')
            missing = isolation.change(context, action, token, toggle=True, proof=proof)
        else:
            missing = isolation.change(context, action, token)
    except (ReferenceError, RuntimeError, ValueError, TypeError) as error:
        return _isolation_error(operator, context, error)
    if missing:
        operator.report({'WARNING'}, _t(context, 'Some objects are missing from this view layer',
                                       '部分对象不在当前视图层中'))
    return {'FINISHED'}


class VIEW3D_OT_axismeld_isolate_members(Operator):
    bl_idname = 'view3d.axismeld_isolate_members'
    bl_label = 'Isolate Select'
    bl_options = {'INTERNAL'}
    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: bpy.props.EnumProperty(items=[(name, name, '') for name in ('LOAD', 'ADD', 'REMOVE')])

    @classmethod
    def poll(cls, context):
        return (_can_isolate(context)
                and any(ob.select_get(view_layer=context.view_layer) for ob in context.view_layer.objects))

    def execute(self, context):
        return _change_isolation(self, context, self.action)


class VIEW3D_OT_axismeld_isolation_recall(Operator):
    bl_idname = 'view3d.axismeld_isolation_recall'
    bl_label = 'Recall Isolated Objects'
    bl_options = {'INTERNAL'}
    kind: _bookmark_kind()
    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    token: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    toggle: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    proof: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if face_isolation.supported(context):
            return True
        if not _can_isolate(context):
            cls.poll_message_set(_t(context, 'Enable Isolate Select in Object Mode first',
                                   '请先在对象模式下启用独立显示'))
            return False
        return True

    @classmethod
    def description(cls, context, properties):
        if _face_role(properties):
            if properties.toggle:
                return _t(context, 'Combine checked face bookmarks. Clear all checks to restore the previous view',
                          '同时显示勾选的面书签。取消最后一项后恢复原来的视图')
            return _t(context, 'Recall isolated faces in this viewport and keep the current selection',
                      '仅在当前视窗独立显示书签中的面，保留当前选择')
        if not properties.token:
            return _t(context, 'Swap the current and previous isolated objects in this view',
                      '在当前视窗的两组隔离对象间切换')
        if properties.toggle:
            return _t(context, 'Toggle this bookmark. Clear the last check to restore the previous manual display',
                      '切换书签勾选。取消最后一项时恢复勾选前的手工显示')
        return _t(context, 'Recall this bookmark in this view and keep the current selection',
                  '在当前视窗中载入书签，保留当前选择')

    def execute(self, context):
        if _face_role(self):
            try:
                _check_isolation(self, context)
                return face_isolation.change(context, self.token, self.toggle)
            except (ReferenceError, RuntimeError, ValueError, AttributeError, TypeError) as error:
                return _isolation_error(self, context, error)
        return _change_isolation(self, context, 'BOOKMARK' if self.token else 'PREVIOUS', self.token)


def _creation_members(context, faces, objects=()):
    return face_isolation.visible(context) if faces else frozenset(obj.session_uid for obj in objects)


class VIEW3D_OT_axismeld_isolation_bookmark(Operator):
    bl_idname = 'view3d.axismeld_isolation_bookmark'
    bl_label = 'Isolate Select Bookmark'
    bl_options = {'INTERNAL', 'UNDO'}
    kind: _bookmark_kind()
    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    token: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    name: bpy.props.StringProperty(name='Name', options={'SKIP_SAVE'})
    auto_name: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    action: bpy.props.EnumProperty(items=[(key, key, '') for key in ('CREATE', 'RENAME', 'UPDATE', 'DELETE')],
                                   options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (context.area is not None and context.area.type == 'VIEW_3D'
                and (context.mode == 'OBJECT' or face_isolation.supported(context))
                and isolation.writable(context.scene))

    @classmethod
    def description(cls, context, properties):
        if properties.token:
            return _t(context, 'Rename, update or delete this bookmark', '重命名、更新或删除此书签')
        if not properties.auto_name:
            return _t(context, 'Choose a name before saving this isolation bookmark',
                      '为当前独立显示书签指定名称后保存')
        if _face_role(properties):
            return _t(context, 'Save the isolated faces with the scene, regardless of the current selection',
                      '将此视窗当前隔离的面随场景保存，不受当前选择影响')
        return _t(context, 'Save the isolated objects with the scene. Toggling isolation alone does not save a bookmark',
                  '将此视窗当前隔离的对象随场景保存。仅切换独立显示不会保存书签')

    def invoke(self, context, _event):
        if self.auto_name:
            return self.execute(context)
        try:
            rows = _bookmark_rows(context, _face_role(self))
            original = _check_isolation(self, context, rows)
            if self.token:
                self.name = original
                self.action = 'RENAME'
                title = (_t(context, 'Edit Face Isolation Bookmark', '编辑面独立显示书签') if _face_role(self)
                         else _t(context, 'Edit Object Isolation Bookmark', '编辑对象独立显示书签'))
            else:
                faces = _face_role(self)
                if not _can_save_bookmark(context, faces):
                    raise isolation.IsolationError('CHANGED')
                self._members = _creation_members(context, faces, () if faces else isolation.current(context))
                self.name = isolation.suggested_name(context.scene, _t(context, 'Bookmark', '书签'))
                title = (_t(context, 'Bookmark Current Faces', '为当前面建立书签') if faces else
                         _t(context, 'Bookmark Current Objects', '为当前对象建立书签'))
        except (isolation.IsolationError, set_management.SetError, ReferenceError, RuntimeError,
                AttributeError, TypeError, ValueError) as error:
            return _isolation_error(self, context, error)
        return context.window_manager.invoke_props_dialog(self, title=title, width=320, translate=False)

    def draw(self, context):
        layout = self.layout
        if self.token:
            buttons = layout.row(align=True)
            for key, en, zh in (('RENAME', 'Rename', '重命名'), ('UPDATE', 'Update', '更新'),
                                ('DELETE', 'Delete', '删除')):
                button = buttons.row(align=True)
                button.enabled = key != 'UPDATE' or _can_save_bookmark(context, _face_role(self))
                button.prop_enum(self, 'action', key, text=_t(context, en, zh), translate=False)
        if self.action in {'CREATE', 'RENAME'}:
            layout.prop(self, 'name', text=_t(context, 'Name', '名称'), translate=False)
        elif self.action == 'UPDATE':
            question = ('Replace with currently isolated faces?', '用当前隔离的面替换书签内容？') if _face_role(self) else (
                'Replace with currently isolated objects?', '用当前隔离对象替换书签内容？')
            layout.label(text=_t(context, *question), icon='QUESTION', translate=False)
        else:
            layout.label(text=_t(context, 'Delete this bookmark?', '删除此书签？'), icon='QUESTION', translate=False)

    def execute(self, context):
        save = self.action in {'CREATE', 'UPDATE'}
        if self.auto_name and (not self.source or self.action != 'CREATE' or self.token or self.name):
            return {'CANCELLED'}
        if not _face_role(self) and save and not _can_isolate(context):
            return {'CANCELLED'}
        try:
            _check_isolation(self, context)
            faces = _face_role(self)
            members = isolation.current(context) if save and not faces else ()
            if self.action == 'CREATE':
                _check_isolation(self, context)
                if hasattr(self, '_members') and self._members != _creation_members(context, faces, members):
                    raise isolation.IsolationError('CHANGED')
            name = (isolation.suggested_name(context.scene, _t(context, 'Bookmark', '书签'))
                    if self.auto_name else self.name)
            if faces:
                face_isolation.edit(context, self.action, name, self.token)
            else:
                isolation.edit(bpy.data, context.scene, self.action, token=self.token, name=name, members=members)
        except component_sets.CleanupWarning:
            self.report({'WARNING'}, _t(context, 'Bookmark saved. Cleanup incomplete. Undo to restore',
                                         '书签已保存，旧标记清理未完成，可撤销恢复'))
        except (ReferenceError, RuntimeError, AttributeError, TypeError, ValueError) as error:
            return _isolation_error(self, context, error)
        return {'FINISHED'}


@bpy.app.handlers.persistent
def _reset_isolation(_file):
    _view_searches.clear()
    sequence_view.clear()
    isolation.clear_previous()
    face_isolation.reset()
    presets.forget()
    _menu_profiles.cache_clear()


@bpy.app.handlers.persistent
def _reset_checks(_scene):
    _view_searches.clear()
    sequence_view.clear()
    isolation.clear_checks()
    face_isolation.reset()


def _isolation_manual():
    # Resolve only these two operators, at help-request time, in the current UI language.
    language = _t(bpy.context, 'ENU', 'CHS')
    page = 'GUID-A15B3808-D3C4-482F-98DD-BC7F45E13A36'
    paragraph = page + '__GUID-5C4AFBBE-8393-4A8F-A44D-0988BA112EDD'
    prefix = f'https://help.autodesk.com/cloudhelp/2026/{language}/Maya-Basics/files/'
    target = f'{page}.htm#{paragraph}'
    return prefix, (('bpy.ops.view3d.axismeld_isolation_bookmark', target),
                    ('bpy.ops.view3d.axismeld_isolation_recall', target))


def register_props():
    from axismeld import playblast_display
    playblast_display.register()
    setattr(bpy.types.Scene, views.BOOKMARKS,
            bpy.props.CollectionProperty(type=AXISMELD_PG_view_bookmark, options={'HIDDEN'}))
    setattr(bpy.types.Scene, isolation.BOOKMARKS, bpy.props.StringProperty(options={'HIDDEN'}))
    setattr(bpy.types.Object, isolation.TAGS, bpy.props.StringProperty(options={'HIDDEN'}))
    bpy.app.handlers.load_pre.append(_reset_isolation)
    bpy.app.handlers.undo_pre.append(_reset_checks)
    bpy.app.handlers.redo_pre.append(_reset_checks)
    bpy.utils.register_manual_map(_isolation_manual)


def unregister_props():
    from axismeld import playblast_display
    playblast_display.unregister()
    bpy.utils.unregister_manual_map(_isolation_manual)
    delattr(bpy.types.Scene, views.BOOKMARKS)
    if _reset_isolation in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_reset_isolation)
    for handlers in (bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
        if _reset_checks in handlers:
            handlers.remove(_reset_checks)
    _reset_isolation(None)
    delattr(bpy.types.Object, isolation.TAGS)
    delattr(bpy.types.Scene, isolation.BOOKMARKS)


class AXISMELD_PG_view_bookmark(bpy.types.PropertyGroup):
    token: bpy.props.StringProperty(options={'HIDDEN'})
    title: bpy.props.StringProperty(options={'HIDDEN'})
    payload: bpy.props.StringProperty(options={'HIDDEN'})
    camera: bpy.props.PointerProperty(type=bpy.types.Object, options={'HIDDEN'})


_VIEW_ERRORS = {
    'INDIRECT': ('Cannot bookmark an indirectly linked camera', '无法为间接链接的相机保存书签'),
    'LOCK': ('Use an unlocked single viewport', '请使用未锁定的单个视窗'),
    'CAMERA': ('Camera missing from this view layer', '当前视图层找不到原相机'),
    'MISSING': ('View bookmark no longer available', '此视图书签已失效'),
    'READ_ONLY': ('Cannot edit bookmarks on a read-only scene', '无法编辑只读场景的视图书签'),
    'NAME': ('Enter a name with 1 to 80 printable characters', '请输入 1 到 80 个可显示字符'),
    'DUPLICATE': ('A view bookmark with this name already exists', '已存在同名视图书签'),
    'DATA': ('Cannot read the saved view', '无法读取保存的视图'),
}


def _view_error(operator, context, error):
    message = _VIEW_ERRORS.get(str(error), ('Cannot change the view bookmark', '无法操作视图书签'))
    operator.report({'WARNING'}, _t(context, *message))
    return {'CANCELLED'}


def _view_origin(context):
    from .space_axismeld_dock import _panel_token
    area, window = context.area, context.window
    if (not area or area.type != 'VIEW_3D' or area.spaces.active != context.space_data or
            not window or window.scene != context.scene or window.view_layer != context.view_layer or
            window.screen != context.screen):
        return ''
    return (f'{_panel_token(context, area)}:{context.screen.session_uid}:'
            f'{context.scene.session_uid}:{context.view_layer.as_pointer()}')


class VIEW3D_OT_axismeld_view_recall(Operator):
    bl_idname = 'view3d.axismeld_view_recall'
    bl_label = 'Restore View Bookmark'
    bl_options = {'INTERNAL'}

    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return views.available(context.space_data)

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Restore this view using the original camera at the current frame',
                  '恢复视图，相机取景使用原相机在当前帧的状态')

    def execute(self, context):
        if self.source and self.source != _view_origin(context):
            return _view_error(self, context, 'MISSING')
        try:
            views.recall(context, self.token)
        except (ReferenceError, RuntimeError, AttributeError, TypeError, ValueError) as error:
            return _view_error(self, context, error)
        context.area.tag_redraw()
        return {'FINISHED'}


# Keep dynamic EnumProperty strings alive, without keeping any window, camera or row alive.
_view_searches = {}


def _view_signature(row):
    return row.title, row.payload, row.camera.session_uid if row.camera else None


class VIEW3D_OT_axismeld_find_view_bookmark(Operator):
    bl_idname = 'view3d.axismeld_find_view_bookmark'
    bl_label = 'Find View Bookmark'
    bl_options = {'INTERNAL'}
    bl_property = 'choice'

    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    request: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return views.available(context.space_data)

    def items(self, _context):
        entry = _view_searches.get(self.request)
        return entry[3] if entry else ()

    choice: bpy.props.EnumProperty(items=items, translation_context='AXISMELD_VIEW_NAME',
                                   options={'SKIP_SAVE'})

    def invoke(self, context, event):
        from collections import Counter
        from uuid import uuid4

        if not self.source or self.source != _view_origin(context):
            return _view_error(self, context, 'MISSING')
        rows = getattr(context.scene, views.BOOKMARKS)
        records = {row.token: _view_signature(row) for row in rows}
        if not records or '' in records or len(records) != len(rows):
            return _view_error(self, context, 'DATA')
        heads = Counter(name[:12] for name, _, _ in records.values())
        items = []
        for number, (token, (name, _, _)) in enumerate(records.items(), 1):
            label = name
            if len(name) > 12 and heads[name[:12]] > 1:
                label = f'[{number}] {name[-4:]} · {name}'
            items.append((token, label, name, number))
        window = context.window.as_pointer()
        for ticket, entry in tuple(_view_searches.items()):
            if entry[0] == window:
                del _view_searches[ticket]
        if len(_view_searches) >= 16:
            del _view_searches[next(iter(_view_searches))]
        self.request = uuid4().hex
        _view_searches[self.request] = (window, self.source, records, tuple(items))
        context.window_manager.invoke_search_popup(self)
        return {'INTERFACE'}

    def execute(self, context):
        entry = _view_searches.get(self.request)
        if not entry or entry[1] != self.source or self.source != _view_origin(context):
            return _view_error(self, context, 'MISSING')
        # Resolve the enum while its original order and labels are still available.
        token = self.choice
        del _view_searches[self.request]
        try:
            _, row = views.find(getattr(context.scene, views.BOOKMARKS), token)
            if entry[2].get(token) != _view_signature(row):
                return _view_error(self, context, 'MISSING')
        except (ReferenceError, RuntimeError, AttributeError, TypeError, ValueError) as error:
            return _view_error(self, context, error)
        return bpy.ops.view3d.axismeld_view_recall('EXEC_DEFAULT', source=self.source, token=token)


class AXISMELD_UL_view_bookmark_order(bpy.types.UIList):
    def filter_items(self, context, data, propname):
        flags = bpy.types.UI_UL_list.filter_items_by_name(
            self.filter_name, self.bitflag_filter_item, getattr(data, propname), 'title')
        return flags, []

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layout.label(text=f'{index + 1}. {item.title}', translate=False)
        if item.camera:
            layout.label(text=item.camera.name, icon='CAMERA_DATA', translate=False)


class VIEW3D_OT_axismeld_order_view_bookmarks(Operator):
    bl_idname = 'view3d.axismeld_order_view_bookmarks'
    bl_label = 'Order View Bookmarks'
    bl_options = {'INTERNAL', 'UNDO'}

    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    selected: bpy.props.IntProperty(min=0, options={'SKIP_SAVE'})
    position: bpy.props.IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (context.area is not None and context.area.type == 'VIEW_3D' and
                views.writable(context.scene))

    @staticmethod
    def snapshot(rows):
        return tuple((row.token, _view_signature(row)) for row in rows)

    def invoke(self, context, event):
        if not self.source or self.source != _view_origin(context):
            return _view_error(self, context, 'MISSING')
        rows = getattr(context.scene, views.BOOKMARKS)
        self._before = self.snapshot(rows)
        tokens = {token for token, _ in self._before}
        if len(rows) < 2 or '' in tokens or len(tokens) != len(rows):
            return _view_error(self, context, 'DATA')
        self.selected = 0
        self.position = 1
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=_t(context, 'Order View Bookmarks', '排列视图书签'), translate=False)

    def draw(self, context):
        layout = self.layout
        rows = getattr(context.scene, views.BOOKMARKS)
        if self.source != _view_origin(context) or self.snapshot(rows) != self._before:
            layout.label(text=_t(context, *_VIEW_ERRORS['MISSING']), icon='ERROR', translate=False)
            return
        layout.template_list('AXISMELD_UL_view_bookmark_order', '', context.scene, views.BOOKMARKS,
                             self, 'selected', rows=min(8, len(rows)), maxrows=12, sort_lock=True)
        title = _t(context, 'New Position', '新位置')
        layout.prop(self, 'position', text=f'{title} (1–{len(rows)})', translate=False)
        i, dest = self.selected, self.position - 1
        if not (0 <= i < len(rows) and 0 <= dest < len(rows)):
            layout.label(text=_t(context, 'Position out of range', '位置超出范围'), translate=False, icon='ERROR')
            return
        layout.label(text=f'{i + 1}. {rows[i].title}', translate=False, icon='BOOKMARKS')
        if i == dest:
            layout.label(text=_t(context, 'Order unchanged', '顺序不变'), translate=False)
        else:
            where = _t(context, 'Move after', '移到此项之后') if i < dest else _t(context, 'Move before', '移到此项之前')
            layout.label(text=f'{where}  {dest + 1}. {rows[dest].title}', translate=False)

    def execute(self, context):
        if not self.source or self.source != _view_origin(context) or not views.writable(context.scene):
            return _view_error(self, context, 'MISSING')
        rows = getattr(context.scene, views.BOOKMARKS)
        if self.snapshot(rows) != getattr(self, '_before', None):
            return _view_error(self, context, 'MISSING')
        i, dest = self.selected, self.position - 1
        if i == dest or not (0 <= i < len(rows) and 0 <= dest < len(rows)):
            return {'CANCELLED'}
        rows.move(i, dest)
        context.scene.update_tag()
        return {'FINISHED'}


class VIEW3D_OT_axismeld_view_bookmark(Operator):
    bl_idname = 'view3d.axismeld_view_bookmark'
    bl_label = 'View Bookmark'
    bl_options = {'INTERNAL', 'UNDO'}

    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    name: bpy.props.StringProperty(name='Name', options={'SKIP_SAVE'})
    action: bpy.props.EnumProperty(items=[(key, key, '') for key in ('CREATE', 'RENAME', 'UPDATE', 'DELETE')],
                                   options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (context.area is not None and context.area.type == 'VIEW_3D' and
                views.writable(context.scene))

    @classmethod
    def description(cls, context, properties):
        if properties.token:
            return _t(context, 'Rename, update or delete this view bookmark', '重命名、更新或删除视图书签')
        return _t(context, 'Save the current viewport in this scene', '将当前视图保存到场景中')

    def invoke(self, context, event):
        source = _view_origin(context)
        if not source or (self.source and self.source != source):
            return _view_error(self, context, 'MISSING')
        self.source = source
        rows = getattr(context.scene, views.BOOKMARKS)
        if self.token:
            try:
                self.name = views.find(rows, self.token)[1].title
            except views.BookmarkError as error:
                return _view_error(self, context, error)
            self.action = 'RENAME'
            title = _t(context, 'Edit View Bookmark', '编辑视图书签')
        else:
            self.action = 'CREATE'
            base = _t(context, 'View', '视图')
            names = {row.title for row in rows}
            number = 1
            while f"{base} {number}" in names:
                number += 1
            self.name = f"{base} {number}"
            title = _t(context, 'Bookmark Current View', '保存当前视图')
        return context.window_manager.invoke_props_dialog(self, title=title, width=320, translate=False)

    def draw(self, context):
        layout = self.layout
        if self.token:
            buttons = layout.row(align=True)
            for key, en, zh in (('RENAME', 'Rename', '改名'), ('UPDATE', 'Update', '更新'),
                                ('DELETE', 'Delete', '删除')):
                button = buttons.row(align=True)
                button.enabled = key != 'UPDATE' or views.available(context.space_data)
                button.prop_enum(self, 'action', key, text=_t(context, en, zh), translate=False)
        if self.action in {'CREATE', 'RENAME'}:
            layout.prop(self, 'name', text=_t(context, 'Name', '名称'), translate=False)
        elif self.action == 'UPDATE':
            layout.label(text=_t(context, 'Replace with the current view?', '用当前视图替换此书签？'),
                         translate=False, icon='QUESTION')
        else:
            layout.label(text=_t(context, 'Delete this view bookmark?', '删除此视图书签？'),
                         translate=False, icon='QUESTION')

    def execute(self, context):
        if self.source and self.source != _view_origin(context):
            return _view_error(self, context, 'MISSING')
        try:
            views.edit(context, self.action, token=self.token, name=self.name)
            # Mesh edit undo only includes changes outside the mesh for tagged IDs.
            # Removing a collection item does not send that signal by itself.
            context.scene.update_tag()
        except (ReferenceError, RuntimeError, AttributeError, TypeError, ValueError) as error:
            return _view_error(self, context, error)
        return {'FINISHED'}


def _draw_views(layout, context, source, *, hotbox=False):
    if not source or source != _view_origin(context):
        layout.label(text=_t(context, *_VIEW_ERRORS['MISSING']), translate=False, icon='INFO')
        return
    layout.operator_context = 'INVOKE_REGION_WIN'
    available = views.available(context.space_data)
    rows = getattr(context.scene, views.BOOKMARKS)

    def save():
        add = layout.row()
        add.enabled = available and views.writable(context.scene)
        add.operator('view3d.axismeld_view_bookmark', text=_t(context, 'Bookmark Current View', '保存当前视图'),
                     translate=False, icon='ADD').source = source

    if not hotbox:
        save()
        if rows:
            layout.separator()
    if not available:
        layout.label(text=_t(context, *_VIEW_ERRORS['LOCK']), translate=False, icon='INFO')
    if hotbox and not rows:
        layout.label(text=_t(context, 'No saved bookmarks', '暂无已保存的书签'), translate=False, icon='INFO')

    if len(rows) >= 10:
        search = layout.operator('view3d.axismeld_find_view_bookmark',
                                 text=_t(context, 'Find View Bookmark...', '查找视图书签…'),
                                 translate=False, icon='VIEWZOOM')
        search.source = source
    reorder = len(rows) >= 2 and views.writable(context.scene)
    if reorder:
        order = layout.operator('view3d.axismeld_order_view_bookmarks',
                                text=_t(context, 'Order View Bookmarks...', '排列视图书签…'),
                                translate=False, icon='SORT_ASC')
        order.source = source
    if reorder or len(rows) >= 10:
        layout.separator()

    # The native menu measures an aligned text/gear pair as a single row.
    for item in rows:
        row = layout.row(align=True)
        op = row.operator('view3d.axismeld_view_recall', text=item.title, translate=False)
        op.token, op.source = item.token, source
        edit = row.operator('view3d.axismeld_view_bookmark', text='', icon='PREFERENCES')
        edit.token, edit.source = item.token, source
    if hotbox:
        layout.separator()
        save()


class VIEW3D_MT_axismeld_view_bookmarks(Menu):
    bl_label = 'View Bookmarks'

    def draw(self, context):
        _draw_views(self.layout, context, _view_origin(context))


def draw_view_bookmarks(layout, context):
    if compact(context):
        layout.menu('VIEW3D_MT_axismeld_view_bookmarks', text=_t(context, 'View Bookmarks', '视图书签'),
                    translate=False)


def _isolation_choice(layout, panel, tag, name, state, *, label=None):
    checked, proofs = state
    button = layout.row(align=True)
    button.enabled = tag in proofs
    op = button.operator('view3d.axismeld_isolation_recall', text=label or name, translate=False,
                         icon='CHECKBOX_HLT' if tag in checked else 'CHECKBOX_DEHLT')
    op.token, op.toggle = tag, True
    op.source = _isolation_source(panel, tag, name)
    op.proof = proofs.get(tag, '')


def _panel_row(row, context, command):
    # Stamp only this button. The previous state used for middle-click is separate.
    from . import space_axismeld_shelf as shelf
    if command:
        shelf.panel_row(row, context, command)
    return row


def _draw_isolation_bookmarks(layout, context, panel, *, hotbox=False):
    faces = context.mode == 'EDIT_MESH'
    try:
        rows = isolation.bookmarks(context.scene)
        entries = isolation.menu_entries(context.scene, chinese=_t(context, False, True))
        # The hotbox already has a separate Bookmark Current Objects command.
        if not hotbox:
            add = layout.row(align=True)
            add.enabled = bool(panel and isolation.writable(context.scene) and _can_save_bookmark(context, faces))
            label = (_t(context, 'Bookmark Current Faces', '为当前面建立书签') if faces else
                     _t(context, 'Bookmark Current Objects', '为当前对象建立书签'))
            for automatic in (True, False):
                button = _panel_row(add.row(align=True), context, viewport_actions.BOOKMARK) if automatic else add
                op = button.operator('view3d.axismeld_isolation_bookmark', text=label if automatic else '',
                                     translate=False, icon='ADD' if automatic else 'PREFERENCES')
                op.kind = face_isolation.KIND if faces else 'ISOLATE'
                op.action, op.auto_name = 'CREATE', automatic
                op.source = _isolation_source(panel)
            if entries:
                layout.separator()
        elif not entries:
            layout.label(text=_t(context, 'No saved bookmarks', '暂无已保存的书签'), translate=False, icon='INFO')
            return
        state = isolation.menu_state(context, rows) if rows and panel and not faces else ((), {})
        face_tokens = face_isolation.state(context) if faces else set()
        current = face_isolation.checks(context, face_tokens) if face_tokens else frozenset()
    except (isolation.IsolationError, set_management.SetError):
        layout.label(text=_t(context, *_ISOLATE_ERRORS['DATA']), icon='ERROR', translate=False)
        return
    for entry in entries:
        row = layout.row(align=True)
        valid = entry.enabled and bool(panel)
        if entry.kind == face_isolation.KIND:
            valid = valid and entry.token in face_tokens
            button = row.row(align=True)
            button.enabled = valid
            icon = 'CHECKBOX_HLT' if entry.token in current else 'FACESEL'
            recall = button.operator('view3d.axismeld_isolation_recall', text=entry.label, translate=False, icon=icon)
            recall.kind, recall.token, recall.toggle = entry.kind, entry.token, True
            recall.source = _isolation_source(panel, entry.token, entry.name)
        else:
            valid = valid and not faces
            _isolation_choice(row, panel, entry.token, entry.name, state, label=entry.label)
        gear = row.row(align=True)
        gear.enabled = valid and entry.editable
        op = gear.operator('view3d.axismeld_isolation_bookmark', text='', icon='PREFERENCES')
        op.kind, op.token = entry.kind, entry.token
        op.source = _isolation_source(panel, entry.token, entry.name)


class VIEW3D_MT_axismeld_isolation_bookmarks(Menu):
    bl_label = 'Bookmarks'

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        _draw_isolation_bookmarks(layout, context, _isolation_panel(context))


def isolate(layout, context, *, icon_only=False):
    active = context.space_data.local_view is not None
    label = _t(context, 'Isolate Select', '独立显示')
    layout.context_string_set('axismeld_help', label + ' (Ctrl+1)')
    layout.context_string_set('axismeld_isolate_tip', _t(
        context, 'Toggle isolation of the selection in this viewport.', '在当前视口中切换选区的独立显示。'))
    if active and not icon_only and context.mode == 'EDIT_MESH' and is_maya_panel(context):
        read = getattr(context.space_data, 'axismeld_isolate_counts', None)
        if read:
            counts = read()
            if counts:
                label += _t(context, ' (Faces {}/{})', '（面 {}/{}）').format(*counts[:2])
            else:
                label += _t(context, ' (Objects)', '（物体）')
    icon = 'SELECT_SET' if icon_only else ('CHECKBOX_HLT' if active else 'CHECKBOX_DEHLT')
    op = layout.operator('view3d.localview', text='' if icon_only else label, translate=False,
                         icon=icon, depress=active and icon_only)
    op.frame_selected = False
    op.allow_empty = True


def _auto_load_allowed(context):
    return _can_isolate(context) and is_maya_panel(context) and bool(_isolation_panel(context))


class VIEW3D_MT_axismeld_isolate(Menu):
    bl_label = 'Isolate Select'

    def draw(self, context):
        self.layout.operator_context = 'INVOKE_REGION_WIN'
        isolate(_panel_row(self.layout.row(), context, 'display.isolate'), context)
        view = context.space_data
        for command, (prop, english, chinese) in viewport_actions.AUTO_LOAD.items():
            if viewport_actions.command_state(context, command) is not None:
                auto = self.layout.row()
                auto.enabled = _auto_load_allowed(context)
                _panel_row(auto, context, command)
                auto.prop(view, prop, text=_t(context, english, chinese), translate=False)
        if (getattr(view, 'axismeld_isolate_auto_selected', False) and
                not getattr(view, 'axismeld_isolate_auto_new', True)):
            self.layout.label(text=_t(context, 'Auto Load Selected Objects takes priority',
                                      '自动加载选定对象优先'), icon='INFO', translate=False)
        self.layout.separator()
        source = _isolation_source(_isolation_panel(context))
        for action, (command, label) in ISOLATE_ACTIONS.items():
            row = _panel_row(self.layout.row(), context, command)
            op = row.operator('view3d.axismeld_isolate_members', text=label)
            op.action, op.source = action, source
        self.layout.separator()
        previous = self.layout.row()
        previous.enabled = isolation.has_previous(context)
        _panel_row(previous, context, viewport_actions.ISOLATION_PREVIOUS)
        previous.operator('view3d.axismeld_isolation_recall', text=_t(context, 'Previous Isolated Objects',
                          '上一组隔离对象'), icon='LOOP_BACK', translate=False).source = source
        self.layout.menu('VIEW3D_MT_axismeld_isolation_bookmarks', text=_t(context, 'Bookmarks', '书签'),
                         translate=False)


def _filter_item(layout, context, action):
    _panel_row(layout, context, 'display.viewport_' + action.lower())
    label, attribute = VIEWPORT_FILTERS[action]
    checked = viewport_filter_checked(context.space_data, action, context)
    if action == 'IMAGE_PLANES':
        from axismeld.modeling_common_ops import image_filter_available
        layout = layout.row()
        layout.enabled = image_filter_available(context)
    elif action == 'DIMENSIONS':
        from axismeld.modeling_common_ops import measurement_filter_available
        layout = layout.row()
        layout.enabled = measurement_filter_available(context)
    elif action in {'IK_HANDLES', 'CONTROLLERS', 'TEXTURE_PLACEMENTS'}:
        from axismeld import view_target_filters
        layout = layout.row()
        layout.enabled = view_target_filters.editable(context)
    elif action in VIEWPORT_ROLES:
        from axismeld.modeling_common_ops import role_filter_available
        layout = layout.row()
        layout.enabled = role_filter_available(context, action)
    if attribute or action in ADAPTED_VIEWPORT_FILTERS:
        icon = 'CHECKBOX_HLT' if checked else 'CHECKBOX_DEHLT'
    else:
        icon = 'RADIOBUT_ON' if checked else 'RADIOBUT_OFF'
    if action in ADAPTED_VIEWPORT_FILTERS:
        label = _t(context, label, ADAPTED_VIEWPORT_FILTERS[action][2])
        layout.operator('view3d.axismeld_viewport_filter', text=label, translate=False, icon=icon).action = action
    else:
        layout.operator('view3d.axismeld_viewport_filter', text=label, icon=icon).action = action


class VIEW3D_MT_axismeld_viewport(Menu):
    bl_label = 'Viewport'
    bl_translation_context = MENU_CONTEXT

    def draw(self, context):
        layout = self.layout
        from axismeld.modeling_common_ops import command_state
        source = repeat.token(context)
        groups = (
            ('GEOMETRY', 'CURVE', 'nurbs_cvs', 'SURF', 'nurbs_hulls', 'MESH'),
            ('CONSTRUCTION_PLANES', 'SUBDIVISON_SURFACES'),
            ('FX', 'HAIR', 'FOLLICLES', 'DYNAMICS', 'DYNAMIC_CONSTRAINTS', 'FLUIDS', 'NCLOTHS', 'NPARTICLES',
             'NRIGIDS', 'PARTICLE_INSTANCERS'),
            ('RIGGING', 'LATTICES', 'JOINTS', 'IK_HANDLES', 'CONTROLLERS', 'EMPTY', 'IMAGE_PLANES',
             'MOTION_TRAILS', 'pivots', 'handles'),
            ('LIGHTING', 'CAMERA', 'LIGHT', 'TEXTURE_PLACEMENTS', 'HOLD_OUTS'),
            ('UTILITIES', 'STROKES', 'CLIP_GHOSTS', 'GRID', 'GIZMO', 'OUTLINE', 'ANNOTATION', 'DIMENSIONS'),
        )
        for index, group in enumerate(groups):
            if index:
                layout.separator()
            for action in group:
                if action in VIEWPORT_SETTINGS:
                    _, command, en, zh = VIEWPORT_SETTINGS[action]
                    state = command_state(context, command)
                    row = layout.row()
                    row.enabled = state is not None
                    _panel_row(row, context, command)
                    repeat.mark(row, context, repeat.SHOW, command, source)
                    row.operator('object.axismeld_m3_setting', text=_t(context, en, zh), translate=False,
                                 icon='CHECKBOX_HLT' if state and state[1] else 'CHECKBOX_DEHLT').action = command
                else:
                    row = layout.row()
                    repeat.mark(row, context, repeat.SHOW, action, source)
                    _filter_item(row, context, action)
        layout.separator()
        row = _panel_row(layout.row(), context, 'view.object_types')
        row.popover(panel='VIEW3D_PT_object_type_visibility', text=_t(context, 'Object Types', '对象类型'))


def _preset_file():
    folder = bpy.utils.user_resource('CONFIG')
    if not folder:
        raise OSError('Missing user configuration directory')
    return Path(folder) / 'axismeld' / 'viewport_presets.json'


@lru_cache(maxsize=1)
def _menu_profiles(path, _stamp, fields):
    # Hotbox hover asks about three commands. Cache only the display snapshot.
    return presets.load_full(path, dict.fromkeys(fields))


def _read_profiles(flags):
    path = _preset_file()
    try:
        info = path.stat()
        stamp = (info.st_ino, info.st_mtime_ns, info.st_size)
    except FileNotFoundError:
        stamp = None
    return _menu_profiles(path, stamp, tuple(flags))


def _preset_enabled(action, flags, profiles, active):
    if action == 'SAVE':
        return not presets.builtin(flags) and flags not in profiles.values()
    if active not in profiles:
        return False
    saved = profiles[active]
    return action == 'DELETE' or (action == 'RESET' and saved.keys() <= flags.keys() and
                                  not presets.matches(flags, saved))


def panel_action(context, action, *, execute=False):
    """Shared fixed hotbox commands, with explicit automatic and named creation."""
    unavailable = {'CANCELLED'} if execute else False
    if not context.area or context.area.type != 'VIEW_3D':
        return unavailable
    try:
        if action in viewport_actions.AUTO_LOAD:
            state = viewport_actions.command_state(context, action)
            if state is None or not _auto_load_allowed(context):
                return unavailable
            if not execute:
                return True
            setattr(context.space_data, viewport_actions.AUTO_LOAD[action][0], not state[1])
            if viewport_actions.command_state(context, action) != ('checkbox', not state[1]):
                return unavailable
            context.area.tag_redraw()
            return {'FINISHED'}
        if action in {'BOOKMARK', 'BOOKMARK_OPTIONS'}:
            faces = context.mode == 'EDIT_MESH'
            panel = _isolation_panel(context)
            if not panel or not _can_save_bookmark(context, faces) or not isolation.writable(context.scene):
                return unavailable
            _bookmark_rows(context, faces)
            if not execute:
                return True
            kind = face_isolation.KIND if faces else 'ISOLATE'
            return bpy.ops.view3d.axismeld_isolation_bookmark('INVOKE_DEFAULT', True, action='CREATE', kind=kind,
                                                       auto_name=action == 'BOOKMARK', source=_isolation_source(panel))
        if action not in {'SAVE', 'RESET', 'DELETE'}:
            return unavailable
        view = context.space_data
        active = presets.current(view)
        if action != 'SAVE' and not active:
            return unavailable
        flags = presets.capture(view)
        if action == 'SAVE' and presets.builtin(flags):
            return unavailable
        profiles, revision = _read_profiles(flags)
        if not _preset_enabled(action, flags, profiles, active):
            return unavailable
        if not execute:
            return True
        return bpy.ops.view3d.axismeld_viewport_preset('INVOKE_DEFAULT', action=action,
                                                name='' if action == 'SAVE' else active, revision=revision)
    except (OSError, ReferenceError, RuntimeError, AttributeError, TypeError, ValueError):
        return unavailable


_PRESET_ERRORS = {
    'NAME': ('Choose a non-reserved name of 1–64 characters', '请输入 1 至 64 个字符，避开内建预设名称'),
    'EXISTS': ('This preset name already exists', '已存在同名预设'),
    'DUPLICATE': ('These visibility filters already match a preset', '已有预设使用相同的显示过滤组合'),
    'DATA': ('Cannot read viewport presets', '无法读取视口预设'),
    'BUSY': ('Viewport presets are busy or read-only', '视口预设正被占用或为只读'),
    'CHANGED': ('Presets changed on disk. Reopen the menu', '预设文件已变更，请重新打开菜单'),
}


class VIEW3D_OT_axismeld_viewport_preset(Operator):
    bl_idname = 'view3d.axismeld_viewport_preset'
    bl_label = 'Viewport Presets'
    bl_options = {'INTERNAL'}

    action: bpy.props.EnumProperty(items=[(key, key, '') for key in ('APPLY', 'RESET', 'SAVE', 'DELETE')],
                                   options={'SKIP_SAVE'})
    name: bpy.props.StringProperty(options={'SKIP_SAVE'})
    revision: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'VIEW_3D'

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'DELETE':
            return _t(context, 'Delete the personal preset. Keep the current view', '仅删除个人预设，保留当前视图')
        if properties.action == 'SAVE':
            return _t(context, 'Save object types, image empties and role filters across projects',
                      '保存对象类型、图像空物体和物体分类过滤设置，供其他工程使用')
        return _t(context, 'Apply saved filters in this view only. Type-only presets keep image and role filters',
                  '仅在此视窗应用预设。“仅类型”预设保留图像和物体分类过滤设置')

    def draw(self, context):
        self.layout.label(text=_t(context, 'Object types, image empties and roles',
                                  '对象类型、图像空物体和物体分类过滤'), translate=False)
        self.layout.prop(self, 'name', text=_t(context, 'Name', '名称'), translate=False)

    def invoke(self, context, event):
        wm = context.window_manager
        if self.action == 'SAVE':
            title = _t(context, 'Save Current Selection', '保存当前选区')
            return wm.invoke_props_dialog(self, title=title, width=310, translate=False)
        if self.action == 'DELETE':
            title = _t(context, 'Delete Current Preset', '删除当前预设')
            return wm.invoke_confirm(self, event, title=title, message=self.name, translate=False)
        return self.execute(context)

    def execute(self, context):
        view = context.space_data
        try:
            if self.action in {'RESET', 'DELETE'} and self.name != presets.current(view):
                raise presets.PresetError('CHANGED')
            path = _preset_file()
            flags = presets.capture(view)
            if self.action in {'SAVE', 'DELETE'}:
                name = presets.edit(path, flags, self.name, self.revision, delete=self.action == 'DELETE')
                if self.action == 'DELETE':
                    presets.forget(name)
                else:
                    presets.remember(view, name)
                _menu_profiles.cache_clear()
            else:
                profiles, revision = presets.load_full(path, flags)
                if revision != self.revision or self.name not in profiles:
                    raise presets.PresetError('CHANGED')
                presets.apply(view, profiles[self.name])
                presets.remember(view, self.name)
        except presets.PresetError as error:
            self.report({'WARNING'}, _t(context, *_PRESET_ERRORS[str(error)]))
            return {'CANCELLED'}
        except (OSError, AttributeError, RuntimeError, TypeError, ValueError):
            self.report({'WARNING'}, _t(context, 'Cannot change viewport presets', '无法更改视口预设'))
            return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


def open_named_list(context, command):
    """Read names after the Space overlay closes. Native operators own recall."""
    _, english, chinese = viewport_actions.LISTS[command]
    if command == 'view.bookmark_list':
        source = _view_origin(context)
        if not source:
            return {'CANCELLED'}

        def draw_views(menu, context):
            _draw_views(menu.layout, context, source, hotbox=True)

        context.window_manager.popup_menu(draw_views, title=_t(context, english, chinese))
        return {'FINISHED'}
    panel = _isolation_panel(context) if command == 'display.isolation_list' else None

    def draw(menu, context):
        layout = menu.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        if command == 'display.preset_list':
            _draw_presets(layout, context, recall_only=True)
            return
        if not panel or panel != _isolation_panel(context):
            layout.label(text=_t(context, *_ISOLATE_ERRORS['CHANGED']), translate=False, icon='INFO')
            return
        if not _can_isolate(context) and not face_isolation.supported(context):
            layout.label(text=_t(context, 'Enable Isolate Select in Object Mode first',
                                 '请先在对象模式下启用独立显示'), translate=False, icon='INFO')
        _draw_isolation_bookmarks(layout, context, panel, hotbox=True)

    context.window_manager.popup_menu(draw, title=_t(context, english, chinese))
    return {'FINISHED'}


def _draw_presets(layout, context, *, recall_only=False):
    view = context.space_data
    flags = presets.capture(view)
    try:
        profiles, revision = _read_profiles(flags)
    except (OSError, presets.PresetError):
        layout.label(text=_t(context, *_PRESET_ERRORS['DATA']), icon='ERROR', translate=False)
        return
    active = presets.current(view)
    layout.operator_context = 'INVOKE_REGION_WIN'
    matched = presets.matching_name(flags, profiles, active)
    for name, saved in profiles.items():
        icon = 'RADIOBUT_ON' if name == matched else 'RADIOBUT_OFF'
        label = name
        if presets.types_only(saved):
            label += ' · ' + _t(context, 'Types only', '仅类型')
        row = layout.row()
        row.enabled = saved.keys() <= flags.keys()
        op = row.operator('view3d.axismeld_viewport_preset', text=label, icon=icon, translate=False)
        op.action, op.name, op.revision = 'APPLY', name, revision
    if recall_only:
        if not profiles:
            layout.label(text=_t(context, 'No saved presets', '暂无已保存的预设'), translate=False, icon='INFO')
        return
    layout.separator()
    if active in profiles:
        for action, en, zh in (('RESET', 'Reset Current Preset', '重置当前预设'),
                               ('DELETE', 'Delete Current Preset', '删除当前预设')):
            row = layout.row()
            row.enabled = _preset_enabled(action, flags, profiles, active)
            text = _t(context, en, zh) + ' · ' + active
            _panel_row(row, context, 'display.preset_' + action.lower())
            op = row.operator('view3d.axismeld_viewport_preset', text=text, translate=False)
            op.action, op.name, op.revision = action, active, revision
    row = layout.row()
    row.enabled = _preset_enabled('SAVE', flags, profiles, active)
    _panel_row(row, context, 'display.preset_save')
    op = row.operator('view3d.axismeld_viewport_preset', text=_t(context, 'Save Current Selection…', '保存当前选区…'),
                      icon='ADD', translate=False)
    op.action, op.revision = 'SAVE', revision


class VIEW3D_MT_axismeld_playblast_display(Menu):
    bl_label = 'Playblast Display'

    def draw(self, context):
        from axismeld import menubar_runtime, playblast_display
        from .space_axismeld_menubar import _shortcut_context
        source = menubar_runtime.resolve_source(context)
        if not source or source.area != context.area:
            return
        token = menubar_runtime.source_token(context)
        with menubar_runtime._override(source):
            states = playblast_display.menu_state(bpy.context)
        for key, (_id, en, zh) in playblast_display.ROWS.items():
            if key in playblast_display.SECTIONS:
                self.layout.separator()
            allowed, hint, check = states[key]
            row = self.layout.row()
            row.enabled = allowed
            icon = 'NONE' if check is None else ('CHECKBOX_HLT' if check else 'CHECKBOX_DEHLT')
            _panel_row(row, context, key)
            _shortcut_context(row, source)
            op = row.operator('wm.axismeld_menubar_execute', text=_t(context, en, zh), translate=False, icon=icon)
            op.kind, op.key, op.token, op.reason = 'command', key, token, hint


class VIEW3D_MT_axismeld_show(Menu):
    bl_label = 'Show'

    def draw(self, context):
        layout = self.layout
        layout.menu('VIEW3D_MT_axismeld_isolate', text=_t(context, 'Isolate Select', '隔离选择（独立显示）'),
                    translate=False, icon='SELECT_SET')
        layout.separator()
        layout.menu('VIEW3D_MT_axismeld_viewport', text=_t(context, 'Viewport', '视口'), translate=False)
        layout.menu('VIEW3D_MT_axismeld_playblast_display',
                    text=_t(context, 'Playblast Display', '拍屏显示'), translate=False)
        layout.separator()
        from .space_axismeld_menubar import section_row
        section_row(layout, context).label(text=_t(context, 'Viewport Presets', '视口预设'), translate=False)
        _filter_item(layout.row(), context, 'ALL')
        _filter_item(layout.row(), context, 'NONE')
        _draw_presets(layout, context)
        layout.separator()
        row = _panel_row(layout.row(), context, 'view.overlay_settings')
        row.popover(panel='VIEW3D_PT_overlay', text=_t(context, 'Overlays', '叠加层'))
        edit_overlay = viewport_actions.EDIT_OVERLAYS.get(context.mode)
        if edit_overlay:
            _, panel, english, chinese = viewport_actions.POPOVERS[edit_overlay]
            row = layout.row()
            row.enabled = context.space_data.overlay.show_overlays
            _panel_row(row, context, edit_overlay)
            row.popover(panel=panel, text=_t(context, english, chinese), translate=False)
        row = _panel_row(layout.row(), context, 'view.gizmo_settings')
        row.popover(panel='VIEW3D_PT_gizmo_display', text=_t(context, 'Gizmos', '操纵器'))
        view = context.space_data
        source = repeat.token(context)
        for prop in ('show_text', 'show_stats', 'show_relationship_lines'):
            row = layout.row()
            repeat.mark(row, context, repeat.SHOW, prop, source)
            row.prop(view.overlay, prop)


def _shade_command(flat, selected):
    if selected:
        return viewport_actions.FLAT_SELECTION if flat else viewport_actions.SHADED_SELECTION
    return viewport_actions.FLAT_MESH if flat else 'view.shaded'


def _shading_modes(layout, context, *, icons=False):
    view = context.space_data
    shading = view.shading
    boxed = bool(getattr(view, 'axismeld_mesh_bounds', False))
    if icons and not boxed:
        layout.prop(shading, 'type', text='', expand=True)
        return
    # Only the menu needs one context per mode. Solid's command also clears
    # flat and selected-only overrides; don't assign it when the RNA button would keep them.
    commands = {'WIREFRAME': 'view.wireframe', 'MATERIAL': viewport_actions.PREVIEW_MATERIAL}
    if not (getattr(view, 'axismeld_flat_triangles', False) or
            getattr(view, 'axismeld_shade_selected', False)):
        commands['SOLID'] = 'view.shaded'
    for mode in ('WIREFRAME', 'SOLID', 'MATERIAL', 'RENDERED'):
        label = bpy.types.UILayout.enum_item_name(shading, 'type', mode)
        if not label:
            continue
        button = layout if icons else _panel_row(layout.column(align=True), context, commands.get(mode))
        if boxed and mode == 'SOLID':
            back = button.row(align=True)
            back.operator_context = 'EXEC_REGION_WIN'
            op = back.operator('wm.context_set_boolean', text='' if icons else label, translate=False,
                               icon='SHADING_SOLID', depress=False)
            op.data_path, op.value = 'space_data.axismeld_mesh_bounds', False
        else:
            button.prop_enum(shading, 'type', mode, text='' if icons else label, translate=False)


class VIEW3D_MT_axismeld_shading(Menu):
    bl_label = 'Shading'

    def draw(self, context):
        from axismeld import menubar_runtime
        from axismeld.translations import iface
        source = repeat.token(context)
        modes = self.layout.column(align=True)
        boxed = bool(getattr(context.space_data, 'axismeld_mesh_bounds', False))
        repeat.mark(modes, context, repeat.SHADING,
                    viewport_actions.BOUNDS if boxed else 'shading.type.' + context.space_data.shading.type, source)
        _shading_modes(modes, context)
        if hasattr(context.space_data, 'axismeld_mesh_bounds'):
            key = viewport_actions.BOUNDS
            entry = self.layout.row()
            ready, reason = menubar_runtime.available(context, 'command', key, source)
            entry.enabled = bool(source and ready)
            _panel_row(entry, context, key)
            repeat.mark(entry, context, repeat.SHADING, key, source)
            toggle = entry.operator('wm.axismeld_menubar_execute', text=iface(viewport_actions.BOUNDS_LABEL, MENU_CONTEXT),
                                    icon='RADIOBUT_ON' if boxed else 'RADIOBUT_OFF', translate=False)
            toggle.kind, toggle.key, toggle.token = 'command', key, source
            toggle.reason = reason or viewport_actions.COMMANDS[key][2]
        from axismeld import flat_viewport
        if boxed and flat_viewport.available(context)[0]:
            for key in (viewport_actions.FLAT_MESH, *viewport_actions.SELECTION_LABELS):
                label = viewport_actions.SELECTION_LABELS.get(key, viewport_actions.FLAT_MESH_LABEL)
                entry = self.layout.row()
                ready, reason = menubar_runtime.available(context, 'command', key, source)
                entry.enabled = bool(source and ready)
                _panel_row(entry, context, key)
                op = entry.operator('wm.axismeld_menubar_execute', text=iface(label, MENU_CONTEXT),
                                    translate=False, icon='RADIOBUT_OFF')
                op.kind, op.key, op.token = 'command', key, source
                op.reason = reason or viewport_actions.COMMANDS[key][2]
        elif flat_viewport.available(context)[0]:
            view = context.space_data
            flat = getattr(view, 'axismeld_flat_triangles', False)
            assign_mode = not getattr(view, 'axismeld_vertex_lighting', 0)
            scoped = getattr(view, 'axismeld_shade_selected', False)
            allowed = flat_viewport.available(context, viewport_actions.SHADED_SELECTION)[0]
            if scoped or allowed:
                row = self.layout.row()
                if assign_mode:
                    _panel_row(row, context, _shade_command(flat, not scoped))
                repeat.mark(row, context, repeat.SHADING, 'axismeld_shade_selected', source)
                row.prop(view, 'axismeld_shade_selected',
                         text=_t(context, 'Shade Selected Meshes Only', '仅着色选中网格'), translate=False)
            if not scoped or allowed:
                label = (viewport_actions.SELECTION_LABELS[viewport_actions.FLAT_SELECTION] if scoped else
                         viewport_actions.FLAT_MESH_LABEL)
                row = self.layout.row()
                if assign_mode:
                    _panel_row(row, context, _shade_command(not flat, scoped))
                repeat.mark(row, context, repeat.SHADING, 'axismeld_flat_triangles', source)
                row.prop(view, 'axismeld_flat_triangles', text=iface(label, MENU_CONTEXT), translate=False)
        self.layout.separator()
        token = menubar_runtime.source_token(context)
        toggles = {
            'display.wire_overlay': ('Wireframe on Shaded', 'Toggle the wire overlay on shaded surfaces in this viewport.'),
            'display.xray': ('X-Ray', 'Toggle X-Ray for the current Solid or Wireframe mode.'),
            'display.backface_culling': ('Backface Culling', 'Toggle backface culling in Solid mode.'),
        }
        for key in (viewport_actions.DEFAULT_MATERIAL, 'display.wire_overlay', 'display.xray',
                    viewport_actions.XRAY_JOINTS, viewport_actions.XRAY_COMPONENTS, viewport_actions.CYCLE_RIG,
                    'display.backface_culling',
                    viewport_actions.SMOOTH_WIRE, viewport_actions.TEXTURES, viewport_actions.FOG,
                    viewport_actions.DEPTH_OF_FIELD, viewport_actions.APPLY_SHADING):
            if key == viewport_actions.CYCLE_RIG:
                if context.mode == 'POSE':
                    row = self.layout.row()
                    row.enabled = bool(token and menubar_runtime.available(context, 'command', key, token)[0])
                    _panel_row(row, context, key)
                    op = row.operator('wm.axismeld_menubar_execute', text=iface('Cycle Bone Display', MENU_CONTEXT),
                                      translate=False, icon='ARMATURE_DATA')
                    op.kind, op.key, op.token, op.reason = 'command', key, token, viewport_actions.COMMANDS[key][2]
                continue
            if key == viewport_actions.SMOOTH_WIRE:
                row = _panel_row(self.layout.row(), context, key)
                row.popover(panel=viewport_actions.PANEL_NAMES[key],
                            text=iface(viewport_actions.SMOOTH_WIRE_LABEL, MENU_CONTEXT), translate=False)
                continue
            if key in toggles:
                label, hint = toggles[key]
            else:
                _, path, hint = viewport_actions.COMMANDS[key]
                label = path[-1]
            apply = key == viewport_actions.APPLY_SHADING
            if apply:
                self.layout.separator()
            pair = self.layout.row(align=True) if key == viewport_actions.FOG else None
            row = pair.row(align=True) if pair is not None else self.layout.row()
            _panel_row(row, context, key)
            state = None if apply else menubar_runtime.state(context, 'command', key, token)
            blocked = viewport_actions.shading_block(context, key)
            if state and state[0] == 'checkbox':
                repeat.mark(row, context, repeat.SHADING, key, source)
            row.enabled = bool(token and not blocked and (apply or state) and
                               menubar_runtime.available(context, 'command', key, token)[0])
            icon = 'DUPLICATE' if apply else ('CHECKBOX_HLT' if state and state[1] else 'CHECKBOX_DEHLT')
            op = row.operator('wm.axismeld_menubar_execute', text=iface(label, MENU_CONTEXT),
                              translate=False, icon=icon)
            op.kind, op.key, op.token, op.reason = 'command', key, token, blocked or hint
            if pair is not None:
                gear = pair.row(align=True)
                option = viewport_actions.FOG_OPTIONS
                ready, reason = menubar_runtime.available(context, 'command', option, token)
                gear.enabled = bool(token and ready)
                gear.operator_context = 'INVOKE_REGION_WIN'
                edit = gear.operator('wm.axismeld_menubar_execute', text='', icon='PREFERENCES')
                edit.kind, edit.key, edit.token = 'command', option, token
                edit.reason = reason or viewport_actions.COMMANDS[option][2]
        self.layout.separator()
        row = _panel_row(self.layout.row(), context, 'view.shading_settings')
        row.popover(panel='VIEW3D_PT_shading', text=_t(context, 'Shading Settings', '着色设置'))


class VIEW3D_MT_axismeld_lighting(Menu):
    bl_label = 'Lighting'

    def draw(self, context):
        shading = context.space_data.shading
        if shading.type == 'SOLID':
            modes = self.layout.column(align=True)
            repeat.mark(modes, context, repeat.LIGHTING, 'light.' + shading.light)
            commands = {mode: key for key, mode in viewport_actions._LIGHTING.items()}
            for mode in ('STUDIO', 'MATCAP', 'FLAT'):
                row = _panel_row(modes.column(align=True), context, commands.get(mode))
                row.prop_enum(shading, 'light', mode)
            from axismeld import menubar_runtime
            from axismeld.translations import iface
            # Header menus must never fall back to a larger viewport in another area.
            source = menubar_runtime.resolve_source(context)
            local = source and source.area == context.area and context.space_data == context.area.spaces.active
            token = menubar_runtime.source_token(context) if local else ''
            key = viewport_actions.TWO_SIDED
            _, path, hint = viewport_actions.COMMANDS[key]
            toggle = self.layout.row()
            state = menubar_runtime.state(context, 'command', key, token) if token else None
            ready, reason = menubar_runtime.available(context, 'command', key, token)
            toggle.enabled = bool(token and ready and state)
            _panel_row(toggle, context, key)
            repeat.mark(toggle, context, repeat.LIGHTING, key, token)
            op = toggle.operator('wm.axismeld_menubar_execute', text=iface(path[-1], MENU_CONTEXT),
                                 translate=False, icon='CHECKBOX_HLT' if state and state[1] else 'CHECKBOX_DEHLT')
            op.kind, op.key, op.token, op.reason = 'command', key, token, reason or hint
            key = 'view.shadows'
            _, path, hint = viewport_actions.COMMANDS[key]
            state = menubar_runtime.state(context, 'command', key, token) if token else None
            enabled = bool(state and menubar_runtime.available(context, 'command', key, token)[0])
            checked = bool(state and state[1])
            self.layout.separator()
            row = self.layout.row()
            row.enabled = enabled
            _panel_row(row, context, key)
            repeat.mark(row, context, repeat.LIGHTING, key, token)
            op = row.operator('wm.axismeld_menubar_execute', text=iface(path[-1], MENU_CONTEXT),
                              translate=False, icon='CHECKBOX_HLT' if checked else 'CHECKBOX_DEHLT')
            op.kind, op.key, op.token, op.reason = 'command', key, token, hint
            row = self.layout.row()
            row.enabled = enabled and checked
            row.prop(shading, 'shadow_intensity', text=_t(context, 'Shadow Intensity', '阴影强度'),
                     translate=False, slider=True)
        elif shading.type in {'MATERIAL', 'RENDERED'}:
            suffix = '_render' if shading.type == 'RENDERED' else ''
            if viewport_actions.selected_light_field(context):
                from axismeld import menubar_runtime
                from axismeld.translations import iface
                token = menubar_runtime.source_token(context)
                source = repeat.token(context)
                lamps = (viewport_actions.SCENE_LIGHTS, viewport_actions.SELECTED_LIGHTS,
                         viewport_actions.NO_SCENE_LIGHTS)
                states = {key: menubar_runtime.state(context, 'command', key, token) for key in lamps}
                previous = next((key for key in lamps if states[key] == ('radio', True)), None)
                for key in lamps:
                    _, path, hint = viewport_actions.COMMANDS[key]
                    state = states[key]
                    row = self.layout.row()
                    _panel_row(row, context, key)
                    if previous and previous != key:
                        repeat.mark(row, context, repeat.LIGHTING, shading.type + '.' + previous, source)
                    row.enabled = bool(token and state and menubar_runtime.available(context, 'command', key, token)[0])
                    icon = 'RADIOBUT_ON' if state and state[1] else 'RADIOBUT_OFF'
                    op = row.operator('wm.axismeld_menubar_execute', text=iface(path[-1], MENU_CONTEXT),
                                      translate=False, icon=icon)
                    op.kind, op.key, op.token, op.reason = 'command', key, token, hint
                self.layout.separator()
            else:
                row = self.layout.row()
                if viewport_actions._scene_lights(context):
                    command = (viewport_actions.NO_SCENE_LIGHTS if getattr(shading, 'use_scene_lights' + suffix)
                               else viewport_actions.SCENE_LIGHTS)
                    _panel_row(row, context, command)
                repeat.mark(row, context, repeat.LIGHTING, 'use_scene_lights' + suffix)
                row.prop(shading, 'use_scene_lights' + suffix)
            row = self.layout.row()
            _panel_row(row, context, viewport_actions.SCENE_WORLD)
            repeat.mark(row, context, repeat.LIGHTING, 'use_scene_world' + suffix)
            row.prop(shading, 'use_scene_world' + suffix)
        else:
            self.layout.label(text=_t(context, 'Wireframe uses no lights', '线框模式不使用灯光'))
        row = _panel_row(self.layout.row(), context, 'view.lighting_settings')
        row.popover(panel='VIEW3D_PT_shading_lighting', text=_t(context, 'Lighting Settings', '照明设置'))


def _draw_mode_switch(layout, context):
    from .space_view3d import VIEW3D_HT_header
    obj = context.active_object
    mode = obj.mode if obj else 'OBJECT'
    if not cad.draw_switch(layout, context, mode):
        VIEW3D_HT_header.draw_mode_switch(layout.row(align=True), mode)


def draw_menus(layout, context):
    layout.template_header()
    _draw_mode_switch(layout, context)
    if cad.active(context):
        return cad.draw_menus(layout, context)
    from .space_view3d import VIEW3D_MT_editor_menus
    row = layout.row(align=True)
    source = repeat.token(context)
    for menu, en, zh in (('view', 'View', '视图'), ('axismeld_shading', 'Shading', '着色'),
                         ('axismeld_lighting', 'Lighting', '照明'), ('axismeld_show', 'Show', '显示'),
                         ('axismeld_renderer', 'Renderer', '渲染器'), ('axismeld_panels', 'Panels', '面板')):
        name = 'VIEW3D_MT_' + menu
        identifier = 'panel.' + menu.removeprefix('axismeld_')
        title = row
        if (source and identifier in repeat.ACTIONS and
                (identifier != repeat.VIEW or repeat.view_title(context))):
            title = row.row(align=True)
            title.context_string_set('axismeld_repeat_menu', identifier)
            title.context_string_set('axismeld_repeat_token', source)
            title.context_string_set('axismeld_repeat_name', name)
        title.menu(name, text=_t(context, en, zh), translate=False)
        if menu == 'view':
            # Share native Select / Add / Object and their mode-specific replacements.
            # The Maya menu sets remain on the main menu bar.
            VIEW3D_MT_editor_menus.draw_mode_menus(row, context,
                                                  show_uv=context.workspace.get('axismeld_builtin') == 'UV')


def _xray_button(context, shading_type):
    # Match the native _toggle_xray_operator target, including a posing rig in weight paint.
    obj = context.active_object
    if obj and (obj.mode == 'POSE' or (obj.mode == 'WEIGHT_PAINT' and context.pose_object is not None)):
        return True, _t(context, 'Bone Selection X-Ray', '骨骼选择透显')
    enabled = context.mode == 'EDIT_MESH' or shading_type in {'WIREFRAME', 'SOLID'}
    return enabled, _t(context, 'X-Ray', 'X 射线显示')


def _preview_colors(layout, context, slots):
    """Compare the viewport display without changing the scene or render output."""
    view = context.space_data
    if not slots or not hasattr(view, 'axismeld_preview_transform'):
        return
    bar = layout.row(align=True)
    enable = view.axismeld_preview_managed
    for field, icon, en, zh in (
            ('exposure', 'MOD_BRIGHTNESS_CONTRAST', 'Exposure', '曝光'),
            ('gamma', 'SMOOTHCURVE', 'Gamma', '伽马')):
        if field not in slots:
            continue
        group = bar.row(align=True)
        group.enabled = enable
        group.context_string_set('axismeld_help', _t(context, en, zh))
        group.prop(view, 'axismeld_preview_use_' + field, text='', icon=icon, toggle=True)
        number = group.row(align=True)
        number.ui_units_x = 2.35
        number.context_string_set('axismeld_help', _t(
            context, 'Preview only. Ctrl + drag with left, middle or right for fine, normal or coarse steps',
            '仅当前视窗预览。按 Ctrl 横拖，左键微调、中键常规、右键粗调'))
        number.prop(view, 'axismeld_preview_' + field, text='')
    if 'transform' not in slots:
        return
    if 'exposure' in slots or 'gamma' in slots:
        bar.separator(factor=0.35)
    toggle = bar.row(align=True)
    toggle.enabled = view.axismeld_preview_has_raw
    toggle.context_string_set('axismeld_help', _t(context, 'Compare with Raw', '对照原始颜色'))
    toggle.prop(view, 'axismeld_preview_managed', text='', icon='IMAGE_RGB', toggle=True)
    transform = bar.row(align=True)
    transform.ui_units_x = 5.6
    transform.context_string_set('axismeld_help', _t(
        context, 'Preview view transform, independent of render settings', '仅预览视图变换，渲染设置保持原样'))
    transform.prop(view, 'axismeld_preview_transform', text='')


def _selection_modes(layout, context):
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    if not tool or tool.idname not in {'builtin.select_box', 'builtin.select_lasso', 'builtin.select_circle'}:
        return
    # Native operator RNA supplies the supported modes, icons, order and current selection.
    props = tool.operator_properties('view3d.' + tool.idname.removeprefix('builtin.'))
    row = layout.row(align=True)
    row.use_property_split = False
    row.prop(props, 'mode', text='', expand=True, icon_only=True)


def draw_buttons(layout, context, *, header=None):
    from .space_view3d import VIEW3D_HT_header, VIEW3D_HT_tool_header
    if not context.space_data.show_region_tool_header:
        layout.template_header()
        _draw_mode_switch(layout, context)
        if cad.active(context):
            cad.draw_menus(layout, context)
    if cad.active(context):
        return cad.draw_buttons(layout, context)
    panel_bar.draw_view_camera(layout, context)
    _selection_modes(layout, context)
    mirror = header is not None and context.mode == 'EDIT_MESH'
    # Keep the native group accessible before optional tools on short headers.
    narrow = context.region.width < 1250 * context.preferences.system.ui_scale
    if mirror and narrow:
        VIEW3D_HT_tool_header.draw_mode_settings(header, context, mirror_only=True)
    bar = panel_bar.PanelBar(context)
    if bar.show_camera:
        layout.separator(type='LINE', factor=1.6)
    view = context.space_data
    overlay = view.overlay
    shading = view.shading
    row = layout.row(align=True)
    row.operator_context = 'INVOKE_REGION_WIN'
    slots = bar.group(row, 0) if bar.show_camera else frozenset()
    if 'camera' in slots:
        from axismeld.menubar_runtime import view_pane
        pane = view_pane(context, view) or view.region_3d
        bar.button(row, 'camera').operator('view3d.view_camera', text='', icon='VIEW_CAMERA',
                                           depress=pane.view_perspective == 'CAMERA')
    bar.command(row, slots, 'projection', viewport_actions.PERSP_ORTHO, 'VIEW_ORTHO')
    bar.command(row, slots, 'select_camera', viewport_actions.SELECT_CAMERA, 'OUTLINER_OB_CAMERA')
    bar.command(row, slots, 'sequence', viewport_actions.SEQUENCE_TIME, 'MARKER_HLT')
    bar.camera(row, slots)
    if 'views' in slots:
        bar.button(row, 'views').menu('VIEW3D_MT_axismeld_view_bookmarks', text='', icon='BOOKMARKS')
    bar.command(row, slots, 'pan_zoom', viewport_actions.PAN_ZOOM, 'VIEW_PAN')

    slots = bar.group(row, 1)
    if 'grid' in slots:
        bar.button(row, 'grid').prop(overlay, viewport_grid_property(view, context), text='', icon='GRID')
    controls = set(slots)
    bar.command(row, slots, 'film', viewport_actions.FILM_GATE, 'CAMERA_STEREO')
    bar.command(row, slots, 'resolution', viewport_actions.RESOLUTION_GATE, 'RESTRICT_RENDER_OFF',
                off=viewport_actions.NO_GATE)
    bar.command(row, slots, 'mask', viewport_actions.GATE_MASK, 'MOD_MASK')
    bar.command(row, slots, 'chart', viewport_actions.FIELD_CHART, 'SNAP_GRID')
    bar.command(row, slots, 'origin', viewport_actions.FILM_ORIGIN, 'OBJECT_ORIGIN')
    bar.command(row, slots, 'roll_pivot', viewport_actions.FILM_PIVOT, 'DRIVER_ROTATIONAL_DIFFERENCE')
    bar.command(row, slots, 'thirds', viewport_actions.THIRDS, 'MESH_GRID')
    bar.command(row, slots, 'center', viewport_actions.FRAME_CENTER, 'SNAP_FACE_CENTER')
    bar.command(row, slots, 'safe', viewport_actions.SAFE_AREAS, 'FULLSCREEN_EXIT')

    slots = bar.group(row, 2)
    controls.update(slots)
    bar.command(row, slots, 'bounds', viewport_actions.BOUNDS, 'SHADING_BBOX')
    bar.command(row, slots, 'default_material', viewport_actions.DEFAULT_MATERIAL, 'MATERIAL')
    bar.command(row, slots, 'textures', viewport_actions.TEXTURES, 'TEXTURE')
    bar.command(row, slots, 'lights', viewport_actions.SCENE_LIGHTS, 'LIGHT_DATA',
                off=viewport_actions.NO_SCENE_LIGHTS)
    bar.command(row, slots, 'two_sided', viewport_actions.TWO_SIDED, 'NORMALS_FACE')
    bar.command(row, slots, 'shadows', 'view.shadows', 'LIGHT_SUN')

    slots = bar.group(row, 3)
    if 'cavity' in slots:
        cavity = bar.button(row, 'cavity')
        cavity.enabled = shading.type == 'SOLID' and not (shading.show_xray and shading.xray_alpha != 1.0)
        cavity.prop(shading, 'show_cavity', text='', icon='MOD_SMOOTH')
    bar.command(row, slots, 'fog', viewport_actions.FOG, 'VOLUME_DATA')
    bar.command(row, slots, 'dof', viewport_actions.DEPTH_OF_FIELD, 'VIEWZOOM')

    if 'isolate' in bar.group(row, 4):
        isolate(bar.button(row, 'isolate'), context, icon_only=True)
    slots = bar.group(row, 5)
    controls.update(slots)
    bar.command(row, slots, 'components', viewport_actions.XRAY_COMPONENTS, 'RESTRICT_SELECT_OFF')
    # Keep the native paint masks, but leave mesh component switching to menus and shortcuts.
    if context.mode != 'EDIT_MESH':
        row.template_header_3D_mode()

    # Keep only the native transform controls between the two flexible separators.
    layout.separator_spacer()
    VIEW3D_HT_header.draw_xform_template(layout, context)
    layout.separator_spacer()
    if mirror and not narrow:
        VIEW3D_HT_tool_header.draw_mode_settings(header, context, mirror_only=True)
    colors = layout.row(align=True)
    colors.context_string_set('axismeld_panel_group', '6')
    _preview_colors(colors, context, bar.group(colors, 6))
    VIEW3D_HT_header.draw_viewport_controls(layout, context, slots=controls, panel_bar=bar)


class VIEW3D_OT_axismeld_camera_from_view(Operator):
    bl_idname = 'view3d.axismeld_camera_from_view'
    bl_label = 'Create Camera From View'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        from axismeld import camera_views
        return camera_views.can_create(context)

    def execute(self, context):
        from axismeld import camera_views
        return camera_views.create(context, self)


class VIEW3D_PT_axismeld_smooth_wire(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Smooth Wireframe'
    bl_ui_units_x = 18

    def draw(self, context):
        system = context.preferences.system
        layout = self.layout
        layout.label(text=_t(context, 'Applies to all viewports', '影响所有视窗'), icon='PREFERENCES')
        layout.prop(system, 'use_overlay_smooth_wire', text=_t(context, 'Overlays', '叠加层'))
        layout.prop(system, 'use_edit_mode_smooth_wire', text=_t(context, 'Edit Mode', '编辑模式'))
        layout.label(text=_t(context, 'Edit Mode changes require a restart', '编辑模式的更改需重启生效'), icon='INFO')


class VIEW3D_PT_axismeld_mesh_mirror(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Mirror Options'
    bl_ui_units_x = 21

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and context.area and context.area.type == 'VIEW_3D'

    def draw(self, context):
        from axismeld import symmetry
        symmetry.draw_options(context, self.layout)


classes = (*cad.classes, *panel_bar.classes, *viewport_fog.classes, VIEW3D_PT_axismeld_smooth_wire, VIEW3D_PT_axismeld_mesh_mirror, VIEW3D_OT_axismeld_camera_from_view,
           AXISMELD_PG_view_bookmark, VIEW3D_OT_axismeld_view_recall, VIEW3D_OT_axismeld_find_view_bookmark,
           AXISMELD_UL_view_bookmark_order, VIEW3D_OT_axismeld_order_view_bookmarks,
           VIEW3D_OT_axismeld_view_bookmark,
           VIEW3D_MT_axismeld_view_bookmarks, VIEW3D_OT_axismeld_view_header, VIEW3D_OT_axismeld_isolate_members, VIEW3D_OT_axismeld_isolation_recall,
           VIEW3D_OT_axismeld_isolation_bookmark, VIEW3D_MT_axismeld_isolation_bookmarks, VIEW3D_MT_axismeld_isolate,
           VIEW3D_OT_axismeld_viewport_preset, VIEW3D_MT_axismeld_viewport,
           VIEW3D_MT_axismeld_playblast_display, VIEW3D_MT_axismeld_show,
           VIEW3D_MT_axismeld_shading, VIEW3D_MT_axismeld_lighting)
