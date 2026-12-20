# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compact Modeling Toolkit for the Maya sidebar, backed by existing view commands."""
from functools import cache

import bpy
from axismeld import adapter, menubar_runtime, modeling_adapter, selection_constraints as constraints
from axismeld import modeling_tool_entries, pick_angle, preselection, property_navigation, selection_depth
from . import space_axismeld_toolkit_falloff, space_axismeld_toolkit_keys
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


class AXISMELD_OT_toolkit_constraint(bpy.types.Operator):
    bl_idname = 'axismeld.toolkit_constraint'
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
                result = bpy.ops.axismeld.pick_angle('INVOKE_DEFAULT', False)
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


class AXISMELD_OT_toolkit_mode(bpy.types.Operator):
    bl_idname = 'axismeld.toolkit_mode'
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
            return bpy.ops.axismeld.command('EXEC_DEFAULT', True, command=key)


classes = (AXISMELD_OT_toolkit_constraint, AXISMELD_OT_toolkit_mode, *space_axismeld_toolkit_falloff.classes)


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
        op = cell.operator('axismeld.toolkit_constraint', text=_t(context, *_CONSTRAINTS[key]),
                           translate=False, depress=key in active)
        op.command, op.token = key, token
        op.reason = reason or constraints.COMMANDS[key][1]
        if key == _PICK['angle']:
            ok, reason = status.get(pick_angle.COMMAND, (False, 'Requires a 3D View.'))
            options = cell.row(align=True)
            options.enabled = ok
            op = options.operator('axismeld.toolkit_constraint', text='', icon='PREFERENCES')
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
    ('mesh.subdivision_modifier', 'Subsurf', '细分曲面', 'MOD_SUBSURF'),
    ('mesh.boolean_difference', 'Active − B', '活动项差集', 'MOD_BOOLEAN'),
)
_COMPONENTS = (
    ('mesh.extrude_region', 'Extrude', '挤出', 'ops.mesh.extrude_region_move'),
    ('mesh.bevel_edges', 'Bevel', '倒角', 'ops.mesh.bevel'),
    ('mesh.bridge', 'Bridge', '桥接', 'MOD_WIREFRAME'),
    ('mesh.subdivide', 'Subdivide', '添加分段', 'MESH_GRID'),
)
_TOOLS = (
    ('tool.mesh_knife', 'Multi-Cut', '多切割', 'ops.mesh.knife_tool'),
    ('tool.mesh_target_weld', 'Target Weld', '目标焊接', 'ops.mesh.axismeld_target_weld'),
    ('tool.mesh_connect', 'Connect Tool', '连接工具', 'ops.mesh.axismeld_connect'),
    ('tool.mesh_crease', 'Crease Tool', '折痕工具', 'ops.mesh.axismeld_crease'),
    ('mesh.connect_path', 'Connect Vtx', '连接顶点', 'SNAP_EDGE'),
    ('tool.mesh_poly_build', 'Quad Draw', '四边形绘制', 'ops.mesh.axismeld_quad_draw'),
    ('tool.mesh_loopcut', 'Insert Edge Loop', '插入循环边', None),
    ('tool.mesh_offset_loop', 'Offset Edge Loop', '偏移循环边', None),
)

# Follow the registered edge slide tool without adding a third button to the grid.
_FOLLOW = (('tool.mesh_edge_slide', 'Slide Edge', '滑移边', None),
           ('tool.mesh_append', 'Append to Polygon', '附加到多边形', 'ops.mesh.axismeld_append'))
_SETTINGS = {key: modeling_tool_entries.ENTRIES[key].tool
             for key, *_ in (*_TOOLS, *_FOLLOW) if key in modeling_tool_entries.ENTRIES}


@cache
def _loop_icons():
    # Resolve the edit tools even when drawing the toolkit in Object Mode.
    from .space_toolsystem_toolbar import _defs_edit_mesh
    return {item.idname: item.icon for item in (_defs_edit_mesh.loopcut_slide,
                                               _defs_edit_mesh.offset_edge_loops_slide)}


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
    if call.invoke and call.operator in {'axismeld.mesh_parameters', 'axismeld.extrude_options'}:
        return option
    return None


# Only expose the exact object dialogs paired with the toolkit's existing actions.
_MESH_DIALOGS = {
    'mesh.combine_objects': ('axismeld.combine_options', {}),
    'mesh.subdivision_modifier': ('axismeld.object_modeling_action',
                                  {'command': 'object.modeling_smooth_options', 'target_uid': ''}),
    'mesh.boolean_difference': ('axismeld.boolean_options', {'operation': 'DIFFERENCE', 'reverse': False}),
}


@cache
def _toolkit_option(mode, key):
    if mode == 'EDIT_MESH':
        return _component_option(key)
    if mode != 'OBJECT' or key not in _MESH_DIALOGS:
        return None
    option = key + '.options'
    spec = modeling_adapter.SPECS.get(option)
    if option not in OPTION_COMMANDS or not spec or len(spec.calls) != 1:
        return None
    call = spec.calls[0]
    if call.invoke and mode in call.modes and (call.operator, dict(call.kwargs)) == _MESH_DIALOGS[key]:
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
        for key, *_ in _DOMAINS:
            results[key] = adapter.available(bpy.context, key)[0]
        if active_tool and any(_SETTINGS.get(item[0]) == active_tool for item in _FOLLOW):
            groups = (*groups, _FOLLOW)
        for group in groups:
            for key, *_ in group:
                ok, reason = modeling_adapter.available(bpy.context, key, cache=cache, panel_preview=True)
                results[key] = (ok, reason, key in _SETTINGS and active_tool == _SETTINGS[key])
                if option := _toolkit_option(bpy.context.mode, key):
                    enabled, hint = modeling_adapter.available(
                        bpy.context, option, cache=cache, panel_preview=True)
                    results[option] = (enabled, hint, False)
    return results


def _selection(layout, context, status, edit, token):
    narrow = context.region.width < 220 * context.preferences.system.ui_scale
    modes = layout.column(align=True) if narrow else layout.split(factor=.73, align=True)
    row = modes.split(align=True)
    row.scale_y = 1.18
    row.operator_context = 'INVOKE_DEFAULT'
    domains = tuple(context.tool_settings.mesh_select_mode)
    selection = (context.mode == 'OBJECT', *domains, all(domains))
    for (key, icon, en, zh), active in zip(_DOMAINS, selection):
        cell = row.column(align=True)
        cell.enabled = status.get(key, False)
        op = cell.operator('axismeld.toolkit_mode', icon=icon, text='',
                           depress=active and (edit or key == 'mode.object'))
        op.command, op.token = key, token
        hint = _t(context, en, zh)
        if edit and key in _CONVERT:
            hint += _t(context, '  ·  Ctrl-click to convert selection', '  ·  Ctrl 单击转换选区')
        op.hint = hint
    modes.operator_context = 'EXEC_REGION_WIN'
    modes.operator_menu_enum('object.mode_set', 'mode', text=_t(context, 'Mode', '模式'), translate=False)
    if not edit:
        return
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
            op = row.operator('axismeld.toolkit_mode', text=label, translate=False,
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
            op = cell.operator('axismeld.toolkit_mode', text=_t(context, en, zh), translate=False,
                               icon='CHECKBOX_HLT' if active else 'CHECKBOX_DEHLT', emboss=False)
            op.command, op.token, op.hint = key, token, tip(reason or preselection.COMMANDS[key][1])


def _xray_options(layout, context, token):
    # Keep the previous solid/wireframe X-Ray pairing as an explicit display operation.
    source = menubar_runtime._from_token(context, token, True)
    if not source or source.area != context.area:
        return
    with menubar_runtime._override(source):
        ctx = bpy.context
        for key, en, zh in ((selection_depth.TOGGLE, 'Visible Only (X-Ray Off)', '仅可见（关闭透显）'),
                            (selection_depth.AUTOMATIC, 'X-Ray in Wireframe Only', '仅线框模式透显')):
            row = layout.row()
            row.operator_context = 'EXEC_DEFAULT'
            row.enabled, reason = selection_depth.xray_available(ctx, key)
            op = row.operator('axismeld.toolkit_mode', text=_t(context, en, zh), translate=False,
                              depress=selection_depth.xray_state(ctx, key)[1])
            op.command, op.token, op.hint = key, token, tip(reason) if reason else _t(context, en, zh)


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


def _group(layout, context, status, token, columns, title, commands):
    layout.label(text=_t(context, *title), translate=False)
    grid = layout.grid_flow(row_major=True, columns=columns, even_columns=True, align=True)
    grid.scale_y = 1.12
    for key, english, chinese, icon in commands:
        ok, reason, active = status.get(key, (False, '', False))
        option = _toolkit_option(context.mode, key)
        row = grid.row(align=True)
        cell = row.row(align=True) if option else row
        cell.enabled = ok
        if icon is None:
            icon = _loop_icons()[_SETTINGS[key]]
            if columns == 2:
                english = 'Insert Loop' if key == 'tool.mesh_loopcut' else 'Offset Loop'
        if option and context.region.width < 144 * context.preferences.system.ui_scale:
            art = {}
        elif icon.startswith('ops.'):
            cell.context_string_set('axismeld_toolkit_icon', icon)
            art = {'icon_value': ToolSelectPanelHelper._icon_value_from_icon_handle(icon)}
        else:
            art = {'icon': icon}
        cell.context_string_set('axismeld_toolkit_capture', _t(
            context, 'Use an open shelf in the main window to add a registered menu command',
            '请在主窗口打开工具架后添加已登记的菜单命令'))
        op = cell.operator('axismeld.menubar_execute', text=_t(context, english, chinese),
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
            op = gear.operator('axismeld.menubar_execute', text='', icon='PREFERENCES')
            op.kind, op.key, op.token = 'command', option, token
            op.reason = hint or modeling_adapter.SPECS[option].label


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
    from . import space_axismeld_menubar as menus
    edit = context.mode == 'EDIT_MESH'
    vertex = edit and tuple(context.tool_settings.mesh_select_mode) == (True, False, False)
    components = list(_COMPONENTS)
    if vertex:
        components[1] = ('mesh.bevel_vertices', 'Bevel Vtx', '顶点倒角', 'ops.mesh.bevel')
    token = menubar_runtime.source_token(context)
    mesh_mode = edit or context.mode == 'OBJECT'
    status = _availability(context, token, (_MESH, components, _TOOLS) if mesh_mode else ())
    _selection(layout, context, status, edit, token)
    if mesh_mode:
        columns = 2 if context.region.width >= 242 * context.preferences.system.ui_scale else 1
        space_axismeld_toolkit_falloff.draw(layout, context, token, edit)
        _constraints(layout, context, token, columns)
        # Use the active transform only. The toolkit's generic source token can fall
        # back to a different viewport, so let the Tool panel resolve its own origin.
        tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
        if tool and tool.idname in {'builtin.move', 'builtin.rotate', 'builtin.scale'}:
            from .space_toolsystem_toolbar import _defs_transform
            _defs_transform.draw_step_snap(context, layout, tool.idname.removeprefix('builtin.'), toolkit=True)
        option_columns = 1 if context.region.width < 312 * context.preferences.system.ui_scale else columns
        mesh_columns = columns if edit else option_columns
        _group(layout, context, status, token, mesh_columns, ('Mesh', '网格'), _MESH)
        component_columns = option_columns if edit else columns
        _group(layout, context, status, token, component_columns, ('Components', '组件'), components)
        _group(layout, context, status, token, columns, ('Tools', '工具'), _TOOLS)
        if edit:
            _current_settings(layout, context, status, token)

    header, body = layout.panel('AXISMELD_PT_toolkit_more', default_closed=mesh_mode)
    header.label(text=_t(context, 'More Modeling Commands', '更多建模命令'), translate=False)
    if body:
        if edit:
            body.template_header_3D_mode()
            _xray_options(body, context, token)
        col = body.column(align=True)
        for identifier in menus._CATALOG['modeling_roots']:
            menus._root_menu(col, identifier, icon='FILE_FOLDER')
    if mesh_mode:
        space_axismeld_toolkit_keys.draw(layout, context)
