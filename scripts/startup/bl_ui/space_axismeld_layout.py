# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""The General workspace uses live Blender menus, editors and operators."""
import bpy
from bpy.types import Menu, Operator, Panel
from bpy.props import StringProperty, BoolProperty
from axismeld import menubar_runtime
from bl_ui import space_axismeld_menubar as bar


def is_maya(context):
    workspace = getattr(context, 'workspace', None)
    return bool(workspace and workspace.get('axismeld_maya_layout') == 1 and
                getattr(context, 'window', None) and not context.window.parent and bar.enabled(context))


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
        ('PROPERTIES', 'Properties', '属性编辑器', 'PROPERTIES'),
        ('VIEW_3D', '3D Viewport', '3D 视图', 'VIEW3D'),
        ('SPREADSHEET', 'Spreadsheet', '电子表格', 'SPREADSHEET'),
        ('PREFERENCES', 'Preferences', '偏好设置', 'PREFERENCES'))),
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
        ('PROJECT', 'Project', '项目', 'FILE_FOLDER'))),
    ('Developer Tools', '脚本与诊断', (
        ('TEXT_EDITOR', 'Text Editor', '文本编辑器', 'TEXT'),
        ('CONSOLE', 'Python Console', 'Python 控制台', 'CONSOLE'),
        ('INFO', 'Info', '信息', 'INFO'))),
)
_TARGETS = {key: (en, zh, icon) for _, _, rows in _GROUPS for key, en, zh, icon in rows}


class AXISMELD_OT_open_editor(Operator):
    bl_idname = 'axismeld.open_editor'
    bl_label = 'Open Blender Editor'
    bl_options = {'INTERNAL'}
    editor: StringProperty(options={'SKIP_SAVE'})
    axismeld_shelf_index: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        en, zh, _ = _TARGETS.get(properties.editor, ('Editor', '编辑器', None))
        return _t(context, 'Open ' + en + ' in a separate window', '在独立窗口中打开' + zh)

    def execute(self, context):
        if self.editor not in _TARGETS:
            return {'CANCELLED'}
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
            return {'FINISHED'}
        except (AssertionError, ReferenceError, RuntimeError, TypeError, ValueError) as error:
            with context.temp_override(window=win):
                bpy.ops.wm.window_close('EXEC_DEFAULT', False)
            self.report({'WARNING'}, str(error) or self.editor)
            return {'CANCELLED'}


def _editor(layout, context, key, *, icon_only=False, index=-1):
    en, zh, icon = _TARGETS[key]
    op = layout.operator('axismeld.open_editor', text='' if icon_only else _t(context, en, zh),
                         icon=icon, translate=False)
    op.editor, op.axismeld_shelf_index, op.axismeld_shelf_key = key, index, '@' + key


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
    bl_label = 'Blender Editors'

    def draw(self, context):
        draw_editor_groups(self.layout, context)
        self.layout.separator()
        self.layout.menu('TOPBAR_MT_window', text=_t(context, 'Window (Blender)', '窗口（Blender）'))


def _bar_switch(layout, context, element, text):
    mask = context.workspace.get('axismeld_hidden_bars', 0)
    bit = {'STATUS': 1, 'SHELF': 2, 'TABS': 4}[element]
    hidden = isinstance(mask, int) and mask & bit
    cell = layout.row()
    cell.enabled = context.workspace.get('axismeld_layout_locked') != 1
    op = cell.operator('screen.axismeld_bar', text=text, translate=False,
                       icon='CHECKBOX_DEHLT' if hidden else 'CHECKBOX_HLT')
    op.element = element


class AXISMELD_MT_ui_elements(Menu):
    bl_label = 'UI Elements'

    def draw(self, context):
        for key, en, zh in (('STATUS', 'Status Line', '状态行'), ('SHELF', 'Shelf', '工具架'),
                            ('TABS', 'Shelf Tabs', '工具架选项卡')):
            _bar_switch(self.layout, context, key, _t(context, en, zh))
        source = _source(context)
        if source:
            self.layout.separator()
            view = source.area.spaces.active
            self.layout.prop(view, 'show_region_header', text=_t(context, 'View Header', '视图标题栏'))
            self.layout.prop(view, 'show_region_tool_header', text=_t(context, 'Tool Settings', '工具设置'))
            self.layout.prop(view, 'show_region_ui', text=_t(context, 'Sidebar', '侧栏'))


class AXISMELD_MT_native_ui(Menu):
    bl_label = 'Blender'

    def draw(self, context):
        layout = self.layout
        layout.menu('AXISMELD_MT_ui_elements', text=_t(context, 'UI Elements', '用户界面元素'), icon='WINDOW')
        layout.menu('TOPBAR_MT_editor_menus', text=_t(context, 'Blender Main Menus', 'Blender 主菜单'))
        layout.menu('AXISMELD_MT_editors', text=_t(context, 'Editors', '编辑器'))
        layout.separator()
        layout.operator('workspace.add', text=_t(context, 'Add Workspace', '添加工作区'), icon='ADD')
        layout.menu('TOPBAR_MT_workspace_menu', text=_t(context, 'Manage Workspaces', '管理工作区'))
        layout.template_ID(context.window, 'scene', new='scene.new', unlink='scene.delete')
        layout.template_search(context.window, 'view_layer', context.scene, 'view_layers',
                               new='scene.view_layer_add', unlink='scene.view_layer_remove')
        layout.operator('wm.search_menu', icon='VIEWZOOM')


class AXISMELD_MT_general_workspace(Menu):
    bl_label = 'Workspaces'

    def draw(self, context):
        for workspace in bpy.data.workspaces:
            op = self.layout.operator('axismeld.choose_workspace', text=workspace.name, translate=False,
                                      icon='CHECKMARK' if workspace == context.workspace else 'NONE')
            op.name = workspace.name
        self.layout.separator()
        self.layout.operator('workspace.duplicate', icon='DUPLICATE', text=_t(context, 'Duplicate Workspace', '复制当前工作区'))
        self.layout.operator('workspace.add', icon='ADD')
        self.layout.menu('TOPBAR_MT_workspace_menu', text=_t(context, 'Manage Workspaces', '管理工作区'))


class AXISMELD_OT_layout_lock(Operator):
    bl_idname = 'axismeld.layout_lock'
    bl_label = 'Lock Workspace Layout'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return is_maya(context)

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Lock or unlock area layout. View navigation and scene editing remain available.',
                  '锁定或解锁区域布局，仍可操作视图和编辑场景')

    def execute(self, context):
        workspace = context.workspace
        workspace['axismeld_layout_locked'] = int(workspace.get('axismeld_layout_locked') != 1)
        from .space_axismeld_shelf import _redraw
        _redraw(context)
        for area in context.screen.areas:
            area.tag_redraw()
        return {'FINISHED'}


class AXISMELD_OT_choose_workspace(Operator):
    bl_idname = 'axismeld.choose_workspace'
    bl_label = 'Switch Workspace'
    bl_options = {'INTERNAL'}
    name: StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        workspace = bpy.data.workspaces.get(self.name)
        if not workspace:
            return {'CANCELLED'}
        context.window.workspace = workspace
        return {'FINISHED'}


# Commands are chosen from a closed set. They always run in this window's
# viewport. A shelf is a shortcut to a real operation, not a stored command line.
_PRIMITIVES = {
    'sphere': ('Sphere', '球体', 'MESH_UVSPHERE', 'mesh.primitive_uv_sphere_add'),
    'cube': ('Cube', '立方体', 'MESH_CUBE', 'mesh.primitive_cube_add'),
    'cylinder': ('Cylinder', '圆柱体', 'MESH_CYLINDER', 'mesh.primitive_cylinder_add'),
    'cone': ('Cone', '圆锥体', 'MESH_CONE', 'mesh.primitive_cone_add'),
    'torus': ('Torus', '圆环', 'MESH_TORUS', 'mesh.primitive_torus_add'),
    'plane': ('Plane', '平面', 'MESH_PLANE', 'mesh.primitive_plane_add'),
    'circle': ('Circle', '圆', 'MESH_CIRCLE', 'mesh.primitive_circle_add'),
    'ico': ('Icosphere', '棱角球', 'MESH_ICOSPHERE', 'mesh.primitive_ico_sphere_add'),
    'grid': ('Grid', '网格', 'MESH_GRID', 'mesh.primitive_grid_add'),
    'bezier': ('Bezier Curve', '贝塞尔曲线', 'CURVE_BEZCURVE', 'curve.primitive_bezier_curve_add'),
    'bezier_circle': ('Bezier Circle', '贝塞尔圆', 'CURVE_BEZCIRCLE', 'curve.primitive_bezier_circle_add'),
    'nurbs': ('NURBS Curve', 'NURBS 曲线', 'CURVE_NCURVE', 'curve.primitive_nurbs_curve_add'),
    'nurbs_circle': ('NURBS Circle', 'NURBS 圆', 'CURVE_NCIRCLE', 'curve.primitive_nurbs_circle_add'),
    'surface': ('NURBS Surface', 'NURBS 曲面', 'SURFACE_NSURFACE', 'surface.primitive_nurbs_surface_surface_add'),
    'surface_sphere': ('NURBS Sphere', 'NURBS 球体', 'SURFACE_NSPHERE', 'surface.primitive_nurbs_surface_sphere_add'),
    'surface_cylinder': ('NURBS Cylinder', 'NURBS 圆柱体', 'SURFACE_NCYLINDER', 'surface.primitive_nurbs_surface_cylinder_add'),
    'text': ('Text', '文本', 'OUTLINER_OB_FONT', 'object.text_add'),
    'camera': ('Camera', '摄影机', 'OUTLINER_OB_CAMERA', 'object.camera_add'),
    'light': ('Light', '灯光', 'LIGHT_POINT', 'object.light_add'),
    'bone': ('Armature', '骨架', 'ARMATURE_DATA', 'object.armature_add'),
    'empty': ('Empty', '空物体', 'EMPTY_DATA', 'object.empty_add'),
    'key': ('Set Key', '设置关键帧', 'KEY_HLT', 'anim.keyframe_insert'),
    'fit': ('Frame Selected', '框显所选对象', 'ZOOM_SELECTED', 'view3d.view_selected'),
    'quad': ('Four View', '四视图', 'MESH_GRID', 'screen.region_quadview'),
    'toggle': ('Blender Toolbar', 'Blender 工具栏', 'TOOL_SETTINGS', None),
    'focus': ('Maximize Area', '最大化区域', 'FULLSCREEN_ENTER', 'screen.screen_full_area'),
    'mode': ('Object / Component', '对象 / 组件', 'EDITMODE_HLT', 'object.editmode_toggle'),
}
_TOOLS = {
    'select_box': ('Select', '选择', 'RESTRICT_SELECT_OFF'),
    'select_lasso': ('Lasso Tool', '套索工具', 'SELECT_EXTEND'),
    'select_circle': ('Paint Selection Tool', '绘制选择工具', 'BRUSH_DATA'),
    'move': ('Move', '移动', 'ORIENTATION_GLOBAL'),
    'rotate': ('Rotate', '旋转', 'ORIENTATION_GIMBAL'),
    'scale': ('Scale', '缩放', 'FULLSCREEN_ENTER'),
    'transform': ('Transform', '变换', 'ORIENTATION_NORMAL'),
    'measure': ('Measure', '测量', 'DRIVER_DISTANCE'),
    'extrude_region': ('Extrude', '挤出', 'FACESEL'),
    'inset_faces': ('Inset Faces', '内插面', 'FACESEL'),
    'bevel': ('Bevel', '倒角', 'MOD_BEVEL'),
    'loop_cut': ('Insert Edge Loop', '插入循环边', 'MOD_EDGESPLIT'),
    'knife': ('Multi-Cut', '多切割', 'MOD_BOOLEAN'),
    'poly_build': ('Quad Draw', '四边形绘制', 'MESH_GRID'),
    'edge_slide': ('Slide Edge', '滑动边', 'EDGESEL'),
    'vertex_slide': ('Slide Vertex', '滑动顶点', 'VERTEXSEL'),
    'spin': ('Spin', '旋绕', 'MOD_SCREW'),
    'bisect': ('Bisect', '切分', 'MOD_MIRROR'),
    'annotate': ('Annotate', '标注', 'GREASEPENCIL'),
}
_SHELVES = (
    ('Curves', '曲线', 'bezier bezier_circle nurbs nurbs_circle | text | move rotate scale'),
    ('Surfaces', '曲面', 'surface surface_sphere surface_cylinder | nurbs nurbs_circle | move rotate scale'),
    ('Poly Modeling', '多边形建模', 'sphere cube cylinder cone torus plane circle ico grid | text | mode | extrude_region inset_faces bevel loop_cut knife poly_build edge_slide vertex_slide spin bisect | move rotate scale | measure annotate'),
    ('Sculpting', '雕刻', 'sphere ico cube | mode toggle | move rotate scale | fit @PROPERTIES'),
    ('UV Editing', 'UV 编辑', '@UV @IMAGE_EDITOR | select_box select_lasso select_circle | mode knife loop_cut'),
    ('Rigging', '绑定', 'bone empty | move rotate scale | @PROPERTIES @OUTLINER @DRIVERS'),
    ('Animation', '动画', 'key | @TIMELINE @GRAPH_EDITOR @DOPESHEET_EDITOR @NLA_EDITOR @DRIVERS | camera'),
    ('Rendering', '渲染', 'camera light | @ShaderNodeTree @CompositorNodeTree @IMAGE_EDITOR @PROPERTIES'),
    ('FX', '特效', '@GeometryNodeTree @SPREADSHEET @CompositorNodeTree @TextureNodeTree'),
    ('Custom', '自定义', '@ASSETS @FILE_BROWSER @PROJECT | @TEXT_EDITOR @CONSOLE @INFO @PREFERENCES'),
)


def _tool_item(source, key):
    from bl_ui.space_toolsystem_common import item_from_id
    if source is not None:
        with _view(source):
            return item_from_id(bpy.context, 'VIEW_3D', 'builtin.' + key)


def _op(key):
    namespace, name = _PRIMITIVES[key][3].split('.')
    return getattr(getattr(bpy.ops, namespace), name)


def _target(key):
    return key in _TOOLS and _tool_item(_source(bpy.context), key) is not None


class AXISMELD_OT_shelf_action(Operator):
    bl_idname = 'axismeld.shelf_action'
    bl_label = 'Maya Shelf'
    bl_options = {'INTERNAL'}
    key: StringProperty(options={'SKIP_SAVE'})
    axismeld_shelf_index: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_tool_target: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'}, get=lambda p: _target(p.key))

    @classmethod
    def description(cls, context, properties):
        key = properties.key
        values = _TOOLS.get(key) or _PRIMITIVES.get(key)
        return _t(context, *values[:2]) if values else ''

    def execute(self, context):
        source = _source(context)
        if not source or not is_maya(context):
            return {'CANCELLED'}
        key = self.key
        with _view(source):
            if key in _TOOLS:
                if not _target(key):
                    return {'CANCELLED'}
                return bpy.ops.wm.tool_set_by_id(name='builtin.' + key, cycle=False)
            if key == 'toggle':
                space = source.area.spaces.active
                space.show_region_toolbar = not space.show_region_toolbar
                return {'FINISHED'}
            if key not in _PRIMITIVES:
                return {'CANCELLED'}
            op = _op(key)
            if not op.poll():
                return {'CANCELLED'}
            return op('EXEC_DEFAULT', True)


def _button(layout, context, source, key, *, index=-1):
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    if key == '|':
        layout.separator(type='LINE')
        return
    if key.startswith('@'):
        _editor(layout, context, key[1:], icon_only=True, index=index)
        return
    cell = layout.row(align=True)
    depressed = False
    if key in _TOOLS:
        item = _tool_item(source, key)
        cell.enabled = item is not None
        if item and item.icon:
            icon = {'icon_value': ToolSelectPanelHelper._icon_value_from_icon_handle(item.icon)}
        else:
            icon = {'icon': _TOOLS[key][2]}
        active = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
        depressed = active is not None and active.idname == 'builtin.' + key
    else:
        cell.enabled = source is not None
        if source and key != 'toggle':
            with _view(source):
                cell.enabled = _op(key).poll()
        icon = {'icon': _PRIMITIVES[key][2]}
    op = cell.operator('axismeld.shelf_action', text='', depress=depressed, **icon)
    op.key, op.axismeld_shelf_key, op.axismeld_shelf_index = key, key, index


class OUTLINER_PT_axismeld_toolbox(Panel):
    bl_space_type = 'OUTLINER'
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
        for key in 'select_box select_lasso select_circle move rotate scale | transform toggle | quad focus | fit'.split():
            if key == '|':
                column.separator(factor=1.3)
            else:
                _button(column, context, source, key)
        column.operator('wm.search_menu', text='', icon='VIEWZOOM')


_SETS_ZH = {'MODELING': '建模', 'RIGGING': '绑定', 'ANIMATION': '动画', 'FX': '特效', 'RENDERING': '渲染'}
_STATUS_GROUPS = (
    ('File', '文件'), ('History', '历史记录'), ('Selection', '选择'),
    ('Snapping', '捕捉'), ('Transform', '变换'), ('Rendering', '渲染'),
)


class AXISMELD_OT_status_group(Operator):
    bl_idname = 'axismeld.status_group'
    bl_label = 'Status Line'
    bl_options = {'INTERNAL'}
    index: bpy.props.IntProperty(options={'SKIP_SAVE'}, min=0, max=len(_STATUS_GROUPS) - 1)

    @classmethod
    def description(cls, context, properties):
        en, zh = _STATUS_GROUPS[properties.index]
        return _t(context, 'Show or hide ' + en, '展开或收起' + zh)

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


def _status_group(row, context, index):
    closed = bool(_closed(context.workspace) & (1 << index))
    handle = row.row(align=True)
    handle.scale_x = .56
    handle.emboss = 'NONE'
    op = handle.operator('axismeld.status_group', text='', icon='RIGHTARROW' if closed else 'GRIP_V')
    op.index = index
    return not closed


class AXISMELD_MT_menu_set(Menu):
    bl_label = 'Menu Set'

    def draw(self, context):
        self.layout.prop_enum(context.window_manager, 'axismeld_viewport_menus', 'MAYA',
                              text=_t(context, 'Automatic', '自动'))
        for key, label in bar._SET_LABELS.items():
            self.layout.prop_enum(context.window_manager, 'axismeld_viewport_menus', key,
                                  text=_t(context, label, _SETS_ZH[key]), translate=False)
        self.layout.separator()
        self.layout.prop_enum(context.window_manager, 'axismeld_viewport_menus', 'BLENDER')



class AXISMELD_OT_maya_layout(Operator):
    bl_idname = 'axismeld.maya_layout'
    bl_label = 'Maya General'
    bl_description = 'Open the General workspace without changing your current layout'

    @classmethod
    def poll(cls, context):
        return (bar.enabled(context) and context.window and not context.window.parent and
                bpy.ops.workspace.axismeld_maya.poll())

    def execute(self, context):
        return bpy.ops.workspace.axismeld_maya('EXEC_DEFAULT', False)


def draw_entry(layout, context, *, compact=False):
    if bar.enabled(context) and context.window and not context.window.parent and not is_maya(context):
        layout.operator('axismeld.maya_layout', icon='WORKSPACE',
                        text='Maya' if compact else _t(context, 'Maya General', 'Maya 常规工作区'))


def _status(layout, context):
    style = bar._style(context)
    label = 'Blender' if style == 'BLENDER' else bar._SET_LABELS.get(style, 'Modeling')
    choose = layout.row(align=True)
    choose.ui_units_x = 5.2
    if style != 'BLENDER':
        label = _t(context, label, _SETS_ZH.get(style, '建模'))
    choose.menu('AXISMELD_MT_menu_set', text=label, translate=False, icon='DOWNARROW_HLT')
    row = layout.row(align=True)
    row.scale_x = 1.12
    row.emboss = 'NONE_OR_STATUS'
    settings = context.tool_settings
    if _status_group(row, context, 0):
        row.operator('wm.read_homefile', text='', icon='FILE_NEW')
        row.operator('wm.open_mainfile', text='', icon='FILE_FOLDER')
        row.operator('wm.save_as_mainfile' if not bpy.data.is_saved else 'wm.save_mainfile', text='', icon='FILE_TICK')
    if _status_group(row, context, 1):
        row.operator('ed.undo', text='', icon='LOOP_BACK')
        row.operator('ed.redo', text='', icon='LOOP_FORWARDS')
    if _status_group(row, context, 2):
        source = _source(context)
        _button(row, context, source, 'mode')
        for key in ('select_box', 'select_lasso', 'select_circle'):
            _button(row, context, source, key)
        if context.mode == 'EDIT_MESH':
            row.prop(context.tool_settings, 'mesh_select_mode', text='', expand=True)
    if _status_group(row, context, 3):
        row.prop(settings, 'use_snap', text='')
        row.prop(settings, 'snap_elements', expand=True, icon_only=True)
    if _status_group(row, context, 4):
        row.prop(settings, 'transform_pivot_point', text='', icon_only=True)
        row.prop(context.scene.transform_orientation_slots[0], 'type', text='')
        row.prop(settings, 'use_proportional_edit_objects' if context.mode == 'OBJECT' else 'use_proportional_edit',
                 text='', icon='PROP_ON')
    if _status_group(row, context, 5):
        _editor(row, context, 'ShaderNodeTree', icon_only=True)
        row.operator('render.view_show', text='', icon='IMAGE_DATA')
        row.operator('render.render', text='', icon='RENDER_STILL')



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
            layout.template_reports_banner()
            layout.template_running_jobs()
        layout.label(text=_t(context, 'Workspace', '工作区'))
        work = layout.row(align=True)
        work.ui_units_x = 8.5
        work.menu('AXISMELD_MT_general_workspace', text=_t(context, 'General', '常规') if context.workspace.name == 'Maya' else context.workspace.name,
                    translate=False, icon='DOWNARROW_HLT')
        locked = context.workspace.get('axismeld_layout_locked') == 1
        layout.operator('axismeld.layout_lock', text='', icon='LOCKED' if locked else 'UNLOCKED', depress=locked)
        return
    if slot == 0:
        layout.menu('AXISMELD_MT_native_ui', icon='BLENDER', text='')
        style = bar._style(context)
        if style == 'BLENDER':
            from .space_topbar import TOPBAR_MT_editor_menus
            TOPBAR_MT_editor_menus.draw_collapsible(context, layout)
            layout.menu('AXISMELD_MT_editors', text=_t(context, 'Editors', '编辑器'))
        else:
            for identifier in bar._CATALOG['sets'].get(style, bar._CATALOG['sets']['MODELING']):
                bar._root_menu(layout, identifier)
        if context.screen.show_fullscreen:
            layout.operator('screen.back_to_previous', icon='SCREEN_BACK', text='Back to Previous')
    elif slot == 2:
        _status(layout, context)
    elif slot == 5:
        from .space_axismeld_shelf import draw_tabs
        draw_tabs(layout, context)
    else:
        from .space_axismeld_shelf import draw_items
        draw_items(layout, context, _source(context))


class VIEW3D_MT_axismeld_renderer(Menu):
    bl_label = 'Renderer'

    def draw(self, context):
        self.layout.prop(context.scene.render, 'engine', expand=True)
        self.layout.separator()
        self.layout.menu('TOPBAR_MT_render')


def draw_panel_menus(layout, context):
    if not is_maya(context):
        return
    row = layout.row(align=True)
    row.menu('VIEW3D_MT_view', text=_t(context, 'View', '视图'))
    row.popover(panel='VIEW3D_PT_shading', text=_t(context, 'Shading', '着色'))
    row.popover(panel='VIEW3D_PT_shading_lighting', text=_t(context, 'Lighting', '照明'))
    row.popover(panel='VIEW3D_PT_overlay', text=_t(context, 'Show', '显示'))
    row.menu('VIEW3D_MT_axismeld_renderer', text=_t(context, 'Renderer', '渲染器'))
    row.menu('VIEW3D_MT_axismeld_panels', text=_t(context, 'Panels', '面板'))
    layout.separator(type='LINE')


def draw_statusbar(layout, context):
    if not is_maya(context):
        return
    row = layout.row(align=True)
    _editor(row, context, 'CONSOLE')
    row.operator('wm.search_menu', icon='VIEWZOOM', text=_t(context, 'Search Commands', '搜索命令'))
    _editor(row, context, 'INFO', icon_only=True)
    layout.separator(type='LINE')


_hooks = []


def _window_groups(self, context):
    if is_maya(context):
        for index in (4, 5):
            en, zh, rows = _GROUPS[index]
            self.layout.menu('AXISMELD_MT_editor_group_' + str(index), text=_t(context, en, zh),
                             translate=False, icon=rows[0][3])
        self.layout.separator()


def _editor_hook(index, identifier):
    native = {'editor.uv': 'UV', 'editor.geometry_nodes': 'GeometryNodeTree',
              'editor.graph': 'GRAPH_EDITOR', 'editor.dopesheet': 'DOPESHEET_EDITOR',
              'editor.nla': 'NLA_EDITOR', 'editor.shader': 'ShaderNodeTree',
              'editor.compositor': 'CompositorNodeTree'}
    existing = {native.get(node.get('action_key')) for node in bar._NODES[identifier]['children']}

    def draw(self, context):
        if is_maya(context):
            for key, *_ in _GROUPS[index][2]:
                if key not in existing:
                    _editor(self.layout, context, key)
            self.layout.separator()
    return draw


def _workspaces(self, context):
    if is_maya(context):
        self.layout.menu('AXISMELD_MT_general_workspace', text=_t(context, 'Blender Workspaces', 'Blender 工作区'),
                         icon='WORKSPACE')
        self.layout.separator()


def register_props():
    bpy.types.WindowManager.axismeld_shelf = StringProperty(
        name='Shelf', default='Poly Modeling', options={'SKIP_SAVE'})
    callbacks = {'common.windows': _window_groups, 'maya.common.windows.workspaces': _workspaces}
    for i, group in enumerate(('general', 'modeling', 'animation', 'rendering')):
        identifier = 'maya.common.windows.' + group + '_editors'
        callbacks[identifier] = _editor_hook(i, identifier)
    for identifier, draw in callbacks.items():
        host = getattr(bpy.types, bar._MENU_NAMES[identifier])
        host.prepend(draw)
        _hooks.append((host, draw))


def unregister_props():
    for host, draw in reversed(_hooks):
        host.remove(draw)
    _hooks.clear()
    del bpy.types.WindowManager.axismeld_shelf


classes = (
    AXISMELD_OT_status_group, AXISMELD_OT_layout_lock, AXISMELD_OT_open_editor, AXISMELD_OT_choose_workspace, AXISMELD_OT_maya_layout, AXISMELD_OT_shelf_action,
    *(_group(i) for i in range(len(_GROUPS))),
    AXISMELD_MT_editors, AXISMELD_MT_ui_elements, AXISMELD_MT_native_ui, AXISMELD_MT_general_workspace, AXISMELD_MT_menu_set,
    OUTLINER_PT_axismeld_toolbox, VIEW3D_MT_axismeld_renderer,
)
