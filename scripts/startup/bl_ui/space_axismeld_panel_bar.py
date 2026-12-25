# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Button groups in the second row of a Maya viewport."""
import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Menu, Operator, Panel
from axismeld import camera_views
from axismeld import menubar_runtime as runtime
from axismeld import panel_icon_bar as config
from axismeld import viewport_actions as actions
from .space_axismeld_layout import _t, is_maya_panel
from .space_axismeld_menubar import _shortcut_context


class SCREEN_OT_axismeld_panel_icon_group(Operator):
    bl_idname = 'screen.axismeld_panel_icon_group'
    bl_label = 'Viewport Toolbar'
    bl_options = {'INTERNAL'}

    index: IntProperty(options={'SKIP_SAVE'}, min=0, max=len(config.GROUPS) - 1)
    owner: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    action: StringProperty(options={'SKIP_SAVE'}, default='FOLD')
    slot: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'FOLD':
            en, zh, _ = config.GROUPS[properties.index]
            return _t(context, 'Show or hide ' + en + '. Right-click to choose buttons',
                      '展开或收起' + zh + '，右键选择要显示的按钮')
        return _t(context, 'Change the viewport toolbar in this workspace', '调整当前工作区的视窗按钮行')

    def execute(self, context):
        workspace = context.workspace
        if (not is_maya_panel(context) or not context.area or context.area.type != 'VIEW_3D' or
                self.owner != str(workspace.session_uid) or not workspace.is_editable):
            return {'CANCELLED'}
        if not config.change(workspace, self.action, self.index, self.slot):
            return {'CANCELLED'}
        for window in context.window_manager.windows:
            if window.workspace == workspace:
                for area in window.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()
        return {'FINISHED'}


def _item(row, context, index, action, label, icon, slot=''):
    op = row.operator('screen.axismeld_panel_icon_group', text=label, icon=icon, translate=False)
    op.owner, op.index = str(context.workspace.session_uid), index
    op.action, op.slot = action, slot


def context_menu(layout, context, group):
    if not is_maya_panel(context):
        return
    index = next((i for i in range(len(config.GROUPS)) if str(i) == group), None)
    if index is None:
        return
    en, zh, names = config.GROUPS[index]
    _, mask = config.state(context.workspace)
    layout.separator()
    layout.label(text=_t(context, en + ' Buttons', zh + '按钮'), translate=False)
    for name in names:
        label = _t(context, *config.BUTTONS[name][1:])
        icon = 'CHECKBOX_HLT' if mask & config.bit(name) else 'CHECKBOX_DEHLT'
        _item(layout, context, index, 'SLOT', label, icon, name)
    layout.separator()
    _item(layout, context, index, 'GROUP', _t(context, 'Show Entire Group', '显示此组全部按钮'), 'HIDE_OFF')
    _item(layout, context, index, 'RESET_GROUP', _t(context, 'Reset Group Buttons', '恢复此组按钮'), 'LOOP_BACK')
    layout.separator()
    if index != 0 and not config.has_camera_group(mask):
        # Keep both camera opt-ins reachable even when their group is empty.
        for name in ('camera', 'projection'):
            _item(layout, context, 0, 'SLOT', _t(context, *config.BUTTONS[name][1:]),
                  'CHECKBOX_DEHLT', name)
        layout.separator()
    for i, (en, zh, names) in enumerate(config.GROUPS):
        if i != index and not any(mask & config.bit(name) for name in names):
            _item(layout, context, i, 'GROUP', _t(context, 'Show ' + en + ' Buttons', '显示' + zh + '按钮'),
                  'HIDE_OFF')
    _item(layout, context, index, 'ALL', _t(context, 'Show All Viewport Buttons', '显示全部视窗按钮'), 'ADD')
    _item(layout, context, index, 'RESET', _t(context, 'Restore Compact Toolbar', '恢复精简按钮行'), 'FILE_REFRESH')


_BUTTON_GROUP = {name: str(i) for i, (_, _, names) in enumerate(config.GROUPS) for name in names}


class PanelBar:
    """Capture the header's own viewport once. Never operate on another split."""

    def __init__(self, context):
        self.context = context
        # Legacy fold bits remain serializable. Only explicit button visibility controls drawing.
        _, self.mask = config.state(context.workspace)
        self.has_buttons = False
        self.show_camera = config.has_camera_group(self.mask)
        self.token = runtime.source_token(context)
        source = runtime.shortcut_source(context, 'command', actions.PERSP_ORTHO, self.token)
        self.source = source if source and source.area == context.area else None

    def group(self, layout, index):
        slots = {name for name in config.GROUPS[index][2] if self.mask & config.bit(name)}
        # The native end section owns these controls. Avoid spacing empty groups twice.
        if index != 6 and slots.difference({'overlays', 'gizmos', 'shading', 'xray', 'wire'}):
            if self.has_buttons:
                layout.separator(factor=0.4)
            self.has_buttons = True
        return slots

    def button(self, row, name):
        item = row.row(align=True)
        item.context_string_set('axismeld_panel_group', _BUTTON_GROUP[name])
        item.context_string_set('axismeld_help', _t(self.context, *config.BUTTONS[name][1:]))
        if name in {'grid', 'overlays', 'wire'}:
            item.context_string_set('axismeld_panel_marking', name)
        return item

    def wire_overlay(self, layout):
        wire = self.button(layout, 'wire')
        blocked = actions.shading_block(self.context, 'display.wire_overlay')
        wire.enabled = not blocked
        if blocked:
            from axismeld.translations import iface
            wire.context_string_set('axismeld_help', iface(blocked))
        wire.prop(self.context.space_data.overlay, 'show_wireframes', text='', icon='MOD_WIREFRAME')

    def command(self, row, slots, name, command, icon, *, off=None):
        if name not in slots:
            return
        item = self.button(row, name)
        state = runtime.state(self.context, 'command', command, self.token) if self.source else None
        pressed = bool(state and state[1])
        if pressed and off:
            command = off
        enabled, reason = (runtime.available(self.context, 'command', command, self.token)
                           if self.source else (False, 'Requires a 3D viewport'))
        item.enabled = enabled
        if enabled and off is None:
            item.context_string_set('axismeld_panel_marking', command)
        _shortcut_context(item, self.source)
        op = item.operator('wm.axismeld_menubar_execute', text='', icon=icon, depress=pressed)
        op.kind, op.key, op.token = 'command', command, self.token
        op.reason = reason or actions.COMMANDS[command][2]

    def camera(self, row, slots):
        if not slots.intersection({'camera_properties', 'image', 'lock_camera'}):
            return
        # Use the same captured camera identities as the View and Image Plane menus.
        from axismeld import lock_camera
        camera, image, snapshot, locked = None, False, '', False
        if self.source:
            with runtime._override(self.source):
                context = bpy.context
                if 'lock_camera' in slots:
                    if lock_camera.available(context)[0]:
                        snapshot = lock_camera.snapshot(context)
                    locked = lock_camera.state(context)
                if slots.intersection({'camera_properties', 'image'}) and actions.available(
                        context, actions.CAMERA_ATTRIBUTES)[0]:
                    camera = context.space_data.camera
                    image = 'image' in slots and actions.available(context, 'view.import_image')[0]
        if 'lock_camera' in slots:
            item = self.button(row, 'lock_camera')
            item.enabled = bool(snapshot)
            item.operator_context = 'EXEC_REGION_WIN'
            op = item.operator('view3d.axismeld_lock_camera', text='', icon='VIEW_LOCKED', depress=locked)
            op.source = snapshot
        if 'camera_properties' in slots:
            item = self.button(row, 'camera_properties')
            item.enabled = camera is not None
            op = item.operator('view3d.axismeld_camera_attributes', text='', icon='CAMERA_DATA')
            if camera:
                op.camera_token = f'{camera.session_uid}/{camera.data.session_uid}'
        if 'image' in slots:
            item = self.button(row, 'image')
            item.enabled = image
            op = item.operator('object.axismeld_camera_background', text='', icon='IMAGE_PLANE')
            op.movie = False
            if image:
                op.camera_token = f'{camera.session_uid}/{camera.data.session_uid}'
                op.source = self.token


def _camera_source(context):
    from .space_axismeld_view import _view_origin
    return _view_origin(context) if is_maya_panel(context) else ''


# Session-only host -> viewport tokens. Never retain RNA across redraws.
_free_requests = {}
_RNA_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _view_token(context, area):
    from .space_axismeld_dock import _panel_token
    # Match _view_origin, also when drawing from a Properties region.
    return (f'{_panel_token(context, area)}:{context.screen.session_uid}:'
            f'{context.scene.session_uid}:{context.view_layer.as_pointer()}')


def _free_space(context, source):
    try:
        window = context.window
        if (not source or not is_maya_panel(context) or window.scene != context.scene or
                window.view_layer != context.view_layer):
            return None
        for area in context.screen.areas:
            if area.type == 'VIEW_3D' and _view_token(context, area) == source:
                space = area.spaces.active
                return space if camera_views.toolbar_current(space) is None else None
    except _RNA_ERRORS:
        pass
    return None


def _clear_free(context, source):
    for host, token in tuple(_free_requests.items()):
        if token == source:
            del _free_requests[host]
            for area in context.screen.areas:
                if area.type == 'PROPERTIES' and _view_token(context, area) == host:
                    area.tag_redraw()


def _common_target(context):
    from . import space_axismeld_channel_host as channel_host
    from .space_axismeld_dock import _show_common

    def usable(area):
        return (area.type == 'PROPERTIES' and not area.spaces.active.use_pin_id and
                any(r.type == 'WINDOW' and r.width > 1 and r.height > 1 for r in area.regions))

    try:
        props = channel_host.properties_for(context, context.area)
        if props is None:
            candidates = [a for a in context.screen.areas if usable(a)]
            if len(candidates) != 1:
                return None
            props = candidates[0]
        if not usable(props):
            return None
        _show_common(props)
        if channel_host.is_common(props):
            return props
    except _RNA_ERRORS:
        pass
    return None


def _requested_free(context):
    from . import space_axismeld_channel_host as channel_host
    try:
        area = context.area
        if (not is_maya_panel(context) or not channel_host.is_common(area) or
                area.spaces.active != context.space_data):
            return None
        host = _view_token(context, area)
        source = _free_requests.get(host)
        if source and _free_space(context, source) is not None:
            return source
        _free_requests.pop(host, None)
    except _RNA_ERRORS:
        pass
    return None


def _draw_free(layout, context, source):
    space = _free_space(context, source)
    if space is not None:
        try:
            invalid = space.clip_start >= space.clip_end
            layout.prop(space, 'lens', text=_t(context, 'Lens (mm)', '焦距 (mm)'), translate=False)
            clips = layout.column(align=True)
            clips.alert = invalid
            clips.prop(space, 'clip_start', text=_t(context, 'Clip Start', '近裁剪'), translate=False)
            clips.prop(space, 'clip_end', text=_t(context, 'Clip End', '远裁剪'), translate=False)
            return
        except _RNA_ERRORS:
            pass
    layout.label(text=_t(context, 'Free View is no longer available', '自由视图已不可用'),
                 icon='INFO', translate=False)


def _show_camera_properties(context, source, free):
    _clear_free(context, source)
    props = _common_target(context)
    if props is not None:
        host = _view_token(context, props)
        if free:
            _free_requests[host] = source
        else:
            _free_requests.pop(host, None)
        props.tag_redraw()
    elif free:
        def draw(self, popup_context):
            _draw_free(self.layout, popup_context, source)

        context.window_manager.popup_menu(draw, title=_t(context, 'Free View', '自由视图'),
                                          icon='VIEW_PERSPECTIVE')


class SCREEN_OT_axismeld_dismiss_free_view(Operator):
    bl_idname = 'screen.axismeld_dismiss_free_view'
    bl_label = 'Dismiss Free View'
    bl_options = {'INTERNAL'}

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Hide Free View properties', '隐藏自由视图属性')

    def execute(self, context):
        if not _requested_free(context):
            return {'CANCELLED'}
        _free_requests.pop(_view_token(context, context.area), None)
        context.area.tag_redraw()
        return {'FINISHED'}


class PROPERTIES_PT_axismeld_free_view(Panel):
    bl_label = 'Free View'
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = 'axismeld_channel'
    bl_order = 0
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls, context):
        return bool(_requested_free(context))

    def draw(self, context):
        source = _requested_free(context)
        if not source:
            return
        box = self.layout.box()
        row = box.row()
        row.label(text=_t(context, 'Free View', '自由视图'), icon='VIEW_PERSPECTIVE', translate=False)
        row.operator('screen.axismeld_dismiss_free_view', text='', icon='X', emboss=False)
        _draw_free(box, context, source)


class VIEW3D_OT_axismeld_view_camera_switch(Operator):
    bl_idname = 'view3d.axismeld_view_camera_switch'
    bl_label = 'Switch View Camera'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.target:
            return _t(context, 'Navigate this camera in this viewport without changing selection',
                      '在当前视窗联动此摄像机，保持现有选择')
        return _t(context, 'Navigate freely without moving the camera', '解除摄像机联动并自由导航')

    def execute(self, context):
        if not self.source or self.source != _camera_source(context):
            return {'CANCELLED'}
        result = camera_views.toolbar_choose(context, self.target)
        if 'FINISHED' in result:
            _clear_free(context, self.source)
        return result


class VIEW3D_OT_axismeld_view_camera_button(Operator):
    bl_idname = 'view3d.axismeld_view_camera_button'
    bl_label = 'Create or Select View Camera'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    create: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.create:
            return _t(context, 'Create and select a camera from this view', '按当前构图新建并选中摄像机')
        if properties.target:
            return _t(context, 'Select this viewport’s camera', '选中当前视窗的摄像机')
        return _t(context, 'Show Free View properties', '显示自由视图属性')

    def execute(self, context):
        try:
            if not self.source or self.source != _camera_source(context):
                return {'CANCELLED'}
            current = camera_views.toolbar_current(context.space_data)
            if current is not None and current.type != 'CAMERA':
                return {'CANCELLED'}
            if self.target != (camera_views.panel_identity(current) if current else ''):
                return {'CANCELLED'}
        except _RNA_ERRORS:
            return {'CANCELLED'}
        if self.create:
            result = camera_views.toolbar_create(context, self)
        else:
            result = camera_views.toolbar_button(context, self)
        if 'FINISHED' in result:
            _show_camera_properties(context, self.source, not self.create and current is None)
        elif 'CANCELLED' in result:
            self.report({'WARNING'}, _t(context, 'Cannot create or select a camera in this view',
                                         '无法在此视窗新建或选择摄像机'))
        return result


class VIEW3D_MT_axismeld_view_camera(Menu):
    bl_label = 'View Camera'

    @classmethod
    def poll(cls, context):
        return is_maya_panel(context)

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'EXEC_REGION_WIN'
        try:
            source = _camera_source(context)
            current = camera_views.toolbar_current(context.space_data)
            items = [(_t(context, 'Free View', '自由视图'), '', current is None)]
            items.extend((camera.name_full, camera_views.panel_identity(camera), current == camera)
                         for camera in camera_views.toolbar_targets(context.scene))
        except _RNA_ERRORS:
            return
        for name, target, active in items:
            icon = 'CHECKMARK' if active else ('CAMERA_DATA' if target else 'VIEW_PERSPECTIVE')
            op = layout.operator('view3d.axismeld_view_camera_switch', text=name, translate=False, icon=icon)
            op.source = source
            op.target = target


def draw_view_camera(layout, context):
    if not is_maya_panel(context):
        return
    try:
        view = context.space_data
        source = _camera_source(context)
        current = camera_views.toolbar_current(view)
        name = current.name_full if current else _t(context, 'Free View', '自由视图')
        valid = current is None or current.type == 'CAMERA'
        target = camera_views.panel_identity(current) if current and valid else ''
        available = camera_views.toolbar_available(view)
    except _RNA_ERRORS:
        name = _t(context, 'Free View', '自由视图')
        source = target = ''
        available = valid = False
        current = None

    # Separate the fixed-width menu from the two single-icon hit regions.
    row = layout.row(align=False)
    selector = row.row(align=False)
    selector.ui_units_x = 4.6
    selector.enabled = available
    selector.context_string_set('axismeld_view_camera', name)
    selector.context_string_set('axismeld_help', name)
    selector.menu('VIEW3D_MT_axismeld_view_camera', text=name, translate=False)
    for icon, create in (('CAMERA_DATA', False), ('ADD', True)):
        button = row.row(align=False)
        button.enabled = (available and valid and bool(source) and
                          (context.mode == 'OBJECT' or (not create and current is None)))
        button.operator_context = 'EXEC_REGION_WIN'
        op = button.operator('view3d.axismeld_view_camera_button', text='', icon=icon)
        op.source, op.target, op.create = source, target, create


classes = (SCREEN_OT_axismeld_panel_icon_group, VIEW3D_OT_axismeld_view_camera_switch,
           VIEW3D_OT_axismeld_view_camera_button, VIEW3D_MT_axismeld_view_camera,
           SCREEN_OT_axismeld_dismiss_free_view, PROPERTIES_PT_axismeld_free_view)
