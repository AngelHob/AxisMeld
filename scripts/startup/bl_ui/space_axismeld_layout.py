# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""The General workspace uses live Blender menus, editors and operators."""
import bpy
from bpy.types import Menu, Operator, Panel
from bpy.props import StringProperty, BoolProperty
from axismeld import cad_commands, interface_switch, menubar_runtime, paint_return, popup_choices, toolbox_recent
from axismeld.modeling_common import BAR_BITS as _BAR_BITS
from axismeld.workflows import PRIMITIVES as _PRIMITIVES, TOOLS as _TOOLS, SHELVES as _SHELVES, SETS_ZH as _SETS_ZH
from axismeld.workflows.modeling import SHELF_TOOL_ICONS
from axismeld.workflows.shared import TOOLBOX
from axismeld.workflows import validate_shortcuts
from bl_ui import space_axismeld_command as command
from bl_ui import space_axismeld_status_snap as status_snap
from bl_ui import space_axismeld_menubar as bar, space_axismeld_quick as quick, space_axismeld_masks as masks


def _tagged(workspace):
    return workspace is not None and workspace.get('axismeld_maya_layout') == 1


def is_maya_panel(context):
    """A detached editor shares the workspace but owns its screen and its return path."""
    window = getattr(context, 'window', None)
    return bool(window and _tagged(context.workspace) and context.screen == window.screen and
                not context.screen.is_temporary and
                (not window.parent or window.parent.workspace == context.workspace) and
                (bar.enabled(context) if bpy.app.factory_startup else
                 not context.preferences.view.use_axismeld_blender_ui))


def is_maya(context):
    return is_maya_panel(context) and not context.window.parent


def _set_keymap(context, name):
    configs = context.window_manager.keyconfigs
    if configs.active.name == name:
        return True
    if name in configs:
        configs.active = configs[name]
    else:
        path = bpy.utils.preset_find(name, 'keyconfig')
        if not path or not bpy.utils.keyconfig_set(path):
            return False
    configs.update()
    return configs.active.name == name


# A compatibility round trip should return to each window's existing screen,
# even if a workspace is renamed. Never retain RNA references across a load.
_interface_workspaces = {}
_interface_pending = {}


def _window_key(window, native):
    return window.as_pointer(), window.stereo_3d_display.as_pointer(), native


def remember_interface(window):
    _interface_workspaces[_window_key(window, not _tagged(window.workspace))] = window.workspace.session_uid


def queue_interface_window(window, target):
    # Workspace notifications are deduplicated by target, ignoring the window.
    # Queue one per event loop so two windows can share the same workspace.
    key = _window_key(window, not _tagged(target))
    _interface_pending[key] = window.workspace.session_uid, target.session_uid
    if not bpy.app.timers.is_registered(_next_interface_window):
        bpy.app.timers.register(_next_interface_window, first_interval=.02)


def _next_interface_window():
    if not _interface_pending:
        return None
    key, (origin, target) = _interface_pending.popitem()
    native = bpy.context.preferences.view.use_axismeld_blender_ui
    window = next((w for w in bpy.context.window_manager.windows
                   if not w.parent and not w.screen.is_temporary and _window_key(w, native) == key), None)
    if window and window.workspace.session_uid == origin:
        workspace = next((w for w in bpy.data.workspaces if w.session_uid == target), None)
        if workspace and _tagged(workspace) != native:
            window.workspace = workspace
    return .02 if _interface_pending else None


def _open_maya_workspace(context, *, fresh=False):
    # The native operator can also select a pre-existing project workspace.
    # Only the newly allocated layout needs initial display settings.
    from .space_outliner import init_maya_outliner
    existing = {w.session_uid for w in bpy.data.workspaces}
    result = bpy.ops.workspace.axismeld_maya('EXEC_DEFAULT', False, fresh=fresh)
    if result == {'FINISHED'} and not context.preferences.view.use_axismeld_blender_ui:
        for workspace in bpy.data.workspaces:
            if workspace.session_uid not in existing and _tagged(workspace):
                workspace['axismeld_layout_release'] = bpy.app.axismeld_version
                workspace['axismeld_builtin'] = 'GENERAL'
                for screen in workspace.screens:
                    for area in screen.areas:
                        init_maya_outliner(area.spaces.active)
    return result


def _apply_interface(context, *, switching=False):
    """Use the selected profile, never a layout flag from a loaded file."""
    native = context.preferences.view.use_axismeld_blender_ui
    manager = context.window_manager
    windows = [w for w in manager.windows if not w.parent and not w.screen.is_temporary]
    if not windows:
        return False

    if native:
        # The native profile owns its own preset (including Industry Compatible).
        if manager.keyconfigs.active.name == bar.PRESET_NAME and not _set_keymap(context, 'Blender'):
            return False
    elif not _set_keymap(context, bar.PRESET_NAME):
        return False

    _interface_pending.clear()
    targets = set()
    for window in windows:
        with context.temp_override(window=window):
            if not native and window == windows[0] and _window_key(window, False) not in _interface_workspaces:
                from .space_axismeld_workspaces import restore_startup
                if restore_startup(context):
                    targets.update(w.session_uid for w in bpy.data.workspaces if _tagged(w))
                    continue
            if _tagged(window.workspace) != native:
                continue
            remember_interface(window)
            uid = _interface_workspaces.get(_window_key(window, native))
            candidates = [w for w in bpy.data.workspaces if _tagged(w) != native]
            target = next((w for w in candidates if w.session_uid == uid), None)
            if target is None and native:
                target = next((w for w in candidates if w.name == 'Layout'), None)
            if target is None and candidates:
                target = candidates[0]
            if target is None:
                if native:
                    result = bpy.ops.workspace.append_activate(
                        'EXEC_DEFAULT', False, idname='Layout', filepath='<startup.blend>')
                else:
                    result = _open_maya_workspace(context)
                if result != {'FINISHED'}:
                    return False
                targets.update(w.session_uid for w in bpy.data.workspaces if _tagged(w) != native)
                continue
            if switching or target.session_uid in targets:
                queue_interface_window(window, target)
            else:
                targets.add(target.session_uid)
                window.workspace = target
    return True


@bpy.app.handlers.persistent
def _load_interface(_filepath):
    interface_switch.cancel()
    quick.reset()
    command.reset()
    _interface_pending.clear()
    _interface_workspaces.clear()
    _recent_tools.clear()
    _tool_requests.clear()
    toolbox_recent.subscribe()
    from .space_axismeld_workspaces import rebind
    rebind(_filepath)
    # Command-line factory startup is the upstream clean-room diagnostic mode.
    if bpy.app.background or bpy.app.factory_startup:
        return
    if not _apply_interface(bpy.context):
        # Native window geometry can be unavailable during window creation. Retry
        # on the main loop, never across file loads or after a user changes mode.
        if not bpy.app.timers.is_registered(_retry_interface):
            bpy.app.timers.register(_retry_interface)


def _retry_interface():
    if not _apply_interface(bpy.context):
        print('AxisMeld: could not activate the requested workspace. Check window size and keymap.')


class WM_OT_axismeld_interface_mode(Operator):
    bl_idname = 'wm.axismeld_interface_mode'
    bl_label = 'Switch Interface'
    bl_options = {'INTERNAL'}

    native: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(context.area and context.area.type in {'TOPBAR', 'PREFERENCES'} and
                    not bpy.app.background)

    @classmethod
    def description(cls, context, properties):
        name = 'Blender' if properties.native else 'AxisMeld'
        return _t(context,
                  f'Switch to {name} with its own layout, shortcuts and preferences. Keep this project open',
                  f'切换到 {name} 的界面、快捷键和个人偏好，保留当前工程')

    def execute(self, context):
        if not interface_switch.request(context, self.native):
            self.report({'WARNING'}, _t(context, 'Finish the current tool or workspace change first',
                                        '请先结束当前工具或等待工作区切换完成'))
            return {'CANCELLED'}
        return {'FINISHED'}


def draw_interface_switch(layout, context):
    if (bpy.app.factory_startup or context.window.parent or context.screen.is_temporary or
            context.screen.show_fullscreen):
        return
    native = context.preferences.view.use_axismeld_blender_ui
    layout.operator('wm.axismeld_interface_mode', icon='ARROW_LEFTRIGHT',
                    text='AxisMeld' if native else 'Blender', translate=False).native = not native


def _t(context, english, chinese):
    view = context.preferences.view
    return chinese if view.use_translate_interface and view.language.startswith('zh') else english


def _source(context):
    return menubar_runtime.resolve_source(context)


def _view(source):
    return bpy.context.temp_override(window=source.window, area=source.area, region=source.region)


# One group per editor use. Subtypes (UV, individual node trees and Timeline)
# enter the native editor directly instead of relying on its last-used subtype.
_GROUPS = (
    ('General Editors', '常规编辑器', (
        ('OUTLINER', 'Outliner', '大纲视图', 'OUTLINER'),
        ('PROPERTIES', 'Properties', '属性', 'WINDOW'),
        ('VIEW_3D', '3D Viewport', '3D 视图', 'VIEW3D'),
        ('SPREADSHEET', 'Spreadsheet', '电子表格', 'SPREADSHEET'),
        ('PREFERENCES', 'Preferences', '偏好设置', 'OPTIONS'))),
    ('Modeling Editors', '建模编辑器', (
        ('UV', 'UV Editor', 'UV 编辑器', 'UV'),
        ('IMAGE_EDITOR', 'Image Editor', '图像编辑器', 'IMAGE'),
        ('GeometryNodeTree', 'Geometry Nodes', '几何节点', 'GEOMETRY_NODES'),
        ('TextureNodeTree', 'Texture Nodes', '纹理节点', 'TEXTURE'))),
    ('Animation Editors', '动画编辑器', (
        ('GRAPH_EDITOR', 'Graph Editor', '曲线图编辑器', 'GRAPH'),
        ('DRIVERS', 'Drivers', '驱动器', 'DRIVER'),
        ('DOPESHEET_EDITOR', 'Dope Sheet', '摄影表', 'ACTION'),
        ('TIMELINE', 'Timeline', '时间轴', 'TIME'),
        ('NLA_EDITOR', 'Nonlinear Animation', '非线性动画', 'NLA'))),
    ('Rendering Editors', '渲染编辑器', (
        ('ShaderNodeTree', 'Shader Editor', '着色器编辑器', 'NODE_MATERIAL'),
        ('CompositorNodeTree', 'Compositor', '合成器', 'NODE_COMPOSITING'),
        ('SEQUENCE_EDITOR', 'Video Sequencer', '视频序列编辑器', 'SEQUENCE'),
        ('CLIP_EDITOR', 'Movie Clip Editor', '影片剪辑编辑器', 'TRACKER'))),
    ('Files and Projects', '文件与项目', (
        ('FILE_BROWSER', 'File Browser', '文件浏览器', 'FILEBROWSER'),
        ('ASSETS', 'Asset Browser', '资产浏览器', 'ASSET_MANAGER'),
        ('PROJECT', 'Project', '项目', 'FILE_BLEND'))),
    ('Developer Tools', '脚本与诊断', (
        ('TEXT_EDITOR', 'Text Editor', '文本编辑器', 'TEXT'),
        ('CONSOLE', 'Python Console', 'Python 控制台', 'CONSOLE'),
        ('INFO', 'Info', '信息', 'INFO'))),
)
_TARGETS = {key: (en, zh, icon) for _, _, rows in _GROUPS for key, en, zh, icon in rows}


class SCREEN_OT_axismeld_open_editor(Operator):
    bl_idname = 'screen.axismeld_open_editor'
    bl_label = 'Open Blender Editor'
    bl_options = {'INTERNAL'}
    editor: StringProperty(options={'SKIP_SAVE'})
    axismeld_shelf_index: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_tip: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        en, zh, _ = _TARGETS.get(properties.editor, ('Editor', '编辑器', None))
        if properties.editor == 'OUTLINER' and is_maya_panel(context):
            from axismeld.menubar_actions import OUTLINER_HINT
            original = _t(context, OUTLINER_HINT, '切换到已有的大纲视图，没有时打开一个')
        else:
            original = _t(context, 'Open ' + en + ' in a separate window', '在独立窗口中打开' + zh)
        extra = getattr(properties, 'axismeld_shelf_tip', '')
        return extra + '\n' + original if extra else original

    def execute(self, context):
        if self.editor not in _TARGETS:
            return {'CANCELLED'}
        if self.editor == 'OUTLINER':
            from axismeld.menubar_actions import focus_outliner
            result = focus_outliner()
            if result is not None:
                return result
        manager = context.window_manager
        screens = {w.screen.as_pointer() for w in manager.windows}
        before = {w.as_pointer() for w in manager.windows}
        if 'FINISHED' not in bpy.ops.wm.window_new('EXEC_DEFAULT', False):
            return {'CANCELLED'}
        windows = [w for w in manager.windows if w.as_pointer() not in before]
        if len(windows) != 1:
            return {'CANCELLED'}
        win = windows[0]
        try:
            if win.screen.as_pointer() in screens or len(win.screen.areas) != 1:
                raise RuntimeError('Expected a new single-editor window')
            area = win.screen.areas[0]
            with context.temp_override(window=win, area=area):
                if area.type == 'VIEW_3D' and is_maya_panel(context):
                    area.spaces.active.show_region_header = True
                    area.spaces.active.show_region_tool_header = True
                if self.editor in {'ShaderNodeTree', 'GeometryNodeTree', 'CompositorNodeTree', 'TextureNodeTree'}:
                    area.type = 'NODE_EDITOR'
                    area.spaces.active.tree_type = self.editor
                    assert area.spaces.active.tree_type == self.editor
                elif self.editor in {'UV', 'TIMELINE', 'DRIVERS', 'ASSETS'}:
                    area.ui_type = self.editor
                    assert area.ui_type == self.editor
                else:
                    area.type = self.editor
                    assert area.type == self.editor
                    if self.editor == 'SEQUENCE_EDITOR' and not context.preferences.view.use_axismeld_blender_ui:
                        area.spaces.active.view_type = 'SEQUENCER_PREVIEW'
                from axismeld.menubar_actions import initialize_new_editor
                initialize_new_editor(context, hierarchy=self.editor == 'OUTLINER')
            return {'FINISHED'}
        except (AssertionError, ReferenceError, RuntimeError, TypeError, ValueError) as error:
            with context.temp_override(window=win):
                bpy.ops.wm.window_close('EXEC_DEFAULT', False)
            self.report({'WARNING'}, str(error) or self.editor)
            return {'CANCELLED'}


def _editor(layout, context, key, *, icon_only=False, index=-1, appearance=None, custom_tip='',
            shelf_view='DEFAULT'):
    en, zh, icon = _TARGETS[key]
    if index >= 0:
        style = appearance or {}
        icon = style.get('icon') or icon
        layout.context_string_set('axismeld_help', style.get('tip') or style.get('label') or _t(context, en, zh))
    caption = '' if icon_only else _t(context, en, zh)
    if index >= 0 and shelf_view in {'TEXT', 'BOTH'}:
        caption = style.get('label') or _t(context, en, zh)
        if shelf_view == 'TEXT':
            icon = 'NONE'
    op = layout.operator('screen.axismeld_open_editor', text=caption,
                         icon=icon, translate=False)
    op.editor, op.axismeld_shelf_index, op.axismeld_shelf_key = key, index, '@' + key
    if custom_tip:
        op.axismeld_shelf_tip = custom_tip


def _group(index):
    name, _, rows = _GROUPS[index]
    def draw(self, context):
        for key, *_ in rows:
            _editor(self.layout, context, key)
    return type('AXISMELD_MT_editor_group_' + str(index), (Menu,), {
        '__module__': __name__, 'bl_label': name, 'draw': draw})


def draw_editor_groups(layout, context):
    for i, (en, zh, rows) in enumerate(_GROUPS):
        layout.menu('AXISMELD_MT_editor_group_' + str(i), text=_t(context, en, zh),
                    icon=rows[0][3], translate=False)


class AXISMELD_MT_editors(Menu):
    bl_label = 'Editors'

    def draw(self, context):
        draw_editor_groups(self.layout, context)
        self.layout.separator()
        self.layout.menu('TOPBAR_MT_window', text=_t(context, 'Window Commands', '窗口命令'))


def _hidden_bars(context):
    mask = context.workspace.get('axismeld_hidden_bars', 0)
    return mask if type(mask) is int else 0


def _bar_switch(layout, context, element, text):
    hidden = _hidden_bars(context) & _BAR_BITS[element]
    cell = layout.row()
    cell.enabled = context.workspace.get('axismeld_layout_locked') != 1
    op = cell.operator('screen.axismeld_bar', text=text, translate=False,
                       icon='CHECKBOX_DEHLT' if hidden else 'CHECKBOX_HLT')
    op.element = element


class AXISMELD_MT_ui_elements(Menu):
    bl_label = 'UI Elements'

    def draw(self, context):
        from axismeld.window_elements import compact_choice
        if is_maya(context) and not context.screen.show_fullscreen:
            action, source = compact_choice(context)
            label = {'HIDE': ('Compact Interface', '精简界面'),
                     'RESTORE': ('Exit Compact Interface', '退出精简界面'),
                     'SHOW': ('Show All UI Elements', '显示全部界面元素')}[action]
            op = self.layout.operator('screen.axismeld_ui_elements', text=_t(context, *label), translate=False)
            op.action, op.compact_source = action, source
            self.layout.separator()
        if _top_menu_set(context) != 'BLENDER':
            _bar_switch(self.layout, context, 'MAIN_MENU', _t(context, 'Main Menubar', '主菜单栏'))
        _bar_switch(self.layout, context, 'MODEL', _t(context, 'Model Editor Icon Bar', '模型视图按钮栏'))
        for key, en, zh in (('STATUS', 'Status Line', '状态行'), ('SHELF', 'Shelf', '工具架'),
                            ('TABS', 'Shelf Tabs', '工具架选项卡'), ('RANGE', 'Range Slider', '范围滑块'),
                            ('COMMAND', 'Command Line', '命令行'), ('HELP', 'Help Line', '帮助行')):
            _bar_switch(self.layout, context, key, _t(context, en, zh))
        self.layout.menu('AXISMELD_MT_status_buttons', text=_t(context, 'Status Line Buttons', '状态行按钮'),
                         translate=False)
        from .space_axismeld_view import header_choice
        header_choice(self.layout, context)
        source = _source(context)
        if source:
            self.layout.separator()
            view = source.area.spaces.active
            self.layout.prop(view, 'show_region_header', text=_t(context, 'View Header', '视图标题栏'))
            self.layout.prop(view, 'show_region_tool_header', text=_t(context, 'Tool Settings', '工具设置'))
            self.layout.prop(view, 'show_region_ui', text=_t(context, 'Sidebar', '侧栏'))


class AXISMELD_MT_native_ui(Menu):
    bl_label = 'AxisMeld'

    def draw(self, context):
        layout = self.layout
        layout.operator('screen.userpref_show', text=_t(context, 'Preferences', '偏好设置'),
                        translate=False, icon='PREFERENCES').section = 'INTERFACE'
        layout.menu('AXISMELD_MT_ui_elements', text=_t(context, 'UI Elements', '用户界面元素'), icon='WINDOW')
        layout.menu('TOPBAR_MT_editor_menus', text=_t(context, 'All Main Menus', '完整主菜单'))
        layout.menu('AXISMELD_MT_editors', text=_t(context, 'Editors', '编辑器'))
        layout.separator()
        layout.template_ID(context.window, 'scene', new='scene.new', unlink='scene.delete')
        layout.template_search(context.window, 'view_layer', context.scene, 'view_layers',
                               new='scene.view_layer_add', unlink='scene.view_layer_remove')
        layout.operator('wm.search_menu', icon='VIEWZOOM')


class WORKSPACE_OT_axismeld_rename_workspace(Operator):
    """Rename the workspace in this project, independently of saved layout profiles"""
    bl_idname = 'workspace.axismeld_rename_workspace'
    bl_label = 'Rename Workspace'
    bl_options = {'INTERNAL'}

    name: StringProperty(name='Name', options={'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return is_maya_panel(context) and not context.workspace.is_property_readonly('name')

    def invoke(self, context, event):
        self.token = str(context.workspace.session_uid)
        self.name = context.workspace.name
        title = _t(context, 'Rename Project Workspace', '重命名工程工作区')
        return context.window_manager.invoke_props_dialog(self, width=300, title=title, translate=False)

    def execute(self, context):
        if self.token != str(context.workspace.session_uid) or not self.name.strip():
            return {'CANCELLED'}
        context.workspace.name = self.name
        return {'FINISHED'}


def _workspace_menu(layout, context, *, extra=False):
    from .space_axismeld_workspaces import draw_menu
    draw_menu(layout, context, extra=extra)
    layout.operator('workspace.duplicate', icon='DUPLICATE', text=_t(context, 'Duplicate Workspace', '复制当前工作区'))
    layout.operator('workspace.axismeld_rename_workspace', icon='GREASEPENCIL', translate=False,
                    text=_t(context, 'Rename Workspace…', '重命名当前工作区…'))


class AXISMELD_MT_general_workspace(Menu):
    bl_label = 'Workspaces'

    def draw(self, context):
        _workspace_menu(self.layout, context)


class AXISMELD_MT_workspace_extras(Menu):
    bl_label = 'Other Workspaces and Settings'

    def draw(self, context):
        _workspace_menu(self.layout, context, extra=True)


class WORKSPACE_OT_axismeld_layout_lock(Operator):
    bl_idname = 'workspace.axismeld_layout_lock'
    bl_label = 'Lock Workspace Layout'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return is_maya(context)

    @classmethod
    def description(cls, context, properties):
        return _t(context,
                  'Lock or unlock docking, undocking, area splitting, joining and resizing in this workspace only. '
                  'View navigation and scene editing remain available.',
                  '锁定或解锁当前工作区的停靠、取消停靠、区域拆分、合并和边界调整。仍可操作视图和编辑场景。')

    def execute(self, context):
        workspace = context.workspace
        workspace['axismeld_layout_locked'] = int(workspace.get('axismeld_layout_locked') != 1)
        from .space_axismeld_shelf import _redraw
        _redraw(context)
        for area in context.screen.areas:
            area.tag_redraw()
        return {'FINISHED'}


class WORKSPACE_OT_axismeld_choose_workspace(Operator):
    bl_idname = 'workspace.axismeld_choose_workspace'
    bl_label = 'Switch Workspace'
    bl_options = {'INTERNAL'}
    name: StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        workspace = bpy.data.workspaces.get(self.name)
        if not _tagged(workspace):
            return {'CANCELLED'}
        from .space_axismeld_workspaces import choose
        choose(context, workspace)
        return {'FINISHED'}


_SHELF_EDIT_TOOLS = {
    'loop_cut': 'tool.mesh_loopcut',
    'knife': 'tool.mesh_knife',
    'poly_build': 'tool.mesh_poly_build',
}


def _tool_route(source, key, index):
    """Return the current tool first, or an explicit Object-to-Edit shelf route."""
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper, item_from_id
    if source is not None:
        with _view(source):
            ctx = bpy.context
            name = 'builtin.' + key
            if index >= 0 and key == 'poly_build' and is_maya(ctx):
                # Existing user shelves store the former Blender tool key for Quad Draw.
                from axismeld import adapter, modeling_tool_entries
                command = _SHELF_EDIT_TOOLS[key]
                name = modeling_tool_entries.ENTRIES[command].tool
                if ctx.mode == 'EDIT_MESH' and not adapter.available(
                        ctx, command, cache=getattr(source, 'tool_cache', None))[0]:
                    return None, ''
            item = paint_return.target(ctx, key) or item_from_id(ctx, 'VIEW_3D', name)
            if item or index < 0 or ctx.mode != 'OBJECT' or not is_maya(ctx):
                return item, ''
            from axismeld import adapter, modeling_tool_entries, shelf_mesh_entry
            from axismeld.object_modeling_hotbox import OBJECT_TOOLS
            cache = getattr(source, 'tool_cache', None)
            entry = modeling_tool_entries.ENTRIES.get(_SHELF_EDIT_TOOLS.get(key))
            if (entry and entry.tool == name and OBJECT_TOOLS.get(entry.object_command) == name
                    and adapter.available(ctx, entry.object_command, cache=cache)[0]):
                command = entry.object_command
            elif shelf_mesh_entry.allowed(ctx, key, cache):
                command = 'shelf.mesh.' + key
            else:
                return None, ''
            # The edit-mode toolbar can contain dynamic tool groups. Cache its
            # resolved items only for this draw, never across clicks or windows.
            token = ('shelf_edit_tools',)
            if cache is None:
                cache = {}
            if token not in cache:
                cls = ToolSelectPanelHelper._tool_class_from_space_type('VIEW_3D')
                if not cls:
                    return None, ''
                tools = cls.tools_from_context(ctx, mode='EDIT_MESH')
                cache[token] = {tool.idname: tool for tool in cls._tools_flatten(tools) if tool}
            tool = cache[token].get(name)
            if tool:
                return tool, command
    return None, ''


def _tool_item(source, key, index=-1):
    return _tool_route(source, key, index)[0]


def _op(key):
    namespace, name = _PRIMITIVES[key][3].split('.')
    return getattr(getattr(bpy.ops, namespace), name)


# Only built-in pages with equivalent Create menu rows. The native surface
# patch is not a plane, and a mesh circle is not a filled disc.
_SHELF_PLACEMENT = {
    **{key: ('Poly Modeling', 'mesh.create_' + key)
       for key in ('sphere', 'cube', 'cylinder', 'cone', 'torus', 'plane')},
    'nurbs_circle': ('Curves', 'curve.create_nurbs_circle'),
    'surface_sphere': ('Surfaces', 'surface.create_sphere'),
    'surface_cylinder': ('Surfaces', 'surface.create_cylinder'),
}


def _placement_command(context, key, index):
    if index < 0 or key not in _SHELF_PLACEMENT or context.mode != 'OBJECT' or not is_maya(context):
        return ''
    from . import space_axismeld_shelf as shelf
    from axismeld import nurbs_primitives, primitive_workflow

    page, command = _SHELF_PLACEMENT[key]
    if shelf.active(context) != page:
        return ''
    node = bar._NODES.get(shelf._OPTION_ROWS.get(key))
    if not node or node.get('kind') != 'command' or node.get('command') != command:
        return ''
    if command.startswith('mesh.'):
        return command if primitive_workflow.uses_placement(command, context) else ''
    return command if nurbs_primitives.placement(context, command) else ''


_toolbox_primary = frozenset(TOOLBOX.split('|', 1)[0].split())
_toolbox_fixed = frozenset('builtin.' + key for key in TOOLBOX.split() if key in _TOOLS)
_recent_tools = {}


def _recent_item(source, *, remember=False, items=None):
    """Session-local tool identity only. Never store the last executed operator."""
    from bl_ui.space_toolsystem_common import item_from_id
    if not source:
        return None
    with _view(source):
        context = bpy.context
        workspace = context.workspace
        slot = (source.window.as_pointer(), workspace.session_uid, source.screen.session_uid, context.mode)
        if remember:
            active = workspace.tools.from_space_view3d_mode(context.mode, create=False)
            name = active.idname if active else ''
            if (name.startswith('builtin.') and name not in _toolbox_fixed and
                    not toolbox_recent.held(context, name)):
                item = items.get(name) if items is not None else item_from_id(context, 'VIEW_3D', name)
                if item and item.icon:
                    _recent_tools[slot] = name
                    return item
        name = _recent_tools.get(slot)
        if items is not None:
            return items.get(name)
        return item_from_id(context, 'VIEW_3D', name) if name else None


def _recent_title(context, item):
    label = bpy.app.translations.pgettext_iface(item.label)
    if item.idname == 'builtin.knife':
        alias = _t(context, 'Multi-Cut', '多切割')
        if alias != label:
            label = f'{alias} ({label})'
    return _t(context, 'Recent Tool', '最近工具') + ' · ' + label


def _target(key, recent='', index=-1, *, preflight=False):
    if recent:
        source = _source(bpy.context)
        item = _recent_item(source)
        if not item or item.idname != recent:
            return False
        if preflight and recent in toolbox_recent.MODELING_TOOLS:
            with _view(source):
                return toolbox_recent.modeling_available(bpy.context, recent)[0]
        return True
    return key in _TOOLS and _tool_item(_source(bpy.context), key, index) is not None


def _shelf_target(props):
    if getattr(props, 'toolbox_id', ''):
        return _mode_tool_valid(_source(bpy.context), props)
    if not props.axismeld_placement_source:
        return _target(props.key, props.recent, props.axismeld_shelf_index, preflight=True)
    context = bpy.context
    token = menubar_runtime.shelf_handoff_origin(props)
    if not token or token != (props.axismeld_handoff_source or props.axismeld_placement_source):
        return False
    command = _placement_command(context, props.key, props.axismeld_shelf_index)
    return bool(command and menubar_runtime.is_tool_target(context, 'command', command, token))


def _double_click_hint(context, command):
    if command:
        from .space_axismeld_shelf import _POPUP
        if command in _POPUP:
            return _t(context, 'Double-click · ', '双击 · ') + _t(context, *_POPUP[command])
    return _t(context, 'Double-click for Tool Settings', '双击显示工具设置')


class WM_OT_axismeld_shelf_action(Operator):
    bl_idname = 'wm.axismeld_shelf_action'
    # description() already names the actual tool on these icon-only buttons.
    bl_label = ''
    bl_options = {'INTERNAL'}
    key: StringProperty(options={'SKIP_SAVE'})
    axismeld_shelf_index: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_tip: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_unavailable: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_revision: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_handoff_origin: StringProperty(
        options={'HIDDEN', 'SKIP_SAVE'}, get=menubar_runtime.shelf_handoff_origin)
    axismeld_handoff_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_toolbox_button: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_tool: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_double_command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_double_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_placement_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_show_settings: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    recent: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    toolbox_id: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    toolbox_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    toolbox_label: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_tool_target: BoolProperty(
        options={'HIDDEN', 'SKIP_SAVE'}, get=_shelf_target)

    @classmethod
    def description(cls, context, properties):
        key = properties.key
        values = _TOOLS.get(key) or _PRIMITIVES.get(key)
        if key == 'toggle' and properties.axismeld_shelf_index < 0:
            return _t(context, 'Search Tools in Current Mode', '查找当前模式工具')
        mode_tool = getattr(properties, 'toolbox_id', '')
        if mode_tool:
            title = properties.toolbox_label or mode_tool
        elif properties.recent:
            item = _recent_item(_source(context))
            if item and item.idname == properties.recent:
                title = _recent_title(context, item)
            else:
                return _t(context, 'No recent tool', '暂无最近工具')
        else:
            title = _t(context, *values[:2]) if values else ''
        unavailable = getattr(properties, 'axismeld_shelf_unavailable', '')
        if unavailable:
            return '\n'.join(filter(None, (properties.axismeld_shelf_tip, title, unavailable)))
        if properties.axismeld_toolbox_button or properties.axismeld_shelf_tool:
            title += '\n' + _double_click_hint(context, properties.axismeld_double_command)
        if properties.axismeld_shelf_index >= 0 and context.mode == 'OBJECT':
            from axismeld import shelf_mesh_entry
            if key in shelf_mesh_entry.TOOLS:
                title += _t(context, '\nActivate the tool, then pick components',
                            '\n先激活工具，再选择要编辑的组件')
        if mode_tool or properties.recent or (properties.axismeld_shelf_index >= 0 and key in _TOOLS):
            from .space_axismeld_toolkit_keys import mesh_menu_shortcut
            shortcut = mesh_menu_shortcut(context, mode_tool or properties.recent or 'builtin.' + key,
                                          enters_mesh=properties.axismeld_shelf_index >= 0)
            if shortcut:
                title += _t(context, '\nCurrent tool menu · ', '\n当前工具菜单 · ') + shortcut
        extra = getattr(properties, 'axismeld_shelf_tip', '')
        return extra + '\n' + title if extra else title

    def execute(self, context):
        source = (menubar_runtime._from_token(context, self.axismeld_handoff_source, True)
                  if self.axismeld_handoff_source else _source(context))
        if not source or not is_maya(context):
            return {'CANCELLED'}
        key = self.key
        if self.toolbox_id:
            if not _mode_tool_valid(source, self):
                return {'CANCELLED'}
            with _view(source):
                ctx = bpy.context
                if self.axismeld_show_settings:
                    active = ctx.workspace.tools.from_space_view3d_mode(ctx.mode, create=False)
                    op = bpy.ops.view3d.axismeld_show_tool_settings
                    if active and active.idname == self.toolbox_id and op.poll():
                        return op('EXEC_DEFAULT', False)
                    return {'CANCELLED'}
                return bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', False, name=self.toolbox_id,
                                                 space_type='VIEW_3D', cycle=False)
        if key == 'toggle':
            _, stamp = _toolbox_origin(context)
            if not stamp:
                return {'CANCELLED'}
            result = bpy.ops.wm.axismeld_toolbox_search('INVOKE_DEFAULT', False, origin=stamp)
            return {'FINISHED'} if 'INTERFACE' in result else result
        cad = key in cad_commands.ITEMS
        if cad and (self.axismeld_show_settings or self.recent or self.axismeld_placement_source):
            return {'CANCELLED'}
        if self.axismeld_placement_source or (cad and self.axismeld_shelf_index >= 0):
            from . import space_axismeld_shelf as shelf
            from axismeld import shelf_config
            token = self.axismeld_handoff_source or self.axismeld_placement_source
            source = menubar_runtime._from_token(context, token, True)
            tab = shelf.active(context)
            items = shelf.pages().get(tab, ())
            index = self.axismeld_shelf_index
            if (not source or self.axismeld_shelf_revision != shelf._drag_token(tab) or
                    not 0 <= index < len(items) or self.axismeld_shelf_key != key or
                    shelf_config.action(items[index]) != key):
                return {'CANCELLED'}
        if cad:
            with _view(source):
                result = cad_commands.invoke(bpy.context, key, report=self.report)
            # The child owns its modal handler or popup.
            return {'FINISHED'} if result & {'RUNNING_MODAL', 'INTERFACE'} else result
        if self.axismeld_placement_source:
            with _view(source):
                command = _placement_command(bpy.context, key, index)
            if not command:
                return {'CANCELLED'}
            try:
                result = menubar_runtime.run(context, 'command', command, token)
            except (ValueError, RuntimeError) as error:
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
            # The nested placement operator owns its modal handler and undo.
            return {'FINISHED'} if 'RUNNING_MODAL' in result else result
        if self.axismeld_show_settings and self.axismeld_shelf_tool:
            from . import space_axismeld_shelf as shelf
            from axismeld import shelf_config
            tab = shelf.active(context)
            items = shelf.pages().get(tab, ())
            index = self.axismeld_shelf_index
            if (self.recent or key not in _TOOLS or not 0 <= index < len(items) or
                    shelf_config.action(items[index]) != key or self.axismeld_shelf_key != key or
                    self.axismeld_shelf_revision != shelf._drag_token(tab)):
                return {'CANCELLED'}
            command_id = shelf_config.double_click(items[index])
            if command_id != self.axismeld_double_command:
                return {'CANCELLED'}
            if command_id:
                token = self.axismeld_double_source
                captured = menubar_runtime._from_token(context, token, True)
                if (shelf._problem or command_id not in shelf._ALLOWED.double_choices(key) or
                        not captured or captured.area != source.area or captured.region != source.region):
                    return {'CANCELLED'}
            with _view(source):
                ctx = bpy.context
                active = ctx.workspace.tools.from_space_view3d_mode(ctx.mode, create=False)
                if not active or active.idname != 'builtin.' + key:
                    return {'CANCELLED'}
                if not command_id:
                    op = bpy.ops.view3d.axismeld_show_tool_settings
                    return op('EXEC_DEFAULT', False) if op.poll() else {'CANCELLED'}
            try:
                result = menubar_runtime.run(context, 'command', command_id, token)
            except (RuntimeError, ValueError) as error:
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
            return {'FINISHED'} if 'RUNNING_MODAL' in result else result
        with _view(source):
            if key in _TOOLS or self.recent:
                if self.recent:
                    if not _target(key, self.recent):
                        return {'CANCELLED'}
                else:
                    item, command_id = _tool_route(source, key, self.axismeld_shelf_index)
                    if not item:
                        return {'CANCELLED'}
                    if command_id:
                        from axismeld import adapter, shelf_mesh_entry
                        if command_id in shelf_mesh_entry.KEYS:
                            return bpy.ops.object.axismeld_object_modeling_tool(
                                'EXEC_DEFAULT', True, command=command_id, target_uid='')
                        return adapter.run(bpy.context, command_id)
                if not self.recent and key in paint_return.KEYS and paint_return.active(bpy.context):
                    return paint_return.switch(bpy.context, paint_return.KEYS[key], self)
                name = self.recent or (item.idname if key == 'poly_build' else 'builtin.' + key)
                if self.axismeld_show_settings and self.axismeld_toolbox_button:
                    active = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
                    if active and active.idname == name:
                        return bpy.ops.view3d.axismeld_show_tool_settings('EXEC_DEFAULT', False)
                if self.recent in toolbox_recent.MODELING_TOOLS:
                    return toolbox_recent.recall_modeling(bpy.context, self.recent)
                return bpy.ops.wm.tool_set_by_id(name=name, cycle=False)
            if key not in _PRIMITIVES:
                return {'CANCELLED'}
            op = _op(key)
            if not op.poll():
                return {'CANCELLED'}
            return op('EXEC_DEFAULT', True)


def _button(layout, context, source, key, *, index=-1, appearance=None, custom_tip='',
            shelf_view='DEFAULT', placement_feedback=('', ''), toolbox_items=None, toolbox_active='', toolbox_stamp=''):
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    if key == '|':
        layout.separator(type='LINE')
        return
    if key.startswith('@'):
        _editor(layout, context, key[1:], icon_only=True, index=index, appearance=appearance,
                custom_tip=custom_tip, shelf_view=shelf_view)
        return
    # A nested row collapses an isolated icon to 20 px even in a wide toolbox.
    cell = layout.column(align=True) if context.region.type == 'TOOLS' else layout.row(align=True)
    depressed = False
    placement_token = ''
    placement_hint = ''
    cad_token = ''
    unavailable = ''
    if key in _TOOLS:
        if toolbox_items is None:
            item = _tool_item(source, key, index)
        else:
            item = toolbox_items.get('builtin.' + key)
            if key in paint_return.KEYS and source:
                with _view(source):
                    item = paint_return.target(bpy.context, key) or item
        cell.enabled = item is not None
        if item:
            cell.context_string_set('axismeld_handoff_button', key)
        if item and key in {'select_box', 'move', 'rotate', 'scale'}:
            # Only the shortcut lookup borrows the 3D source. Keep the actual
            # shelf action, drag payload and double-click properties untouched.
            bar._shortcut_context(cell, source)
        # Text buttons have a compact icon gutter. Use the existing native
        # fallback instead of expanding a geometry icon across the caption.
        handle = SHELF_TOOL_ICONS.get(key) if index >= 0 else (item.icon if item else None)
        if handle and shelf_view not in {'TEXT', 'BOTH'}:
            icon = {'icon_value': ToolSelectPanelHelper._icon_value_from_icon_handle(handle)}
        else:
            icon = {'icon': _TOOLS[key][2]}
        if toolbox_items is None:
            active = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
            name = item.idname if item and key == 'poly_build' else 'builtin.' + key
            depressed = active is not None and active.idname == name
        else:
            depressed = toolbox_active == 'builtin.' + key
        if depressed and key in paint_return.KEYS and source:
            with _view(source):
                depressed = not paint_return.active(bpy.context)
    elif key in cad_commands.ITEMS:
        if source:
            with _view(source):
                cache = getattr(source, 'tool_cache', None)
                unavailable = cad_commands.reason(bpy.context, key, cache)
                if cache is None:
                    cad_token = menubar_runtime.source_token(bpy.context)
                else:
                    if 'cad_source' not in cache:
                        cache['cad_source'] = menubar_runtime.source_token(bpy.context)
                    cad_token = cache['cad_source']
        cell.enabled = bool(cad_token and not unavailable)
        icon = {'icon': _PRIMITIVES[key][2]}
    else:
        cell.enabled = source is not None
        if source and key != 'toggle':
            with _view(source):
                placement = _placement_command(bpy.context, key, index)
                if placement:
                    placement_token = menubar_runtime.source_token(bpy.context)
                else:
                    cell.enabled = _op(key).poll()
            if placement:
                if placement == placement_feedback[0]:
                    depressed = True
                    placement_hint = placement_feedback[1]
                cell.enabled = bool(placement_token and menubar_runtime.available(
                    context, 'command', placement, placement_token)[0])
                if cell.enabled:
                    cell.context_string_set('axismeld_handoff_button', key)
        icon = {'icon': _PRIMITIVES[key][2]}
    if context.region.type == 'TOOLS' and index < 0 and key in TOOLBOX.split():
        cell.context_string_set('axismeld_toolbox_add', key)
    primary = context.region.type == 'TOOLS' and key in _toolbox_primary
    if primary and index < 0:
        cell.context_string_set('axismeld_toolbox_settings', key)
    title = _t(context, *(_TOOLS.get(key) or _PRIMITIVES[key])[:2])
    caption = ''
    if index >= 0 and shelf_view in {'TEXT', 'BOTH'}:
        caption = (appearance or {}).get('label') or title
    if appearance:
        if appearance['icon']:
            icon = {'icon': appearance['icon']}
        title = appearance['tip'] or appearance['label'] or title
    double_command = ''
    if index >= 0 and key in _TOOLS and appearance:
        from axismeld import shelf_config
        double_command = shelf_config.double_click(appearance)
    if index >= 0 and not cell.enabled:
        from axismeld import shelf_mesh_entry
        if not source or (key in cad_commands.ITEMS and not cad_token):
            unavailable = _t(context, 'A 3D viewport is required', '需要三维视口')
        elif key in _SHELF_EDIT_TOOLS or key in shelf_mesh_entry.TOOLS:
            unavailable = _t(context, 'Select an editable mesh or switch to Mesh Edit Mode',
                             '请选择可编辑网格，或进入网格编辑模式')
        elif not unavailable:
            unavailable = _t(context, 'Unavailable in the current mode or selection', '当前模式或选区不可用')
        title += ' · ' + unavailable
    elif primary or (index >= 0 and key in _TOOLS):
        title += ' · ' + _double_click_hint(context, double_command)
    if placement_hint:
        title += placement_hint
        custom_tip = (custom_tip + placement_hint) if custom_tip else placement_hint.lstrip(' ·')
    cell.context_string_set('axismeld_help', title)
    if index >= 0 and shelf_view == 'TEXT':
        icon = {}
    from axismeld.toolbox_tools import SELECT_KEYS
    if primary and key in SELECT_KEYS and toolbox_items is not None and toolbox_stamp:
        op = cell.operator_menu_hold('wm.axismeld_shelf_action', menu='AXISMELD_MT_toolbox_group',
                                     text=caption, translate=False, depress=depressed, **icon)
        op.toolbox_source = toolbox_stamp
    else:
        op = cell.operator('wm.axismeld_shelf_action', text=caption, translate=False, depress=depressed, **icon)
    op.key, op.axismeld_shelf_key, op.axismeld_shelf_index = key, key, index
    op.axismeld_toolbox_button = primary
    if unavailable:
        op.axismeld_shelf_unavailable = unavailable
    if cad_token:
        from . import space_axismeld_shelf as shelf
        op.axismeld_handoff_source = cad_token
        op.axismeld_shelf_revision = shelf._drag_token(shelf.active(context))
    if placement_token:
        from . import space_axismeld_shelf as shelf
        op.axismeld_placement_source = placement_token
        op.axismeld_shelf_revision = shelf._drag_token(shelf.active(context))
    if index >= 0 and key in _TOOLS:
        from . import space_axismeld_shelf as shelf
        op.axismeld_shelf_tool = True
        op.axismeld_shelf_revision = shelf._drag_token(shelf.active(context))
        if double_command:
            op.axismeld_double_command = double_command
            op.axismeld_double_source = menubar_runtime.source_token(context)
    if custom_tip:
        op.axismeld_shelf_tip = custom_tip


def toolbox_region(context):
    return (context.area and context.area.type == 'TOPBAR' and
            context.region and context.region.type == 'TOOLS')


def toolbox_key_available(context, key):
    return key != '|' and key in TOOLBOX.split()


def _shelf_builtin_key(idname):
    # Shelf tools always activate 'builtin.' + key. Never infer from an icon or label.
    key = idname.removeprefix('builtin.')
    return key if idname.startswith('builtin.') and key in _TOOLS else ''


def _mode_tools(source, *, groups=True):
    """Resolve only registered tool definitions in the real 3D view, never in TOPBAR."""
    from axismeld.toolbox_tools import project
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    cls = ToolSelectPanelHelper._tool_class_from_space_type('VIEW_3D')
    if not cls or not source:
        return {}, (), '', ''
    with _view(source):
        ctx = bpy.context
        token = menubar_runtime.source_token(ctx)
        if not token:
            return {}, (), '', ''
        stamp = str((token, ctx.workspace.session_uid, ctx.space_data.as_pointer(), ctx.mode,
                     ctx.active_object.session_uid if ctx.active_object else 0))
        active = ctx.workspace.tools.from_space_view3d_mode(ctx.mode, create=False)
        name = active.idname if active else ''
        items, rows = project(cls.tools_from_context(ctx), _toolbox_fixed, name, cls._tool_group_active if groups else None)
        return items, rows, name, stamp


def _mode_tool_valid(source, props):
    from axismeld.toolbox_tools import SELECT_KEYS
    if (not props.axismeld_toolbox_button or props.axismeld_shelf_index != -1 or
            props.recent or props.key or not props.toolbox_source or
            (props.toolbox_id in _toolbox_fixed and _shelf_builtin_key(props.toolbox_id) not in SELECT_KEYS)):
        return False
    items, _, _, stamp = _mode_tools(source, groups=False)
    return props.toolbox_source == stamp and props.toolbox_id in items


def _mode_button(layout, item, active, stamp, *, grouped=False, menu=False):
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    name = item.idname
    caption = bpy.app.translations.pgettext_iface(item.label or name)
    key = _shelf_builtin_key(name)
    cell = layout if menu else layout.column(align=True)
    if not menu:
        cell.context_string_set('axismeld_toolbox_add', key)
        cell.context_string_set('axismeld_handoff_button', name)
        cell.context_string_set('axismeld_help', caption)
    icon = ({'icon_value': ToolSelectPanelHelper._icon_value_from_icon_handle(item.icon)}
            if item.icon else {'icon': 'TOOL_SETTINGS'})
    args = dict(text=caption if menu else '', translate=False, depress=name == active, **icon)
    if grouped:
        op = cell.operator_menu_hold('wm.axismeld_shelf_action', menu='AXISMELD_MT_toolbox_group', **args)
    else:
        op = cell.operator('wm.axismeld_shelf_action', **args)
    op.toolbox_id, op.toolbox_source, op.toolbox_label = name, stamp, caption
    op.axismeld_toolbox_button = True
    if not menu and key:
        op.axismeld_shelf_key = key


def _selection_menu(layout, context, button):
    from axismeld.toolbox_tools import SELECT_KEYS
    if (not getattr(button, 'axismeld_toolbox_button', False) or
            getattr(button, 'key', '') not in SELECT_KEYS or not button.toolbox_source):
        return False
    items, _, active, stamp = _mode_tools(_source(context), groups=False)
    if not stamp or button.toolbox_source != stamp:
        return False
    for key in SELECT_KEYS:
        item = items.get('builtin.' + key)
        if item:
            _mode_button(layout, item, active, stamp, menu=True)
    return True


class AXISMELD_MT_toolbox_group(Menu):
    bl_label = ''

    def draw(self, context):
        button = getattr(context, 'button_operator', None)
        if not is_maya(context) or _selection_menu(self.layout, context, button):
            return
        if not getattr(button, 'toolbox_id', ''):
            return
        _, rows, active, stamp = _mode_tools(_source(context))
        if not stamp or stamp != button.toolbox_source:
            return
        for row in rows:
            if row and row[0].idname == button.toolbox_id:
                for item in row[1]:
                    if item:
                        _mode_button(self.layout, item, active, stamp, menu=True)
                    else:
                        self.layout.separator()
                return


class TOPBAR_PT_axismeld_toolbox(Panel):
    bl_space_type = 'TOPBAR'
    bl_region_type = 'TOOLS'
    bl_label = 'Tool Box'
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls, context):
        return is_maya(context)

    def draw(self, context):
        source = _source(context)
        column = self.layout.column(align=True)
        column.scale_y = 1.55
        items, _, active, stamp = _mode_tools(source, groups=False)
        from axismeld.toolbox_tools import fixed_buttons
        # Y still recalls the last eligible tool without occupying a button.
        _recent_item(source, remember=True, items=items)
        for key in fixed_buttons(TOOLBOX, active):
            if key == '|':
                column.separator(factor=1.3)
            else:
                _button(column, context, source, key, toolbox_items=items, toolbox_active=active,
                        toolbox_stamp=stamp)


# Keep the legacy snap slot for saved collapse bits and button keys, outside the visible status line.
_STATUS_SNAP_GROUP = 3
_STATUS_GROUPS = (
    ('File', '文件'), ('History', '历史记录'), ('Selection', '选择'),
    ('Snapping', '捕捉'), ('Transform', '变换'), ('Rendering', '渲染'), ('Quick Input', '快速输入'),
)

# Persist names, not positions or labels. Snap elements use their native RNA identifiers.
_STATUS_BUTTONS = (
    (('new', 'New Scene', '新建场景'), ('open', 'Open Scene', '打开场景'), ('save', 'Save Scene', '保存场景')),
    (('undo', 'Undo', '撤消'), ('redo', 'Redo', '重做')),
    (('selection_lock', 'Lock Selection in Transform Tools', '变换时锁定选择'),
     ('mode', *_PRIMITIVES['mode'][:2]),
     *((key, *_TOOLS[key][:2]) for key in ('select_box', 'select_lasso', 'select_circle')),
     ('vertex', 'Vertex', '顶点'), ('edge', 'Edge', '边'), ('face', 'Face', '面')),
    (('use_snap', 'Snap', '启用捕捉'), ('INCREMENT', 'Increment', '增量'), ('GRID', 'Grid', '栅格'),
     ('ORIGIN', 'Origin', '原点'), ('VERTEX', 'Vertex', '顶点'), ('EDGE', 'Edge', '边'),
     ('FACE', 'Face', '面'), ('VOLUME', 'Volume', '体积'), ('EDGE_MIDPOINT', 'Edge Center', '边中点'),
     ('EDGE_PERPENDICULAR', 'Edge Perpendicular', '边垂点'), ('FACE_MIDPOINT', 'Face Center', '面中心'),
     ('FACE_PROJECT', 'Face Project', '面投影'), ('FACE_NEAREST', 'Face Nearest', '最近面')),
    (('pivot', 'Pivot Point', '轴心点'), ('orientation', 'Transform Orientation', '变换坐标系'),
     ('proportional', 'Proportional Editing', '衰减编辑')),
    (('shader', *_TARGETS['ShaderNodeTree'][:2]), ('view_render', 'View Render', '查看渲染结果'),
     ('render', 'Render', '渲染')),
    (('quick', 'Quick Input', '快速输入'),),
)
_STATUS_LABELS = {key: (en, zh) for group in _STATUS_BUTTONS for key, en, zh in group}
_STATUS_KEYS = {key: index for index, group in enumerate(_STATUS_BUTTONS) for key, _, _ in group}
_STATUS_KEYS.update({key: _STATUS_SNAP_GROUP for key, _, _ in status_snap.BUTTONS})
_STATUS_KEYS[status_snap.NATIVE] = _STATUS_SNAP_GROUP
# Selection and transform already live in the toolbox and view header. Keep their
# shortcuts available to custom layouts, including those saved with the full row.
_STATUS_DEFAULT_HIDDEN = {key for key, index in _STATUS_KEYS.items()
                          if index in {2, 4} and key != 'selection_lock'} | {
    'use_snap', 'shader', 'FACE_PROJECT', status_snap.NATIVE,  # FACE_PROJECT shares the FACE icon.
}


def _status_hidden(workspace):
    value = workspace.get('axismeld_status_hidden')
    return set(value.split()) - {'pick_mask'} if isinstance(value, str) else _STATUS_DEFAULT_HIDDEN.copy()


class WM_OT_axismeld_status_button(Operator):
    bl_idname = 'wm.axismeld_status_button'
    bl_label = 'Status Line Buttons'
    bl_options = {'INTERNAL'}
    key: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return is_maya(context) and context.workspace.get('axismeld_layout_locked') != 1

    @classmethod
    def description(cls, context, properties):
        if properties.key == status_snap.NATIVE:
            return _t(context, 'Switch between shared Blender targets and the viewport snap buttons',
                      '在 Blender 共享目标与当前视图吸附按钮间切换')
        if properties.key == 'RESET':
            return _t(context, 'Restore the compact status line for this workspace', '恢复当前工作区的精简状态行')
        if properties.key == 'SHOW_ALL':
            return _t(context, 'Show all status line buttons and expand all groups',
                      '显示状态行全部按钮并展开所有分组')
        return _t(context, 'Show or hide this shortcut in the current workspace', '在当前工作区显示或隐藏此快捷按钮')

    def execute(self, context):
        workspace = context.workspace
        hidden = _status_hidden(workspace)
        if self.key in {'RESET', 'SHOW_ALL'}:
            hidden = _STATUS_DEFAULT_HIDDEN if self.key == 'RESET' else set()
            workspace['axismeld_status_collapsed'] = 0
        elif self.key in _STATUS_KEYS:
            if self.key in hidden:
                hidden.remove(self.key)
                workspace['axismeld_status_collapsed'] = _closed(workspace) & ~(1 << _STATUS_KEYS[self.key])
            else:
                hidden.add(self.key)
        else:
            return {'CANCELLED'}
        workspace['axismeld_status_hidden'] = ' '.join(sorted(hidden))
        from .space_axismeld_shelf import _redraw
        _redraw(context)
        return {'FINISHED'}


def _move_group(context, view, *, candidate):
    members = getattr(view, 'axismeld_live_move_members', None)
    rows = members(candidate=candidate).splitlines() if members else ()
    if not rows:
        return ()
    # Include every identity in the click token. Names may change while the popup is open.
    entries = [row.split(' ', 2) for row in rows]
    keys = tuple((int(obj), int(mesh)) for obj, mesh, _ in entries)
    title = _t(context, 'Move surfaces', '移动参考面')
    name = entries[0][2] if all(entry[2] for entry in entries) else _t(context, 'Unavailable', '不可用')
    return ((-1 if candidate else 0, keys), f'{title} ({len(keys)}) · {name}')


def _status_live_rows(context, source):
    if not source or not is_maya(context):
        return ()
    with _view(source):
        view = source.area.spaces.active
        reference = getattr(view, 'axismeld_live_reference', None)
        token = menubar_runtime.source_token(bpy.context)
        if not reference or not token:
            return ()
        origin = (token, view.as_pointer(), source.scene.session_uid)
        current, recent = (), []
        history = getattr(view, 'axismeld_live_history', None)
        if history:
            # Keep names out of the identity. Only the first three fields are numeric.
            for line in history().split('\n'):
                if not line:
                    continue
                slot, uid, mesh, name = line.split(' ', 3)
                key = (int(slot), int(uid), int(mesh))
                if key[0]:
                    recent.append((key, name))
                else:
                    current = (key, name)
        else:
            obj = reference()
            if obj:
                current = ((0, obj.session_uid, obj.data.session_uid), obj.name)

        only = getattr(view, 'axismeld_quad_reference_only', None)
        if current and only and only():
            key, name = current
            name = name or _t(context, 'Unavailable', '不可用')
            current = key, name + ' · ' + _t(context, 'Quad Draw only', '仅四边形绘制')
        if not current:
            current = _move_group(context, view, candidate=False)
        registration = current[0] if current else ()
        if not current:
            obj = reference(candidate=True)
            if obj:
                current = ((-1, obj.session_uid, obj.data.session_uid), obj.name)
            else:
                current = _move_group(context, view, candidate=True)
        if current:
            recent.insert(0, current)
        return tuple((str((origin, registration, key)), key, name) for key, name in recent)


class VIEW3D_OT_axismeld_status_live(Operator):
    bl_idname = 'view3d.axismeld_status_live'
    bl_label = 'Live Surface'
    bl_options = {'INTERNAL'}
    identity: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Select up to 32 static meshes for Move, or one mesh for Quad Draw. Click again to clear',
                  '选择最多 32 个静态网格用于移动吸附，也可单选网格用于四边形绘制。再次单击清除')

    def execute(self, context):
        source = _source(context)
        key = next((key for identity, key, _ in _status_live_rows(context, source)
                    if identity == self.identity), None)
        if not key:
            return {'CANCELLED'}
        with _view(source):
            if key[0] > 0:
                restored = source.area.spaces.active.axismeld_live_restore(*key)
                return {'FINISHED'} if restored else {'CANCELLED'}
            clear = bpy.ops.view3d.axismeld_live_clear
            if clear.poll() != (key[0] == 0):
                return {'CANCELLED'}
            action = clear if key[0] == 0 else bpy.ops.view3d.axismeld_live
            return action('EXEC_DEFAULT') if action.poll() else {'CANCELLED'}


def _status_live_menu(layout, context):
    from axismeld import quad_reference_ui
    quad_reference_ui.draw_button(layout, context, menubar_runtime.source_token(context))
    heading = True
    for identity, key, name in _status_live_rows(context, _source(context)):
        if key[0] > 0:
            if heading:
                layout.separator()
                layout.label(text=_t(context, 'Recent Move Snap Targets', '最近的移动吸附目标'),
                             translate=False)
                heading = False
            layout.operator('view3d.axismeld_status_live', text=name, translate=False,
                            icon='MESH_DATA').identity = identity
            continue
        clear = key[0] == 0
        layout.separator()
        if len(key) == 2:
            label = name
            text = (_t(context, 'Clear Move Surfaces', '清除移动参考面') if clear else
                    _t(context, 'Make Selected Meshes Live', '将所选网格设为移动参考面'))
        else:
            label = (_t(context, 'Live Surface', '活动参考曲面') if clear else
                     _t(context, 'Active Mesh', '活动网格'))
            label += ' · ' + (name or _t(context, 'Unavailable', '不可用'))
            text = (_t(context, 'Clear Live Surface', '取消激活参考曲面') if clear else
                    _t(context, 'Make Active Mesh Live', '激活当前网格作为参考曲面'))
        layout.label(text=label, translate=False, icon='MESH_DATA')
        layout.operator('view3d.axismeld_status_live', text=text, translate=False).identity = identity


def _status_render_menu(layout, context):
    """Use the same captured window commands as Windows > Rendering Editors."""
    from axismeld import menubar_actions
    if not is_maya(context):
        return
    first = True
    for key in ('properties.render', 'window.render_layers', 'window.light_editor'):
        node = bar._NODES.get(menubar_actions.HOTBOX_WINDOWS.get(key))
        if not node or node.get('kind') != 'action' or node.get('action_key') != key:
            continue
        if first:
            layout.separator()
            first = False
        bar._draw_item(layout, context, node)


def _status_options(layout, context, index):
    hidden = _status_hidden(context.workspace)
    buttons = _STATUS_BUTTONS[index]
    if index == 3:
        status_snap.draw_mode(layout, context, hidden)
        layout.separator()
        if status_snap.NATIVE in hidden:
            buttons = status_snap.BUTTONS
    for key, en, zh in buttons:
        layout.operator('wm.axismeld_status_button', text=_t(context, en, zh), translate=False,
                        icon='CHECKBOX_DEHLT' if key in hidden else 'CHECKBOX_HLT').key = key
    if index == 3:
        _status_live_menu(layout, context)
    elif index == 5:
        _status_render_menu(layout, context)


def _status_menu(index):
    def draw(self, context):
        _status_options(self.layout, context, index)
    return type('AXISMELD_MT_status_buttons_' + str(index), (Menu,), {
        '__module__': __name__, 'bl_label': _STATUS_GROUPS[index][0], 'draw': draw})


class AXISMELD_MT_status_buttons(Menu):
    bl_label = 'Status Line Buttons'

    def draw(self, context):
        for index, (en, zh) in enumerate(_STATUS_GROUPS):
            if index == _STATUS_SNAP_GROUP:
                continue
            self.layout.menu('AXISMELD_MT_status_buttons_' + str(index), text=_t(context, en, zh),
                             translate=False)
        self.layout.separator()
        self.layout.operator('wm.axismeld_status_button', text=_t(context, 'Show All Buttons', '显示全部按钮'),
                             icon='HIDE_OFF', translate=False).key = 'SHOW_ALL'
        self.layout.operator('wm.axismeld_status_button', text=_t(context, 'Reset to Compact Layout', '恢复精简布局'),
                             icon='FILE_REFRESH', translate=False).key = 'RESET'


# The search popup copies the operator's RNA properties. Keep the item strings
# alive with the request, never a Space, WorkSpaceTool or add-on callback.
_tool_requests = {}


def _toolbox_origin(context):
    source = _source(context) if is_maya(context) else None
    if not source or context.window_manager.is_interface_locked:
        return None, ''
    with _view(source):
        ctx = bpy.context
        token = menubar_runtime.source_token(ctx)
        if not token:
            return None, ''
        active = ctx.workspace.tools.from_space_view3d_mode(ctx.mode, create=False)
        return source, str((token, ctx.workspace.session_uid, ctx.space_data.as_pointer(), ctx.mode,
                            ctx.active_object.session_uid if ctx.active_object else 0,
                            active.idname if active else ''))


def _toolbox_catalog(ctx):
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    cls = ToolSelectPanelHelper._tool_class_from_space_type('VIEW_3D')
    if not cls:
        return ()
    # Match the native _tool_get_by_id traversal, including collapsed subgroups.
    tools = {}
    for item in cls._tools_flatten(cls.tools_from_context(ctx)):
        if item and item.idname:
            tools.setdefault(item.idname, item.label or item.idname)
    return tuple(tools.items())


class WM_OT_axismeld_toolbox_search(Operator):
    bl_idname = 'wm.axismeld_toolbox_search'
    bl_label = 'Search Tools in Current Mode'
    bl_options = {'INTERNAL'}
    bl_property = 'choice'

    origin: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice: bpy.props.EnumProperty(items=popup_choices.items('choice'), options={'SKIP_SAVE'},
                                   translation_context='AXISMELD_TOOL_NAME')

    def invoke(self, context, event):
        source, stamp = _toolbox_origin(context)
        if not source or stamp != self.origin:
            return {'CANCELLED'}
        with _view(source):
            ctx = bpy.context
            tools = _toolbox_catalog(ctx)
            active = ctx.workspace.tools.from_space_view3d_mode(ctx.mode, create=False)
            current = active.idname if active else ''
        if not tools:
            self.report({'INFO'}, _t(context, 'No tools in this mode', '当前模式无可用工具'))
            return {'CANCELLED'}
        choices = []
        for i, (name, label) in enumerate(tools):
            aliases = dict.fromkeys((bpy.app.translations.pgettext_iface(label), label, name))
            choices.append((str(i), ' · '.join(aliases), '', 'CHECKMARK' if name == current else 'NONE', i))
        popup_choices.bind(self, choice=choices)
        window = context.window.as_pointer()
        _tool_requests.pop(window, None)
        if len(_tool_requests) >= 8:
            del _tool_requests[next(iter(_tool_requests))]
        _tool_requests[window] = self.choice_request, stamp, tools, self._popup_choices
        context.window_manager.invoke_search_popup(self)
        return {'INTERFACE'}

    def execute(self, context):
        window = context.window.as_pointer()
        request = _tool_requests.get(window)
        if not request or request[0] != self.choice_request:
            return {'CANCELLED'}
        del _tool_requests[window]
        source, stamp = _toolbox_origin(context)
        if (not source or request[1] != stamp or stamp != self.origin or
                not self.properties.is_property_set('choice')):
            return {'CANCELLED'}
        with _view(source):
            tools = _toolbox_catalog(bpy.context)
            if tools != request[2]:
                return {'CANCELLED'}
            choice = self.choice
            name = next((name for i, (name, _) in enumerate(tools) if str(i) == choice), None)
            if not name or not bpy.ops.wm.tool_set_by_id.poll():
                return {'CANCELLED'}
            return bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', False, name=name,
                                             space_type='VIEW_3D', cycle=False)


def _toolbox_settings(context, key, *, request=None):
    """Read or reveal the current tool. Never dispatch the tool activation operator."""
    from axismeld import property_navigation
    if key not in _toolbox_primary or not is_maya(context):
        return ''
    source = _source(context)
    if not source:
        return ''
    with _view(source):
        ctx = bpy.context
        active = ctx.workspace.tools.from_space_view3d_mode(ctx.mode, create=False)
        if not active or active.idname != 'builtin.' + key or paint_return.active(ctx):
            return ''
        token = menubar_runtime.source_token(ctx)
        if not token:
            return ''
        identity = str((token, ctx.workspace.session_uid, ctx.space_data.as_pointer(),
                        ctx.mode, active.idname))
        if request is not None and request != identity:
            return ''
        ok, _reason = property_navigation.menu_panel(ctx, 'TOOL', show=request is not None, windows=True)
        return identity if ok else ''


class WM_OT_axismeld_toolbox_settings(Operator):
    bl_idname = 'wm.axismeld_toolbox_settings'
    bl_label = 'Show Tool Settings'
    bl_options = {'INTERNAL'}
    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        if not self.source or not _toolbox_settings(context, self.key, request=self.source):
            return {'CANCELLED'}
        return {'FINISHED'}


def _status_context(self, context):
    if getattr(context, 'axismeld_search_history_token', ''):
        command.draw_history(self.layout, context)
    panel_group = getattr(context, 'axismeld_panel_group', None)
    if panel_group is not None:
        from . import space_axismeld_panel_bar
        space_axismeld_panel_bar.context_menu(self.layout, context, panel_group)
    key = getattr(context, 'axismeld_toolbox_settings', '')
    if key in _toolbox_primary and is_maya(context):
        token = _toolbox_settings(context, key)
        self.layout.separator()
        row = self.layout.row()
        row.enabled = bool(token)
        label = (_t(context, 'Show Tool Settings', '显示工具设置') if token else
                 _t(context, 'Tool Settings (Active Tool Only)', '工具设置（仅限当前工具）'))
        op = row.operator('wm.axismeld_toolbox_settings', text=label, translate=False, icon='TOOL_SETTINGS')
        op.key, op.source = key, token
    if is_maya(context):
        from . import space_axismeld_shelf as shelf
        shelf.draw_source_bindings(self.layout, context)
    menu_key = getattr(context, 'axismeld_menu_marking', '')
    if menu_key and is_maya(context):
        from . import space_axismeld_shelf_marking as shelf_marking
        shelf_marking.draw_menu(self.layout, context, menu_key)
    elif not menu_key and context.area and context.area.type == 'VIEW_3D':
        panel_menu = getattr(context, 'axismeld_panel_shelf_key', '')
        panel_bar = getattr(context, 'axismeld_panel_marking', '')
        if panel_menu or panel_bar:
            from . import space_axismeld_shelf_marking as shelf_marking
            shelf_marking.draw_panel(self.layout, context, panel_menu, panel_bar)
    add_key = getattr(context, 'axismeld_toolbox_add', '')
    if add_key and (add_key in _TOOLS or add_key in _PRIMITIVES) and is_maya(context):
        from . import space_axismeld_shelf as shelf
        tab = shelf.active(context)
        self.layout.separator()
        if toolbox_region(context):
            _selection_menu(self.layout, context, getattr(context, 'button_operator', None))
        if add_key == 'toggle':
            _, stamp = _toolbox_origin(context)
            search = self.layout.row()
            search.enabled = bool(stamp)
            search.operator_context = 'INVOKE_DEFAULT'
            search.operator('wm.axismeld_toolbox_search', icon='VIEWZOOM', translate=False,
                            text=_t(context, 'Search Tools in Current Mode…', '查找当前模式工具…')).origin = stamp
        row = self.layout.row()
        row.enabled = not shelf._problem and len(shelf.pages()[tab]) < shelf.shelf_config.MAX_ITEMS
        label = _t(context, 'Add to Shelf', '添加到工具架') + ' · ' + shelf._title(context, tab)
        op = row.operator('wm.axismeld_shelf_drop', text=label, translate=False, icon='ADD')
        op.key, op.route, op.destination = add_key, 'add', tab
        op.drag_token = shelf._drag_token(tab)
        shelf.shelf_marking.draw_toolbox(self.layout, context, add_key)
    if getattr(context, 'axismeld_status_live', None) == '1':
        status_snap.draw_choices(self.layout, context)
        status_snap.draw_mode(self.layout, context, _status_hidden(context.workspace))
        _status_live_menu(self.layout, context)
    if getattr(context, 'axismeld_status_render', None) == '1':
        _status_render_menu(self.layout, context)
    group = getattr(context, 'axismeld_status_group', None)
    if group is not None and is_maya(context):
        for index, (en, zh) in enumerate(_STATUS_GROUPS):
            if group == str(index):
                self.layout.separator()
                self.layout.label(text=_t(context, en + ' Buttons', zh + '按钮'), translate=False)
                _status_options(self.layout, context, index)
                break


class WM_OT_axismeld_status_group(Operator):
    bl_idname = 'wm.axismeld_status_group'
    bl_label = 'Status Line'
    bl_options = {'INTERNAL'}
    index: bpy.props.IntProperty(options={'SKIP_SAVE'}, min=0, max=len(_STATUS_GROUPS) - 1)

    @classmethod
    def description(cls, context, properties):
        en, zh = _STATUS_GROUPS[properties.index]
        return _t(context, 'Show or hide ' + en + '. Right-click to choose buttons',
                  '展开或收起' + zh + '，右键选择要显示的按钮')

    def execute(self, context):
        if not is_maya(context):
            return {'CANCELLED'}
        workspace = context.workspace
        workspace['axismeld_status_collapsed'] = _closed(workspace) ^ (1 << self.index)
        from .space_axismeld_shelf import _redraw
        _redraw(context)
        return {'FINISHED'}


def _closed(workspace):
    value = workspace.get('axismeld_status_collapsed', 0)
    return value if isinstance(value, int) else 0


def _status_group(row, context, index, visible):
    if index not in visible:
        return False
    closed = bool(_closed(context.workspace) & (1 << index))
    if index != min(visible):
        row.separator(type='LINE')
    handle = row.row(align=True)
    handle.ui_units_x = 0.85
    handle.context_string_set('axismeld_status_group', str(index))
    handle.context_string_set('axismeld_help', _t(context, *_STATUS_GROUPS[index]))
    op = handle.operator('wm.axismeld_status_group', text='', icon='TRIA_RIGHT' if closed else 'TRIA_DOWN')
    op.index = index
    return not closed


def _top_menu_set(context):
    style = bar._style(context)
    if style != 'MAYA':
        return style
    # Resolve automatic without overwriting it. General and UV use the modeling menus.
    key = context.workspace.get('axismeld_builtin')
    return key if isinstance(key, str) and key in bar._SET_LABELS else 'MODELING'


class AXISMELD_MT_menu_set(Menu):
    bl_label = 'Menu Set'

    def draw(self, context):
        active = _top_menu_set(context)
        # prop_enum draws the stored value, which has no visible row in automatic mode.
        for key, label in bar._SET_LABELS.items():
            op = self.layout.operator('wm.context_set_enum', text=_t(context, label, _SETS_ZH[key]),
                                      translate=False, icon='CHECKMARK' if key == active else 'NONE')
            op.data_path = 'window_manager.axismeld_viewport_menus'
            op.value = key




class WORKSPACE_OT_axismeld_maya_layout(Operator):
    bl_idname = 'workspace.axismeld_maya_layout'
    bl_label = 'Maya General'
    bl_description = 'Open the General workspace without changing your current layout'

    @classmethod
    def poll(cls, context):
        return (bar.enabled(context) and context.window and not context.window.parent and
                bpy.ops.workspace.axismeld_maya.poll())

    def execute(self, context):
        return _open_maya_workspace(context)


def draw_entry(layout, context, *, compact=False):
    if (not context.preferences.view.use_axismeld_blender_ui and bar.enabled(context) and
            context.window and not context.window.parent and not is_maya(context)):
        layout.operator('workspace.axismeld_maya_layout', icon='WORKSPACE',
                        text='Maya' if compact else _t(context, 'Maya General', 'Maya 常规工作区'))


def _status(layout, context):
    style = _top_menu_set(context)
    label = 'Blender' if style == 'BLENDER' else bar._SET_LABELS.get(style, 'Modeling')
    choose = layout.row(align=True)
    choose.ui_units_x = 5.2
    if style != 'BLENDER':
        label = _t(context, label, _SETS_ZH.get(style, '建模'))
    choose.context_string_set('axismeld_help', _t(context, 'Menu Set', '菜单集'))
    choose.menu('AXISMELD_MT_menu_set', text=label, translate=False)
    row = layout.row(align=True)
    row.scale_x = row.scale_y = 1.1
    row.emboss = 'NORMAL'
    # Nested items receive the scale once, like the tools inside _button's own cell.
    row = row.row(align=True)
    hidden = _status_hidden(context.workspace)
    source = _source(context)
    if not source or context.mode not in {'OBJECT', 'EDIT_MESH'}:
        hidden.add('selection_lock')
    if context.mode != 'EDIT_MESH':
        hidden.update(('vertex', 'edge', 'face'))
    visible = {group for key, group in _STATUS_KEYS.items() if group != _STATUS_SNAP_GROUP and key not in hidden}
    settings = context.tool_settings
    if _status_group(row, context, 0, visible):
        if 'new' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['new']))
            row.operator('wm.read_homefile', text='', icon='FILE_NEW')
        if 'open' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['open']))
            row.operator('wm.open_mainfile', text='', icon='FILE_FOLDER')
        if 'save' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['save']))
            row.operator('wm.save_mainfile' if bpy.data.is_saved else 'wm.save_as_mainfile', text='', icon='FILE_TICK')
    if _status_group(row, context, 1, visible):
        if 'undo' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['undo']))
            row.operator('ed.undo', text='', icon='LOOP_BACK')
        if 'redo' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['redo']))
            row.operator('ed.redo', text='', icon='LOOP_FORWARDS')
    if _status_group(row, context, 2, visible):
        masks.draw(row, context, source, hidden)
        for key in ('mode', 'select_box', 'select_lasso', 'select_circle'):
            if key not in hidden:
                _button(row, context, source, key)
        if context.mode == 'EDIT_MESH':
            for index, (key, icon) in enumerate((('vertex', 'VERTEXSEL'), ('edge', 'EDGESEL'), ('face', 'FACESEL'))):
                if key not in hidden:
                    row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS[key]))
                    row.prop(settings, 'mesh_select_mode', text='', index=index, icon=icon)
    if _status_group(row, context, 4, visible):
        if 'pivot' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['pivot']))
            row.prop(settings, 'transform_pivot_point', text='', icon_only=True)
        if 'orientation' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['orientation']))
            row.prop(context.scene.transform_orientation_slots[0], 'type', text='')
        if 'proportional' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['proportional']))
            row.prop(settings, 'use_proportional_edit_objects' if context.mode == 'OBJECT' else 'use_proportional_edit',
                     text='', icon='PROP_ON')
    if _status_group(row, context, 5, visible):
        if 'shader' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['shader']))
            _editor(row, context, 'ShaderNodeTree', icon_only=True)
        row.context_string_set('axismeld_status_render', '1')
        hint = _t(context, ' · Right-click for render settings and lights', ' · 右键打开渲染设置和灯光菜单')
        if 'view_render' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['view_render']) + hint)
            row.operator('render.view_show', text='', icon='RENDER_RESULT')
        if 'render' not in hidden:
            row.context_string_set('axismeld_help', _t(context, *_STATUS_LABELS['render']) + hint)
            row.operator('render.render', text='', icon='RENDER_STILL')
        row.context_string_set('axismeld_status_render', '')
    if _status_group(row, context, 6, visible):
        quick.draw(row, context)
    else:
        quick.dismiss(context)


def draw_main_menus(layout, context, style):
    """Use the same visible roots for the Maya top bar and native command search."""
    if style == 'BLENDER' or _hidden_bars(context) & _BAR_BITS['MAIN_MENU']:
        return
    for identifier in bar._APPLICATION_SETS.get(style, bar._APPLICATION_SETS['MODELING']):
        bar._root_menu(layout, identifier, context=context)


def draw_topbar(layout, context):
    region = context.region
    headers = [r for r in context.area.regions if r.type == 'HEADER']
    slot = headers.index(region)
    if slot == 3:
        from .space_axismeld_dock import draw_dock_buttons
        draw_dock_buttons(layout, context)
        return
    if slot == 4:
        from .space_axismeld_shelf import draw_rail
        draw_rail(layout, context)
        return
    if slot == 1:
        if not context.screen.show_statusbar:
            command.dismiss(context)
            layout.template_reports_banner()
            layout.template_running_jobs()
        draw_interface_switch(layout, context)
        layout.label(text=_t(context, 'Workspace', '工作区'))
        work = layout.row(align=True)
        # Match the stock menu labels while allowing long project names to grow the popup.
        from .space_axismeld_workspaces import _label, picker_units
        work.ui_units_x = picker_units(context)
        work.menu('AXISMELD_MT_general_workspace', text=_label(context, context.workspace),
                  translate=False)
        locked = context.workspace.get('axismeld_layout_locked') == 1
        layout.operator('workspace.axismeld_layout_lock', text='', icon='LOCKED' if locked else 'UNLOCKED', depress=locked)
        return
    if slot == 0:
        layout.menu('AXISMELD_MT_native_ui', icon='MENU_PANEL', text='')
        style = _top_menu_set(context)
        if style == 'BLENDER':
            from .space_topbar import TOPBAR_MT_editor_menus
            TOPBAR_MT_editor_menus.draw_collapsible(context, layout)
            layout.menu('AXISMELD_MT_editors', text=_t(context, 'Editors', '编辑器'))
        else:
            draw_main_menus(layout, context, style)
        if context.screen.show_fullscreen:
            layout.operator('screen.back_to_previous', icon='SCREEN_BACK', text='Back to Previous')
    elif slot == 2:
        _status(layout, context)
    elif slot == 5:
        from .space_axismeld_shelf import draw_tabs
        draw_tabs(layout, context)
    else:
        from .space_axismeld_shelf import draw_items
        from types import SimpleNamespace
        source = _source(context)
        # Share only within this synchronous draw. Handoff and execution resolve fresh sources.
        draw_items(layout, context, SimpleNamespace(**vars(source), tool_cache={}) if source else None)


class VIEW3D_MT_axismeld_renderer(Menu):
    bl_label = 'Renderer'

    def draw(self, context):
        self.layout.prop(context.scene.render, 'engine', expand=True)
        self.layout.separator()
        self.layout.menu('TOPBAR_MT_render')


class WM_OT_axismeld_status_search(Operator):
    bl_idname = 'wm.axismeld_status_search'
    bl_label = 'Search Commands'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return is_maya(context)

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Search menus and commands in this window', '搜索当前窗口内的菜单和命令')

    def execute(self, context):
        # The native status bar has no editor menu of its own. Use the same visible
        # viewport as the menu bar, keeping global menu search in windows without one.
        source = _source(context)
        if source is None:
            result = bpy.ops.wm.search_menu('INVOKE_DEFAULT', False)
        else:
            with _view(source):
                result = bpy.ops.wm.search_menu('INVOKE_DEFAULT', False)
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result


def _active_tool_help(context):
    """Describe only tools with a known viewport gesture. Never create a tool during redraw."""
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    if not tool:
        return ''
    key = tool.idname.removeprefix('builtin.')
    if key not in _TOOLS:
        return ''
    title = _t(context, *_TOOLS[key][:2])
    compact = context.region.width < 900 * context.preferences.system.ui_scale
    # Match wm_axismeld_transform_selection_locked. The fallback drag is blocked
    # even when no object or component is selected and there is no handle.
    if (tool.idname in {'builtin.move', 'builtin.rotate', 'builtin.scale'} and
            context.mode in {'OBJECT', 'EDIT_MESH'} and
            context.window_manager.axismeld_transform_selection_lock):
        from axismeld.commands import PRESET_NAME
        if getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME:
            if compact:
                return title + _t(context, ' · LMB selection locked', ' · 左键选择已锁定')
            return title + _t(context, ' · LMB selection locked · Switch to the Select tool',
                              ' · 左键选择已锁定，请切换到选择工具')
    if compact:
        return title
    if key == 'select_box':
        return _t(context, 'Select · Drag to box select', '选择 · 拖动框选')
    if key in {'move', 'rotate', 'scale', 'transform'}:
        if context.tool_settings.workspace_tool_type == 'FALLBACK':
            drag = tool.idname_fallback
            if drag == 'builtin.select_box':
                return title + _t(context, ' · Drag to box select', ' · 空白处拖动框选')
            if drag == 'builtin.select_lasso':
                return title + _t(context, ' · Drag to lasso select', ' · 空白处拖动套索选择')
            if drag == 'builtin.select_circle':
                return title + _t(context, ' · Drag to paint select', ' · 空白处拖动绘制选择')
        return title + _t(context, ' · Drag a handle', ' · 拖动手柄')
    return title


def draw_statusbar(layout, context):
    if not is_maya(context):
        command.dismiss(context)
        return
    mask = _hidden_bars(context)
    if not mask & _BAR_BITS['COMMAND']:
        row = layout.row(align=True)
        _editor(row, context, 'CONSOLE')
        command.draw(row, context)
        _editor(row, context, 'INFO', icon_only=True)
        layout.separator(type='LINE')
    else:
        command.dismiss(context)
    # The active tool key also keeps reports beside modal measurements.
    hide_help = mask & _BAR_BITS['HELP']
    if hide_help:
        layout.context_string_set('axismeld_hide_help', '1')
    layout.context_string_set('axismeld_active_tool', '' if hide_help else _active_tool_help(context))


_hooks = []


def window_file_keys():
    # Assets already has its own Content Browser entry.
    return tuple(key for key, *_ in _GROUPS[4][2] if key != 'ASSETS')


class AXISMELD_MT_window_files(Menu):
    bl_label = 'Files and Projects'

    def draw(self, context):
        for key in window_file_keys():
            _editor(self.layout, context, key)


_WINDOW_EDITOR_GROUPS = {
    'maya.common.windows.' + group + '_editors': index
    for index, group in enumerate(('general', 'modeling', 'animation', 'rendering'))
}


def window_editor_keys(identifier):
    index = _WINDOW_EDITOR_GROUPS.get(identifier)
    if index is None:
        return ()
    native = {'editor.uv': 'UV', 'editor.geometry_nodes': 'GeometryNodeTree',
              'editor.viewport': 'VIEW_3D',
              'editor.graph': 'GRAPH_EDITOR', 'editor.dopesheet': 'DOPESHEET_EDITOR',
              'editor.nla': 'NLA_EDITOR', 'editor.shader': 'ShaderNodeTree',
              'editor.compositor': 'CompositorNodeTree'}
    existing = {native.get(node.get('action_key')) for node in bar._NODES[identifier]['children']}
    if index == 0:
        existing.add('OUTLINER')  # Directly on the Windows menu.
    if index == 3 and bar._NODES.get(
            'maya.common.windows.animation_editors.camera_sequencer', {}).get('action_key') == 'editor.sequencer':
        existing.add('SEQUENCE_EDITOR')  # Already available under Animation Editors.

    keys = tuple(key for key, *_ in _GROUPS[index][2] if key not in existing)
    return keys + ('INFO',) if index == 0 else keys


def draw_window_entries(layout, context, identifier):
    """Draw the extra editor entries below the grip, before the catalog rows."""
    if not is_maya(context):
        return False
    if identifier == 'common.windows':
        en, zh, rows = _GROUPS[4]
        layout.menu('AXISMELD_MT_window_files', text=_t(context, en, zh),
                    translate=False, icon=rows[0][3])
        return True
    keys = window_editor_keys(identifier)
    for key in keys:
        _editor(layout, context, key)
    return bool(keys)


def _workspaces(self, context):
    if is_maya(context):
        self.layout.separator()
        self.layout.menu('AXISMELD_MT_workspace_extras',
                         text=_t(context, 'Other Workspaces and Settings', '其他工作区与管理'),
                         icon='WORKSPACE', translate=False)


_CONTROL_EDIT = {
    'EDIT_CURVE': ('CURVE', 'Curve Control Points', '曲线控制点'),
    'EDIT_SURFACE': ('SURFACE', 'Surface Control Points', '曲面控制点'),
    'EDIT_LATTICE': ('LATTICE', 'Lattice Points', '晶格点'),
}


def _control_domain(context):
    from axismeld.commands import PRESET_NAME
    spec = _CONTROL_EDIT.get(context.mode)
    if (not spec or getattr(context.area, 'type', '') != 'VIEW_3D' or
            getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            getattr(context.edit_object, 'type', '') != spec[0] or
            not is_maya(context) or context.screen.show_fullscreen):
        return None
    config = context.window_manager.keyconfigs.active
    return spec if config and config.name == PRESET_NAME else None


def _control_setting(layout, context, action, en, zh):
    from axismeld.modeling_common import SETTINGS
    from axismeld.modeling_common_ops import _setting_available, _setting_owner
    owner, attribute, _, _ = SETTINGS[action]
    checked = bool(getattr(_setting_owner(context, owner), attribute, False))
    row = layout.row()
    row.enabled = _setting_available(context, action)
    row.operator('object.axismeld_m3_setting', text=_t(context, en, zh), translate=False,
                 icon='CHECKBOX_HLT' if checked else 'CHECKBOX_DEHLT').action = action
    return checked


class AXISMELD_MT_control_points(Menu):
    bl_label = 'Control Points'

    @classmethod
    def poll(cls, context):
        return _control_domain(context) is not None

    def draw(self, context):
        spec = _control_domain(context)
        if not spec:
            return
        domain = spec[0]
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        view = context.space_data
        visible = view.overlay.show_overlays
        if domain == 'SURFACE':
            visible &= _control_setting(layout, context, 'display.surface_cvs', 'Show CVs', '显示控制点')
            _control_setting(layout, context, 'display.surface_hulls', 'Show Control Hull', '显示控制笼')
        elif domain == 'LATTICE':
            visible &= _control_setting(layout, context, 'display.lattice_points', 'Show Lattice Points', '显示晶格点')
            _control_setting(layout, context, 'display.lattice_shape', 'Show Lattice Cage', '显示晶格线框')
        elif any(s.type == 'BEZIER' for s in context.edit_object.data.splines):
            row = layout.row()
            row.enabled = visible
            row.prop_menu_enum(view.overlay, 'display_handle', text=_t(context, 'Bezier Handles', '贝塞尔手柄'),
                               translate=False)

        if not view.overlay.show_overlays:
            layout.prop(view.overlay, 'show_overlays', text=_t(context, 'Show Overlays', '显示叠加层'),
                        translate=False)
        choices = layout.column()
        choices.enabled = visible
        if domain == 'SURFACE':
            choices.operator('view3d.axismeld_m3_surface_hull', text=_t(context, 'Hull Row / Column…', '选控制行或列…'),
                             translate=False)
            choices.operator('view3d.axismeld_m3_surface_border', text=_t(context, 'Control Point Borders…', '选择控制点边界…'),
                             translate=False).show_options = True
        choices.menu('VIEW3D_MT_select_edit_' + domain.lower(),
                     text=_t(context, 'Select Points', '选择控制点'), translate=False)


def _control_context(self, context):
    spec = _control_domain(context)
    if not spec:
        return
    # Scope INVOKE_REGION_WIN to the new rows, keeping native and extension entries intact.
    group = self.layout.column()
    group.operator_context = 'INVOKE_REGION_WIN'
    group.menu('AXISMELD_MT_control_points', text=_t(context, *spec[1:]), translate=False)
    group.operator('object.mode_set', text=_t(context, 'Object Mode', '物体模式'),
                   translate=False, icon='OBJECT_DATAMODE').mode = 'OBJECT'
    self.layout.separator()


def register_props():
    validate_shortcuts(_TARGETS)
    quick.register_props()
    toolbox_recent.subscribe()
    command.register_props()
    if _load_interface not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_load_interface)
    bpy.types.WindowManager.axismeld_shelf = StringProperty(
        name='Shelf', default='Poly Modeling', options={'SKIP_SAVE'})
    for host in (bpy.types.VIEW3D_MT_edit_curve_context_menu, bpy.types.VIEW3D_MT_edit_lattice_context_menu):
        host.prepend(_control_context)
        _hooks.append((host, _control_context))
    bpy.types.UI_MT_button_context_menu.append(_status_context)
    _hooks.append((bpy.types.UI_MT_button_context_menu, _status_context))
    host = getattr(bpy.types, bar._MENU_NAMES['maya.common.windows.workspaces'])
    host.append(_workspaces)
    _hooks.append((host, _workspaces))


def unregister_props():
    interface_switch.cancel()
    command.unregister_props()
    toolbox_recent.unsubscribe()
    quick.unregister_props()
    _interface_pending.clear()
    if bpy.app.timers.is_registered(_next_interface_window):
        bpy.app.timers.unregister(_next_interface_window)
    _interface_workspaces.clear()
    _recent_tools.clear()
    _tool_requests.clear()
    if _load_interface in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_load_interface)
    if bpy.app.timers.is_registered(_retry_interface):
        bpy.app.timers.unregister(_retry_interface)
    for host, draw in reversed(_hooks):
        host.remove(draw)
    _hooks.clear()
    del bpy.types.WindowManager.axismeld_shelf


classes = (
    AXISMELD_MT_control_points,
    WM_OT_axismeld_interface_mode, WM_OT_axismeld_status_search, *command.classes, WORKSPACE_OT_axismeld_rename_workspace,
    WM_OT_axismeld_toolbox_settings, WM_OT_axismeld_toolbox_search, VIEW3D_OT_axismeld_status_live,
    *masks.classes, *status_snap.classes, WM_OT_axismeld_status_button, AXISMELD_MT_status_buttons,
    *(_status_menu(i) for i in range(len(_STATUS_GROUPS))),
    WM_OT_axismeld_status_group, WORKSPACE_OT_axismeld_layout_lock, SCREEN_OT_axismeld_open_editor, WORKSPACE_OT_axismeld_choose_workspace, WORKSPACE_OT_axismeld_maya_layout, WM_OT_axismeld_shelf_action,
    AXISMELD_MT_window_files,
    *(_group(i) for i in range(len(_GROUPS))),
    AXISMELD_MT_editors, AXISMELD_MT_ui_elements, AXISMELD_MT_native_ui, AXISMELD_MT_general_workspace, AXISMELD_MT_workspace_extras,
    AXISMELD_MT_menu_set,
    AXISMELD_MT_toolbox_group, TOPBAR_PT_axismeld_toolbox, VIEW3D_MT_axismeld_renderer,
)
