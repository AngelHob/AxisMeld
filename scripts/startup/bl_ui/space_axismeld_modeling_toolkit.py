# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compact Modeling Toolkit for the Maya sidebar, backed by existing view commands."""
from functools import cache

import bpy
from axismeld import adapter, menubar_runtime, modeling_adapter, selection_constraints as constraints
from axismeld import modeling_tool_entries, pick_angle, preselection, property_navigation, selection_depth
from . import space_axismeld_toolkit_falloff, space_axismeld_toolkit_modeling
from axismeld.maya_options import OPTION_COMMANDS
from axismeld.translations import tip
from .space_axismeld_layout import _t, is_maya_panel
from .space_toolsystem_common import ToolSelectPanelHelper

_PICK = constraints.PICK_ROWS
_PICK_LABELS = {
    _PICK['off']: ('Off', '关闭'),
    _PICK['angle']: ('Angle', '角度'),
    _PICK['border']: ('Border', '边界'),
    _PICK['loop']: ('Edge Loop', '循环边'),
    _PICK['ring']: ('Edge Ring', '并排边'),
    _PICK['shell']: ('Shell', '壳'),
}
_SLIDE_LABELS = {
    constraints.SLIDE_OFF: ('Off', '关闭'),
    constraints.SLIDE_EDGE: ('Edge', '沿边'),
    constraints.SLIDE_SURFACE: ('Surface', '沿表面'),
}
_CONSTRAINTS = {**_PICK_LABELS, **_SLIDE_LABELS, constraints.NORMALS: ('Along Normals', '沿法线')}


class VIEW3D_OT_axismeld_toolkit_constraint(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_toolkit_constraint'
    bl_label = 'Modeling Toolkit'
    bl_options = {'INTERNAL'}

    command: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    reason: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return tip(properties.reason)

    def execute(self, context):
        if ((self.command not in _CONSTRAINTS and self.command != pick_angle.COMMAND) or
                not self.token or not is_maya_panel(context) or
                context.mode not in {'OBJECT', 'EDIT_MESH'}):
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, self.token, True)
        if source is None or source.area != context.area:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            if self.command == pick_angle.COMMAND:
                if not pick_angle.available(bpy.context, self.command)[0]:
                    return {'CANCELLED'}
                result = bpy.ops.mesh.axismeld_pick_angle('INVOKE_DEFAULT', False)
                return {'FINISHED'} if 'RUNNING_MODAL' in result else result
            if (self.command == constraints.NORMALS and
                    not constraints.state(bpy.context, constraints.SLIDE_SURFACE)[1]):
                return {'CANCELLED'}
            return constraints.run(bpy.context, self.command)


_CONVERT = {
    'selection.vertex_mode': 'selection.convert_vert',
    'selection.edge_mode': 'selection.convert_edge',
    'selection.face_mode': 'selection.convert_face',
}


class VIEW3D_OT_axismeld_toolkit_mode(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_toolkit_mode'
    bl_label = 'Modeling Toolkit'
    bl_options = {'INTERNAL'}

    command: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hint: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return properties.hint

    def invoke(self, context, event):
        if event.ctrl and self.command in _CONVERT and context.mode == 'EDIT_MESH':
            self.command = _CONVERT[self.command]
        return self.execute(context)

    def execute(self, context):
        if not self.token or not is_maya_panel(context):
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, self.token, True)
        if not source or source.area != context.area:
            return {'CANCELLED'}
        key = self.command
        with menubar_runtime._override(source):
            ctx = bpy.context
            if key in {'style.box', 'style.drag'}:
                if not selection_depth.available(ctx, selection_depth.DRAG)[0]:
                    return {'CANCELLED'}
                ctx.space_data.axismeld_drag_selection = key == 'style.drag'
                return {'FINISHED'}
            if key in preselection.COMMANDS:
                return preselection.run(ctx, key)
            if key in {selection_depth.TOGGLE, selection_depth.AUTOMATIC}:
                return selection_depth.xray_run(ctx, key)
            if key not in _CONVERT.values() and not any(item[0] == key for item in _DOMAINS):
                return {'CANCELLED'}
            if not adapter.available(ctx, key, invoke=False)[0]:
                return {'CANCELLED'}
            return bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command=key)


def _constraints(layout, context, token, columns):
    active = {key for key in _CONSTRAINTS if constraints.state(context, key)[1]}
    modes = [key for key in (*_PICK_LABELS, *_SLIDE_LABELS)
             if key in active and key not in {_PICK['off'], constraints.SLIDE_OFF}]
    if not modes and context.mode != 'EDIT_MESH':
        return
    header, body = layout.panel('AXISMELD_PT_toolkit_constraints', default_closed=True)
    title = _t(context, 'Constraints', '约束')
    if modes:
        values = ' / '.join(_t(context, *_CONSTRAINTS[key]) for key in modes)
        title = values
    header.label(text=title, translate=False, icon='CONSTRAINT')
    if not body:
        return

    status = {}
    source = menubar_runtime._from_token(context, token, True)
    if source and source.area == context.area:
        with menubar_runtime._override(source):
            status = {key: constraints.available(bpy.context, key) for key in _CONSTRAINTS}
            status[pick_angle.COMMAND] = pick_angle.available(bpy.context, pick_angle.COMMAND)

    def button(row, key):
        ok, reason = status.get(key, (False, 'Requires a 3D View.'))
        cell = row.row(align=True)
        cell.operator_context = 'EXEC_DEFAULT'
        cell.enabled = ok
        op = cell.operator('view3d.axismeld_toolkit_constraint', text=_t(context, *_CONSTRAINTS[key]),
                           translate=False, depress=key in active)
        op.command, op.token = key, token
        op.reason = reason or constraints.COMMANDS[key][1]
        if key == _PICK['angle']:
            ok, reason = status.get(pick_angle.COMMAND, (False, 'Requires a 3D View.'))
            options = cell.row(align=True)
            options.enabled = ok
            op = options.operator('view3d.axismeld_toolkit_constraint', text='', icon='PREFERENCES')
            op.command, op.token = pick_angle.COMMAND, token
            op.reason = reason or _t(context, 'Linked Face Angle · This View', '相连面角度 · 当前视区')

    body.label(text=_t(context, 'Selection Constraints', '选择约束'), translate=False)
    grid = body.grid_flow(row_major=True, columns=columns, even_columns=True, align=True)
    for key in _PICK_LABELS:
        button(grid, key)
    body.label(text=_t(context, 'Transform Constraints (W/E/R)', '变换约束（W/E/R）'), translate=False)
    slide = body.row(align=True) if columns == 2 else body.column(align=True)
    for key in _SLIDE_LABELS:
        button(slide, key)
    if constraints.SLIDE_SURFACE in active:
        button(body, constraints.NORMALS)

_DOMAINS = (
    ('mode.object', 'OBJECT_DATA', 'Object Mode', '物体模式'),
    ('selection.vertex_mode', 'VERTEXSEL', 'Vertex', '顶点'),
    ('selection.edge_mode', 'EDGESEL', 'Edge', '边'),
    ('selection.face_mode', 'FACESEL', 'Face', '面'),
    ('selection.multi_component', 'MESH_DATA', 'Multi-Component', '多组件'),
)
_MESH = (
    ('mesh.combine_objects', 'Combine', '结合', 'AUTOMERGE_ON'),
    ('mesh.separate_shells', 'Separate', '分离', 'MOD_EDGESPLIT'),
    ('mesh.subdivision_modifier', 'Smooth', '平滑', 'MOD_SUBSURF'),
    ('mesh.boolean_union', 'Boolean', '布尔', 'MOD_BOOLEAN'),
)
_COMPONENTS = (
    ('mesh.extrude_region', 'Extrude', '挤出', 'ops.mesh.extrude_region_move'),
    ('mesh.bevel_edges', 'Bevel', '倒角', 'ops.mesh.bevel'),
    ('mesh.smart_extrude', 'Smart Extrude', '智能挤出', 'ops.mesh.extrude_manifold'),
    ('mesh.smart_bevel', 'Smart Bevel', '智能倒角', 'MOD_BEVEL'),
    ('mesh.subdivide', 'Add Divisions', '添加分段', 'MESH_GRID'),
    ('mesh.bridge', 'Bridge', '桥接', 'MOD_WIREFRAME'),
)
_TOOLS = (
    ('tool.mesh_knife', 'Multi-Cut', '多切割', 'ops.mesh.knife_tool'),
    ('tool.mesh_target_weld', 'Target Weld', '目标焊接', 'ops.mesh.axismeld_target_weld'),
    ('tool.mesh_connect', 'Connect', '连接', 'ops.mesh.axismeld_connect'),
    ('tool.mesh_poly_build', 'Quad Draw', '四边形绘制', 'ops.mesh.axismeld_quad_draw'),
)

# Follow active tools from the menu without duplicating their buttons.
_FOLLOW = (('tool.mesh_loopcut', 'Insert Edge Loop', '插入循环边', None),
           ('tool.mesh_crease', 'Crease Tool', '折痕工具', None),
           ('tool.mesh_offset_loop', 'Offset Edge Loop', '偏移循环边', None),
           ('tool.mesh_edge_slide', 'Slide Edge', '滑移边', None),
           ('tool.mesh_append', 'Append to Polygon', '附加到多边形', 'ops.mesh.axismeld_append'))
_SETTINGS = {key: modeling_tool_entries.ENTRIES[key].tool
             for key, *_ in (*_TOOLS, *_FOLLOW) if key in modeling_tool_entries.ENTRIES}


def _active_tool(context):
    if context.mode == 'EDIT_MESH' and context.workspace:
        tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        if tool:
            return tool.idname
    return ''


def show_settings(context, operator):
    key = operator.key
    if (operator.kind != 'command' or key not in _SETTINGS or not is_maya_panel(context) or
            context.area.type != 'VIEW_3D' or context.region.type not in {'UI', 'WINDOW'}):
        return {'CANCELLED'}
    source = menubar_runtime._from_token(context, operator.token, True)
    if not source or source.area != context.area:
        return {'CANCELLED'}
    with menubar_runtime._override(source):
        # The first click owns activation. Rows can move on entering Edit Mode.
        if _active_tool(bpy.context) != _SETTINGS[key]:
            return {'CANCELLED'}
        ok, reason = property_navigation.menu_panel(bpy.context, 'TOOL', hotbox=True, show=True)
    if not ok and reason:
        operator.report({'WARNING'}, tip(reason))
    return {'FINISHED'} if ok else {'CANCELLED'}



@cache
def _component_option(key):
    if key not in {'mesh.extrude_region', 'mesh.bevel_vertices', 'mesh.bevel_edges',
                   'mesh.bridge', 'mesh.subdivide'}:
        return None
    option = key + '.options'
    spec = modeling_adapter.SPECS.get(option)
    if option not in OPTION_COMMANDS or not spec or len(spec.calls) != 1:
        return None
    call = spec.calls[0]
    if call.invoke and call.operator in {'mesh.axismeld_mesh_parameters', 'mesh.axismeld_extrude_options'}:
        return option
    return None


@cache
def _toolkit_option(mode, key):
    if mode == 'EDIT_MESH':
        return _component_option(key)
    if mode != 'OBJECT' or key != 'mesh.combine_objects':
        return None
    option = key + '.options'
    spec = modeling_adapter.SPECS.get(option)
    if option not in OPTION_COMMANDS or not spec or len(spec.calls) != 1:
        return None
    call = spec.calls[0]
    if call.invoke and mode in call.modes and call.operator == 'mesh.axismeld_combine_options' and not call.kwargs:
        return option
    return None


def _availability(context, token, groups):
    # The sidebar must not dispatch to a different viewport if its own view is hidden.
    source = menubar_runtime.shortcut_source(context, 'command', 'tool.mesh_knife', token)
    if source is None or source.area != context.area:
        return {}
    cache, results = {}, {}
    with menubar_runtime._override(source):
        active_tool = _active_tool(bpy.context)
        if active_tool and any(_SETTINGS.get(item[0]) == active_tool for item in _FOLLOW):
            groups = (*groups, _FOLLOW)
        for group in groups:
            for key, *_ in group:
                ok, reason = modeling_adapter.available(bpy.context, key, cache=cache, panel_preview=True)
                results[key] = (ok, reason, key in _SETTINGS and active_tool == _SETTINGS[key])
                if bpy.context.mode == 'OBJECT' and (option := _toolkit_option('OBJECT', key)):
                    enabled, hint = modeling_adapter.available(
                        bpy.context, option, cache=cache, panel_preview=True)
                    results[option] = (enabled, hint, False)
    return results


def _selection(layout, context, token):
    header, body = layout.panel('AXISMELD_PT_toolkit_selection', default_closed=True)
    header.label(text=_t(context, 'Selection Options', '选择选项'), translate=False)
    if not body:
        return
    source = menubar_runtime._from_token(context, token, True)
    if not source or source.area != context.area:
        return
    view = context.space_data
    if hasattr(view, 'axismeld_drag_selection'):
        row = body.row(align=True)
        row.operator_context = 'EXEC_DEFAULT'
        for drag, en, zh in ((False, 'Marquee', '框选'), (True, 'Drag Select', '拖选')):
            label = _t(context, en, zh)
            op = row.operator('view3d.axismeld_toolkit_mode', text=label, translate=False,
                              depress=drag == view.axismeld_drag_selection)
            op.command, op.token, op.hint = 'style.drag' if drag else 'style.box', token, label
    if hasattr(view, 'axismeld_selection_depth'):
        body.prop(view, 'axismeld_selection_depth', text=_t(context, 'Depth', '遮挡'), translate=False)
    with menubar_runtime._override(source):
        for key, en, zh in ((preselection.TOGGLE, 'Preselection Highlight', '预选高亮'),
                            (preselection.CLOSEST, 'Highlight Nearest Component', '高亮最近组件'),
                            (preselection.BACKFACES, 'Highlight Backfaces', '高亮背面')):
            ctx = bpy.context
            active = preselection.state(ctx, key)[1]
            allowed, reason = preselection.available(ctx, key)
            cell = body.row(align=True)
            cell.enabled = allowed
            cell.operator_context = 'EXEC_DEFAULT'
            op = cell.operator('view3d.axismeld_toolkit_mode', text=_t(context, en, zh), translate=False,
                               icon='CHECKBOX_HLT' if active else 'CHECKBOX_DEHLT', emboss=False)
            op.command, op.token, op.hint = key, token, tip(reason or preselection.COMMANDS[key][1])


@cache
def _shelf_keys():
    # Resolve once after bl_ui startup. Use the menu's actual IDs, including Maya rows
    # which do not have a second menubar.command.* entry.
    from .space_axismeld_shelf import _COMMANDS
    keys = {}
    for item, node in _COMMANDS.items():
        if node['kind'] == 'command' and node.get('command'):
            keys.setdefault(node['command'], item)
    return keys


def _components(context):
    if context.mode == 'EDIT_MESH' and tuple(context.tool_settings.mesh_select_mode) == (True, False, False):
        return (_COMPONENTS[0], ('mesh.bevel_vertices', 'Bevel', '倒角', 'ops.mesh.bevel'), *_COMPONENTS[2:])
    return _COMPONENTS


class VIEW3D_OT_axismeld_toolkit_options(bpy.types.Operator):
    """Open parameters without running a topology-changing command first"""
    bl_idname = 'view3d.axismeld_toolkit_options'
    bl_label = 'Component Options'
    bl_options = {'INTERNAL'}

    token: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        token = self.token
        source = menubar_runtime._from_token(context, token, True)
        if (not source or source.area != context.area or not is_maya_panel(context) or
                context.mode != 'EDIT_MESH'):
            return {'CANCELLED'}
        rows = []
        with menubar_runtime._override(source):
            cache = {}
            for key, en, zh, _ in _components(bpy.context):
                option = _toolkit_option('EDIT_MESH', key)
                if option:
                    enabled, reason = modeling_adapter.available(
                        bpy.context, option, cache=cache, panel_preview=True)
                    rows.append((option, _t(context, en, zh), enabled, reason))

        def draw_options(menu, ctx):
            for key, label, enabled, reason in rows:
                row = menu.layout.row()
                row.enabled = enabled
                op = row.operator('wm.axismeld_menubar_execute', text=label + '…', translate=False)
                op.kind, op.key, op.token = 'command', key, token
                op.reason = reason or modeling_adapter.SPECS[key].label

        context.window_manager.popup_menu(draw_options, title=_t(context, 'Component Options', '组件选项'))
        return {'FINISHED'}


classes = (VIEW3D_OT_axismeld_toolkit_constraint, VIEW3D_OT_axismeld_toolkit_mode, VIEW3D_OT_axismeld_toolkit_options,
           *space_axismeld_toolkit_falloff.classes, *space_axismeld_toolkit_modeling.classes)


def _group(layout, context, status, token, title, commands):
    header, body = layout.panel('AXISMELD_PT_toolkit_' + title[0].lower(), default_closed=False)
    header.label(text=_t(context, *title), translate=False)
    if title[0] == 'Components' and context.mode == 'EDIT_MESH':
        header.operator_context = 'EXEC_DEFAULT'
        header.operator('view3d.axismeld_toolkit_options', text='', icon='PREFERENCES', emboss=False).token = token
    if not body:
        return
    grid = body.grid_flow(row_major=True, columns=2, even_columns=True, even_rows=True, align=False)
    grid.scale_y = 1.12
    for key, english, chinese, icon in commands:
        ok, reason, active = status.get(key, (False, '', False))
        option = _toolkit_option(context.mode, key) if context.mode == 'OBJECT' else None
        row = grid.row(align=True)
        cell = row.row(align=True) if option else row
        cell.enabled = ok
        if icon.startswith('ops.'):
            cell.context_string_set('axismeld_toolkit_icon', icon)
            art = {'icon_value': ToolSelectPanelHelper._icon_value_from_icon_handle(icon)}
        else:
            art = {'icon': icon}
        cell.context_string_set('axismeld_toolkit_capture', _t(
            context, 'Use an open shelf in the main window to add a registered menu command',
            '请在主窗口打开工具架后添加已登记的菜单命令'))
        op = cell.operator('wm.axismeld_menubar_execute', text=_t(context, english, chinese),
                           translate=False, depress=active, **art)
        op.kind, op.key, op.token = 'command', key, token
        op.reason = reason or modeling_adapter.SPECS[key].difference
        op.axismeld_shelf_key = _shelf_keys().get(key, '')
        if key in _SETTINGS:
            op.axismeld_toolkit_settings = True
        if op.axismeld_shelf_key:
            op.axismeld_shelf_tip = _t(context, 'Ctrl+Shift+click to add to the shelf, or middle-drag',
                                      'Ctrl+Shift+单击添加到工具架，也可用中键拖入')
        if key in _SETTINGS and ok:
            hint = _t(context, 'Double-click to open Tool Settings', '双击打开工具设置')
            op.axismeld_shelf_tip = '\n'.join(filter(None, (hint, op.axismeld_shelf_tip)))
        if option:
            # A separate sibling keeps both the tool artwork and the shelf payload off the gear.
            gear = row.row(align=True)
            gear.ui_units_x = 1.15
            enabled, hint, _ = status.get(option, (False, 'Requires a 3D View.', False))
            gear.enabled = enabled
            op = gear.operator('wm.axismeld_menubar_execute', text='', icon='PREFERENCES')
            op.kind, op.key, op.token = 'command', option, token
            op.reason = hint or modeling_adapter.SPECS[option].label

    if commands is _TOOLS and context.mode == "EDIT_MESH":
        space_axismeld_toolkit_modeling.draw(body, context)


def _current_settings(layout, context, status, token):
    from .space_axismeld_dock import _MODELING
    if context.region.type != 'UI' or context.region.active_panel_category != _MODELING:
        return  # Do not repeat settings on a different tab with the toolkit pinned.
    active = next(((key, en, zh) for key, en, zh, _ in (*_TOOLS, *_FOLLOW)
                   if key in _SETTINGS and status.get(key, (False, '', False))[2]), None)
    if not active:
        return
    key, en, zh = active
    source = menubar_runtime._from_token(context, token, True)
    if not source or source.area != context.area:
        return

    from .space_toolsystem_toolbar import VIEW3D_PT_tools_active
    item, tool, _ = VIEW3D_PT_tools_active._tool_get_active(context, 'VIEW_3D', 'EDIT_MESH')
    if not item or not item.draw_settings or not tool or tool.idname != _SETTINGS[key]:
        return

    header, body = layout.panel('AXISMELD_PT_toolkit_current', default_closed=False)
    header.label(text=_t(context, en + ' Settings', zh + '设置'), icon='PREFERENCES', translate=False)
    if not body:
        return
    column = body.column(align=True)
    column.enabled = status[key][0]
    column.operator_context = 'INVOKE_REGION_WIN'
    column.use_property_decorate = False
    if key == 'tool.mesh_connect':
        # The toolkit already has the component mode row.
        from axismeld import connect_tool
        connect_tool.draw_options(context, column, tool)
    else:
        if key == 'tool.mesh_crease':
            column.context_string_set('axismeld_toolkit_crease_source', token)
        item.draw_settings(context, column, tool)


def draw(layout, context):
    if context.mode not in {'OBJECT', 'EDIT_MESH'}:
        layout.label(text=_t(context, 'Use Object or Edit Mode', '请切换到物体或编辑模式'), translate=False)
        return
    edit = context.mode == 'EDIT_MESH'
    components = _components(context)
    token = menubar_runtime.source_token(context)
    status = _availability(context, token, (_MESH, components, _TOOLS))
    if edit:
        _selection(layout, context, token)
    columns = 2 if context.region.width >= 242 * context.preferences.system.ui_scale else 1
    _constraints(layout, context, token, columns)
    # Use the active transform only. The toolkit's generic source token can fall
    # back to a different viewport, so let the Tool panel resolve its own origin.
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    if tool and tool.idname in {'builtin.move', 'builtin.rotate', 'builtin.scale'}:
        from .space_toolsystem_toolbar import _defs_transform
        _defs_transform.draw_step_snap(context, layout, tool.idname.removeprefix('builtin.'), toolkit=True)
    _group(layout, context, status, token, ('Mesh', '网格'), _MESH)
    _group(layout, context, status, token, ('Components', '组件'), components)
    _group(layout, context, status, token, ('Tools', '工具'), _TOOLS)
    from axismeld import quad_reference_ui
    quad_reference_ui.draw_button(layout, context, token)
    if edit:
        _current_settings(layout, context, status, token)
        header, body = layout.panel('AXISMELD_PT_toolkit_history', default_closed=True)
        header.label(text=_t(context, 'Construction History', '建模历史'), icon='RECOVER_LAST', translate=False)
        if body:
            from axismeld import construction_history
            construction_history.draw_history(body, context)
