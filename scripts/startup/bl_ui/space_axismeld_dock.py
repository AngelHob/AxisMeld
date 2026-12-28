# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya workspace pages in the standard 3D View sidebar."""
import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Menu, Operator, Panel
from axismeld import channel_actions, channel_mute, menubar_runtime, panel_node_create, popup_choices
from axismeld import normal_toolkit, normal_transfer
from . import space_axismeld_attribute_tabs as attribute_tabs
from . import space_axismeld_attribute_pin as attribute_pin
from . import space_axismeld_attribute_filter as attribute_filter
from . import space_axismeld_attribute_focus as attribute_focus
from . import space_axismeld_attribute_menus as attribute_menus
from . import space_axismeld_constraint_fields as constraint_fields
from . import space_axismeld_object_fields as object_fields
from . import space_axismeld_shape_fields as shape_fields
from . import space_axismeld_channel_attributes as channel_attributes
from . import space_axismeld_channel_host as channel_host
from . import space_axismeld_modifier_fields as modifier_fields
from . import space_axismeld_shader_fields as shader_fields
from . import space_axismeld_channel_editors as channel_editors
from . import space_axismeld_channel_links as channel_links
from . import space_axismeld_channel_keys as channel_keys
from . import space_axismeld_channel_sync as channel_sync
from . import space_axismeld_channel_values as channel_values
from . import space_axismeld_channel_points as channel_points
from . import space_axismeld_point_clipboard as point_clipboard
from . import space_axismeld_channel_blends as channel_blends
from . import space_axismeld_channel_shape as channel_shape
from . import space_axismeld_channel_presets as channel_presets
from . import space_axismeld_track_bar as track_bar
from axismeld.translations import iface, tip

_CHANNEL = 'Channel Box'
_ATTRIBUTE = 'Attribute Editor'
_MODELING = 'Modeling Toolkit'
NORMAL_PAGE = 'Normal Toolkit'
_BUTTONS = (
    (_MODELING, 'EDITMODE_HLT', 'Show or hide the Modeling Toolkit'),
    (_ATTRIBUTE, 'PROPERTIES', 'Show or hide the Attribute Editor'),
    ('Tool', 'TOOL_SETTINGS', 'Show or hide the active tool settings'),
    (_CHANNEL, 'RENDERLAYERS', 'Show or hide the Channel Box and Layer Editor'),
)
# Distinct from the native View Layer and Tool icons on the same rail.
_NAV_BUTTONS = {_MODELING: 'EDITMODE_HLT'}
_PAGES = {name: text for name, _, text in _BUTTONS}
_PAGES['Item'] = 'Show the native Item sidebar'
_PAGES['Sets'] = 'Show selection sets in the source view'
NURBS_PAGE = 'NURBS Proto'
_PAGES[NURBS_PAGE] = 'Show NURBS Proto in the source view'
_PAGES[NORMAL_PAGE] = 'Show Normal Toolkit in the source view'
_TOOLKITS = {_MODELING, NORMAL_PAGE, NURBS_PAGE}
_pending = {}


def is_maya(context):
    from .space_axismeld_layout import is_maya_panel as enabled
    return enabled(context)


def _sidebar(area):
    return next((region for region in area.regions if region.type == 'UI'), None)


def _current(area):
    if channel_host.is_common(area):
        return _CHANNEL
    if not area or area.type != 'VIEW_3D':
        return None
    sidebar = _sidebar(area)
    prefs = bpy.context.preferences
    compact = 32 if prefs.system.show_panel_tabs_compact else 26
    if (sidebar and area.spaces.active.show_region_ui and
            sidebar.width > round(compact * prefs.system.ui_scale)):
        return sidebar.active_panel_category
    return None


def _activate(area, page):
    sidebar = _sidebar(area)
    if not sidebar or sidebar.width <= 1 or sidebar.is_property_readonly('active_panel_category'):
        return False
    try:
        sidebar.active_panel_category = page
    except TypeError:
        return False  # Category enums are populated by a visible panel draw.
    area.tag_redraw()
    return True


def _redraw_navigation(window):
    # The native Properties editor does not listen to a neighboring sidebar's category changes.
    for area in window.screen.areas:
        if area.type == 'PROPERTIES':
            for region in area.regions:
                if region.type == 'NAVIGATION_BAR' and region.alignment == 'RIGHT':
                    region.tag_redraw()


def _show_common(props, *, show=True):
    space = props.spaces.active
    if space.use_pin_id or space.is_property_readonly('context'):
        return False
    if show and not channel_host.is_common(props):
        try:
            space.context = channel_host.COMMON
        except (TypeError, ValueError):
            return False
        props.tag_redraw()
    return True


def nurbs_available():
    # Use the extension's live registrations. Never import or enable an add-on
    # while generating a menu, including when a saved workspace names this tab.
    panel = getattr(bpy.types, 'VIEW3D_PT_nproto_curves', None)
    return (getattr(panel, 'bl_category', None) == NURBS_PAGE and
            hasattr(bpy.types.WindowManager, 'nproto_view'))


def _show(window, area, page, *, toggle=False):
    if area.type != 'VIEW_3D' or page not in _PAGES or not _sidebar(area):
        return False
    if page in _TOOLKITS:
        with bpy.context.temp_override(window=window, area=area):
            if not _toolkit_visible(bpy.context, page):
                return False
    space = area.spaces.active
    key = (window.as_pointer(), window.screen.as_pointer(), area.as_pointer(), space.as_pointer())
    _pending.pop(key, None)
    if page == _CHANNEL and not _detached(area, page):
        props = channel_host.properties_for(bpy.context, area)
        if props:
            return _show_common(props)
    _redraw_navigation(window)
    if toggle and _current(area) == page:
        space.show_region_ui = False
        area.tag_redraw()
        return True
    space.show_region_ui = True
    area.tag_redraw()
    if _activate(area, page):
        return True
    ticket = object()
    _pending[key] = ticket
    attempts = 0

    def after_draw():
        nonlocal attempts
        if _pending.get(key) is not ticket:
            return None
        attempts += 1
        try:
            owner = next((w for w in bpy.context.window_manager.windows if w.as_pointer() == key[0]), None)
            if owner and owner.screen.as_pointer() == key[1]:
                target = next((a for a in owner.screen.areas if a.as_pointer() == key[2]), None)
                if target and target.type == 'VIEW_3D' and target.spaces.active.as_pointer() == key[3]:
                    with bpy.context.temp_override(window=owner, area=target):
                        if (is_maya(bpy.context) and not _detached(target, page) and
                                target.spaces.active.show_region_ui and
                                (page not in _TOOLKITS or _toolkit_visible(bpy.context, page))):
                            if _activate(target, page):
                                _redraw_navigation(owner)
                            elif attempts < 24:
                                return .04
        except (AttributeError, ReferenceError, RuntimeError, ValueError):
            pass
        _pending.pop(key, None)
        return None

    bpy.app.timers.register(after_draw, first_interval=.04)
    return True


_plugin_draws = set()


def _plugin_notice(context, page, timeout):
    from .space_axismeld_layout import _t
    reason = (_t(context, 'The 3D sidebar did not finish drawing. Try again.', '三维视图侧栏未完成绘制，请重试。')
              if timeout else
              _t(context, 'No visible panel in this view. Check the add-on, mode and selection.',
                 '此视图没有可见的插件面板。请检查插件、编辑模式和选区。'))
    context.window_manager.popup_menu(
        lambda menu, ctx: menu.layout.label(text=reason, translate=False),
        title=_t(context, 'Add-on tab unavailable', '插件页签不可用') + ' · ' + page, icon='INFO')


class _PluginReveal:
    """Wait for the source sidebar's own poll results. Keep only identities across events."""
    def __init__(self, key, area, page, still_valid):
        self.key, self.page, self.still_valid = key, page, still_valid
        self.region = _sidebar(area).as_pointer()
        self.opened = not area.spaces.active.show_region_ui
        self.initial = None if self.opened else self.category(_sidebar(area))
        self.drawn = None
        self.attempts = 0
        self.handle = None

    @staticmethod
    def category(region):
        if region.is_property_readonly('active_panel_category'):
            return ''
        return region.active_panel_category or ''

    def observe(self):
        # No writes to RNA from a draw callback. The native category list now includes
        # only the panels Blender polled successfully for this view.
        region = bpy.context.region
        if (self.drawn is None and region and region.as_pointer() == self.region and region.width > 1 and
                _pending.get(self.key) is self):
            self.drawn = self.category(region)

    def close(self):
        if _pending.get(self.key) is self:
            _pending.pop(self.key)
        _plugin_draws.discard(self)
        if self.handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self.handle, 'UI')
            self.handle = None

    def finish(self, ctx, target):
        sidebar = _sidebar(target)
        if not sidebar or sidebar.as_pointer() != self.region or not self.still_valid(ctx, live=False):
            return
        current = self.category(sidebar)
        if any(value is not None and value != current for value in (self.initial, self.drawn)):
            return  # A different category was chosen while this request was pending.
        if (self.drawn is not None and self.still_valid(ctx) and _activate(target, self.page) and
                self.category(sidebar) == self.page):
            if not self.opened and ctx.workspace.get('axismeld_layout_locked') != 1:
                target.spaces.active.show_region_ui = True  # Expand a tabs-only strip only after success.
        else:
            if self.opened and ctx.workspace.get('axismeld_layout_locked') != 1:
                target.spaces.active.show_region_ui = False
                target.tag_redraw()
            _plugin_notice(ctx, self.page, self.drawn is None)
        _redraw_navigation(ctx.window)

    def tick(self):
        if _pending.get(self.key) is not self:
            self.close()
            return None
        self.attempts += 1
        try:
            ctx = bpy.context
            owner = next((w for w in ctx.window_manager.windows if w.as_pointer() == self.key[0]), None)
            if owner and owner.screen.as_pointer() == self.key[1]:
                target = next((a for a in owner.screen.areas if a.as_pointer() == self.key[2]), None)
                if (target and target.type == 'VIEW_3D' and target.spaces.active.as_pointer() == self.key[3] and
                        target.spaces.active.show_region_ui):
                    if self.drawn is None and self.attempts < 24:
                        return .04
                    with ctx.temp_override(window=owner, area=target):
                        self.finish(ctx, target)
        except (AttributeError, ReferenceError, RuntimeError, ValueError):
            pass  # The window or its sidebar can disappear between callbacks.
        self.close()
        return None


def show_plugin_category(window, area, destination, still_valid):
    from axismeld import shelf_plugins
    identity = shelf_plugins.identity(destination)
    if (not identity or window != bpy.context.window or area != bpy.context.area or
            area.type != 'VIEW_3D' or not still_valid(bpy.context)):
        return False
    key = (window.as_pointer(), window.screen.as_pointer(), area.as_pointer(), area.spaces.active.as_pointer())
    request = _PluginReveal(key, area, identity[2], still_valid)
    previous = _pending.get(key)
    if isinstance(previous, _PluginReveal):
        if previous.opened and previous.drawn in (None, request.initial):
            request.opened, request.initial = True, None
        previous.close()
    request.handle = bpy.types.SpaceView3D.draw_handler_add(request.observe, (), 'UI', 'POST_PIXEL')
    _plugin_draws.add(request)
    _pending[key] = request
    if request.opened:
        area.spaces.active.show_region_ui = True
    area.tag_redraw()
    bpy.app.timers.register(request.tick, first_interval=.04)
    return True


def activate_default(window, area):
    """Called only for a newly prepared Maya workspace."""
    with bpy.context.temp_override(window=window, area=area):
        return is_maya(bpy.context) and _show(window, area, _CHANNEL)


_MENU_PAGES = {
    'CHANNEL': (_CHANNEL, 'axismeld_channel_detached'),
    'ATTRIBUTE': (_ATTRIBUTE, 'axismeld_attribute_detached'),
    'TOOL': ('Tool', 'axismeld_tool_settings_detached'),
}
_DETACHED = dict(_MENU_PAGES.values())
_DETACHED[_MODELING] = 'axismeld_toolkit_detached'


def _paired(area, page):
    return page == 'Tool' and getattr(area, 'axismeld_outliner_tool', False)


def _detached(area, page):
    prop = _DETACHED.get(page)
    return bool(prop and not _paired(area, page) and getattr(area, prop, False))


def _focus_existing(window, area, page):
    """Explicit navigation only. Never use this as a side effect of tool setup."""
    if window != bpy.context.window or not _detached(area, page):
        return False
    key = (window.as_pointer(), window.screen.as_pointer(), area.as_pointer(),
           area.spaces.active.as_pointer())
    _pending.pop(key, None)
    try:
        op = bpy.ops.screen.axismeld_panel_editor
        return op.poll() and 'FINISHED' in op('EXEC_DEFAULT', False, sidebar_page=page)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False


def _detached_hint(context):
    from .space_axismeld_layout import _t
    return _t(context, 'Show the existing detached tab or bring its window forward',
              '切到已有的独立页签或将其浮窗置前')


def windows_panel(context, destination, *, show, hotbox):
    """Only explicit Windows navigation may raise a detached sidebar page."""
    page = _MENU_PAGES[destination][0]
    if not _detached(context.area, page):
        return menu_panel(context, destination, show=show)
    if (not bpy.ops.screen.axismeld_panel_editor.poll() or
            (hotbox and not hotbox_editor_available(context)) or
            (not hotbox and context.window.modal_operators)):
        return False, 'Source window is unavailable'
    if not show:
        return True, ''

    def focus(ctx, _token):
        from axismeld.commands import PRESET_NAME
        if (is_maya(ctx) and ctx.window_manager.keyconfigs.active.name == PRESET_NAME and
                not ctx.window.modal_operators and _focus_existing(ctx.window, ctx.area, page)):
            return {'FINISHED'}
        return {'CANCELLED'}

    # Do not reopen a local sidebar if the detached page closes before Space is released.
    result = _after_hotbox_release(context, focus, defer=True) if hotbox else focus(context, None)
    return 'FINISHED' in result, ''


def menu_panel(context, destination, *, show, activating_tool=False):
    """Windows and general hotbox entries show a page; never toggle or create a dock."""
    area, window = context.area, context.window
    page = _MENU_PAGES[destination][0]
    paired = _paired(area, page)
    if _detached(area, page):
        return False, 'This page is already in a separate dock or window'
    if page == _CHANNEL and (props := channel_host.properties_for(context, area)):
        return (_show_common(props, show=show), 'Unlock the pinned Properties editor' if props.spaces.active.use_pin_id else '')
    sidebar = _sidebar(area)
    if not sidebar or context.region.width <= 1 or context.region.height <= 1:
        return False, 'Requires a Maya workspace sidebar'
    locked = context.workspace.get('axismeld_layout_locked') == 1
    if locked and not paired and (not _current(area) or sidebar.is_property_readonly('active_panel_category')):
        return False, 'Unlock the workspace to expand the sidebar'
    if destination == 'TOOL':
        tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
        # Preflight for Pen/Draw may precede tool initialization in a new mode.
        # Every actual request still requires the tool to be active.
        needs_tool = show or not activating_tool
        if ((needs_tool and (not tool or not tool.idname)) or
                not bpy.ops.view3d.axismeld_show_tool_settings.poll()):
            return False, 'No active tool in this view'
    if not show:
        return True, ''
    # Do not let a pending first draw from a previous page override a newer request.
    key = (window.as_pointer(), window.screen.as_pointer(), area.as_pointer(),
           area.spaces.active.as_pointer())
    _pending.pop(key, None)
    if paired:
        result = bpy.ops.view3d.axismeld_show_tool_settings('EXEC_DEFAULT', False)
        return 'FINISHED' in result, ''
    if _current(area) == page:
        return True, ''
    if locked:
        # The native show-only operator can expand a tabs-only strip. Never resize here.
        return _activate(area, page), ''
    if destination == 'TOOL':
        result = bpy.ops.view3d.axismeld_show_tool_settings('EXEC_DEFAULT', False)
        return 'FINISHED' in result, ''
    return _show(window, area, page), ''


def switch_panel(context, destination):
    if destination == 'SWAP':
        destination = 'CHANNEL' if _current(context.area) == _ATTRIBUTE else 'ATTRIBUTE'
    page = {'CHANNEL': _CHANNEL, 'ATTRIBUTE': _ATTRIBUTE}.get(destination)
    if page and _detached(context.area, page):
        return _focus_existing(context.window, context.area, page)
    return bool(page and _show(context.window, context.area, page))


class SCREEN_OT_axismeld_dock_page(Operator):
    bl_idname = 'screen.axismeld_dock_page'
    bl_label = 'Switch Sidebar Page'
    bl_options = {'INTERNAL'}

    page: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    detached: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    paired: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, _context, properties):
        if properties.detached:
            return _detached_hint(_context)
        return tip(_PAGES.get(properties.page, cls.bl_label), 'Operator')

    def execute(self, context):
        if not is_maya(context):
            return {'CANCELLED'}
        if context.window.parent and context.area and context.area.type == 'PROPERTIES':
            view = _properties_view(context, context.area)
            if not view:
                return {'CANCELLED'}
            with context.temp_override(window=context.window.parent, area=view,
                                       region=view.axismeld_active_view_region):
                source = menubar_runtime._from_token(context, self.token, True)
        else:
            source = menubar_runtime._from_token(context, self.token, True)
        if not source:
            return {'CANCELLED'}
        if context.area and context.area.type == 'PROPERTIES' and (
                (self.page not in _NAV_BUTTONS and self.page not in {'Item', NURBS_PAGE}) or
                _properties_view(context, context.area) != source.area):
            return {'CANCELLED'}
        paired = _paired(source.area, self.page)
        if self.properties.is_property_set('paired') and paired != self.paired:
            return {'CANCELLED'}
        detached = _detached(source.area, self.page)
        if self.properties.is_property_set('detached') and detached != self.detached:
            return {'CANCELLED'}
        if paired:
            with menubar_runtime._override(source):
                return bpy.ops.view3d.axismeld_show_tool_settings('EXEC_DEFAULT', False, toggle_paired=True)
        if detached:
            if _focus_existing(source.window, source.area, self.page):
                return {'FINISHED'}
            from .space_axismeld_layout import _t
            self.report({'WARNING'}, _t(context, 'Cannot focus this page. Check the Panel Editor and layout lock.',
                                       '无法定位该页，请在面板编辑器中查看，并检查布局锁。'))
            return {'CANCELLED'}
        if _show(source.window, source.area, self.page, toggle=True):
            return {'FINISHED'}
        return {'CANCELLED'}


def _properties_view(context, props):
    return channel_host.properties_view(context, props)


def _dock_button(cell, context, area, token, page, icon, current):
    if page == _MODELING and nurbs_available():
        with context.temp_override(window=context.window.parent or context.window, area=area):
            if _toolkit_visible(context, NURBS_PAGE):
                page, icon = NURBS_PAGE, 'CURVE_NCURVE'
    paired = _paired(area, page)
    detached = _detached(area, page)
    active = area.axismeld_outliner_tool_active if paired else page == current or detached
    cell.context_string_set('axismeld_help', _detached_hint(context) if detached else iface(_PAGES[page], 'Operator'))
    op = cell.operator('screen.axismeld_dock_page', text='', icon=icon, depress=active)
    op.page, op.token, op.detached, op.paired = page, token, detached, paired


def draw_properties_buttons(layout, context):
    if not is_maya(context):
        return
    area = _properties_view(context, context.area)
    if not area:
        return
    with context.temp_override(window=context.window.parent or context.window, area=area,
                               region=area.axismeld_active_view_region):
        token = menubar_runtime.source_token(context)
    current = _current(area)
    layout.separator(factor=0.4)
    column = layout.column(align=True)
    for page, icon in _NAV_BUTTONS.items():
        _dock_button(column.row(align=True), context, area, token, page, icon, current)


def draw_dock_buttons(layout, context):
    if not is_maya(context):
        return
    source = menubar_runtime.resolve_source(context)
    if not source:
        return
    token = menubar_runtime.source_token(context)
    current = _current(source.area)
    row = layout.row(align=True)
    has_navigation = any(_properties_view(context, area) for area in context.screen.areas)
    for page, icon, _hint in _BUTTONS:
        if has_navigation and (page in _NAV_BUTTONS or page == _CHANNEL):
            continue
        _dock_button(row.row(align=True), context, source.area, token, page, icon, current)


class SCREEN_OT_axismeld_properties_window(Operator):
    """Open a separate full Properties editor without changing the current layout"""
    bl_idname = 'screen.axismeld_properties_window'
    bl_label = 'Open Properties in New Window'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return is_maya(context) and context.window and bpy.ops.wm.window_new.poll()

    def execute(self, context):
        return bpy.ops.screen.axismeld_open_editor('EXEC_DEFAULT', False, editor='PROPERTIES')


class _DockPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'

    @classmethod
    def poll(cls, context):
        return is_maya(context)


class _ChannelSidebar(_DockPanel):
    @classmethod
    def poll(cls, context):
        if not is_maya(context):
            return False
        # Keep existing standalone pages and older, viewport-only layouts usable.
        return (context.window.parent is not None or context.area.axismeld_channel_detached or
                channel_host.properties_for(context, context.area) is None)


def _target(context):
    obj = context.active_object
    if not obj or not obj.select_get(view_layer=context.view_layer):
        return None
    if context.mode == 'POSE':
        return context.active_pose_bone
    if context.mode == 'EDIT_ARMATURE':
        return context.active_bone
    return obj


_channel_selection = {}
_channel_clipboard = {}
_scrub_targets = {}
_scrub_preview = {}


def _channel_token(context, *, transform=False):
    component = transform and context.mode in channel_actions.COMPONENT_MODES
    if not (channel_host.is_host(context) and is_maya(context) and
            (component or context.mode in {'OBJECT', 'POSE'})):
        return ''
    obj = _target(context)
    if not obj or (component and obj != context.edit_object):
        return ''
    if context.mode == 'POSE' and obj not in (context.selected_pose_bones_from_active_object or ()):
        return ''
    # Undo rebuilds ViewLayer pointers. Layer names are unique within a scene,
    # while the scene and object session IDs survive a native undo/redo.
    host = channel_host.channel_area(context)
    token = ':'.join(map(str, (context.window.as_pointer(), context.screen.session_uid, host.as_pointer(),
                               context.scene.session_uid, context.view_layer.name, context.active_object.session_uid,
                               context.mode, obj.name if context.mode == 'POSE' else '', obj.rotation_mode)))
    if channel_host.is_common(host):
        view = channel_host.source_area(context)
        token += f':{host.spaces.active.as_pointer()}:{view.as_pointer() if view else 0}'
    return token


_channel_filters = {}
_TRANSFORM_FILTERS = (
    ('TRANSLATE', 'Translation Rows Only', '仅平移行'),
    ('ROTATE', 'Rotation Rows Only', '仅旋转行'),
    ('SCALE', 'Scale Rows Only', '仅缩放行'),
)
_GROUP_MODES = frozenset(mode for mode, _, _ in _TRANSFORM_FILTERS)
_TYPE_SWITCHES = (
    ('TOGGLE_TRANSLATE', 'Translate', '平移'),
    ('TOGGLE_ROTATE', 'Rotate', '旋转'),
    ('TOGGLE_SCALE', 'Scale', '缩放'),
)
_TYPE_BITS = {mode: 1 << i for i, (mode, _, _) in enumerate(_TYPE_SWITCHES)}
_FILTERS = (
    ('ALL', 'Show All Transform Channels', '显示全部变换通道'),
    ('SELECTED', 'Only Selected Rows', '仅所选行'),
    ('SELECTED_TYPES', 'Show Selected Types', '显示所选类型'),
    ('INVERT_SHOWN', 'Invert Shown Rows', '反转显示行'),
    *_TRANSFORM_FILTERS,
    ('KEYED', 'Keys or Samples in Active Action', '当前动作中有键或采样的行'),
    ('MUTED', 'Muted Curves in Active Action', '当前动作中已禁用的曲线'),
    ('DRIVEN', 'Channels with Drivers', '有驱动的通道'),
    ('UNLOCKED', 'Unlocked Rows', '未锁定行'),
    ('LOCKED', 'Locked Rows Only', '仅锁定行'),
    ('HIDE', 'Hide Highlighted Rows (View Only)', '隐藏高亮行（仅本视图）'),
)


def _shown(target, rows, mode, pinned):
    if mode == 'ALL':
        return (1 << len(rows)) - 1
    if mode in {'SELECTED', 'HIDE', 'TYPE_ROWS'}:
        return pinned
    if mode in _GROUP_MODES:
        # Preserve original row indices, including the fourth quaternion or axis-angle row.
        path = {'TRANSLATE': 'location', 'ROTATE': channel_actions.rotation_path(target), 'SCALE': 'scale'}[mode]
        return sum(1 << i for i, (prop, _) in enumerate(rows) if prop == path)
    if mode in {'KEYED', 'MUTED', 'DRIVEN'}:
        from bpy_extras.anim_utils import action_get_channelbag_for_slot
        data = target.id_data.animation_data
        if not data:
            return 0
        if mode == 'DRIVEN':
            curves = data.drivers
        else:
            if not data.action or not data.action_slot:
                return 0
            bag = action_get_channelbag_for_slot(data.action, data.action_slot)
            if not bag:
                return 0
            curves = bag.fcurves
        paths = {prop: target.path_from_id(prop) if hasattr(target, 'bone') else prop
                 for prop in dict(rows)}
        mask = 0
        for i, (prop, index) in enumerate(rows):
            curve = curves.find(paths[prop], index=index)
            if curve is None:
                continue
            if (mode == 'DRIVEN' or (mode == 'MUTED' and curve.mute) or
                    (mode == 'KEYED' and (curve.keyframe_points or curve.sampled_points))):
                mask |= 1 << i
        return mask
    result = 0
    for i, (prop, index) in enumerate(rows):
        lock, axis = channel_actions.lock_field(prop, index)
        value = getattr(target, lock)
        if (value if axis is None else value[axis]):
            continue
        if (prop in {'rotation_quaternion', 'rotation_axis_angle'} and
                not target.lock_rotations_4d and all(target.lock_rotation)):
            continue
        result |= 1 << i
    # Invert only actual rows, including the implicit whole-orientation lock above.
    return ((1 << len(rows)) - 1) ^ result if mode == 'LOCKED' else result


def _hideable_locks(target, rows):
    result = 0
    for i, (prop, index) in enumerate(rows):
        if prop in {'rotation_quaternion', 'rotation_axis_angle'} and not target.lock_rotations_4d:
            continue
        lock, axis = channel_actions.lock_field(prop, index)
        value = getattr(target, lock)
        if (value if axis is None else value[axis]):
            result |= 1 << i
    return result


def _set_filter(context, token, mode, pinned, mask, anchor, *, hide_locked=0):
    channel_values.forget(context)
    if mode == 'ALL' and not hide_locked:
        _channel_filters.pop(token, None)
    else:
        if len(_channel_filters) >= 64 and token not in _channel_filters:
            old = next(iter(_channel_filters))
            _channel_filters.pop(old)
            _scrub_targets.pop(old, None)
        _channel_filters[token] = mode, pinned, hide_locked
    if token in _channel_selection:
        shown = _channel_view(context, token)[1]
        _channel_selection[token] = mask & shown, anchor if anchor >= 0 and shown & (1 << anchor) else -1
        if mask & ~shown:
            channel_sync.sync(context, token, mask & shown)
    _scrub_targets.pop(token, None)
    context.area.tag_redraw()


def _channel_view(context, token):
    target = _target(context)
    mode, pinned, hide_locked = _channel_filters.get(token, ('ALL', 0, 0))
    rows = channel_actions.rows(target)
    shown = _shown(target, rows, mode, pinned)
    if hide_locked:
        shown &= ~(hide_locked & _hideable_locks(target, rows))
        if mode == 'ALL':
            mode = 'LOCK_HIDE'
    mask, anchor = _channel_selection.get(token, (0, -1))
    return mode, shown, mask & shown, anchor if anchor >= 0 and shown & (1 << anchor) else -1


def _type_rows(target):
    rows = channel_actions.rows(target)
    for i, (mode, _, _) in enumerate(_TRANSFORM_FILTERS):
        yield 1 << i, mode, _shown(target, rows, mode, 0)


def type_bits(target, shown):
    """A partially shown type also contributes its bit (T=1, R=2, S=4)."""
    return sum(bit for bit, _, rows in _type_rows(target) if shown & rows)


def type_mask(target, bits):
    return sum(rows for bit, _, rows in _type_rows(target) if bits & bit)


def _apply_rows(context, token, view, shown):
    target = _target(context)
    mode = next((name for _, name, rows in _type_rows(target) if rows == shown), 'TYPE_ROWS')
    if shown == type_mask(target, 7):
        mode = 'ALL'
    _set_filter(context, token, mode, shown if mode == 'TYPE_ROWS' else 0, view[2], view[3])


def apply_types(context, token, view, bits):
    """Replace only the original transform view, including a valid empty set."""
    if (type(bits) is not int or not 0 <= bits <= 7 or not token or token != _channel_token(context) or
            token in _scrub_preview or view != _channel_view(context, token)):
        return False
    _apply_rows(context, token, view, type_mask(_target(context), bits))
    return True


def _channel_stamp(context, token):
    return repr(_channel_view(context, token)) if token else ''


def _clipboard_stamp():
    from hashlib import sha256
    return sha256(repr(sorted(_channel_clipboard.items())).encode('utf-8')).hexdigest()


def _paste_values(context, view, clicked=-1):
    mode, shown, selected, _ = view
    if clicked >= 0:
        bit = 1 << clicked
        if not shown & bit:
            return {}
        shown = selected if selected & bit else bit
    elif mode == 'ALL':
        return _channel_clipboard
    return {key: _channel_clipboard[key] for key in channel_actions.fields(_target(context), shown)
            if key in _channel_clipboard}


class UI_OT_axismeld_channel_filter(Operator):
    bl_idname = 'ui.axismeld_channel_filter'
    bl_label = 'Show Transform Channels'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    display: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    mode: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.mode in _TYPE_BITS:
            from .space_axismeld_layout import _t
            return _t(context, 'Toggle this transform type. A dash means some rows are visible. '
                      'Click to hide them, then click again to show the entire type.',
                      '切换此变换类型。短横线表示仅显示部分行，单击隐藏，再次单击显示整类。')
        if properties.mode == 'SELECTED_TYPES':
            from .space_axismeld_layout import _t
            return _t(context, 'Show all transform rows of the highlighted types, including hidden rows',
                      '显示高亮行所属类型的全部变换行，包括已隐藏的行')
        if properties.mode == 'INVERT_SHOWN':
            from .space_axismeld_layout import _t
            return _t(context, 'Replace the filter with the currently hidden transform rows. Locks stay unchanged',
                      '替换筛选条件，仅显示当前隐藏的变换行。锁定状态不变')
        if properties.mode == 'LOCKED':
            from .space_axismeld_layout import _t
            return _t(context, 'Replace the filter and show locked transform rows, including hidden ones. '
                      'Unlocking a row removes it from this view.',
                      '替换筛选条件，显示锁定的变换行，包括已隐藏的行。解锁后该行不再显示。')
        if properties.mode == 'HIDE':
            from .space_axismeld_layout import _t
            return _t(context, 'Keep a snapshot of the remaining visible rows. Show All restores every row. '
                      'Keyability and locks stay unchanged.',
                      '固定显示其余可见行，用“显示全部变换通道”恢复。不改变可键控性或锁定状态。')
        return ''

    def execute(self, context):
        if (not self.token or self.token != _channel_token(context) or
                (self.mode not in _TYPE_BITS and self.mode not in {key for key, _, _ in _FILTERS})):
            return {'CANCELLED'}
        view = _channel_view(context, self.token)
        _, visible, mask, anchor = view
        if self.display != repr(view) or (self.mode in {'SELECTED', 'SELECTED_TYPES', 'HIDE'} and not mask):
            return {'CANCELLED'}
        if self.mode in _TYPE_BITS or self.mode in {'SELECTED_TYPES', 'INVERT_SHOWN'}:
            if self.token in _scrub_preview:
                return {'CANCELLED'}
            target = _target(context)
            if self.mode == 'SELECTED_TYPES':
                shown = type_mask(target, type_bits(target, mask))
            elif self.mode == 'INVERT_SHOWN':
                shown = type_mask(target, 7) & ~visible
            else:
                group = type_mask(target, _TYPE_BITS[self.mode])
                shown = visible & ~group if visible & group else visible | group
            _apply_rows(context, self.token, view, shown)
            return {'FINISHED'}
        if (self.mode in _GROUP_MODES or self.mode == 'LOCKED') and self.token in _scrub_preview:
            return {'CANCELLED'}
        pinned = mask if self.mode == 'SELECTED' else 0
        if self.mode == 'HIDE':
            if self.token in _scrub_preview:
                return {'CANCELLED'}
            pinned = visible & ~mask
            anchor = -1
        _set_filter(context, self.token, self.mode, pinned, mask, anchor)
        return {'FINISHED'}


def _filter_button(layout, token, view, mode, text, icon):
    op = layout.operator('ui.axismeld_channel_filter', text=text, translate=False, icon=icon)
    op.token, op.display, op.mode = token, repr(view), mode


def _empty_display_menu(layout, context, section):
    from . import space_axismeld_channel_controls as controls
    from .space_axismeld_layout import _t
    source = getattr(context, 'axismeld_empty_display', '')
    if not source:
        return False
    if source == controls.empty_display_source(context):
        layout.operator_context = 'INVOKE_REGION_WIN'
        if section != 'SHOW':
            layout.label(text=_t(context, 'Channel Names', '通道名称'), translate=False)
            controls.draw_names(layout, context, source)
        if section != 'EDIT':
            channel_attributes.draw_toggle(layout, context, source, separate=section == 'BOTH')
    return True


class VIEW3D_MT_axismeld_channel_types(Menu):
    bl_label = 'Transform Attributes'

    def draw(self, context):
        from .space_axismeld_layout import _t
        token = _channel_token(context)
        if not token or token != getattr(context, 'axismeld_group_source', None):
            return
        view = _channel_view(context, token)
        if repr(view) != getattr(context, 'axismeld_channel_view', None):
            return
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        layout.enabled = token not in _scrub_preview
        target = _target(context)
        for mode, en, zh in _TYPE_SWITCHES:
            group = type_mask(target, _TYPE_BITS[mode])
            visible = view[1] & group
            icon = 'CHECKBOX_HLT' if visible == group else 'REMOVE' if visible else 'CHECKBOX_DEHLT'
            _filter_button(layout, token, view, mode, _t(context, en, zh), icon)
        layout.separator()
        for mode, en, zh in _TRANSFORM_FILTERS:
            icon = 'RADIOBUT_ON' if view[0] == mode else 'RADIOBUT_OFF'
            _filter_button(layout, token, view, mode, _t(context, en, zh), icon)


class VIEW3D_MT_axismeld_channel_filter(Menu):
    bl_label = 'Show Transform Channels'

    def draw(self, context):
        if _empty_display_menu(self.layout, context, 'SHOW'):
            return
        from .space_axismeld_layout import _t
        token = _channel_token(context)
        if not token or token != getattr(context, 'axismeld_group_source', None):
            return
        view = _channel_view(context, token)
        if repr(view) != getattr(context, 'axismeld_channel_view', None):
            return
        self.layout.operator_context = 'INVOKE_REGION_WIN'
        for mode, en, zh in _FILTERS:
            if mode in _GROUP_MODES:
                if mode == 'TRANSLATE':
                    sub = self.layout.row()
                    sub.enabled = token not in _scrub_preview
                    sub.context_string_set('axismeld_group_source', token)
                    sub.context_string_set('axismeld_channel_view', repr(view))
                    sub.menu('VIEW3D_MT_axismeld_channel_types', text=_t(context, 'Attributes', '属性'),
                             translate=False, icon='FILTER')
                continue
            row = self.layout.row()
            row.enabled = ((mode not in {'SELECTED', 'SELECTED_TYPES', 'HIDE'} or bool(view[2])) and
                           (token not in _scrub_preview or mode not in {
                               'HIDE', 'LOCKED', 'SELECTED_TYPES', 'INVERT_SHOWN'}))
            icon = 'RADIOBUT_ON' if view[0] == mode else 'RADIOBUT_OFF'
            if mode == 'SELECTED_TYPES':
                icon = 'RESTRICT_SELECT_OFF'
            elif mode == 'INVERT_SHOWN':
                icon = 'ARROW_LEFTRIGHT'
            elif mode == 'HIDE' and view[0] != mode:
                icon = 'HIDE_ON'
            _filter_button(row, token, view, mode, _t(context, en, zh), icon)
        channel_presets.draw(self.layout, context, token, view)
        channel_attributes.draw_toggle(self.layout, context, token)


def _channel_groups(target, mask, shown=1023):
    rows = channel_actions.rows(target)
    for path, en, zh in (('location', 'Translate', '平移'),
                         (channel_actions.rotation_path(target), 'Rotate', '旋转'),
                         ('scale', 'Scale', '缩放')):
        yield path, en, zh, shown & sum(1 << i for i, (prop, _) in enumerate(rows) if prop == path)
    # The lock mapping normalizes XYZ indices and gives W/angle no axis index.
    columns = [0, 0, 0]
    for row, field in enumerate(rows):
        _, axis = channel_actions.lock_field(*field)
        if axis is not None:
            columns[axis] |= 1 << row
    for letter, bits in zip('XYZ', columns):
        yield f'AXIS_{letter}', f'{letter} Components', f'{letter} 分量', shown & bits
    yield 'INVERT', 'Invert Channel Selection', '反选通道', ((1 << len(rows)) - 1) & shown & ~mask


class UI_OT_axismeld_select_channel(Operator):
    bl_idname = 'ui.axismeld_select_channel'
    bl_label = 'Select Channels'
    bl_options = {'INTERNAL'}
    display: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'SKIP_SAVE'})
    row: IntProperty(min=-3, max=9, options={'SKIP_SAVE'})
    range_end: IntProperty(default=-1, min=-1, max=9, options={'HIDDEN', 'SKIP_SAVE'})
    range_ctrl: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    full_label: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    group: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    expected_mask: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        if properties.row < 0:
            return _t(context, 'Change the channel selection only', '仅更改通道选择')
        prefix = iface(properties.full_label, 'AxisMeld') + '\n' if properties.full_label else ''
        prefix += _t(context, 'Ctrl-drag from an unselected row to add a range, or a selected row to remove it',
                     'Ctrl 拖动通道名，从未选行开始追加，从已选行开始移除') + '\n'
        if context.mode == 'POSE':
            return prefix + _t(
                context, 'Shift extends, Ctrl toggles, right-click edits. With Select active, middle-drag '
                'horizontally for location, Euler rotation or scale on selected bones of the active armature. '
                'Shift for fine, Ctrl for fast. Release to apply, Esc to cancel.',
                'Shift 连选，Ctrl 增减，右键编辑。选择工具下中键横拖，调整活动骨架选中骨的位置、欧拉角或缩放。'
                'Shift 微调，Ctrl 加速，松开应用，Esc 取消。')
        if context.mode == 'OBJECT' or context.mode in channel_actions.COMPONENT_MODES:
            prefix += _t(context, 'Drag or Shift-click labels for a range. Ctrl toggles. Type a number in a '
                         'highlighted row or middle-drag in the viewport with Select active.',
                         '拖过通道名或 Shift 连选，Ctrl 增减。在选中行输入数字，或使用选择工具在视区中键横拖调值。')
            if context.mode == 'OBJECT':
                return prefix + _t(context, ' Right-click to edit. Shift for fine, Ctrl for fast.',
                                   '右键编辑，Shift 微调，Ctrl 加速。')
            return prefix + _t(context, ' Only the active object changes, not its control points.',
                               '仅调整当前物体的变换，保持局部控制点坐标。')
        return prefix + _t(context, 'Drag labels or Shift-click for a range. Ctrl toggles. Right-click to edit',
                           '拖过通道名或 Shift 连选，Ctrl 增减，右键编辑')

    def invoke(self, context, event):
        if not self.token or self.token != _channel_token(context, transform=self.row >= 0):
            return {'CANCELLED'}
        view = _channel_view(context, self.token)
        _, shown, mask, anchor = view
        if ((self.display and self.display != repr(view)) or
                (self.row >= 0 and not shown & (1 << self.row))):
            return {'CANCELLED'}
        if self.range_end >= 0:
            if self.row < 0 or not self.display or not shown & (1 << self.range_end):
                return {'CANCELLED'}
            bits, start = channel_actions.select(0, self.row, self.range_end, shift=True)
            bits &= shown
            if self.range_ctrl:
                if self.expected_mask != mask:
                    return {'CANCELLED'}
                if mask & (1 << self.row):
                    bits, start = channel_actions.deselect_rows(mask, anchor, bits)
                else:
                    bits |= mask
            selection = bits, start
        elif self.row == -3:
            if mask != self.expected_mask:
                return {'CANCELLED'}
            new = next((bits for key, _, _, bits in _channel_groups(_target(context), mask, shown)
                        if key == self.group), None)
            if new is None or new == mask or (not new and self.group != 'INVERT'):
                return {'CANCELLED'}
            selection = (new, (new & -new).bit_length() - 1)
        elif self.row == -2:
            selection = (0, -1)
        elif self.row == -1:
            selection = (shown, (shown & -shown).bit_length() - 1)
        else:
            bits, anchor = channel_actions.select(mask, anchor, self.row, shift=event.shift, ctrl=event.ctrl)
            selection = bits & shown, anchor
        if len(_channel_selection) >= 64 and self.token not in _channel_selection:
            old = next(iter(_channel_selection))
            _channel_selection.pop(old)
            _scrub_targets.pop(old, None)
        channel_values.forget(context)
        _channel_selection[self.token] = selection
        if context.mode in {'OBJECT', 'POSE'}:
            channel_sync.sync(context, self.token, selection[0])
        _scrub_targets.pop(self.token, None)
        if self.row >= 0 and selection[0]:
            _scrub_targets[self.token] = _scrub_binding(context)
        context.area.tag_redraw()
        return {'FINISHED'}


def _path_source(context, targets):
    owner = context.active_object
    target = _target(context)
    return repr((context.workspace.session_uid, owner.as_pointer(), owner.name,
                 owner.library.filepath if owner.library else '', target.as_pointer(), targets))


class UI_OT_axismeld_copy_channel_paths(Operator):
    bl_idname = 'ui.axismeld_copy_channel_paths'
    bl_label = 'Copy Channel Paths'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    display: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    mask: IntProperty(min=0, max=1023, options={'HIDDEN', 'SKIP_SAVE'})
    clicked: IntProperty(default=-1, min=-1, max=9, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context, 'Copy active object or bone paths to the system clipboard, one per line. '
                  'Hold Shift for full bpy paths. Copied values stay available.',
                  '将活动物体或骨骼的通道路径逐行复制到系统剪贴板。按住 Shift 复制完整 bpy 路径。保留已复制的通道数值。')

    def invoke(self, context, event):
        from .space_axismeld_layout import _t
        if not self.token or self.token != _channel_token(context):
            return {'CANCELLED'}
        view = _channel_view(context, self.token)
        if self.display != repr(view) or self.source != _path_source(context, _channel_targets(context)):
            return {'CANCELLED'}
        _, shown, selected, _ = view
        clicked = 1 << self.clicked if self.clicked >= 0 else 0
        mask = clicked if clicked and not clicked & selected else selected
        if not mask or self.mask != mask or mask & ~shown:
            return {'CANCELLED'}
        target = _target(context)
        if target.id_data != context.active_object:
            return {'CANCELLED'}
        try:
            paths = []
            for prop, index in channel_actions.fields(target, mask):
                # Let RNA handle bone name escaping and library-qualified ID paths.
                relative = target.path_from_id(prop)
                path = target.path_from_module(prop, index) if event.shift else f'{relative}[{index}]'
                if not relative or not path or '\n' in path or '\r' in path:
                    raise ValueError
                paths.append(path)
            if len(paths) != mask.bit_count():
                return {'CANCELLED'}
            context.window_manager.clipboard = '\n'.join(paths)
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            self.report({'WARNING'}, _t(context, 'Cannot copy these channel paths', '无法复制这些通道路径'))
            return {'CANCELLED'}
        return {'FINISHED'}


class UI_OT_axismeld_copy_channels(Operator):
    bl_idname = 'ui.axismeld_copy_channels'
    bl_label = 'Copy Selected Attribute Values'
    bl_options = {'INTERNAL'}
    display: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'SKIP_SAVE'})
    mask: IntProperty(min=0, max=1023, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        if context.mode == 'POSE':
            return _t(context, 'Copy values from the active bone by channel name', '按通道名复制活动骨骼的属性值')
        return _t(context, 'Copy values from the active object by channel name', '按通道名复制活动物体的属性值')

    def execute(self, context):
        if not self.token or self.token != _channel_token(context):
            return {'CANCELLED'}
        view = _channel_view(context, self.token)
        if (self.display and self.display != repr(view)) or self.mask & ~view[1]:
            return {'CANCELLED'}
        values = channel_actions.snapshot(_target(context), self.mask)
        if not values:
            return {'CANCELLED'}
        _channel_clipboard.clear()
        _channel_clipboard.update(values)
        return {'FINISHED'}


_CHANNEL_ACTIONS = {
    'KEY': ('Key Selected', '为选定项设置关键帧', 'KEY_HLT'),
    'KEY_ALL': ('Key All Transform Channels', '为全部变换通道设帧', 'KEY_HLT'),
    'BREAKDOWN': ('Breakdown Selected', '为选定项设置受控关键点', 'KEYTYPE_BREAKDOWN_VEC'),
    'BREAKDOWN_ALL': ('Breakdown All Transforms', '为全部变换设置受控关键点', 'KEYTYPE_BREAKDOWN_VEC'),
    'MUTE': ('Mute Selected Channels', '禁用选定通道', 'MUTE_IPO_ON'),
    'MUTE_ALL': ('Mute All Transform Channels', '禁用全部变换通道', 'MUTE_IPO_ON'),
    'UNMUTE': ('Unmute Selected Channels', '取消禁用选定通道', 'MUTE_IPO_OFF'),
    'UNMUTE_ALL': ('Unmute All Transform Channels', '取消禁用全部变换通道', 'MUTE_IPO_OFF'),
    'PASTE': ('Paste Selected Attribute Values', '粘贴选定属性值', 'PASTEDOWN'),
    'DUPLICATE_VALUES': ('Copy Values to Other Selected Objects', '复制数值到其他所选物体', 'DUPLICATE'),
    'RESET': ('Reset Selected to Default', '重置所选通道为默认值', 'LOOP_BACK'),
    'LOCK': ('Lock Selected', '锁定所选通道', 'LOCKED'),
    'UNLOCK': ('Unlock Selected', '解锁所选通道', 'UNLOCKED'),
    'LOCK_HIDE': ('Lock and Hide Selected in This View', '锁定并在本视图隐藏选定通道', 'HIDE_ON'),
}


def _channel_targets(context):
    # The active row survives changes to the other selected targets. A pending write must not.
    # Only compute this when opening or executing a menu, never for the ordinary panel draw.
    from hashlib import sha256
    if context.mode == 'POSE':
        bones = context.selected_pose_bones_from_active_object or ()
        targets = (context.active_object.data.session_uid, sorted(b.name for b in bones))
    else:
        targets = sorted(o.session_uid for o in (context.selected_editable_objects or ()))
    return sha256(repr(targets).encode('utf-8')).hexdigest()


def _all_key_targets(context, targets):
    scene = context.scene
    return f'{targets}:{scene.frame_current}:{scene.frame_subframe}'


def _duplicate_values(context, mask):
    """Snapshot only the highlighted rows, with the active object excluded from writes."""
    from hashlib import sha256
    from math import isfinite
    from bpy_extras.anim_utils import AutoKeying

    if (not mask or context.mode != 'OBJECT' or context.screen.is_animation_playing or
            context.scene.is_nla_tweakmode or not context.scene.is_editable):
        return None
    stamp, choices = _channel_leads(context)
    if not stamp or set(choices) != set(context.selected_objects):
        return None
    if any(obj.library or obj.override_library or not obj.is_editable or
           (obj.animation_data and obj.animation_data.use_tweak_mode) for obj in choices):
        return None
    values = channel_actions.snapshot(choices[0], mask)
    if not values or not all(map(isfinite, values.values())):
        return None
    try:
        options = AutoKeying.autokeying_options(context)
    except RuntimeError:
        return None
    signature = (_all_key_targets(context, stamp), mask, tuple(values.items()),
                 tuple(obj.rotation_mode for obj in choices), None if options is None else sorted(options))
    return sha256(repr(signature).encode('utf8')).hexdigest(), choices[1:], values, options


class UI_OT_axismeld_channel_action(Operator):
    bl_idname = 'ui.axismeld_channel_action'
    bl_label = 'Edit Channels'
    bl_options = {'INTERNAL', 'UNDO'}
    display: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'SKIP_SAVE'})
    operation: StringProperty(options={'SKIP_SAVE'})
    targets: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    paste_row: IntProperty(default=-1, min=-1, max=9, options={'HIDDEN', 'SKIP_SAVE'})
    clipboard_stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    mask: IntProperty(min=0, max=1023, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        if properties.operation == 'LOCK_HIDE':
            return _t(context, 'Lock selected transform channels. Hide locked rows on the active item until unlocked '
                      'or the display filter changes. Existing keys and drivers stay intact',
                      '锁定所选项的变换通道。在活动项上隐藏已锁行，解锁或切换显示筛选可恢复。保留已有键和驱动')
        if properties.operation == 'DUPLICATE_VALUES':
            return _t(context, 'Copy highlighted transform values from the active object without copying connections. '
                      'Skip protected channels and respect Auto Keying. Keep the clipboard unchanged.',
                      '将活动物体高亮的变换值复制到其他所选物体，不复制连接。跳过受保护通道，遵循自动设帧，不改剪贴板。')
        if properties.operation == 'PASTE' and properties.paste_row >= 0:
            return _t(context, 'Paste matching values on this row or its selected rows. Use Edit for the full set',
                      '仅按名称粘贴至此行或此行所在的高亮行组。整批粘贴请用标题“编辑”菜单')
        if properties.operation in {'BREAKDOWN', 'BREAKDOWN_ALL'}:
            return _t(context, 'Set native Breakdown keys at this frame. Timing stays fixed when adjacent keys move',
                      '在当前帧设置 Blender 受控关键点。移动相邻键时，该点的时间保持不变')
        if properties.operation in channel_mute.COMMANDS:
            return _t(context, 'Toggle evaluation on eligible transform curves of the selection. '
                      'Skip shared actions, NLA, drivers and protected curves. Does not store a hold value',
                      '切换所选项变换曲线的求值。跳过共享动作、NLA、驱动和受保护曲线，不保存保持值')
        if properties.operation == 'KEY_ALL':
            if context.mode == 'POSE':
                return _t(context, 'Key location, rotation and scale of selected bones in the active armature. Skip protected channels',
                          '为活动骨架中所选骨骼的位置、旋转和缩放设帧，跳过受保护通道')
            return _t(context, 'Key location, rotation and scale of selected objects. Skip protected channels',
                      '为所选物体的位置、旋转和缩放设帧，跳过受保护通道')
        if context.mode == 'POSE':
            return _t(context, 'Apply to selected bones of the active armature', '应用到活动骨架中选中的骨骼')
        if properties.operation == 'PASTE':
            return _t(context, 'Paste matching channels to selected objects. Skip locks and drivers',
                      '按复制时的通道名粘贴到选中物体，跳过锁定和驱动的通道')
        return _t(context, 'Apply to selected editable objects', '应用到选中且可编辑的物体')

    def execute(self, context):
        from .space_axismeld_layout import _t
        if not self.token or self.token != _channel_token(context) or self.operation not in _CHANNEL_ACTIONS:
            return {'CANCELLED'}
        view = _channel_view(context, self.token)
        if self.display and self.display != repr(view):
            return {'CANCELLED'}
        if self.operation == 'DUPLICATE_VALUES':
            if self.display != repr(view) or self.mask != view[2]:
                return {'CANCELLED'}
            request = _duplicate_values(context, self.mask)
            if not request or self.targets != request[0]:
                return {'CANCELLED'}
            _, destinations, values, options = request
            scene = context.scene
            result = channel_actions.apply(destinations, 'PASTE', values, options=options,
                                           frame=scene.frame_current + scene.frame_subframe)
            return _channel_result(self, context, self.operation, result)
        if self.operation in channel_mute.COMMANDS:
            if self.display != repr(view) or self.mask & ~view[1]:
                return {'CANCELLED'}
            return channel_mute.execute(self, context, _target(context), _channel_targets(context))
        if self.operation in {'KEY_ALL', 'BREAKDOWN_ALL'}:
            if self.targets != _all_key_targets(context, _channel_targets(context)):
                return {'CANCELLED'}
            channels = ()  # Resolved per target, independently of the selected rows.
        else:
            # Legacy direct calls have no menu snapshot and operate on the current selection.
            if self.operation == 'BREAKDOWN':
                if self.targets != _all_key_targets(context, _channel_targets(context)):
                    return {'CANCELLED'}
            elif self.targets and self.targets != _channel_targets(context):
                return {'CANCELLED'}
            if self.operation != 'PASTE' and self.mask & ~view[1]:
                return {'CANCELLED'}
            if self.operation == 'PASTE':
                if self.clipboard_stamp and self.clipboard_stamp != _clipboard_stamp():
                    self.report({'WARNING'}, _t(context, 'Copied values changed. Reopen the menu',
                                                '复制的属性值已改变，请重新打开菜单'))
                    return {'CANCELLED'}
                channels = _paste_values(context, view, self.paste_row)
            else:
                channels = channel_actions.fields(_target(context), self.mask)
            if not channels:
                return {'CANCELLED'}
        if self.operation == 'LOCK_HIDE':
            if not self.targets or self.display != repr(view) or self.token in _scrub_preview:
                return {'CANCELLED'}
            target = _target(context)
            result = channel_actions.apply_selected(context, 'LOCK', channels)
            hide = self.mask & _hideable_locks(target, channel_actions.rows(target))
            if hide:
                mode, pinned, previous = _channel_filters.get(self.token, ('ALL', 0, 0))
                _set_filter(context, self.token, mode, pinned, view[2], view[3], hide_locked=previous | hide)
            return _channel_result(self, context, self.operation, result)
        result = channel_actions.apply_selected(context, self.operation, channels)
        return _channel_result(self, context, self.operation, result)


def _channel_result(operator, context, operation, result):
    from .space_axismeld_layout import _t
    if result is None:
        operator.report({'WARNING'}, _t(context, 'Active keying set prevents channel editing',
                                    '当前自动关键帧集不支持单独编辑通道'))
        return {'CANCELLED'}
    if result.skipped and context.mode == 'POSE' and operation == 'OFFSET':
        operator.report({'INFO'}, _t(
            context, 'Skipped {} channels (locked, driven, connected locations or incompatible animation)',
            '跳过 {} 个通道（锁定、受驱动、连接骨位置或动画不兼容）').format(result.skipped))
    elif result.skipped:
        operator.report({'INFO'}, _t(context, f'Skipped {result.skipped} protected or incompatible channels',
                                f'已跳过 {result.skipped} 个受保护或不兼容的通道'))
    if result.unkeyable:
        count = result.unkeyable
        operator.report({'WARNING'}, _t(context, f'Skipped {count} channels with samples or locked groups',
                                    f'已跳过 {count} 个通道，曲线已采样或目标组已锁定'))
    if result.shared_nla:
        count = result.shared_nla
        operator.report({'WARNING'}, _t(context, f'Skipped {count} channels sharing an action slot with an NLA strip',
                                    f'已跳过 {count} 个与 NLA 条带共用动作槽位的通道'))
    if result.shared_constraint:
        count = result.shared_constraint
        operator.report({'WARNING'}, _t(context, f'Skipped {count} channels sharing an action slot with a constraint',
                                    f'已跳过 {count} 个与约束共用动作槽位的通道'))
    if result.unsupported_locks:
        operator.report({'WARNING'}, _t(context, 'Skipped individual rotation locks where 4D locking is off',
                                    '已跳过未启用 4D 锁定的旋转分量'))
    if result.grouped_rotation:
        operator.report({'WARNING'}, _t(context, 'NLA blending requires all four editable quaternion channels',
                                    'NLA 混合设帧需要同时选择四个可编辑的四元数分量'))
    if result.untagged_keys:
        count = result.untagged_keys
        operator.report({'WARNING'}, _t(context, f'Updated {count} keys without changing their key type',
                                    f'已更新 {count} 个键值，未能更改关键帧类型'))
    if result.failed_keys:
        count = result.failed_keys
        if operation in {'KEY', 'KEY_ALL', 'BREAKDOWN', 'BREAKDOWN_ALL'}:
            message = _t(context, f'No key inserted for {count} channels', f'{count} 个通道未插入关键帧')
        else:
            message = _t(context, f'Values changed without automatic keys on {count} channels',
                         f'{count} 个通道的值已更改，但未自动插入关键帧')
        operator.report({'WARNING'}, message)
    return {'FINISHED'} if result.changed else {'CANCELLED'}


def _scrub_binding(context):
    if context.mode == 'POSE':
        bones = context.selected_pose_bones_from_active_object or ()
        return (context.active_object.data.session_uid,
                tuple(sorted((b.name, b.as_pointer(), b.bone.as_pointer(), b.rotation_mode) for b in bones)))
    return _channel_targets(context)


def _scrub_source(context):
    if ((context.mode not in {'OBJECT', 'POSE'} and context.mode not in channel_actions.COMPONENT_MODES) or
            not context.area or context.area.type != 'VIEW_3D' or
            not context.region or context.region.type != 'WINDOW' or
            context.window_manager.keyconfigs.active.name != 'AxisMeld_Maya_2026' or
            not context.scene.is_editable or context.screen.is_animation_playing or
            context.area.axismeld_channel_detached or _current(channel_host.channel_area(context)) != _CHANNEL):
        return ''
    from .space_axismeld_channel_controls import settings
    if settings(context).mode == 'OFF':
        return ''
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    if not tool or tool.idname not in {'builtin.select', 'builtin.select_box',
                                      'builtin.select_circle', 'builtin.select_lasso'}:
        return ''
    token = _channel_token(context, transform=True)
    if token not in _scrub_targets:
        return ''
    if token in _channel_filters and _channel_selection[token][0] != _channel_view(context, token)[2]:
        return ''
    return token


def _scrub_snapshot(context, token, mask, fields):
    if (_scrub_source(context) != token or _channel_selection[token][0] != mask or
            _scrub_targets[token] != _scrub_binding(context)):
        return None
    values = {}
    if channel_actions.apply_selected(context, 'OFFSET', fields, preview=values) is None or not values:
        return None
    if context.mode == 'POSE':
        # Include the actual keying options and destination, including frame remapping.
        from bpy_extras.anim_utils import AutoKeying
        data = context.active_object.animation_data
        action = data.action if data else None
        pose = (context.scene.frame_current_final, frozenset(AutoKeying.autokeying_options(context) or ()),
                action.session_uid if action else 0, data.action_slot_handle if data else 0)
    else:
        pose = ()
    scene = context.scene
    units = scene.unit_settings
    return (values, scene.frame_current, scene.frame_subframe, scene.tool_settings.use_keyframe_insert_auto,
            units.system, units.scale_length, units.system_rotation, pose)


def _scrub_number(units, path, value, precision=4):
    if path == 'location' and units.system != 'NONE':
        return bpy.utils.units.to_string(units.system, 'LENGTH', value * units.scale_length, precision=precision)
    if path == 'rotation_euler':
        from math import degrees
        return (f'{degrees(value):.{precision}g}°' if units.system_rotation == 'DEGREES'
                else f'{value:.{precision}g} rad')
    return f'{value:.{precision}g}'


class ANIM_OT_axismeld_channel_scrub(Operator):
    """Preview selected channel offsets in their rows and write only on middle release"""
    bl_idname = 'anim.axismeld_channel_scrub'
    bl_label = 'Adjust Selected Channels'
    bl_options = {'INTERNAL', 'BLOCKING', 'UNDO'}

    axis_slot: IntProperty(default=-1, min=-1, max=8, options={'HIDDEN', 'SKIP_SAVE'})
    axis_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(_scrub_source(context))

    def invoke(self, context, event):
        from . import space_axismeld_channel_controls as controls
        self._axis = None
        self._prefs = controls.settings(context)
        if event.alt or event.oskey:
            return {'PASS_THROUGH'}
        if self.axis_slot >= 0:
            if context.mode != 'OBJECT' or event.type != 'LEFTMOUSE' or event.value not in {'PRESS', 'CLICK_DRAG'}:
                return {'PASS_THROUGH'}
            point = ((event.mouse_prev_press_x, event.mouse_prev_press_y)
                     if event.value == 'CLICK_DRAG' else (event.mouse_x, event.mouse_y))
            axis = controls.begin(context, self.axis_slot, self.axis_source, point)
            if not axis:
                return {'CANCELLED'}
            field, self._axis = axis
        elif (event.type != 'MIDDLEMOUSE' or event.value != 'CLICK_DRAG' or event.ctrl or event.shift or
              abs(event.mouse_x - event.mouse_prev_press_x) <= abs(event.mouse_y - event.mouse_prev_press_y)):
            return {'PASS_THROUGH'}
        self._token = _scrub_source(context)
        if not self._token or self._token in _scrub_preview:
            return {'PASS_THROUGH'}
        self._mask = _channel_selection[self._token][0]
        self._fields = (field,) if self._axis else channel_actions.fields(_target(context), self._mask)
        if any(path not in {'location', 'rotation_euler', 'scale'} for path, _ in self._fields):
            return {'PASS_THROUGH'}
        self._start = _scrub_snapshot(context, self._token, self._mask, self._fields)
        if self._start is None:
            if context.mode == 'POSE' and _scrub_targets[self._token] == _scrub_binding(context):
                from .space_axismeld_layout import _t
                self.report({'INFO'}, _t(
                    context, 'No editable channels. Check locks, drivers, connected bone locations and keying settings.',
                    '没有可调通道，请查看锁定、驱动、连接骨位置或关键帧设置。'))
            return {'PASS_THROUGH'}
        if context.mode == 'OBJECT':
            controls.preview.start(context, self._token, self._start[0])
        self._last = event.mouse_prev_press_x
        self._ticks = 0
        self._scale = context.preferences.system.ui_scale
        self._move(context, event)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _move(self, context, event):
        from math import radians
        from .space_axismeld_layout import _t
        # Integrate each segment separately so releasing a modifier never jumps the preview.
        speed = (1 if event.ctrl else 10) if event.shift else (1000 if event.ctrl else 100)
        if self._axis:
            self._ticks += self._axis.advance((event.mouse_x, event.mouse_y)) * speed
            step = self._ticks / 100
        else:
            from .space_axismeld_channel_controls import response
            self._ticks += (event.mouse_x - self._last) * speed
            self._last = event.mouse_x
            step = response(self._ticks / (10000 * self._scale), self._prefs)
        units = context.scene.unit_settings
        uid = context.active_object.session_uid
        if context.mode == 'POSE':
            uid = (uid, context.active_pose_bone.name)
        self._offsets = {}
        precision = 4 if self._axis else self._prefs.precision
        labels = {}
        for path, index in self._fields:
            delta = radians(step * 10) if path == 'rotation_euler' else step
            self._offsets[path, index] = delta
            value = self._start[0].get((uid, path, index))
            if value is None:
                labels[path, index] = _t(context, 'Skipped', '已跳过')
            else:
                sign = ' + ' if delta >= 0 else ' − '
                labels[path, index] = (_scrub_number(units, path, value, precision) + sign +
                                       _scrub_number(units, path, abs(delta), precision))
        from . import space_axismeld_channel_preview as preview
        preview.update(self._token, self._offsets)
        _scrub_preview[self._token] = labels
        context.area.tag_redraw()

    def cancel(self, context):
        from . import space_axismeld_channel_preview as preview
        preview.remove(self._token)
        _scrub_preview.pop(self._token, None)
        if context.area:
            context.area.tag_redraw()

    def modal(self, context, event):
        from .space_axismeld_channel_controls import settings
        if (event.type in {'ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'} or event.alt or event.oskey or
                _scrub_source(context) != self._token or settings(context) != self._prefs):
            self.cancel(context)
            return {'CANCELLED'}
        release = event.type == ('LEFTMOUSE' if self._axis else 'MIDDLEMOUSE') and event.value == 'RELEASE'
        if event.type == 'MOUSEMOVE' or release:
            self._move(context, event)
        if not release:
            return {'RUNNING_MODAL'}
        self.cancel(context)
        if (not self._ticks or
                _scrub_snapshot(context, self._token, self._mask, self._fields) != self._start):
            return {'CANCELLED'}
        from math import isfinite
        for (_, path, index), base in self._start[0].items():
            result = base + self._offsets[path, index]
            prop = _target(context).bl_rna.properties[path]
            if not isfinite(result) or not prop.hard_min <= result <= prop.hard_max:
                return {'CANCELLED'}
        result = channel_actions.apply_selected(context, 'OFFSET', self._offsets)
        if context.mode == 'OBJECT' and result is not None and result.changed:
            channel_values.forget(context)
        return _channel_result(self, context, 'OFFSET', result)


def _channel_leads(context, attribute_page=''):
    """Compute only for Object menu open/commit. Blender exposes Base order, not click order."""
    from hashlib import sha256
    if context.mode != 'OBJECT' or not context.window or context.window.view_layer != context.view_layer:
        return '', ()
    token = _channel_token(context)
    active = context.view_layer.objects.active
    if (not token or active != context.active_object or context.window.screen != context.screen or
            context.window.scene != context.scene or context.space_data != context.area.spaces.active):
        return '', ()
    if attribute_page and (_current(context.area) != _ATTRIBUTE or
                           _attribute_page(context, _attribute_pages(context)) != attribute_page):
        return '', ()
    editable = context.selected_editable_objects or ()
    if len(editable) < 2:
        return '', ()
    selectable = set(context.selectable_objects or ())
    choices = [o for o in editable if o in selectable and o.mode == 'OBJECT']
    if active not in choices or len(choices) < 2:
        return '', ()
    choices.remove(active)
    choices.insert(0, active)
    source = (token, context.workspace.session_uid, context.space_data.as_pointer(), attribute_page,
              _channel_view(context, token), tuple(o.session_uid for o in context.selected_objects),
              tuple((o.session_uid, o.name_full) for o in choices))
    return sha256(repr(source).encode('utf8')).hexdigest(), choices


_lead_searches = {}


class UI_OT_axismeld_channel_lead(Operator):
    bl_idname = 'ui.axismeld_channel_lead'
    bl_label = 'Switch Active Object'
    bl_options = {'INTERNAL', 'UNDO'}
    bl_property = 'choice'

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    attribute_page: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice: bpy.props.EnumProperty(items=popup_choices.items('choice'), options={'SKIP_SAVE'},
                                  translation_context='AXISMELD_CHANNEL_OBJECT_NAME')

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context, 'Change the active object without changing the selection',
                  '切换活动物体，保留当前多选')

    def invoke(self, context, event):
        if self.target_uid:
            return self.execute(context)
        stamp, choices = _channel_leads(context, self.attribute_page)
        if not stamp or self.source != stamp:
            return {'CANCELLED'}
        popup_choices.bind(self, choice=[
            (str(obj.session_uid), obj.name_full, '', 'OBJECT_DATA', i)
            for i, obj in enumerate(choices) if i])
        # Native enum search copies the properties, not the Python operator instance.
        window = context.window.as_pointer()
        _lead_searches.pop(window, None)
        if len(_lead_searches) >= 4:
            del _lead_searches[next(iter(_lead_searches))]
        _lead_searches[window] = self.choice_request, stamp, self._popup_choices
        context.window_manager.invoke_search_popup(self)
        return {'INTERFACE'}

    def execute(self, context):
        stamp, choices = _channel_leads(context, self.attribute_page)
        if not stamp or self.source != stamp:
            return {'CANCELLED'}
        uid = self.target_uid
        if not uid:
            window = context.window.as_pointer()
            entry = _lead_searches.get(window)
            if (not entry or entry[:2] != (self.choice_request, stamp) or
                    not self.properties.is_property_set('choice')):
                return {'CANCELLED'}
            uid = self.choice
            del _lead_searches[window]
        target = next((obj for obj in choices if str(obj.session_uid) == uid), None)
        if not target or target == choices[0] or not target.select_get(view_layer=context.view_layer):
            return {'CANCELLED'}
        old = _channel_token(context)
        context.view_layer.objects.active = target
        if context.view_layer.objects.active != target:
            return {'CANCELLED'}
        if self.attribute_page:
            # _attribute_page falls back to the target's default for an unavailable tab.
            _remember_attribute_page(context, target, self.attribute_page)
        _scrub_targets.pop(old, None)
        _scrub_targets.pop(_channel_token(context), None)
        context.area.tag_redraw()
        return {'FINISHED'}


def _channel_lead_menu(layout, context, attribute_page=''):
    from .space_axismeld_layout import _t
    stamp, choices = _channel_leads(context, attribute_page)
    if not stamp:
        return
    layout.separator()
    layout.label(text=_t(context, 'Active Object · Keep Selection', '活动物体 · 保留多选'), translate=False)
    from .space_axismeld_channel_controls import display_name, settings
    labels = {}
    if not attribute_page and not settings(context).show_namespace:
        from collections import Counter
        short = [display_name(context, obj.name_full) for obj in choices]
        counts = Counter(short)
        labels = {obj: label for obj, label in zip(choices, short) if counts[label] == 1}
    layout.label(text=labels.get(choices[0], choices[0].name_full), icon='CHECKMARK', translate=False)
    if len(choices) > 10:
        text = _t(context, 'Search All Eligible Objects', '搜索全部可切换物体')
        op = layout.operator('ui.axismeld_channel_lead', text=f'{text} ({len(choices) - 1})',
                             icon='VIEWZOOM', translate=False)
        op.source, op.attribute_page = stamp, attribute_page
    for obj in choices[1:10]:
        op = layout.operator('ui.axismeld_channel_lead', text=labels.get(obj, obj.name_full),
                             icon='OBJECT_DATA', translate=False)
        op.source, op.target_uid = stamp, str(obj.session_uid)
        op.attribute_page = attribute_page


def _channel_menu(layout, context, clicked=None, *, section='ALL'):
    from .space_axismeld_layout import _t
    token = _channel_token(context)
    if not token:
        return
    targets = _channel_targets(context)
    view = _channel_view(context, token)
    mode, shown, selected, _ = view
    if section != 'ALL' and (token != getattr(context, 'axismeld_group_source', None) or
                             repr(view) != getattr(context, 'axismeld_channel_view', None)):
        return
    if clicked is not None and (not shown & (1 << clicked) or
                                getattr(context, 'axismeld_channel_token', token) != token or
                                getattr(context, 'axismeld_channel_view', repr(view)) != repr(view)):
        return
    mask = selected
    if clicked is not None and not selected & (1 << clicked):
        mask = 1 << clicked
    paste_row = -1 if clicked is None else clicked
    values = _paste_values(context, view, paste_row)
    layout.operator_context = 'INVOKE_REGION_WIN'
    animation = ('KEY', 'KEY_ALL', 'BREAKDOWN', 'BREAKDOWN_ALL', *channel_mute.COMMANDS)
    mute_targets = (channel_mute.plans(context, _target(context), mask, targets)
                    if section in {'ALL', 'CHANNELS'} else {})
    actions = {
        'ALL': (*animation, 'COPY', 'PASTE', 'PATHS', 'RESET', 'LOCK', 'UNLOCK', 'LOCK_HIDE'),
        'CHANNELS': animation,
        'EDIT': ('COPY', 'PASTE', 'PATHS', 'RESET', 'LOCK', 'UNLOCK', 'LOCK_HIDE'),
        'OBJECT': ('KEY_ALL',),
    }[section]
    for action in actions:
        if action in {'LOCK', 'MUTE'} or (action == 'COPY' and section == 'ALL'):
            layout.separator()
        row = layout.row()
        if action in channel_mute.COMMANDS:
            row.enabled = action in mute_targets
        elif action == 'LOCK_HIDE':
            row.enabled = bool(mask) and token not in _scrub_preview
        else:
            row.enabled = action in {'KEY_ALL', 'BREAKDOWN_ALL'} or bool(values if action == 'PASTE' else mask)
        if action == 'PATHS':
            op = row.operator('ui.axismeld_copy_channel_paths', icon='RNA', translate=False,
                              text=_t(context, 'Copy Channel Paths (Shift for Full)', '复制通道路径（Shift 完整）'))
            op.source = _path_source(context, targets)
            op.clicked = paste_row
        elif action == 'COPY':
            op = row.operator('ui.axismeld_copy_channels', icon='COPYDOWN', translate=False,
                              text=_t(context, 'Copy Selected Attribute Values', '复制选定属性值'))
        else:
            en, zh, icon = _CHANNEL_ACTIONS[action]
            if mode != 'ALL' and action.endswith('_ALL'):
                en += ' (Including Hidden Rows)'
                zh += '（含隐藏行）'
            if action in mute_targets:
                count = len(mute_targets[action][1])
                en += f' ({count})'
                zh += f'（{count}）'
            if action == 'PASTE':
                if clicked is not None:
                    if mask.bit_count() == 1:
                        en, zh = 'Paste to This Row', '粘贴至此行'
                    else:
                        en, zh = 'Paste to Highlighted Rows', '粘贴至高亮行'
                    en += f' ({len(values)} matching)'
                    zh += f'（匹配 {len(values)} 项）'
                elif mode != 'ALL':
                    en, zh = 'Paste into Visible Channels', '粘贴至可见通道'
            op = row.operator('ui.axismeld_channel_action', text=_t(context, en, zh), icon=icon, translate=False)
            op.operation = action
            if action == 'PASTE':
                op.paste_row = paste_row
                op.clipboard_stamp = _clipboard_stamp()
            if action in channel_mute.COMMANDS:
                op.targets = mute_targets[action][0] if action in mute_targets else ''
            else:
                stamp_time = action in {'KEY_ALL', 'BREAKDOWN', 'BREAKDOWN_ALL'}
                op.targets = _all_key_targets(context, targets) if stamp_time else targets
        op.token, op.mask, op.display = token, mask, repr(view)
    if clicked is not None and context.mode == 'OBJECT':
        from axismeld import transform_options
        source = transform_options.channel_source(context)
        row = layout.row()
        row.enabled = bool(source)
        row.context_string_set('axismeld_freeze_source', source)
        row.menu('VIEW3D_MT_axismeld_channel_freeze', translate=False,
                 text=_t(context, 'Freeze Transformations (Selected Meshes)', '冻结变换（所选网格）'))
    if section in {'ALL', 'CHANNELS'}:
        channel_keys.draw(layout, context, mask)
        from axismeld import connection_editor
        connection_editor.draw_break(layout, context, token, view, mask)
    if section == 'CHANNELS':
        layout.separator()
        channel_sync.draw(layout, context, token)
    if section == 'EDIT':
        layout.separator()
        layout.menu('VIEW3D_MT_axismeld_channel_names', text=_t(context, 'Channel Names', '通道名称'), translate=False)
        channel_attributes.draw_edit(layout, context)
        if context.mode == 'OBJECT':
            request = _duplicate_values(context, selected)
            en, zh, icon = _CHANNEL_ACTIONS['DUPLICATE_VALUES']
            row = layout.row()
            row.enabled = bool(request)
            op = row.operator('ui.axismeld_channel_action', text=_t(context, en, zh), icon=icon, translate=False)
            op.operation, op.token, op.display = 'DUPLICATE_VALUES', token, repr(view)
            op.mask, op.targets = selected, request[0] if request else ''
        channel_editors.draw(layout, context, token, view)
        return
    target = _target(context)
    if section in {'ALL', 'OBJECT'} and target.rotation_mode in {'QUATERNION', 'AXIS_ANGLE'}:
        label = (_t(context, '4D Rotation Locks (Active Bone)', '4D 旋转锁定（活动骨骼）')
                 if context.mode == 'POSE' else
                 _t(context, '4D Rotation Locks (Active Object)', '4D 旋转锁定（活动物体）'))
        layout.prop(target, 'lock_rotations_4d', translate=False, text=label)
    if section == 'OBJECT':
        _channel_lead_menu(layout, context)
        if context.mode == 'OBJECT' and channel_host.is_common(context.area):
            layout.separator()
            layout.menu('VIEW3D_MT_axismeld_transform_drivers', icon='DRIVER',
                        text=_t(context, 'Transform Drivers', '变换驱动'), translate=False)
        return
    layout.separator()
    if section == 'ALL':
        filters = layout.row()
        filters.context_string_set('axismeld_group_source', token)
        filters.context_string_set('axismeld_channel_view', repr(view))
        filters.menu('VIEW3D_MT_axismeld_channel_filter', icon='FILTER',
                     text=_t(context, 'Show Transform Channels', '显示变换通道'), translate=False)
    groups = layout.row()
    groups.context_string_set('axismeld_channel_view', repr(view))
    groups.context_string_set('axismeld_group_source', token)
    groups.context_string_set('axismeld_group_mask', str(selected))
    groups.menu('VIEW3D_MT_axismeld_channel_groups', text=_t(context, 'Select Transform Channels', '选择变换通道'),
                translate=False)
    for index, en, zh in ((-1, 'Select All Channels', '选择全部通道'), (-2, 'Clear Channel Selection', '清除通道选择')):
        row = layout.row()
        row.enabled = bool(shown) if index == -1 else bool(selected)
        if mode != 'ALL' and index == -1:
            en, zh = 'Select Visible Channels', '选择可见通道'
        op = row.operator('ui.axismeld_select_channel', text=_t(context, en, zh), translate=False)
        op.token, op.row, op.display = token, index, repr(view)


class VIEW3D_MT_axismeld_channel_freeze(Menu):
    bl_label = 'Freeze Transformations'

    def draw(self, context):
        from axismeld import transform_options
        from .space_axismeld_layout import _t

        source = getattr(context, 'axismeld_freeze_source', '')
        if not source or source != transform_options.channel_source(context):
            return
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        for en, zh, flags in (('Translation…', '平移…', (True, False, False)),
                              ('Rotation…', '旋转…', (False, True, False)),
                              ('Scale…', '缩放…', (False, False, True)),
                              ('All…', '全部…', (True, True, True))):
            op = layout.operator('transform.axismeld_transform_options', text=_t(context, en, zh), translate=False)
            op.channel_source = source
            op.freeze = True
            op.location, op.rotation, op.scale = flags


class VIEW3D_MT_axismeld_channel_groups(Menu):
    bl_label = 'Select Transform Channels'

    def draw(self, context):
        from .space_axismeld_layout import _t
        token = _channel_token(context)
        if not token or token != getattr(context, 'axismeld_group_source', None):
            return
        view = _channel_view(context, token)
        _, shown, mask, _ = view
        if (str(mask) != getattr(context, 'axismeld_group_mask', None) or
                repr(view) != getattr(context, 'axismeld_channel_view', None)):
            return
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        for group, en, zh, bits in _channel_groups(_target(context), mask, shown):
            if group in {'AXIS_X', 'INVERT'}:
                layout.separator()
            row = layout.row()
            row.enabled = bits != mask and (bool(bits) or group == 'INVERT')
            op = row.operator('ui.axismeld_select_channel', text=_t(context, en, zh), translate=False)
            op.token, op.row, op.group, op.expected_mask = token, -3, group, mask
            op.display = repr(view)


class VIEW3D_MT_axismeld_channel_actions(Menu):
    bl_label = 'Edit Channels'

    def draw(self, context):
        _channel_menu(self.layout, context)


def _channel_context(self, context):
    point_page = getattr(context, 'axismeld_point_page', '')
    if point_page:
        button = getattr(context, 'button_operator', None)
        if button and getattr(button, 'source', '') == point_page:
            point_clipboard.draw(self.layout, context, button)
        return
    channel_input = getattr(context, 'axismeld_input_menu', '')
    if channel_input:
        button = getattr(context, 'button_operator', None)
        obj = _target(context)
        if (obj and obj == context.active_object and _current(context.area) == _CHANNEL and
                button and button.bl_rna.identifier == 'UI_OT_axismeld_channel_input' and
                0 <= button.index < len(obj.modifiers) and not context.area.axismeld_attribute_detached and
                not context.area.axismeld_channel_detached):
            mod = obj.modifiers[button.index]
            if channel_input == button.token == _input_token(context, obj, button.index, mod):
                from .space_axismeld_layout import _t
                row = self.layout.row()
                row.operator_context = 'EXEC_DEFAULT'
                op = row.operator('ui.axismeld_attribute_tab', icon='MODIFIER', translate=False,
                                  text=_t(context, 'Show in Attribute Editor', '在属性编辑器中显示'))
                op.token, op.page, op.input_source = _attribute_token(context), attribute_tabs.key(mod), channel_input
        return
    page = getattr(context, 'axismeld_attribute_current_page', '')
    if page and _target(context) is not None:
        button = getattr(context, 'button_operator', None)
        if button is not None and (button.bl_rna.identifier != 'UI_OT_axismeld_attribute_tab' or
                                   button.token != _attribute_token(context)):
            return
        pages = _attribute_pages(context)
        if (_current(context.area) != _ATTRIBUTE or page != _attribute_page(context, pages) or
                (button and button.revision != attribute_tabs.signature(context, context.active_object))):
            return
        attribute_tabs.draw_list(self.layout.column(), context, pages, page, _attribute_token(context))
        if not _channel_token(context):
            return
        column = self.layout.column()
        column.operator_context = 'INVOKE_REGION_WIN'
        _channel_lead_menu(column, context, page)
        if button is not None:
            _draw_attribute_pin(column, context, page, button.page)
        return
    if getattr(context, 'axismeld_control_action', None):
        from .space_axismeld_channel_controls import draw_button_menu
        draw_button_menu(self.layout, context)
        return
    row = getattr(context, 'axismeld_channel_row', None)
    if isinstance(row, str) and len(row) == 1 and row in '0123456789':
        self.layout.separator()
        _channel_menu(self.layout, context, int(row))


class VIEW3D_MT_axismeld_channel_select(Menu):
    bl_label = 'Channels'

    def draw(self, context):
        _channel_menu(self.layout, context, section='CHANNELS')


class VIEW3D_MT_axismeld_channel_edit(Menu):
    bl_label = 'Edit'

    def draw(self, context):
        if not _empty_display_menu(self.layout, context, 'EDIT'):
            _channel_menu(self.layout, context, section='EDIT')
            point_clipboard.draw(self.layout, context)


class VIEW3D_MT_axismeld_channel_object(Menu):
    bl_label = 'Object'

    def draw(self, context):
        _channel_menu(self.layout, context, section='OBJECT')


_CHANNEL_MENUS = (
    ('VIEW3D_MT_axismeld_channel_select', 'Channels', '通道'),
    ('VIEW3D_MT_axismeld_channel_edit', 'Edit', '编辑'),
    ('VIEW3D_MT_axismeld_channel_object', 'Object', '对象'),
    ('VIEW3D_MT_axismeld_channel_filter', 'Show', '显示'),
)


def _channel_titles(layout, context, token, view, *, compact=False, details=True):
    from .space_axismeld_layout import _t
    mode, _, selected, _ = view
    layout.context_string_set('axismeld_group_source', token)
    layout.context_string_set('axismeld_channel_view', repr(view))
    empty = ''
    if not token:
        from .space_axismeld_channel_controls import empty_display_source
        empty = empty_display_source(context)
        if empty:
            layout.context_string_set('axismeld_empty_display', empty)
        else:
            layout.enabled = False
    if compact:
        layout.menu('VIEW3D_MT_axismeld_channel_bar', text=_t(context, 'Channels', '通道'),
                    icon='FILTER' if mode != 'ALL' else 'NONE', translate=False)
        return
    for menu, en, zh in _CHANNEL_MENUS:
        label = _t(context, en, zh)
        if details and en == 'Edit' and selected:
            label += f' ({selected.bit_count()})'
        icon = 'FILTER' if en == 'Show' and mode != 'ALL' else 'NONE'
        cell = layout
        if empty and en not in {'Edit', 'Show'}:
            cell = layout.row(align=True)
            cell.enabled = False
        cell.menu(menu, text=label, icon=icon, translate=False)


class VIEW3D_MT_axismeld_channel_bar(Menu):
    bl_label = 'Channels'

    def draw(self, context):
        if _empty_display_menu(self.layout, context, 'BOTH'):
            return
        token = _channel_token(context)
        if not token or token != getattr(context, 'axismeld_group_source', None):
            return
        view = _channel_view(context, token)
        if repr(view) == getattr(context, 'axismeld_channel_view', None):
            _channel_titles(self.layout, context, token, view)


class VIEW3D_PT_axismeld_channel_bar(_ChannelSidebar, Panel):
    bl_category = _CHANNEL
    bl_label = 'Channels'
    bl_options = {'HIDE_HEADER'}

    def draw(self, context):
        token = _channel_token(context)
        view = _channel_view(context, token) if token else ('ALL', 0, 0, -1)
        width = context.region.width / context.preferences.system.ui_scale
        prefs = context.preferences.view
        minimum = 184 if prefs.use_translate_interface and prefs.language.startswith('zh') else 230
        from .space_axismeld_channel_controls import draw as draw_controls
        column = self.layout.column(align=True)
        column.context_string_set('axismeld_sidebar', _CHANNEL)
        draw_controls(column, context)
        row = column.row(align=True)
        _channel_titles(row, context, token, view, compact=width < minimum, details=width >= minimum + 40)


def _channel_hint(layout, context):
    from .space_axismeld_layout import _t
    width = context.region.width / context.preferences.system.ui_scale
    if width < 182:
        lines = _t(context, ('Select an object', 'or bone to edit', 'channels and', 'set keys.'),
                   ('选择物体或骨骼', '即可编辑通道', '并设置关键帧。'))
    else:
        lines = _t(context, ('Select an object or bone', 'to edit channels and', 'set keyframes.'),
                   ('选择场景中的物体或骨骼，', '即可查看和编辑通道，', '并设置关键帧。'))
    hint = layout.column(align=True)
    hint.context_string_set('axismeld_empty_channels', '1')
    for text in lines:
        line = hint.row(align=True)
        line.alignment = 'CENTER'
        line.label(text=text, translate=False)


class VIEW3D_PT_axismeld_channels(_ChannelSidebar, Panel):
    bl_category = _CHANNEL
    bl_label = 'Channels'
    bl_options = {'HIDE_HEADER'}

    def draw(self, context):
        layout = self.layout
        layout.context_string_set('axismeld_sidebar', _CHANNEL)
        target = _target(context)
        token = _channel_token(context, transform=True) if target is not None else ''
        # A component-mode label group does not grant access to object-only operations.
        object_token = token if context.mode in {'OBJECT', 'POSE'} else ''
        reveal = channel_links.take_reveal(context, object_token)
        if target is None:
            channel_values.forget(context)
            _channel_hint(layout, context)
            return
        if reveal is not None:
            layout.context_string_set('axismeld_reveal_channel', str(reveal))
        view = _channel_view(context, token) if token else None
        value_mask, _, value_stamp = channel_values.snapshot(context, token, view)
        heading = layout.row(align=True) if value_mask else layout
        if token in _scrub_preview:
            from .space_axismeld_channel_preview import counts
            if (numbers := counts(token)) is not None:
                heading = layout.row(align=True)
                heading.label(text=f'{numbers[0]}/{numbers[1]}', icon='SHADING_WIRE', translate=False)
        from .space_axismeld_channel_controls import display_name
        if display_name(context, target.name) != target.name:
            heading = heading.row(align=True)
            heading.context_string_set('axismeld_channel_short_name', target.name)
        heading.prop(target, 'name', text='', icon='BONE_DATA' if target != context.active_object else 'OBJECT_DATA')
        channel_values.heading(heading, value_mask, value_stamp)
        if context.mode in channel_actions.COMPONENT_MODES:
            # Child rows share the layout root. Point commands use EXEC, but
            # label selection and the editor link still need the mouse event.
            if context.mode != 'EDIT_MESH' or not channel_host.is_common(context.area):
                previous = layout.operator_context
                try:
                    channel_points.draw(layout, context)
                finally:
                    layout.operator_context = previous
            op = layout.operator('screen.axismeld_dock_page', text='Component Transform', icon='EDITMODE_HLT')
            with channel_host.source_view(context) as source:
                op.page, op.token = 'Item', menubar_runtime.source_token(context) if source else ''
        if context.mode == 'EDIT_ARMATURE':
            layout.use_property_split = True
            for prop in ('head', 'tail', 'roll'):
                layout.prop(target, prop)
            return
        rotation = channel_actions.rotation_path(target)
        if token:
            _, shown, mask, _ = view
            if not shown:
                from .space_axismeld_layout import _t
                _filter_button(layout, token, view, 'ALL', _t(
                    context, 'No Matches · Show All Channels', '无匹配项 · 显示全部通道'), 'FILTER')
        prefs = context.preferences.view
        chinese = prefs.use_translate_interface and prefs.language.startswith('zh')
        common = channel_host.is_common(context.area)
        width = context.region.width / context.preferences.system.ui_scale
        compact = not common and width < (208 if chinese else 268)
        from .space_axismeld_channel_controls import row_label, settings
        names = settings(context).names if token else 'AUTO'
        number = 0
        col = layout.column(align=True)
        col.use_property_split = True
        if common:
            # Leave a line under Shape without moving the user's panel split.
            col.scale_y = .85
        for name, prop, locks in (('Translate', 'location', 'lock_location'),
                                  ('Rotate', rotation, 'lock_rotation'),
                                  ('Scale', 'scale', 'lock_scale')):
            axes = {'rotation_quaternion': 'WXYZ', 'rotation_axis_angle': 'AXYZ'}.get(prop, 'XYZ')
            for index, axis in enumerate(axes):
                if token and not shown & (1 << number):
                    number += 1
                    continue
                row = col.row(align=True)
                if token:
                    row.use_property_split = False
                    row.use_property_decorate = False
                    short = names == 'SHORT' or (names == 'AUTO' and compact)
                    factor = .34 if short else .40
                    if common and names == 'AUTO' and not chinese:
                        # Reserve room for Translate X after panel padding and the lock.
                        factor = min(.54, max(.40, 92 / max(1, width - 34)))
                    split = row.split(factor=factor, align=True)
                    label = split.row(align=True)
                    label.context_string_set('axismeld_channel_row', str(number))
                    label.context_string_set('axismeld_channel_view', repr(view))
                    label.context_string_set('axismeld_channel_token', token)
                    selected = bool(mask & (1 << number))
                    title, translated = row_label(names, name, axis, compact)
                    op = label.operator('ui.axismeld_select_channel', text=title, text_ctxt='AxisMeld',
                                        translate=translated, emboss=selected, depress=selected)
                    if not translated or compact:
                        op.full_label = name + ' ' + axis
                    op.token, op.row, op.display = token, number, repr(view)
                    op.expected_mask = mask
                    value = split.row(align=True)
                    value.context_string_set('axismeld_channel', prop)
                    if context.mode != 'POSE':
                        channel_values.mark(value, number, value_mask, value_stamp, mask,
                                            selectable=context.mode == 'OBJECT')
                    else:
                        value.context_string_set('axismeld_pose_input', token)
                    preview = _scrub_preview.get(token, {}).get((prop, index))
                    if preview is None:
                        value.prop(target, prop, index=index, text='')
                        value.prop_decorator(target, prop, index=index)
                    else:
                        value.label(text=preview, translate=False)
                        value.label(text='', icon='BLANK1')
                    number += 1
                else:
                    row.prop(target, prop, index=index, text=name[0] + axis if compact else name + ' ' + axis,
                             text_ctxt='AxisMeld', translate=not compact)
                lock = row.row(align=True)
                lock.use_property_decorate = False
                if len(axes) == 4 and index == 0:
                    lock.prop(target, 'lock_rotation_w', text='', emboss=False)
                else:
                    lock.prop(target, locks, index='XYZ'.index(axis), text='', emboss=False)
        if object_token:
            channel_attributes.draw(layout, context, target, object_token)
        if target == context.active_object:
            common = channel_host.is_common(context.area)
            if target.data is not None:
                _channel_shape(layout, context, target, include_blends=common)
            if common:
                if target.select_get(view_layer=context.view_layer):
                    _channel_membership(layout, context, target)
            else:
                channel_blends.draw(layout, context, target)
                _channel_inputs(layout, context, target)
                channel_links.draw(layout, context, object_token)


# One open input per view, with no persistent RNA references or modifier activation.
_input_rows = {}


def _input_token(context, obj, index, modifier):
    return repr((_attribute_token(context), context.scene.session_uid, context.view_layer.as_pointer(),
                 obj.data.session_uid if obj.data else None, index, modifier.persistent_uid,
                 modifier.as_pointer(), modifier.type, modifier.name))


class UI_OT_axismeld_channel_input(Operator):
    bl_idname = 'ui.axismeld_channel_input'
    bl_label = 'Modifier'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    title: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    index: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context, 'Expand or collapse modifier settings', '展开或收起修改器设置') + ' · ' + properties.title

    def execute(self, context):
        if (not context.area or context.area.type != 'VIEW_3D' or not is_maya(context) or
                not context.region or context.region.type != 'UI' or self.index < 0 or
                context.region != _sidebar(context.area)):
            return {'CANCELLED'}
        obj = _target(context)
        if not obj or obj != context.active_object:
            return {'CANCELLED'}
        try:
            modifier = obj.modifiers[self.index]
        except IndexError:
            return {'CANCELLED'}
        if (modifier.type in {'COLLISION', 'SURFACE'} or
                self.token != _input_token(context, obj, self.index, modifier)):
            return {'CANCELLED'}
        view = _attribute_view(context)
        if _input_rows.get(view) == self.token:
            del _input_rows[view]
        else:
            if view not in _input_rows:
                live = {(s.session_uid, sp.as_pointer()) for s in bpy.data.screens
                        for area in s.areas for sp in area.spaces if sp.type == 'VIEW_3D'}
                for stale in _input_rows.keys() - live:
                    del _input_rows[stale]
            _input_rows[view] = self.token
        context.area.tag_redraw()
        return {'FINISHED'}


def _input_fields(modifier):
    return modifier_fields.fields(modifier)


def _draw_input(layout, context, obj, modifier):
    from .space_axismeld_layout import _t
    col = layout.column(align=True)
    col.use_property_decorate = False
    if (context.mode != 'OBJECT' or obj.library or obj.override_library or not obj.is_editable or
            tuple(context.selected_objects) != (obj,)):
        col.label(text=_t(context, 'Read only', '只读'), translate=False, icon='LOCKED')
        col = col.column(align=True)
        col.enabled = False
    for prop, en, zh in (('show_viewport', 'Viewport', '视区显示'), ('show_render', 'Render', '渲染')):
        col.prop(modifier, prop, text=_t(context, en, zh), translate=False)
    for field in _input_fields(modifier):
        col.prop(modifier, field)


def _channel_inputs(layout, context, obj):
    """Keep the compact stack and expand native controls only for the requested modifier."""
    from itertools import islice
    from .properties_data_modifier import ModifierAddMenu
    from .space_axismeld_layout import _t

    # Peek only one item past the expanded rows. Avoid counting or indexing a linked list.
    stack = iter(obj.modifiers)
    size = 24
    for start, first in enumerate(stack):
        offset = start * size
        header, body = layout.panel(f'AXISMELD_PT_channel_inputs_{offset}', default_closed=True)
        title = (_t(context, 'Inputs · Modifiers', '输入 · 修改器') if not offset else
                 _t(context, f'Modifiers from {offset + 1}', f'修改器（从第 {offset + 1} 项起）'))
        header.label(text=title, translate=False, icon='MODIFIER')
        if body is None:
            break
        col = body.column(align=True)
        opened = _input_rows.get(_attribute_view(context))
        for index, modifier in enumerate((first, *islice(stack, size - 1)), offset):
            row = col.row(align=True)
            name = row.row(align=True)
            name.active = modifier.show_viewport
            icon = ModifierAddMenu.MODIFIER_TYPES_TO_ICONS.get(modifier.type, 'MODIFIER')
            token = None
            if modifier.type in {'COLLISION', 'SURFACE'}:
                name.label(text=modifier.name, translate=False, icon=icon)
            else:
                token = _input_token(context, obj, index, modifier)
                name.operator_context = 'EXEC_DEFAULT'
                name.context_string_set('axismeld_input_menu', token)
                op = name.operator('ui.axismeld_channel_input', text=modifier.name, translate=False,
                                   icon=icon, emboss=False, depress=token == opened)
                op.index, op.token, op.title = index, token, modifier.name
            row.label(text='', icon='RESTRICT_VIEW_OFF' if modifier.show_viewport else 'RESTRICT_VIEW_ON')
            row.label(text='', icon='RESTRICT_RENDER_OFF' if modifier.show_render else 'RESTRICT_RENDER_ON')
            if token and token == opened:
                _draw_input(col, context, obj, modifier)


def _layer_token(layer):
    # Undo rebuilds LayerCollection pointers while the button under the cursor stays active.
    # Bind the occurrence via context and validate the underlying (possibly linked) ID.
    return str(layer.collection.session_uid)


class OUTLINER_OT_axismeld_layer_members(Operator):
    bl_idname = 'outliner.axismeld_layer_members'
    bl_label = 'Select Objects in Collection'
    bl_options = {'INTERNAL', 'UNDO'}

    direct_only: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    extend_selection: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    row_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context,
                  'Select visible, selectable objects including child collections. Shift-click to add',
                  '选择集合和子集合中可见且允许选择的物体。Shift 单击追加选择')

    @classmethod
    def poll(cls, context):
        if not channel_host.is_host(context):
            return False
        with channel_host.source_view(context) as source:
            return bool(source and bpy.ops.object.collection_objects_select.poll())

    def invoke(self, context, event):
        if self.row_request:
            from .space_axismeld_layer_bar import requested_layer
            layer = requested_layer(context, self.token, self.row_request)
        elif self.direct_only:
            layer = context.view_layer.active_layer_collection
        else:
            layer = context.layer_collection
        if not layer or self.token != _layer_token(layer) or not is_maya(context):
            return {'CANCELLED'}

        # Only inspect membership on click. Keep the current viewport's selection restrictions,
        # including local view, hidden bases and objects with more than one collection path.
        view_layer = context.view_layer
        with channel_host.source_view(context) as source:
            if not source or context.view_layer != view_layer or not layer.visible_get():
                return {'CANCELLED'}
            members = set(layer.collection.objects if self.direct_only else layer.collection.all_objects)
            targets = [obj for obj in context.selectable_objects if obj in members]
            selected = set(context.selected_objects)
        if not targets:
            return {'CANCELLED'}
        desired = set(targets)
        if self.extend_selection or event.shift:
            desired.update(selected)
        objects = context.view_layer.objects
        if desired == selected and objects.active in desired:
            return {'CANCELLED'}
        for obj in selected - desired:
            obj.select_set(False)
        for obj in desired - selected:
            obj.select_set(True)
        if objects.active not in desired:
            objects.active = targets[0]
        return {'FINISHED'}


def _draw_layer_members(row, layer, icon):
    """Split the status icon from the isolation button, leaving the library mark on the name."""
    button = row.row(align=True)
    if icon == 'BLANK1' and (layer.children or next(iter(layer.collection.objects), None)):
        icon = 'LAYER_USED'
    button.enabled = layer.visible_get() and icon != 'BLANK1'
    button.context_pointer_set('layer_collection', layer)
    op = button.operator('outliner.axismeld_layer_members', text='', emboss=False,
                         icon='OUTLINER_COLLECTION' if icon == 'BLANK1' else icon)
    op.token = _layer_token(layer)
    if layer.collection.library:
        return 'LIBRARY_DATA_INDIRECT' if layer.collection.is_library_indirect else 'LIBRARY_DATA_DIRECT'
    return 'NONE'


_anim_views = set()


class OUTLINER_OT_axismeld_layer_tab(Operator):
    bl_idname = 'outliner.axismeld_layer_tab'
    bl_label = 'Layer Editor'
    bl_options = {'INTERNAL'}

    animation: bpy.props.BoolProperty(options={'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return (_t(context, 'Show NLA tracks of the active object', '查看活动物体的 NLA 轨道')
                if properties.animation else
                _t(context, 'Show collections in the current view layer', '查看当前视图层的集合'))

    @classmethod
    def poll(cls, context):
        return bool(channel_host.is_host(context) and is_maya(context))

    def execute(self, context):
        if not self.token or self.token != _panel_token(context, context.area):
            return {'CANCELLED'}
        key = _attribute_view(context)
        if self.animation:
            live = {(screen.session_uid, space.as_pointer()) for screen in bpy.data.screens
                    for area in screen.areas for space in area.spaces if space.type in {'VIEW_3D', 'PROPERTIES'}}
            _anim_views.intersection_update(live)
            _anim_views.add(key)
        else:
            _anim_views.discard(key)
        context.area.tag_redraw()
        return {'FINISHED'}


def _animation_track_source(context):
    area, obj, scene, window = context.area, context.active_object, context.scene, context.window
    if (not channel_host.is_host(context) or area.spaces.active != context.space_data or
            not window or window.screen != context.screen or window.scene != scene or
            window.view_layer != context.view_layer or not is_maya(context) or context.mode != 'OBJECT' or
            not scene.is_editable or scene.library or scene.override_library or scene.is_nla_tweakmode or
            not obj or obj != context.view_layer.objects.active or not obj.select_get(view_layer=context.view_layer) or
            not obj.is_editable or obj.library or obj.override_library or obj.is_evaluated):
        return ''
    data = obj.animation_data
    if data and data.use_tweak_mode:
        return ''
    return ':'.join(map(str, (_attribute_token(context), context.workspace.session_uid, context.screen.session_uid,
                              scene.session_uid, context.view_layer.as_pointer(), _attribute_view(context) in _anim_views,
                              data.as_pointer() if data else 0, len(data.nla_tracks) if data else 0)))


def _animation_track_token(source, index, track):
    return f'{source}:{index}:{track.as_pointer()}:{track.name}'


class ANIM_OT_axismeld_animation_track(Operator):
    bl_idname = 'anim.axismeld_animation_track'
    bl_label = 'NLA Track'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    index: IntProperty(default=-1, min=-1, options={'HIDDEN', 'SKIP_SAVE'})

    selection_stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        if properties.index < 0:
            return _t(context, 'Add an empty NLA track to the active object without pushing down its action',
                      '为活动物体新建空 NLA 轨道，保留当前动作')
        if properties.selection_stamp:
            return _t(context, 'Select a track. Ctrl toggles, Shift selects a range, Ctrl+Shift adds a range',
                      '单击选轨道，Ctrl 切换，Shift 连选，Ctrl＋Shift 追加选区')
        return _t(context, 'Select this NLA track and make it active. Keep other selections.',
                  '选中并设为当前 NLA 轨道，保留其他选择')

    def invoke(self, context, event):
        if self.index >= 0 and self.selection_stamp:
            return track_bar.choose(self, context, event)
        return self.execute(context)

    def execute(self, context):
        source = _animation_track_source(context)
        if not source:
            return {'CANCELLED'}
        obj = context.active_object
        data = obj.animation_data
        if self.index < 0:
            if self.token != source:
                return {'CANCELLED'}
            # The native constructor appends, selects and activates the new track.
            try:
                obj.animation_data_create().nla_tracks.new()
            except (AttributeError, RuntimeError, TypeError) as error:
                fresh = obj.animation_data
                if data is None and fresh and not (fresh.action or fresh.nla_tracks or fresh.drivers):
                    obj.animation_data_clear()
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
        else:
            if not data or self.index >= len(data.nla_tracks):
                return {'CANCELLED'}
            track = data.nla_tracks[self.index]
            if self.token != _animation_track_token(source, self.index, track) or (track.active and track.select):
                return {'CANCELLED'}
            data.nla_tracks.active = track
            track.select = True
        context.area.tag_redraw()
        return {'FINISHED'}


def _animation_layers(layout, context):
    from .space_axismeld_layout import _t
    obj = context.active_object
    if not obj or not obj.select_get(view_layer=context.view_layer):
        layout.label(text=_t(context, 'Select an object to view NLA tracks',
                             '请选择物体以查看 NLA 轨道'), translate=False)
        return
    data = obj.animation_data
    source = _animation_track_source(context)
    title = layout.row(align=True)
    title.label(text=obj.name, icon='OBJECT_DATA', translate=False)
    add = title.row(align=True)
    add.enabled = bool(source)
    add.operator('anim.axismeld_animation_track', text='', icon='ADD').token = source
    if not data or not data.nla_tracks:
        layout.label(text=_t(context, 'No NLA tracks', '没有 NLA 轨道'), translate=False)
        return
    tracks = layout.column(align=True)
    tracks.enabled = (obj.is_editable and not obj.library and not obj.override_library and
                      not data.use_tweak_mode and not context.scene.is_nla_tweakmode)
    tracks.prop(data, 'use_nla', text=_t(context, 'Evaluate NLA Tracks', '启用 NLA 轨道'), translate=False)
    track_bar.draw_rows(layout.column(align=True), context, source, data)


class VIEW3D_PT_axismeld_layer_bar(_ChannelSidebar, Panel):
    bl_category = _CHANNEL
    bl_label = 'Layer Editor'
    bl_options = {'HIDE_HEADER'}

    def draw(self, context):
        from .space_axismeld_layout import _t
        column = self.layout.column(align=True)
        column.context_string_set('axismeld_sidebar', _CHANNEL)
        bar = column.row(align=True)
        row = bar.row(align=True)
        row.alignment = 'LEFT'
        animation = _attribute_view(context) in _anim_views
        row.context_string_set('axismeld_layer_page', 'ANIM' if animation else 'DISPLAY')
        compact = context.region.width / context.preferences.system.ui_scale < 175
        for target, en, zh in ((False, 'Display', '显示'), (True, 'Anim', '动画')):
            icon = ('NLA' if target else 'RENDERLAYERS') if compact else 'NONE'
            op = row.operator('outliner.axismeld_layer_tab', text='' if compact else _t(context, en, zh),
                              translate=False, icon=icon, depress=target == animation)
            op.animation, op.token = target, _panel_token(context, context.area)
        if animation:
            row = bar.row(align=True)
            row.alignment = 'RIGHT'
            row.operator('screen.axismeld_open_editor', text='' if compact else 'NLA',
                         icon='NLA', translate=False).editor = 'NLA_EDITOR'
            track_bar.draw_bar(column, context)
        else:
            from .space_axismeld_layer_bar import draw_bar
            view = channel_host.view_space(context)
            if not view:
                return
            local = view.use_local_collections
            multiple = len(context.scene.view_layers) > 1
            if local or multiple:
                hint = bar.row(align=True)
                hint.alignment = 'RIGHT'
                name = context.view_layer.name if multiple else _t(context, 'Local', '本地')
                hint.label(text='' if compact else name, translate=False,
                           icon='LAYER_ACTIVE' if local else 'RENDERLAYERS')
            draw_bar(column, context, inline=channel_host.is_common(context.area))


class VIEW3D_PT_axismeld_layers(_ChannelSidebar, Panel):
    _axismeld_layer_options = True
    bl_category = _CHANNEL
    bl_label = 'Layer Editor'
    bl_options = {'HIDE_HEADER'}

    def _draw_collection(self, *args):
        from functools import partial
        from .space_view3d import VIEW3D_PT_collections
        from .space_axismeld_layer_edit import common_row, draw_actions
        from .space_axismeld_layer_bar import collection_controls, draw_local_eye, name_control
        context = bpy.context
        common = channel_host.is_common(context.area)
        members, order, grip, prepare_row = collection_controls(
            context, None if common else _draw_layer_members)
        width = context.region.width / context.preferences.system.ui_scale
        return VIEW3D_PT_collections._draw_collection(
            self, *args, draw_members=members, draw_actions=draw_actions, order_children=order,
            draw_name=name_control(context), stack_layer=width < 224,
            draw_local_eye=draw_local_eye if common else None,
            row_layout=partial(common_row, width=width, draw_grip=grip, prepare_row=prepare_row) if common else None)

    def draw(self, context):
        from .space_view3d import VIEW3D_PT_collections
        self.layout.context_string_set('axismeld_sidebar', _CHANNEL)
        if _attribute_view(context) in _anim_views:
            _animation_layers(self.layout, context)
            return
        if channel_host.is_common(context.area):
            view = channel_host.view_space(context)
            if view is None:
                self.layout.label(text='No active 3D viewport', icon='INFO')
                return
            layer = context.view_layer
            body = self.layout.column()
            body.use_property_split = False
            body.use_property_decorate = False
            self._draw_collection(body, layer, view.use_local_collections, layer.layer_collection, 0)
        else:
            VIEW3D_PT_collections.draw(self, context)


class _CommonPanel:
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = 'axismeld_channel'
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls, context):
        # Search draws a temporary SpaceProperties through the same native panel loop.
        return is_maya(context) and not context.space_data.use_pin_id


class PROPERTIES_PT_axismeld_channel_bar(_CommonPanel, Panel):
    bl_label = 'Channel Box'
    draw = VIEW3D_PT_axismeld_channel_bar.draw


class PROPERTIES_PT_axismeld_channels(_CommonPanel, Panel):
    bl_label = 'Channels'
    draw = VIEW3D_PT_axismeld_channels.draw


class PROPERTIES_PT_axismeld_modifier_bar(_CommonPanel, Panel):
    bl_label = 'Modifiers'

    def draw(self, context):
        row = self.layout.row(align=True)
        row.use_property_split = False
        row.label(text='Modifiers', icon='MODIFIER')
        row.enabled = context.object is not None
        row.operator('wm.call_menu', text='Add Modifier', icon='ADD').name = 'OBJECT_MT_modifier_add'


class PROPERTIES_PT_axismeld_modifiers(_CommonPanel, Panel):
    bl_label = 'Modifiers'

    def draw(self, context):
        # Use the same instanced panels and RNA data as DATA_PT_modifiers.
        if context.object is not None:
            self.layout.template_modifiers()
        if context.object is None or not context.object.modifiers:
            from .space_axismeld_layout import _t
            self.layout.label(text=_t(context, 'No modifiers', '暂无修改器'), translate=False)


class PROPERTIES_PT_axismeld_layer_bar(_CommonPanel, Panel):
    bl_label = 'Layer Editor'
    draw = VIEW3D_PT_axismeld_layer_bar.draw


class PROPERTIES_PT_axismeld_layers(_CommonPanel, Panel):
    bl_label = 'Layer Editor'
    _axismeld_layer_options = True
    _draw_collection = VIEW3D_PT_axismeld_layers._draw_collection
    draw = VIEW3D_PT_axismeld_layers.draw


# View-local tab and optional face material identity. Never retain RNA references across draws.
_attribute_tabs = {}
_ATTRIBUTE_LABELS = {
    'OBJECT': ('Object', '对象', 'OBJECT_DATA'),
    'SHAPE': ('Shape', '形状', None),
    'DATA': ('Data', '数据', None),
    'MATERIAL': ('Material', '材质', 'MATERIAL'),
    'BONE': ('Bone', '骨骼', 'BONE_DATA'),
}


def _data_page(obj):
    return 'SHAPE' if obj.type in {'MESH', 'CURVE', 'SURFACE', 'FONT'} else 'DATA'


def _attribute_pages(context):
    target = _target(context)
    if target is None:
        return ()
    obj = context.active_object
    pages = ['OBJECT']
    if obj.data is not None:
        pages.append(_data_page(obj))
    pages.extend(attribute_filter.apply(context, obj, attribute_tabs.inputs(obj)))
    if obj.data is not None and hasattr(obj.data, 'materials'):
        pages.append('MATERIAL')
    if target != obj:
        pages.append('BONE')
    return tuple(pages)


def _attribute_view(context):
    return context.screen.session_uid, context.space_data.as_pointer()


def _attribute_token(context):
    return f'{_panel_token(context, context.area)}:{context.active_object.session_uid}:{context.mode}'


def _shape_source(context):
    area = context.area
    if channel_host.is_common(area) and context.region == channel_host.host_region(area):
        return f'{context.scene.session_uid}:{context.active_object.data.session_uid}:{context.view_layer.name}'
    if (not context.region or context.region.type != 'UI' or _current(area) != _CHANNEL or
            context.region.is_property_readonly('active_panel_category') or
            area.axismeld_channel_detached or area.axismeld_attribute_detached):
        return ''
    return f'{context.scene.session_uid}:{context.active_object.data.session_uid}:{context.view_layer.name}'


def _direct_collections(root, obj):
    """Walk the scene once, including excluded paths and multiply linked collections."""
    pending = [root]
    seen = set()
    name = obj.name
    while pending:
        collection = pending.pop()
        if collection in seen:
            continue
        seen.add(collection)
        # An object from another library can have the same name.
        match = collection.objects.get(name)
        if match == obj or (match is not None and any(item == obj for item in collection.objects)):
            yield collection
        pending.extend(reversed(collection.children[:]))


def _channel_input_groups(root, obj):
    # The scene root is implicit. An ordinary collection can have the same name.
    yield 'OUTLINER_COLLECTION', (owner for owner in _direct_collections(root, obj) if owner != root)
    animation = obj.animation_data
    yield 'NLA', animation.nla_tracks if animation else ()
    yield 'MODIFIER', modifier_fields.deformers(obj)


def _channel_membership(layout, context, obj):
    import blf

    # Share the text budget, but keep the names grouped by their source icon.
    scale = context.preferences.system.ui_scale
    blf.size(0, context.preferences.ui_styles[0].widget.points * scale)
    budget = max(context.region.width - 50 * scale, 1)
    column = None
    for icon, owners in _channel_input_groups(context.scene.collection, obj):
        line = ''
        for owner in owners:
            if column is None:
                column = layout.column(align=True)
            name = owner.name
            joined = f'{line}  ·  {name}' if line else name
            if line and blf.dimensions(0, joined)[0] > budget:
                column.label(text=line, icon=icon, translate=False)
                line = name
            else:
                line = joined
        if line:
            column.label(text=line, icon=icon, translate=False)


def _channel_shape(layout, context, obj, *, include_blends=False):
    from .space_axismeld_layout import _t
    data = obj.data
    icon = bpy.types.Object.bl_rna.properties['type'].enum_items[obj.type].icon
    page = _data_page(obj)
    title = _t(context, 'Shape', '形状') if page == 'SHAPE' else _t(context, 'Data', '数据')
    users = data.users - int(data.use_fake_user)
    if users > 1:
        title += _t(context, f' ({users} users)', f'（{users} 用户）')
    label = f'{title}  {data.name}'
    source = _shape_source(context)
    fields = channel_shape.available(context, obj)
    blends = include_blends and getattr(data, 'shape_keys', None) is not None
    if fields or blends:
        row, body = layout.panel('AXISMELD_PT_channel_data_' + obj.type,
                                 default_closed=not (channel_host.is_common(context.area) and obj.type == 'CAMERA'))
    else:
        row, body = layout.row(), None
    if source:
        row.operator_context = 'EXEC_DEFAULT'
        op = row.operator('ui.axismeld_attribute_tab', text=label, icon=icon, translate=False)
        op.page, op.token, op.shape_source = page, _attribute_token(context), source
    else:
        row.label(text=label, icon=icon, translate=False)
    if body is not None:
        if fields:
            channel_shape.draw(body, context, obj)
        if blends:
            channel_blends.draw(body, context, obj)


def _attribute_page(context, pages):
    key = _attribute_view(context)
    saved = _attribute_tabs.get(key)
    obj = context.active_object
    if saved and len(saved) > 3 and (not obj or not pages or saved[:2] != (obj.session_uid, context.mode)):
        # Do not carry a face preview across a change of object or mode.
        _attribute_tabs[key] = saved = saved[:3]
    if not pages:
        return None
    if saved and saved[:2] == (obj.session_uid, context.mode) and saved[2] in pages:
        return saved[2]
    if 'BONE' in pages:
        return 'BONE'
    if obj.type in {'LIGHT', 'CAMERA'}:
        return 'DATA'
    return 'OBJECT'


def _remember_attribute_page(context, obj, page, *, face_material=None):
    attribute_focus.follow(context)
    attribute_pin.follow(context)
    key = _attribute_view(context)
    if key not in _attribute_tabs:
        # Discard views closed since the previous selection, including inactive editor tabs.
        live = {(screen.session_uid, space.as_pointer()) for screen in bpy.data.screens
                for area in screen.areas for space in area.spaces if space.type == 'VIEW_3D'}
        for stale in _attribute_tabs.keys() - live:
            del _attribute_tabs[stale]
    _attribute_tabs[key] = (obj.session_uid, context.mode, page)
    if face_material is not None:
        _attribute_tabs[key] += (face_material,)


def _attribute_pin(context, page):
    if (context.mode != 'OBJECT' or not context.window or not _channel_token(context) or
            context.screen != context.window.screen or context.scene != context.window.scene or
            context.view_layer != context.window.view_layer or context.active_object != context.view_layer.objects.active or
            context.area.spaces.active != context.space_data or _current(context.area) != _ATTRIBUTE or
            context.workspace.get('axismeld_layout_locked') or context.screen.is_temporary or
            context.screen.show_fullscreen or not bpy.ops.wm.window_new.poll()):
        return None
    pages = _attribute_pages(context)
    if page not in pages:
        return None
    obj = context.active_object
    if page == 'OBJECT':
        block = obj
    elif page == 'MATERIAL':
        block = obj.active_material
    elif page in {'SHAPE', 'DATA'} and obj.type in {
            'MESH', 'CURVE', 'SURFACE', 'FONT', 'ARMATURE', 'META', 'LATTICE', 'CAMERA', 'LIGHT',
            'SPEAKER', 'LIGHT_PROBE', 'GREASEPENCIL', 'CURVES', 'POINTCLOUD', 'VOLUME'}:
        block = obj.data
    else:
        return None
    if not block:
        return None
    current = _attribute_page(context, pages)
    source = (_channel_token(context), context.workspace.session_uid, context.space_data.as_pointer(),
              current, page, block.session_uid)
    return repr(source), current, block


def _draw_attribute_pin(layout, context, current, page):
    from .space_axismeld_layout import _t
    target = _attribute_pin(context, page)
    if not target or target[1] != current:
        return
    en, zh, _ = _ATTRIBUTE_LABELS[page]
    text = _t(context, f'Pin {en} in New Window', f'在新窗口固定{zh}页')
    op = layout.operator('ui.axismeld_pin_attribute', text=text, icon='PINNED', translate=False)
    op.page, op.source = page, target[0]


class UI_OT_axismeld_pin_attribute(Operator):
    bl_idname = 'ui.axismeld_pin_attribute'
    bl_label = 'Pin Attribute Tab in New Window'
    bl_options = {'INTERNAL'}

    page: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context, 'Keep this data-block visible when selection changes. Edits affect all its users',
                  '切换选择时保留此数据块。编辑会影响所有共享用户')

    def execute(self, context):
        target = _attribute_pin(context, self.page)
        if not target or self.source != target[0]:
            return {'CANCELLED'}
        manager = context.window_manager
        before = {win.as_pointer() for win in manager.windows}
        screens = {win.screen.session_uid for win in manager.windows}
        if 'FINISHED' not in bpy.ops.screen.axismeld_open_editor('EXEC_DEFAULT', False, editor='PROPERTIES'):
            return {'CANCELLED'}
        opened = [win for win in manager.windows if win.as_pointer() not in before]
        if len(opened) != 1:
            return {'CANCELLED'}
        win = opened[0]
        if win.screen.session_uid in screens or len(win.screen.areas) != 1:
            return {'CANCELLED'}
        area = win.screen.areas[0]
        if area.type != 'PROPERTIES':
            return {'CANCELLED'}
        space = area.spaces.active
        try:
            # The dynamic context enum is not populated until the first Properties draw.
            # Its native path resolver selects the tab from the pinned ID.
            space.pin_id = target[2]
            space.use_pin_id = True
            if space.pin_id == target[2] and space.use_pin_id:
                area.tag_redraw()
                return {'FINISHED'}
        except (AttributeError, ReferenceError, TypeError, RuntimeError, ValueError):
            pass
        with context.temp_override(window=win):
            bpy.ops.wm.window_close('EXEC_DEFAULT', False)
        return {'CANCELLED'}


class UI_OT_axismeld_attribute_tab(Operator):
    bl_idname = 'ui.axismeld_attribute_tab'
    bl_label = 'Attribute Editor'
    bl_options = {'INTERNAL'}

    page: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    shape_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    channel_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    input_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    current: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    revision: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    step: IntProperty(default=0, min=-1, max=1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        if properties.shape_source:
            if channel_host.is_common(context.area):
                return _t(context, 'Open the Data tab in Properties', '在属性编辑器中打开数据页')
            if properties.page == 'DATA':
                return _t(context, 'Show this data-block in the Data tab of this Attribute Editor',
                          '在本视区的属性编辑器中查看此数据块')
            return _t(context, 'Show this data-block in the Shape tab of this Attribute Editor',
                      '在本视区的属性编辑器中查看此形状数据块')
        if properties.input_source:
            return _t(context, 'Show the settings for this modifier in the Attribute Editor',
                      '在属性编辑器中查看此修改器的设置')
        if properties.step:
            label = (_t(context, 'Previous Tab', '上一页签') if properties.step < 0 else
                     _t(context, 'Next Tab', '下一页签'))
        elif context.active_object:
            label = attribute_tabs.label_icon(context, properties.page)[0]
        else:
            return ''
        if properties.current:
            label += _t(context, '\nWheel to switch tabs. Right-click for the complete list.',
                        '\n滚轮切换页签，右键查看完整列表。')
        if context.mode == 'OBJECT' and not properties.channel_source:
            label += _t(context, '\nRight-click to pin a data-block or switch the active object',
                        '\n右键固定数据块或切换活动物体')
        return label

    def execute(self, context):
        if (not channel_host.is_host(context) or not is_maya(context) or
                _target(context) is None or self.token != _attribute_token(context)):
            return {'CANCELLED'}
        pages = _attribute_pages(context)
        if self.page not in pages and not (
                self.input_source and attribute_tabs.resolve(context.active_object, self.page) is not None):
            return {'CANCELLED'}
        page = self.page
        if self.current:
            if (_current(context.area) != _ATTRIBUTE or _attribute_page(context, pages) != self.current or
                    self.revision != attribute_tabs.signature(context, context.active_object)):
                return {'CANCELLED'}
            if self.step:
                index = pages.index(self.current) + self.step
                if not 0 <= index < len(pages):
                    return {'FINISHED'}
                page = pages[index]
        elif self.step:
            return {'CANCELLED'}
        if self.shape_source or self.channel_source or self.input_source:
            if channel_host.is_common(context.area) and self.input_source:
                return {'CANCELLED'}
            if self.input_source:
                obj = context.active_object
                if (self.shape_source or self.channel_source or self.current or
                        _current(context.area) != _CHANNEL or context.area.axismeld_attribute_detached or
                        context.area.axismeld_channel_detached or
                        not any(attribute_tabs.key(mod) == page and
                                _input_token(context, obj, index, mod) == self.input_source
                                for index, mod in enumerate(obj.modifiers))):
                    return {'CANCELLED'}
            elif self.channel_source:
                key = 'window.shading_group' if self.page == 'MATERIAL' else 'properties.attribute'
                if (self.shape_source or self.channel_source != _channel_token(context) or
                        self.page != channel_editors._page(context, key)):
                    return {'CANCELLED'}
            elif self.page != _data_page(context.active_object) or self.shape_source != _shape_source(context):
                return {'CANCELLED'}
            if channel_host.is_common(context.area):
                # The Properties editor already owns the data-block. Use its native pages;
                # don't open another sidebar or target a hidden/pinned view.
                target = {'SHAPE': 'DATA', 'DATA': 'DATA', 'MATERIAL': 'MATERIAL',
                          'OBJECT': 'OBJECT', 'BONE': 'BONE'}.get(page)
                if not target or self.input_source or context.space_data.use_pin_id:
                    return {'CANCELLED'}
                try:
                    context.space_data.context = target
                except (TypeError, ValueError):
                    return {'CANCELLED'}
                context.area.tag_redraw()
                return {'FINISHED'}
            # Only switch an existing, visible sidebar. Do not queue a deferred change
            # that could run after a page has been detached or the object replaced.
            if not _activate(context.area, _ATTRIBUTE):
                return {'CANCELLED'}
            if self.input_source and not attribute_filter.reveal(context, context.active_object, page):
                return {'CANCELLED'}
            _pending.pop((context.window.as_pointer(), context.screen.as_pointer(),
                          context.area.as_pointer(), context.space_data.as_pointer()), None)
        _remember_attribute_page(context, context.active_object, page)
        context.area.tag_redraw()
        return {'FINISHED'}


def _draw_attribute_data(layout, context, obj):
    shape_fields.draw(layout, context, obj)


def _material_properties(layout, context, material, *, pinned=False):
    from .space_axismeld_layout import _t
    shader_fields.draw(layout, context, material, pinned=pinned)
    layout.separator()
    layout.label(text=_t(context, 'Viewport Display', '视口显示'), translate=False)
    layout.prop(material, 'diffuse_color')
    layout.prop(material, 'metallic')
    layout.prop(material, 'roughness')


def _draw_attribute_material(layout, context, obj):
    saved = _attribute_tabs.get(_attribute_view(context))
    if (context.mode == 'EDIT_MESH' and saved and len(saved) > 3 and
            saved[:3] == (obj.session_uid, context.mode, 'MATERIAL')):
        from .space_axismeld_layout import _t
        mesh_uid, index, material_uid = saved[3]
        row = layout.row()
        row.operator_context = 'EXEC_DEFAULT'
        back = row.operator('ui.axismeld_attribute_tab', icon='BACK',
                            text=_t(context, 'Back to Active Material Slot', '返回活动材质槽'), translate=False)
        back.page, back.token = 'MATERIAL', _attribute_token(context)
        slot = obj.material_slots[index] if (obj.data.session_uid == mesh_uid and
                                              0 <= index < len(obj.material_slots)) else None
        mat = slot.material if slot and slot.link == 'DATA' else None
        if (not mat or mat.session_uid != material_uid or mat.library or mat.override_library or mat.is_evaluated):
            layout.label(text=_t(context, 'Face material unavailable', '该面材质已不可用'),
                         icon='ERROR', translate=False)
            return
        # Changing active_material_index would also set BMEditMesh.mat_nr for new faces.
        body = layout.column()
        body.context_string_set('axismeld_pinned_attribute', '1')
        body.use_property_decorate = False
        body.enabled = (mat.is_editable and not context.screen.is_animation_playing and
                        not context.window_manager.is_interface_locked)
        body.prop(mat, 'name', text=_t(context, 'Face Material', '面材质'), translate=False, icon='MATERIAL')
        _material_properties(body, context, mat, pinned=True)
        return
    if len(obj.material_slots) > 1:
        layout.template_list('MATERIAL_UL_matslots', 'axismeld', obj, 'material_slots',
                             obj, 'active_material_index', rows=2)
    layout.template_ID(obj, 'active_material', new='material.new')
    material = obj.active_material
    if material is not None:
        _material_properties(layout, context, material)


class VIEW3D_PT_axismeld_attributes(_DockPanel, Panel):
    bl_category = _ATTRIBUTE
    bl_label = 'Attribute Editor'

    def draw_header(self, context):
        attribute_pin.draw_header(self.layout, context)

    def draw(self, context):
        from .space_axismeld_layout import _t
        layout = self.layout
        layout.context_string_set('axismeld_sidebar', _ATTRIBUTE)
        pages = _attribute_pages(context)
        page = _attribute_page(context, pages)
        width = context.region.width / context.preferences.system.ui_scale
        attribute_focus.observe(context)
        viewing = attribute_focus.preview(context)
        pin = viewing or attribute_pin.current(context)
        pinned = bool(pin and pin.active)
        attribute_menus.draw(layout, context, width)
        if pages:
            attribute_tabs.draw(layout, context, pages, page, _attribute_token(context), width, focused=not pinned)

        obj = context.active_object
        body = layout.column()
        body.use_property_split = width >= 280
        if pinned:
            attribute_pin.draw_body(body, context, pin, temporary=bool(viewing))
        elif page == 'OBJECT':
            object_fields.draw(body, context, obj)
        elif page in {'SHAPE', 'DATA'}:
            _draw_attribute_data(body, context, obj)
        elif page == 'MATERIAL':
            _draw_attribute_material(body, context, obj)
        elif page and (modifier := attribute_tabs.resolve(obj, page)) is not None:
            attribute_tabs.draw_input(body, context, obj, modifier)
        elif page and (constraint := attribute_tabs.constraint(obj, page)) is not None:
            constraint_fields.draw(body, context, obj, constraint)
        elif page == 'BONE':
            bone = _target(context)
            body.prop(bone, 'name', text='Bone')
            if context.mode == 'POSE':
                body.prop(bone, 'rotation_mode')
            else:
                for prop in ('head', 'tail', 'roll'):
                    body.prop(bone, prop)
        else:
            body.label(text='Select an object or bone')
        layout.separator()
        if pinned:
            layout.operator('screen.axismeld_properties_window',
                            text=_t(context, 'Properties · Selection', '属性 · 当前选择'),
                            translate=False, icon='WINDOW')
        elif width < 260:
            layout.operator('screen.axismeld_properties_window', text=_t(context, 'Properties', '属性'),
                            translate=False, icon='WINDOW')
        else:
            layout.operator('screen.axismeld_properties_window', icon='WINDOW')


def _toolkit_visible(context, page):
    from . import space_axismeld_cad as cad
    if not is_maya(context):
        return False
    if page == NURBS_PAGE:
        return cad.active(context) and nurbs_available()
    if page == NORMAL_PAGE and context.mode not in {'OBJECT', 'EDIT_MESH'}:
        return False
    return not cad.active(context)


class _ToolkitPanel(_DockPanel):
    @classmethod
    def poll(cls, context):
        return _toolkit_visible(context, cls.bl_category)


class VIEW3D_PT_axismeld_modeling(_ToolkitPanel, Panel):
    bl_category = _MODELING
    bl_label = 'Modeling Toolkit'

    def draw(self, context):
        from . import space_axismeld_modeling_toolkit as toolkit
        self.layout.context_string_set('axismeld_sidebar', _MODELING)
        toolkit.draw(self.layout, context)


class VIEW3D_PT_axismeld_normals(_ToolkitPanel, Panel):
    bl_category = NORMAL_PAGE
    bl_label = 'Normal Toolkit'
    bl_options = {'HIDE_HEADER'}

    def draw(self, context):
        from .space_axismeld_layout import _t
        for key, english, chinese in normal_toolkit.GROUPS:
            header, body = self.layout.panel('AXISMELD_PT_normals_' + key, default_closed=False)
            header.label(text=_t(context, english, chinese), translate=False)
            if body:
                body.operator_context = 'INVOKE_REGION_WIN'
                normal_toolkit.draw(body, context, key)


# Area.ui_type names differ from the native Space IDs for these three editors.
# Subtypes are always explicit so returning from UV, Drivers or Assets cannot
# silently turn the next Image, Graph or Files request into its previous mode.
_PANEL_SUBTYPES = {'GRAPH_EDITOR': 'FCURVES', 'DOPESHEET_EDITOR': 'DOPESHEET', 'FILE_BROWSER': 'FILES'}


def _panel_token(context, area):
    """Validate this draw only, never keep an Area or Region across a switch."""
    return ':'.join(str(item.as_pointer()) for item in
                    (context.window, context.screen, area, area.spaces.active))


def _has_view(area):
    # Blender keeps each editor and its regions in this Area's native space list.
    # An ordinary Outliner or Timeline must not acquire a new 3D view on Return.
    return area.axismeld_has_view3d_history


def _panel_enabled(context, *, allow_hotbox=False):
    return (context.window and context.screen == context.window.screen and is_maya(context) and
            not context.workspace.get('axismeld_layout_locked') and not context.screen.is_temporary and
            not context.screen.show_fullscreen and
            (not context.window.modal_operators or
             (allow_hotbox and tuple(op.bl_idname for op in context.window.modal_operators) == (_HOTBOX,))))


_panel_requests = {}
_HOTBOX = 'VIEW3D_OT_axismeld_hotbox'
_RELEASE = 'VIEW3D_OT_axismeld_hotbox_release_guard'


def hotbox_panel_available(context):
    if (getattr(context.area, 'type', None) != 'VIEW_3D' or
            getattr(context.region, 'type', None) != 'WINDOW' or
            context.region.width <= 1 or context.region.height <= 1 or
            not _panel_enabled(context, allow_hotbox=True)):
        return False
    return True


def hotbox_editor_available(context):
    # Opening a window does not modify even a locked layout.
    return (getattr(context.area, 'type', None) == 'VIEW_3D' and
            getattr(context.region, 'type', None) == 'WINDOW' and
            context.region.width > 1 and context.region.height > 1 and is_maya(context) and
            tuple(op.bl_idname for op in context.window.modal_operators) in ((), (_HOTBOX,)))


def can_manage_layouts(context):
    from .space_axismeld_layout import is_maya as main_workspace
    from .space_axismeld_workspaces import _pending as pending_workspaces
    return main_workspace(context) and context.window.as_pointer() not in pending_workspaces


def hotbox_open_editor(context, command):
    from axismeld import menubar_actions
    if (command not in menubar_actions.WINDOW_EDITOR_ROWS or
            not menubar_actions.available(context, command, hotbox=True)[0]):
        return {'CANCELLED'}

    shape = menubar_actions.shape_target(context) if command == 'editor.shape' else None

    def open_window(ctx, _token):
        if shape is not None and shape != menubar_actions.shape_target(ctx):
            return {'CANCELLED'}
        return menubar_actions.run(ctx, command, hotbox=True)

    return _after_hotbox_release(context, open_window)


_PANEL_CHOICES = {
    panel_node_create.CHOICE: ('Create Node', panel_node_create.TYPES),
    'NODE_CHOICES': ('Node Editor', ('GeometryNodeTree', 'CompositorNodeTree')),
    'SCRIPT_CHOICES': ('Script Editor', ('TEXT_EDITOR', 'CONSOLE')),
}


def panel_target_id(context, editor):
    """Do not redirect another editor in this area's native history."""
    if editor == panel_node_create.CHOICE:
        return panel_node_create.targets(context)
    if editor in _PANEL_CHOICES:
        if not any(panel_target_id(context, key) is not None for key in _PANEL_CHOICES[editor][1]):
            return None
    elif editor in {'ShaderNodeTree', 'GeometryNodeTree', 'CompositorNodeTree'}:
        for page in context.area.spaces:
            if page.type != 'NODE_EDITOR':
                continue
            if page.tree_type != editor or page.pin:
                return None
            if editor == 'ShaderNodeTree' and (page.shader_type != 'OBJECT' or len(page.path) > 1):
                return None
        if editor == 'ShaderNodeTree':
            obj = context.active_object
            material = getattr(obj, 'active_material', None)
            if not material:
                return None
            return obj.session_uid, material.session_uid
    elif editor == 'SHAPEKEY':
        obj = context.active_object
        keys = getattr(getattr(obj, 'data', None), 'shape_keys', None)
        if not keys or any(s.type == 'DOPESHEET_EDITOR' and s.mode != 'SHAPEKEY'
                           for s in context.area.spaces):
            return None
        return obj.session_uid, keys.session_uid
    elif editor == 'ASSETS':
        if any(s.type == 'FILE_BROWSER' and s.browse_mode != 'ASSETS' for s in context.area.spaces):
            return None
    elif editor == 'UV':
        # UV shares a SpaceImage with Image, Paint and Render Result. Never repurpose
        # an unrelated history page, including one that appeared before key release.
        pages = [s for s in context.area.spaces if s.type == 'IMAGE_EDITOR']
        if any(s.mode != 'UV' for s in pages):
            return None
        return tuple(s.as_pointer() for s in pages)
    elif editor == 'RENDER_RESULT':
        image = bpy.data.images.get('Render Result')
        if (not image or image.source != 'VIEWER' or image.type != 'RENDER_RESULT' or
                any(s.type == 'IMAGE_EDITOR' and (s.mode != 'VIEW' or s.image != image)
                    for s in context.area.spaces)):
            return None
        return image.session_uid
    return 0


def _choice_origin(context):
    return f'{context.workspace.session_uid}:{menubar_runtime.source_token(context)}'


def _draw_node_targets(layout, context, token, origin):
    from .space_axismeld_layout import _TARGETS, _t
    layout.operator_context = 'EXEC_REGION_WIN'
    for key in panel_node_create.TYPES:
        en, zh, icon = _TARGETS[key]
        target = panel_node_create.target(context, key)
        label = _t(context, en, zh)
        row = layout.row()
        row.enabled = bool(target)
        if target:
            label += '  ·  ' + target[2]
        op = row.operator('screen.axismeld_change_panel', text=label, translate=False, icon=icon)
        op.editor, op.token, op.choice_origin = key, token, origin
        op.node_target = repr(target)


class VIEW3D_MT_axismeld_create_node(Menu):
    bl_label = 'Create Node'

    def draw(self, context):
        if _panel_enabled(context) and context.area.type == 'VIEW_3D':
            _draw_node_targets(self.layout, context, _panel_token(context, context.area), _choice_origin(context))


def _choose_panel(context, token, editor):
    from .space_axismeld_layout import _TARGETS, _t
    title, choices = _PANEL_CHOICES[editor]
    origin = _choice_origin(context)

    def draw(menu, ctx):
        if (not _panel_enabled(ctx) or getattr(ctx.area, 'type', '') != 'VIEW_3D' or
                _panel_token(ctx, ctx.area) != token or
                _choice_origin(ctx) != origin):
            return
        if editor == panel_node_create.CHOICE:
            _draw_node_targets(menu.layout, ctx, token, origin)
            return
        menu.layout.operator_context = 'EXEC_REGION_WIN'
        for key in choices:
            en, zh, icon = _TARGETS[key]
            row = menu.layout.row()
            row.enabled = panel_target_id(ctx, key) is not None
            op = row.operator('screen.axismeld_change_panel', text=_t(ctx, en, zh), translate=False, icon=icon)
            op.editor, op.token, op.choice_origin = key, token, origin

    context.window_manager.popup_menu(draw, title=iface(title))
    return {'FINISHED'}


def hotbox_change_panel(context, editor):
    if not hotbox_panel_available(context):
        return {'CANCELLED'}
    expected = panel_target_id(context, editor)
    if expected is None:
        return {'CANCELLED'}

    def change(ctx, token):
        if not hotbox_panel_available(ctx) or panel_target_id(ctx, editor) != expected:
            return {'CANCELLED'}
        area = ctx.area
        if editor in _PANEL_CHOICES:
            return _choose_panel(ctx, token, editor)
        target = {'RENDER_RESULT': 'IMAGE_EDITOR', 'SHAPEKEY': 'DOPESHEET_EDITOR'}.get(editor, editor)
        result = bpy.ops.screen.axismeld_change_panel('EXEC_DEFAULT', False, editor=target, token=token)
        if editor == 'SHAPEKEY' and 'FINISHED' in result:
            try:
                page = area.spaces.active
                if page.type == 'DOPESHEET_EDITOR' and _has_view(area):
                    if page.mode != 'SHAPEKEY':
                        page.mode = 'SHAPEKEY'
                    if page.mode == 'SHAPEKEY':
                        return result
            except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
                pass
            if area.type == 'DOPESHEET_EDITOR' and _has_view(area):
                area.type = 'VIEW_3D'
            return {'CANCELLED'}
        if editor != 'RENDER_RESULT' or 'FINISHED' not in result:
            return result
        try:
            image = bpy.data.images.get('Render Result')
            page = area.spaces.active
            if (image and image.session_uid == expected and area.ui_type == target and
                    page.mode == 'VIEW' and _has_view(area)):
                if page.image is None:
                    page.image = image
                if page.image == image:
                    return result
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            pass
        if area.type == 'IMAGE_EDITOR':
            area.type = 'VIEW_3D'
        return {'CANCELLED'}

    return _after_hotbox_release(context, change)


def _after_hotbox_release(context, action, *, defer=False):
    # Changing the area can discard the source region; opening a window can take focus.
    # Retain only fixed actions and identities until the source owns no modal handler.
    win = context.window.as_pointer()
    _panel_requests.pop(win, None)
    request = object()
    token = _panel_token(context, context.area)
    source = menubar_runtime.source_token(context)
    workspace = context.workspace.session_uid
    if not defer and not context.window.modal_operators:
        return action(context, token)

    from time import monotonic
    deadline = monotonic() + 5.0
    _panel_requests[win] = request

    def after_release():
        if _panel_requests.get(win) is not request:
            return None
        ctx = bpy.context
        try:
            owner = menubar_runtime._from_token(ctx, source, True)
            if (owner and monotonic() < deadline and ctx.workspace.session_uid == workspace and
                    _panel_token(ctx, owner.area) == token):
                modals = tuple(op.bl_idname for op in owner.window.modal_operators)
                if modals == (_RELEASE,):
                    return .04
                if not modals:
                    with ctx.temp_override(window=owner.window, area=owner.area, region=owner.region):
                        action(ctx, token)
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            pass
        _panel_requests.pop(win, None)
        return None

    bpy.app.timers.register(after_release, first_interval=.02)
    return {'FINISHED'}


def selected_camera(context):
    from axismeld import view_bookmarks
    if (getattr(context, 'mode', None) != 'OBJECT' or
            getattr(context.area, 'type', '') != 'VIEW_3D' or not is_maya(context) or
            not view_bookmarks.available(context.space_data)):
        return None
    camera = context.active_object
    if (camera and camera.type == 'CAMERA' and camera.data and
            camera.select_get(view_layer=context.view_layer) and
            camera.visible_get(view_layer=context.view_layer, viewport=context.space_data) and
            tuple(context.selected_objects) == (camera,)):
        return camera
    return None


def look_target(context):
    from axismeld.look_through import object_target
    return selected_camera(context) or object_target(context)


def look_through_selected(context):
    camera = look_target(context)
    op = bpy.ops.view3d.object_as_camera
    if not camera or context.region.type != 'WINDOW' or not op.poll():
        return {'CANCELLED'}
    view = context.space_data
    region = view.region_3d
    local, previous, perspective = view.use_local_camera, view.camera, region.view_perspective
    if previous == camera and perspective == 'CAMERA':
        return {'FINISHED'}
    try:
        # Native object_as_camera also writes Scene.camera while scene-locked.
        view.use_local_camera = True
        if (view.use_local_camera and 'FINISHED' in op('EXEC_DEFAULT', False) and
                view.camera == camera):
            if camera.type == 'CAMERA' and not local and context.scene.camera == camera:
                view.use_local_camera = False
            return {'FINISHED'}
    except (RuntimeError, TypeError, ValueError):
        pass
    if view.use_local_camera:
        if local:
            view.camera = previous
        else:
            view.use_local_camera = False
    region.view_perspective = perspective
    return {'CANCELLED'}


def panel_copy_available(context, *, hotbox=False):
    if (hotbox and not hotbox_panel_available(context)) or (
            not hotbox and not _panel_enabled(context)):
        return False
    view = context.space_data
    # Native duplication copies the entire area and resets these per-view states.
    return (getattr(view, 'type', None) == 'VIEW_3D' and not view.region_quadviews and
            not view.local_view and not view.use_local_collections and
            not getattr(view, 'mirror_xr_session', False) and view.shading.type != 'RENDERED' and
            bpy.ops.screen.area_dupli.poll())


class SCREEN_OT_axismeld_return_panel(Operator):
    bl_idname = 'screen.axismeld_return_panel'
    bl_label = 'Dock Panel Back'
    bl_description = 'Replace this temporary view with the detached panel and close its window'
    bl_options = {'INTERNAL'}
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _panel_enabled(context) and bpy.ops.view3d.axismeld_return_panel.poll()

    def execute(self, context):
        # A native drag already identified its target. Menu items carry the original token.
        if self.token and _panel_token(context, context.area) != self.token:
            return {'CANCELLED'}
        if context.window.parent:
            if not self.poll(context):
                return {'CANCELLED'}
            owner = context.window.parent
            areas = [area for area in owner.screen.areas if area.type == 'VIEW_3D']
            if len(areas) != 1:
                return {'CANCELLED'}
            region = next((r for r in areas[0].regions if r.type == 'WINDOW'), None)
            if not region:
                return {'CANCELLED'}
            # Schedule on the original window. The floating context must no longer be on
            # the override stack when Blender closes the child.
            with context.temp_override(window=owner, area=areas[0], region=region):
                if not self.poll(context):
                    return {'CANCELLED'}
                return self._schedule(context)
        return self._schedule(context)

    @staticmethod
    def _schedule(context):
        # The temporary menu's region will be freed with the child. Let UI dispatch unwind.
        def restore(ctx, _token):
            from .space_axismeld_workspaces import _pending
            if ctx.window.as_pointer() not in _pending and SCREEN_OT_axismeld_return_panel.poll(ctx):
                return bpy.ops.view3d.axismeld_return_panel('EXEC_DEFAULT', False)
            return {'CANCELLED'}

        return _after_hotbox_release(context, restore, defer=True)


class SCREEN_OT_axismeld_panel_copy(Operator):
    bl_idname = 'screen.axismeld_panel_copy'
    bl_label = 'Tear Off Copy...'
    bl_description = 'Open a copy of this 3D viewport in a new window'
    bl_options = {'INTERNAL'}
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return panel_copy_available(context)

    def invoke(self, context, event):
        if (getattr(context.region, 'type', None) != 'WINDOW' or
                _panel_token(context, context.area) != self.token):
            return {'CANCELLED'}
        return bpy.ops.screen.area_dupli('INVOKE_DEFAULT', False)


class VIEW3D_OT_axismeld_panel_camera(Operator):
    bl_idname = 'view3d.axismeld_panel_camera'
    bl_label = 'Look Through Camera'
    bl_description = 'Use this camera only in this viewport, without changing the scene render camera'
    bl_options = {'INTERNAL'}
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        from axismeld import camera_views
        from .space_axismeld_view import _view_origin
        if not self.source or self.source != _view_origin(context) or not is_maya(context):
            return {'CANCELLED'}
        return camera_views.choose(context, self.target)


# Keep dynamic enum labels alive. Never cache RNA wrappers across undo or screen changes.
_camera_searches = {}


def _camera_search_state(context):
    from axismeld import camera_views
    from .space_axismeld_view import _view_origin
    view = context.space_data
    return (_view_origin(context), menubar_runtime.source_token(context),
            view.region_3d.as_pointer(), view.region_3d.view_perspective, view.use_local_camera,
            camera_views.panel_identity(view.camera) if view.camera and view.camera.type == 'CAMERA' else '')


def _camera_label(context, obj):
    from .space_axismeld_layout import _t
    label = obj.name_full
    if obj == context.scene.camera:
        label += _t(context, ' (Render)', '（渲染）')
    if context.space_data.use_local_camera and obj == context.space_data.camera:
        label += _t(context, ' (Local)', '（本地）')
    return label


class VIEW3D_OT_axismeld_find_panel_camera(Operator):
    bl_idname = 'view3d.axismeld_find_panel_camera'
    bl_label = 'Find Camera by Name'
    bl_options = {'INTERNAL'}
    bl_property = 'choice'

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    projection: bpy.props.EnumProperty(
        items=(('ALL', 'All', ''), ('PERSP', 'Perspective', ''), ('ORTHO', 'Orthographic', '')),
        options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        from axismeld import camera_views
        return camera_views._usable(context) and is_maya(context)

    def items(self, context):
        entry = _camera_searches.get(self.request)
        return entry[2] if entry else ()

    choice: bpy.props.EnumProperty(items=items, translation_context='AXISMELD_CAMERA_NAME',
                                   options={'SKIP_SAVE'})

    def invoke(self, context, event):
        from collections import Counter
        from uuid import uuid4
        from axismeld import camera_views
        from .space_axismeld_layout import _t
        state = _camera_search_state(context)
        if not self.source or self.source != state[0] or not state[1]:
            return {'CANCELLED'}
        cameras = sorted((obj for obj in camera_views.panel_targets(context)
                          if self.projection in {'ALL', obj.data.type}),
                         key=lambda obj: (obj.name_full.casefold(), obj.session_uid))
        if not cameras:
            self.report({'INFO'}, _t(context, 'No matching visible cameras', '当前没有此类可见摄影机'))
            return {'CANCELLED'}
        heads = Counter(obj.name_full[:12] for obj in cameras)
        items, identities = [], {}
        for i, obj in enumerate(cameras, 1):
            key = str(obj.session_uid)
            identities[key] = camera_views.panel_identity(obj)
            label = _camera_label(context, obj)
            if heads[obj.name_full[:12]] > 1:
                label = f'[{i}] {obj.name_full[-4:]} · {label}'
            kind = (_t(context, 'Perspective', '透视') if obj.data.type == 'PERSP'
                    else _t(context, 'Orthographic', '正交'))
            current = state[3] == 'CAMERA' and context.space_data.camera == obj
            items.append((key, f'{label} · {kind}', obj.name_full,
                          'CHECKMARK' if current else 'CAMERA_DATA', i))
        window = context.window.as_pointer()
        for ticket, entry in tuple(_camera_searches.items()):
            if entry[0] == window:
                del _camera_searches[ticket]
        if len(_camera_searches) >= 16:
            del _camera_searches[next(iter(_camera_searches))]
        self.request = uuid4().hex
        _camera_searches[self.request] = (window, state, tuple(items), identities)
        context.window_manager.invoke_search_popup(self)
        return {'INTERFACE'}

    def execute(self, context):
        from axismeld import camera_views
        from .space_axismeld_layout import _t
        entry = _camera_searches.get(self.request)
        if not entry or not context.window or context.window.as_pointer() != entry[0]:
            return {'CANCELLED'}
        target = entry[3].get(self.choice)
        del _camera_searches[self.request]
        source = menubar_runtime._from_token(context, entry[1][1], True)
        if source and target and self.source == entry[1][0]:
            with menubar_runtime._override(source):
                if self.poll(bpy.context) and _camera_search_state(bpy.context) == entry[1]:
                    result = camera_views.choose(bpy.context, target)
                    if 'FINISHED' in result:
                        return result
        self.report({'WARNING'}, _t(context, 'Camera or viewport changed. Search again.',
                                   '摄影机或视区已更改，请重新查找。'))
        return {'CANCELLED'}


def _draw_camera_link(layout, context, obj, source):
    view = context.space_data
    current = view.region_3d.view_perspective == 'CAMERA' and view.camera == obj
    row = layout.operator('view3d.axismeld_panel_camera', text=_camera_label(context, obj),
                          translate=False, icon='CHECKMARK' if current else 'CAMERA_DATA')
    row.source = source
    from axismeld.camera_views import panel_identity
    row.target = panel_identity(obj)


def _draw_camera_create(layout, context, projection):
    from axismeld import panel_camera_create, panel_camera_entries
    from .space_axismeld_view import _view_origin
    source = _view_origin(context)
    origin = menubar_runtime.resolve_source(context)
    layout.operator_context = 'EXEC_REGION_WIN'
    for command, (_, label) in panel_camera_entries.ROWS.items():
        if (command == 'panel.new_perspective') != (projection == 'PERSP'):
            continue
        row = layout.row()
        row.enabled = False
        if source and origin and origin.area == context.area:
            with menubar_runtime._override(origin):
                row.enabled = panel_camera_create.available(bpy.context, command)[0]
        op = row.operator('view3d.axismeld_panel_camera_create', text=iface(label),
                          translate=False, icon='CAMERA_DATA')
        op.command, op.source = command, source


def _draw_camera_projection(layout, context, projection):
    from axismeld import camera_views, view_bookmarks
    from axismeld.hotbox_catalog import _view_items
    from .space_axismeld_layout import _t
    from .space_axismeld_view import _view_origin
    if not is_maya(context):
        return
    axes = _view_items('panel.axis')
    layout.operator_context = 'EXEC_REGION_WIN'
    for entry in (axes[:1] if projection == 'PERSP' else axes[1:]):
        op = layout.operator('wm.axismeld_command', text=iface(entry['label']), translate=False)
        op.command = entry['command']

    source = _view_origin(context)
    view = context.space_data
    if (source and context.mode == 'OBJECT' and view_bookmarks.available(view) and
            not view.local_view and not getattr(view, 'mirror_xr_session', False)):
        cameras = sorted((obj for obj in camera_views.panel_targets(context) if obj.data.type == projection),
                         key=lambda obj: (obj.name_full.casefold(), obj.session_uid))
        if cameras:
            layout.separator()
        if len(cameras) >= 2:
            search = layout.row()
            search.operator_context = 'INVOKE_REGION_WIN'
            op = search.operator('view3d.axismeld_find_panel_camera', translate=False, icon='VIEWZOOM',
                                 text=_t(context, 'Find Camera by Name...', '按名查找摄影机…'))
            op.source, op.projection = source, projection
        # The filtered search includes every camera. Keep this flyout short on production shots.
        if len(cameras) <= 12:
            for obj in cameras:
                _draw_camera_link(layout, context, obj, source)
        elif view.region_3d.view_perspective == 'CAMERA' and view.camera in cameras:
            _draw_camera_link(layout, context, view.camera, source)
    layout.separator()
    if projection == 'PERSP':
        _draw_camera_create(layout, context, projection)
    else:
        layout.menu('VIEW3D_MT_axismeld_new_orthographic',
                    text=_t(context, 'New', '新建'), translate=False, icon='CAMERA_DATA')


class VIEW3D_MT_axismeld_perspective(Menu):
    bl_label = 'Perspective'

    def draw(self, context):
        _draw_camera_projection(self.layout, context, 'PERSP')


class VIEW3D_MT_axismeld_orthographic(Menu):
    bl_label = 'Orthographic'

    def draw(self, context):
        _draw_camera_projection(self.layout, context, 'ORTHO')


class VIEW3D_MT_axismeld_new_orthographic(Menu):
    bl_label = 'New Orthographic Camera'

    def draw(self, context):
        _draw_camera_create(self.layout, context, 'ORTHO')


class VIEW3D_MT_axismeld_panel_cameras(Menu):
    bl_label = 'Look Through Camera'

    def draw(self, context):
        from axismeld import camera_views, view_bookmarks
        from .space_axismeld_layout import _t
        from .space_axismeld_view import _view_origin

        layout = self.layout
        layout.operator_context = 'EXEC_REGION_WIN'
        view = context.space_data
        source = _view_origin(context)
        if (not source or not is_maya(context) or context.mode != 'OBJECT' or
                not view_bookmarks.available(view) or view.local_view or
                getattr(view, 'mirror_xr_session', False)):
            layout.label(text=_t(context, 'Use an unlocked single viewport', '请使用未锁定的单个视窗'),
                         translate=False, icon='INFO')
            return
        cameras = sorted(camera_views.panel_targets(context), key=lambda obj: obj.name_full.casefold())
        if not cameras:
            layout.label(text=_t(context, 'No visible perspective or orthographic cameras',
                                 '当前没有可见的透视或正交摄影机'), translate=False, icon='INFO')
            return
        if len(cameras) >= 2:
            search = layout.row()
            search.operator_context = 'INVOKE_REGION_WIN'
            search.operator('view3d.axismeld_find_panel_camera',
                            text=_t(context, 'Find Camera by Name...', '按名查找摄影机…'),
                            translate=False, icon='VIEWZOOM').source = source
            layout.separator()
        from .space_axismeld_menubar import section_row
        for kind, en, zh in (('PERSP', 'Perspective', '透视'), ('ORTHO', 'Orthographic', '正交')):
            group = [obj for obj in cameras if obj.data.type == kind]
            if not group:
                continue
            section_row(layout, context).label(text=_t(context, en, zh), translate=False)
            for obj in group:
                _draw_camera_link(layout, context, obj, source)


class VIEW3D_OT_axismeld_look_through_selected(Operator):
    bl_idname = 'view3d.axismeld_look_through_selected'
    bl_label = 'Look Through Selected'
    bl_description = 'Look through the selected camera, light or object in this view only'
    bl_options = {'INTERNAL'}
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    camera_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return look_target(context) is not None

    def execute(self, context):
        camera = look_target(context)
        if (not camera or str(camera.session_uid) != self.camera_uid or
                _panel_token(context, context.area) != self.token):
            return {'CANCELLED'}
        return look_through_selected(context)


class SCREEN_OT_axismeld_change_panel(Operator):
    bl_idname = 'screen.axismeld_change_panel'
    bl_label = 'Change Panel'
    bl_options = {'INTERNAL'}
    editor: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_origin: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    node_target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _TARGETS, _t
        if properties.editor == 'VIEW_3D':
            return _t(context, 'Return to the 3D view in this panel', '返回此面板原有的 3D 视图')
        en, zh, _ = _TARGETS.get(properties.editor, ('Editor', '编辑器', None))
        if properties.editor == 'OUTLINER':
            from axismeld.menubar_actions import OUTLINER_HINT
            return _t(context, OUTLINER_HINT, '切换到已有的大纲视图，没有时打开一个')
        return _t(context, 'Show ' + en + ' in this panel', '在当前面板显示' + zh)

    def execute(self, context):
        from .space_axismeld_layout import _TARGETS
        if self.editor not in _TARGETS or not _panel_enabled(context):
            return {'CANCELLED'}
        if self.choice_origin and (
                not hotbox_panel_available(context) or self.choice_origin != _choice_origin(context) or
                not any(self.editor in keys for _, keys in _PANEL_CHOICES.values()) or
                panel_target_id(context, self.editor) is None):
            return {'CANCELLED'}
        area = next((a for a in context.screen.areas if _panel_token(context, a) == self.token), None)
        if area is None:
            return {'CANCELLED'}
        restoring = self.editor == 'VIEW_3D'
        if restoring:
            if not _has_view(area):
                return {'CANCELLED'}
        elif area.type != 'VIEW_3D' or area != context.area:
            return {'CANCELLED'}
        target = _PANEL_SUBTYPES.get(self.editor, self.editor)
        node = panel_node_create.target(context, target) if self.node_target else None
        if self.node_target and (not self.choice_origin or not node or repr(node) != self.node_target):
            return {'CANCELLED'}
        if target == 'OUTLINER':
            from axismeld.menubar_actions import focus_outliner
            result = focus_outliner()
            if result is not None:
                return result
        try:
            area.ui_type = target
            if area.ui_type == target:
                if node:
                    panel_node_create.show_after_switch(context, area, target, node)
                return {'FINISHED'}
        except (TypeError, ValueError, RuntimeError) as error:
            self.report({'WARNING'}, str(error))
        # A missing subtype must never strand the user in the wrong editor.
        if not restoring and _has_view(area):
            area.type = 'VIEW_3D'
        return {'CANCELLED'}


def _panel_button(layout, context, area, key, text, icon):
    op = layout.operator('screen.axismeld_change_panel', text=text, translate=False, icon=icon)
    op.editor, op.token = key, _panel_token(context, area)


def _panel_group(index, name):
    def draw(self, context):
        from .space_axismeld_layout import _GROUPS, _t
        if context.area.type != 'VIEW_3D' or not is_maya(context):
            return
        self.layout.enabled = _panel_enabled(context)
        for key, en, zh, icon in _GROUPS[index][2]:
            if key == 'VIEW_3D':
                self.layout.label(text=_t(context, en, zh), translate=False, icon='CHECKMARK')
            else:
                _panel_button(self.layout, context, context.area, key, _t(context, en, zh), icon)
    return type('VIEW3D_MT_axismeld_panel_group_' + str(index), (Menu,), {
        '__module__': __name__, 'bl_label': name, 'draw': draw})


def _panel_groups():
    from .space_axismeld_layout import _GROUPS
    return tuple(_panel_group(i, name) for i, (name, _, _) in enumerate(_GROUPS))


class VIEW3D_MT_axismeld_panel_layouts(Menu):
    bl_label = 'Layouts'

    @classmethod
    def poll(cls, context):
        return is_maya(context) and getattr(context.area, 'type', None) == 'VIEW_3D'

    def draw(self, context):
        from .space_axismeld_layout import _t
        from .space_axismeld_workspaces import _pending as pending_workspaces
        view = self.layout
        view.operator_context = 'INVOKE_REGION_WIN'
        label = ('Single View', '单视图') if context.space_data.region_quadviews else ('Four View', '四视图')
        view.operator('screen.region_quadview', text=_t(context, *label), translate=False, icon='AREA_DOCK')
        view.separator()
        pair = view.column()
        pair.enabled = context.window.as_pointer() not in pending_workspaces
        pair.operator_context = 'EXEC_REGION_WIN'
        pair.operator('view3d.axismeld_side_by_side', text=iface('Two Panes Side by Side'),
                      translate=False, icon='SPLIT_VERTICAL')
        pair.operator('view3d.axismeld_stacked', text=iface('Two Panes Stacked'),
                      translate=False, icon='SPLIT_HORIZONTAL')
        pair.separator()
        for side in ('top', 'left', 'bottom', 'right'):
            pair.operator('view3d.axismeld_split_' + side, text=iface('Three Panes Split ' + side.title()),
                          translate=False)
        pair.separator()
        count = sum(area.type == 'VIEW_3D' for area in context.screen.areas)
        label = 'Close Both Added Panes' if count == 3 else 'Close Added Pane'
        previous = iface('Previous Arrangement') + ' (' + iface(label) + ')'
        pair.operator('view3d.axismeld_previous_arrangement', text=previous, translate=False, icon='BACK')


class VIEW3D_MT_axismeld_panels(Menu):
    bl_label = 'Panels'

    @classmethod
    def poll(cls, context):
        return is_maya(context) and getattr(context.area, 'type', None) == 'VIEW_3D'

    def draw(self, context):
        from .space_axismeld_layout import _GROUPS, _t
        layout = self.layout
        from .space_axismeld_view import header_choice
        header_choice(layout, context)
        layout.menu('VIEW3D_MT_editor_menus', text=_t(context, 'Mode Menus', '模式菜单'),
                    icon='MENU_PANEL', translate=False)
        layout.separator()
        view = layout.column()
        view.operator_context = 'INVOKE_REGION_WIN'
        if context.mode in {'OBJECT', 'EDIT_MESH'}:
            # The View menu still hosts Blender's full Viewpoint and Cameras menus.
            view.menu('VIEW3D_MT_axismeld_perspective', text=_t(context, 'Perspective', '透视'),
                      translate=False, icon='VIEW_PERSPECTIVE')
            view.menu('VIEW3D_MT_axismeld_orthographic', text=_t(context, 'Orthographic', '正交'),
                      translate=False, icon='VIEW_ORTHO')
            from axismeld import menubar_actions
            key = menubar_actions.STEREO
            token = menubar_runtime.source_token(context)
            stereo = view.row()
            stereo.enabled, reason = menubar_runtime.available(context, 'action', key, token)
            op = stereo.operator('wm.axismeld_menubar_execute',
                                 text=_t(context, 'Create Stereo Camera...', '创建立体摄影机…'),
                                 translate=False, icon='CAMERA_STEREO')
            op.kind, op.key, op.token, op.reason = 'action', key, token, reason
        else:
            view.menu('VIEW3D_MT_view_viewpoint', text=_t(context, 'Viewpoint', '视向'), translate=False)
            view.menu('VIEW3D_MT_view_cameras', text=_t(context, 'Cameras', '摄影机'), translate=False)
        camera = look_target(context)
        row = view.row(align=True)
        row.operator_context = 'INVOKE_REGION_WIN'
        op = row.operator('view3d.axismeld_look_through_selected', text=iface('Look Through Selected'),
                          translate=False, icon='VIEW_CAMERA')
        op.token = _panel_token(context, context.area)
        op.camera_uid = str(camera.session_uid) if camera else ''
        from .space_axismeld_menubar import gear_button
        settings = row.operator('view3d.axismeld_look_through_options', **gear_button(context, 'Look Through Selected', '*'))
        settings.source_panel = op.token
        settings.target_uid = op.camera_uid
        from axismeld import menubar_actions, viewport_actions
        view.separator()
        token = menubar_runtime.source_token(context)
        add = view.row()
        add.enabled = _panel_enabled(context) and bool(panel_node_create.targets(context))
        add.menu('VIEW3D_MT_axismeld_create_node', text=_t(context, 'Create Node', '创建节点'),
                 translate=False, icon='NODE_INSERT_ON')
        for key in viewport_actions.PANEL_OBJECT_DIALOGS.values():
            action = menubar_actions.ACTIONS[key]
            possible, reason = menubar_runtime.available(context, 'action', key, token)
            stamp = menubar_runtime.editor_stamp(context, key, token) if possible else ''
            entry = view.row()
            entry.enabled = bool(stamp)
            op = entry.operator('wm.axismeld_menubar_execute', text=iface(action['label']),
                                translate=False, icon=action['icon'])
            op.kind, op.key, op.token = 'action', key, token
            op.editor_subject, op.reason = stamp, reason or action['reason']
        view.separator()
        view.menu('VIEW3D_MT_axismeld_panel_layouts', text=_t(context, 'Layouts', '布局'),
                  translate=False, icon='AREA_DOCK')
        saved = view.row()
        saved.enabled = can_manage_layouts(context)
        saved.menu('AXISMELD_MT_general_workspace', text=iface('Manage Workspace Layouts...'),
                   translate=False, icon='WORKSPACE')
        if context.screen.show_fullscreen:
            view.operator('screen.back_to_previous', icon='SCREEN_BACK')
        else:
            view.operator('view3d.axismeld_panel_display', text=_t(context, 'Maximize Panel', '最大化面板'),
                          translate=False, icon='FULLSCREEN_ENTER').command = 'view.maximize_panel'
            view.operator('view3d.axismeld_panel_display', text=_t(context, 'Focus Panel', '专注模式'),
                          translate=False, icon='ZOOM_IN').command = 'view.focus_panel'
        from .space_axismeld_workspaces import _pending as pending_workspaces
        tear = view.column()
        tear.operator_context = 'EXEC_REGION_WIN'
        tear.enabled = _panel_enabled(context) and context.window.as_pointer() not in pending_workspaces
        tear.operator('view3d.axismeld_detach_panel', text=_t(context, 'Tear Off...', '脱离面板…'),
                      translate=False, icon='WINDOW')
        if not context.window.parent or bpy.ops.view3d.axismeld_return_panel.poll():
            restore = tear.operator('screen.axismeld_return_panel',
                                    text=_t(context, 'Dock Panel Back (Close Floating Window)',
                                            '停靠回原位（关闭对应浮窗）'),
                                    translate=False, icon='AREA_DOCK')
            restore.token = _panel_token(context, context.area)
        view.operator('screen.axismeld_panel_copy', text=iface('Tear Off Copy...'), translate=False,
                      icon='WINDOW').token = _panel_token(context, context.area)
        layout.separator()
        from .space_axismeld_menubar import section_row
        section_row(layout, context).label(text=_t(context, 'In This Panel', '在当前面板中打开'), translate=False)
        editors = layout.column()
        editors.enabled = _panel_enabled(context)
        for i, (en, zh, rows) in enumerate(_GROUPS):
            editors.menu('VIEW3D_MT_axismeld_panel_group_' + str(i), text=_t(context, en, zh),
                         translate=False, icon=rows[0][3])
        layout.separator()
        layout.menu('AXISMELD_MT_editors', text=_t(context, 'Open in New Window', '在独立窗口中打开'),
                    translate=False, icon='WINDOW')
        from axismeld import file_references
        token = menubar_runtime.source_token(context)
        row = layout.row()
        row.enabled, reason = menubar_runtime.available(context, 'command', file_references.EDITOR, token)
        op = row.operator('wm.axismeld_menubar_execute', text=iface('Linked Libraries'),
                          translate=False, icon='OUTLINER')
        op.kind, op.key, op.token, op.reason = 'command', file_references.EDITOR, token, reason
        layout.separator()
        layout.operator('screen.axismeld_panel_editor', text=_t(context, 'Panel Editor...', '面板编辑器…'),
                        translate=False, icon='WINDOW')


def _return_header(self, context):
    if is_maya(context) and _has_view(context.area):
        row = self.layout.row(align=True)
        row.enabled = _panel_enabled(context)
        _panel_button(row, context, context.area, 'VIEW_3D', '', 'SCREEN_BACK')


def _return_menu(self, context):
    draw_return_menu(self.layout, context)


def return_menu_rows(context):
    if not is_maya(context):
        return
    from .space_axismeld_layout import _TARGETS, _t
    areas = sorted((a for a in context.screen.areas if _has_view(a)), key=lambda a: (-a.y - a.height, a.x))
    if not areas:
        return
    if len(areas) == 2:
        a, b = areas
        if a.x + a.width <= b.x or b.x + b.width <= a.x:
            areas.sort(key=lambda area: area.x)
            positions = (_t(context, 'Left', '左侧'), _t(context, 'Right', '右侧'))
        else:
            positions = (_t(context, 'Top', '上方'), _t(context, 'Bottom', '下方'))
    else:
        positions = [str(i + 1) for i in range(len(areas))]
    for position, area in zip(positions, areas):
        label = _t(context, 'Return to 3D View', '返回 3D 视图')
        if len(areas) > 1:
            key = next((key for key, ui in _PANEL_SUBTYPES.items() if ui == area.ui_type), area.ui_type)
            en, zh, _ = _TARGETS.get(key, (key, key, None))
            label += f' · {position} · {_t(context, en, zh)}'
        yield area, label


def draw_return_menu(layout, context):
    rows = tuple(return_menu_rows(context))
    if not rows:
        return
    column = layout.column()
    column.enabled = _panel_enabled(context)
    for area, label in rows:
        _panel_button(column, context, area, 'VIEW_3D', label, 'SCREEN_BACK')
    layout.separator()


def _return_hooks():
    headers = ('CLIP', 'CONSOLE', 'DOPESHEET', 'FILEBROWSER', 'GRAPH', 'IMAGE', 'INFO', 'NLA',
               'NODE', 'OUTLINER', 'PROJECT', 'PROPERTIES', 'SEQUENCER', 'SPREADSHEET', 'TEXT', 'USERPREF')
    for prefix in headers:
        yield getattr(bpy.types, prefix + '_HT_header'), _return_header
    for name in ('TOPBAR_MT_window', 'AXISMELD_MT_editors'):
        yield getattr(bpy.types, name), _return_menu


@bpy.app.handlers.persistent
def _reset(_unused):
    from .space_axismeld_layer_bar import reset as reset_display
    from .space_axismeld_channel_controls import reset as reset_controls
    reset_display()
    reset_controls()
    for request in tuple(_plugin_draws):
        request.close()
    _pending.clear()
    _panel_requests.clear()
    _attribute_tabs.clear()
    attribute_tabs.reset()
    attribute_pin.reset()
    attribute_menus.clear()
    _input_rows.clear()
    _anim_views.clear()
    track_bar.reset()
    _channel_selection.clear()
    channel_values.reset()
    channel_points.reset()
    point_clipboard.reset()
    channel_sync.reset()
    channel_attributes.reset()
    channel_links.reset()
    channel_keys.reset()
    _channel_filters.clear()
    _scrub_targets.clear()
    _scrub_preview.clear()
    _channel_clipboard.clear()
    _lead_searches.clear()


def register_props():
    attribute_menus.register()
    bpy.types.UI_MT_button_context_menu.append(_channel_context)
    for host, draw in _return_hooks():
        (host.append if draw is _return_header else host.prepend)(draw)
    if _reset not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(_reset)


def unregister_props():
    attribute_menus.unregister()
    bpy.types.UI_MT_button_context_menu.remove(_channel_context)
    for host, draw in _return_hooks():
        host.remove(draw)
    _reset(None)
    if _reset in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_reset)


classes = (
    SCREEN_OT_axismeld_change_panel,
    SCREEN_OT_axismeld_return_panel,
    SCREEN_OT_axismeld_panel_copy,
    VIEW3D_OT_axismeld_panel_camera,
    VIEW3D_OT_axismeld_find_panel_camera,
    VIEW3D_MT_axismeld_perspective,
    VIEW3D_MT_axismeld_orthographic,
    VIEW3D_MT_axismeld_new_orthographic,
    VIEW3D_MT_axismeld_panel_cameras,
    VIEW3D_OT_axismeld_look_through_selected,
    *_panel_groups(),
    VIEW3D_MT_axismeld_create_node,
    VIEW3D_MT_axismeld_panel_layouts,
    VIEW3D_MT_axismeld_panels,
    SCREEN_OT_axismeld_dock_page,
    SCREEN_OT_axismeld_properties_window,
    UI_OT_axismeld_pin_attribute,
    *attribute_tabs.classes,
    *attribute_pin.classes,
    *attribute_menus.classes,
    UI_OT_axismeld_attribute_tab,
    UI_OT_axismeld_channel_input,
    OUTLINER_OT_axismeld_layer_members,
    OUTLINER_OT_axismeld_layer_tab,
    ANIM_OT_axismeld_animation_track,
    *track_bar.classes,
    UI_OT_axismeld_channel_filter,
    *channel_values.classes,
    *channel_points.classes,
    *point_clipboard.classes,
    *channel_presets.classes,
    UI_OT_axismeld_channel_lead,
    VIEW3D_MT_axismeld_channel_types,
    VIEW3D_MT_axismeld_channel_filter,
    *channel_sync.classes,
    *channel_attributes.classes,
    *channel_editors.classes,
    *channel_links.classes,
    *channel_keys.classes,
    UI_OT_axismeld_select_channel,
    ANIM_OT_axismeld_channel_scrub,
    UI_OT_axismeld_copy_channels,
    UI_OT_axismeld_copy_channel_paths,
    UI_OT_axismeld_channel_action,
    VIEW3D_MT_axismeld_channel_freeze,
    VIEW3D_MT_axismeld_channel_groups,
    VIEW3D_MT_axismeld_channel_actions,
    VIEW3D_MT_axismeld_channel_select,
    VIEW3D_MT_axismeld_channel_edit,
    VIEW3D_MT_axismeld_channel_object,
    VIEW3D_MT_axismeld_channel_bar,
    VIEW3D_PT_axismeld_channel_bar,
    VIEW3D_PT_axismeld_channels,
    VIEW3D_PT_axismeld_layer_bar,
    VIEW3D_PT_axismeld_layers,
    PROPERTIES_PT_axismeld_channel_bar,
    PROPERTIES_PT_axismeld_channels,
    PROPERTIES_PT_axismeld_modifier_bar,
    PROPERTIES_PT_axismeld_modifiers,
    PROPERTIES_PT_axismeld_layer_bar,
    PROPERTIES_PT_axismeld_layers,
    VIEW3D_PT_axismeld_attributes,
    *normal_toolkit.classes,
    *normal_transfer.classes,
    VIEW3D_PT_axismeld_modeling,
    VIEW3D_PT_axismeld_normals,
)
