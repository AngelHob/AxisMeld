# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate fresh, data-only workspace layouts in screen coordinates."""


PRESETS = {
    'GENERAL': ('General', '常规'),
    'MODELING': ('Modeling - Standard', '建模 - 标准'),
    'MODELING_EXPERT': ('Modeling - Expert', '建模 - 专家'),
    'SCULPTING': ('Sculpting', '雕刻'),
    'POSE_SCULPTING': ('Pose Sculpting (Shape Keys)', '姿态雕刻（形态键）'),
    'UV': ('UV Editing', 'UV 编辑'),
    'RIGGING': ('Rigging', '绑定'),
    'ANIMATION': ('Animation', '动画'),
    'FX': ('FX', '特效'),
    'RENDERING': ('Rendering - Standard', '渲染 - 标准'),
    'RENDERING_EXPERT': ('Rendering - Expert', '渲染 - 专家'),
    'HAIR_CURVES': ('Hair Curves (Shading and Data)', '毛发曲线（着色与数据）'),
    'HAIR_GROOM': ('Hair Grooming', '毛发梳理'),
    'INSTANCING': ('Instances and Distribution', '实例与分布'),
    'SIMULATION': ('Simulation (Nodes and Graph)', '模拟（节点与曲线图）'),
    'MOTION_GRAPHICS': ('Motion Graphics (Shader and Graph)', '运动图形（着色器与曲线图）'),
}

# Only reviewed equivalents share a route with the workspace picker.
WORKSPACE_MENU = 'maya.common.windows.workspaces'
WORKSPACE_FILES = ('workspace.import_workspace_files', 'workspace.export_workspace_file')
MENU_LINK_PRESETS = frozenset({'GENERAL', 'MODELING', 'MODELING_EXPERT', 'SCULPTING', 'RIGGING', 'ANIMATION',
                               'RENDERING', 'RENDERING_EXPERT', 'POSE_SCULPTING', 'MOTION_GRAPHICS',
                               'HAIR_CURVES', 'HAIR_GROOM', 'INSTANCING', 'SIMULATION'})
WORKSPACE_ROWS = {
    **{WORKSPACE_MENU + '.' + key.split('.')[1]: ('FILE', key) for key in WORKSPACE_FILES},
    WORKSPACE_MENU + '.general': ('PRESET', 'GENERAL'),
    WORKSPACE_MENU + '.modeling_standard': ('PRESET', 'MODELING'),
    WORKSPACE_MENU + '.modeling_expert': ('PRESET', 'MODELING_EXPERT'),
    WORKSPACE_MENU + '.sculpting': ('PRESET', 'SCULPTING'),
    WORKSPACE_MENU + '.pose_sculpting': ('PRESET', 'POSE_SCULPTING'),
    WORKSPACE_MENU + '.uv_editing': ('PRESET', 'UV'),
    WORKSPACE_MENU + '.rigging': ('PRESET', 'RIGGING'),
    WORKSPACE_MENU + '.animation': ('PRESET', 'ANIMATION'),
    WORKSPACE_MENU + '.fx': ('PRESET', 'FX'),
    WORKSPACE_MENU + '.rendering_standard': ('PRESET', 'RENDERING'),
    WORKSPACE_MENU + '.rendering_expert': ('PRESET', 'RENDERING_EXPERT'),
    WORKSPACE_MENU + '.xgen': ('PRESET', 'HAIR_CURVES'),
    WORKSPACE_MENU + '.xgen_interactive_groom': ('PRESET', 'HAIR_GROOM'),
    WORKSPACE_MENU + '.mash': ('PRESET', 'INSTANCING'),
    WORKSPACE_MENU + '.bifrost_fluids': ('PRESET', 'SIMULATION'),
    WORKSPACE_MENU + '.motion_graphics': ('PRESET', 'MOTION_GRAPHICS'),
    WORKSPACE_MENU + '.reset_current_workspace_to_factory_default': ('RESET', ''),
    WORKSPACE_MENU + '.save_current_workspace_as': ('SAVE', ''),
    WORKSPACE_MENU + '.disable_docking_undocking': ('LOCK', ''),
}
WORKSPACE_COMMANDS = {'workspace.' + row.rsplit('.', 1)[-1]: row for row in WORKSPACE_ROWS}
# The Windows menu acts only on the saved record backing this window's current layout.
# The separate workspace picker can still manage other, non-current records.
REMOVE_CURRENT = 'workspace.delete_current_workspace'
WORKSPACE_COMMANDS[REMOVE_CURRENT] = WORKSPACE_MENU + '.delete_current_workspace'
WORKSPACE_ROWS[WORKSPACE_COMMANDS[REMOVE_CURRENT]] = ('DELETE_CURRENT', '')


def _file_rows(nodes):
    # Preserve the Maya import row, and insert our single-file export only at runtime.
    source, target = (WORKSPACE_COMMANDS[key] for key in WORKSPACE_FILES)
    result = [node for node in nodes if node['id'] != target]
    for index, node in enumerate(result):
        if node['id'] == source:
            result.insert(index + 1, dict(id=target, kind='command', label='Export Saved Workspace…',
                                          children=[]))
            break
    return result


def window_items(nodes):
    """Add the AxisMeld FX layout without claiming Maya's Bifrost module workspace."""
    nodes = _file_rows(nodes)
    identifier = WORKSPACE_MENU + '.fx'
    if any(node['id'] == identifier for node in nodes):
        return nodes
    result = list(nodes)
    index = next((i + 1 for i, node in enumerate(nodes) if node['id'] == WORKSPACE_MENU + '.animation'),
                 len(result))
    result.insert(index, dict(id=identifier, kind='command', label=PRESETS['FX'][0],
                              indicator='radio', children=[], origin='axismeld'))
    return result


# Stable menu, shelf, 3D sidebar and companion editor IDs. Labels never serve as IDs.
_LAYOUTS = {
    'GENERAL': ('MODELING', 'Poly Modeling', 'Channel Box', ()),
    'MODELING': ('MODELING', 'Poly Modeling', 'Modeling Toolkit', ()),
    'MODELING_EXPERT': ('MODELING', 'Poly Modeling', '', ()),
    'SCULPTING': ('MODELING', 'Sculpting', 'Channel Box', ()),
    'POSE_SCULPTING': ('MODELING', 'Sculpting', 'Channel Box', ('DOPESHEET_EDITOR', 'ASSETS', 'PROPERTIES')),
    'HAIR_CURVES': ('MODELING', 'FX', 'Attribute Editor', ('ShaderNodeTree', 'PROPERTIES', 'SPREADSHEET')),
    'HAIR_GROOM': ('MODELING', 'Sculpting', 'Channel Box', ('ASSETS', 'PROPERTIES')),
    'INSTANCING': ('MODELING', 'Poly Modeling', 'Modeling Toolkit', ('GeometryNodeTree', 'ASSETS', 'SPREADSHEET')),
    'SIMULATION': ('FX', 'FX', 'Attribute Editor', ('GeometryNodeTree', 'GRAPH_EDITOR', 'PROPERTIES')),
    'MOTION_GRAPHICS': ('ANIMATION', 'Animation', 'Attribute Editor', ('ShaderNodeTree', 'ASSETS', 'GRAPH_EDITOR')),
    'UV': ('MODELING', 'UV Editing', '', ('UV', 'IMAGE_EDITOR')),
    'RIGGING': ('RIGGING', 'Rigging', 'Channel Box', ('DRIVERS', 'PROPERTIES')),
    'ANIMATION': ('ANIMATION', 'Animation', 'Channel Box', ('GRAPH_EDITOR', 'DOPESHEET_EDITOR', 'NLA_EDITOR')),
    'FX': ('FX', 'FX', 'Attribute Editor', ('GeometryNodeTree', 'SPREADSHEET')),
    'RENDERING': ('RENDERING', 'Rendering', 'Attribute Editor',
                  ('ShaderNodeTree', 'CompositorNodeTree', 'IMAGE_EDITOR')),
    'RENDERING_EXPERT': ('RENDERING', 'Poly Modeling', 'Attribute Editor',
                         ('IMAGE_EDITOR', 'PROPERTIES', 'TEXT_EDITOR')),
}


def _area(x, y, width, height, *spaces):
    if width < 3 or height < 3:
        raise ValueError('Workspace area too small for the native screen')
    # New presets share a top-left editor picker. Saved custom header positions are separate.
    for space in spaces:
        space.setdefault('bottom', False)
    if len(spaces) > 1:
        for rank, space in enumerate(spaces, 1):
            space['rank'] = rank
    return {'x': x, 'y': y, 'w': width, 'h': height, 'spaces': list(spaces)}


def preset(key, width, height, scale=1.0):
    """Fit the workspace to the drawable screen. Sidebar widths are in unscaled UI units."""
    if not isinstance(key, str) or key not in _LAYOUTS:
        raise ValueError('Unknown workspace preset')
    if (type(width) is not int or type(height) is not int or
            not 1 <= width <= 32767 or not 1 <= height <= 32767 or
            type(scale) not in (int, float) or not 0 < scale < float('inf')):
        raise ValueError('Invalid workspace dimensions')

    menu, shelf, page, editors = _LAYOUTS[key]
    # The 44-unit toolbox now lives outside the editor rectangle.
    left = round(min(width * 0.28, (310 if key == 'RENDERING_EXPERT' else 266) * scale))
    bottom = round(min(height * 0.21, 94 * scale))
    if key == 'MODELING_EXPERT':
        left = bottom = 0
    body_w, body_h = width - left, height - bottom
    view_w, view_y = body_w, bottom
    outline_y = bottom
    companion = None
    tabs = [{'type': editor, 'header': True} for editor in editors]
    if key == 'POSE_SCULPTING':
        tabs[0].update(shape_keys=True, channels=True)

    if key == 'UV':
        # Give UV the wider half and open its own tool settings instead of two sidebars.
        side_by_side = body_w >= 760 * scale
        uv_tools = body_w >= (970 if side_by_side else 640) * scale
        tabs[0].update(tools=True, sidebar='Tool' if uv_tools else '', sidebar_width=281)
        if side_by_side:
            available = body_w - (281 * scale if uv_tools else 0)
            view_w = round(max(360 * scale, available * 0.43))
            companion = _area(left + view_w, bottom, body_w - view_w, body_h, *tabs)

    if key in {'RENDERING_EXPERT', 'HAIR_CURVES', 'INSTANCING'} and body_w >= 1200 * scale:
        view_w = round(body_w * (0.60 if key == 'RENDERING_EXPERT' else 0.55))
        companion = _area(left + view_w, bottom, body_w - view_w, body_h, *tabs)

    # The native Properties editor replaces only a visible, rightmost 3D sidebar.
    # Remove duplicate companion pages before _area assigns their dock ranks.
    sidebar_width = max(1, int(min(281, width / (3 * scale))))
    sidebar = page if view_w >= 580 * scale else ''
    right = 0
    if sidebar and left + view_w == width:
        right = round(sidebar_width * scale)
        view_w -= right
        sidebar = ''
        tabs = [tab for tab in tabs if tab['type'] != 'PROPERTIES']

    if tabs and companion is None and body_h >= 430 * scale:
        ratio = {'UV': 0.45, 'HAIR_GROOM': 0.24, 'INSTANCING': 0.40, 'SIMULATION': 0.40}
        lower = round(body_h * ratio.get(key, 0.32))
        view_y += lower
        # Keep a usable independent Outliner above a full-width graph.
        start = left
        if key == 'ANIMATION' and height - view_y >= 424 * scale:
            start = 0
            outline_y = view_y
        companion = _area(start, bottom, width - start, lower, *tabs)

    view = {'type': 'VIEW_3D', 'tools': False, 'header': True, 'tool_header': True,
            'sidebar': sidebar, 'sidebar_width': sidebar_width}
    # Short screens keep every companion as a tab beside the active viewport.
    view_tabs = tabs if companion is None else []
    areas = [_area(left, view_y, view_w, height - view_y, view, *view_tabs)]
    if key != 'MODELING_EXPERT':
        areas.append(_area(0, outline_y, left, height - outline_y,
                           {'type': 'OUTLINER', 'header': True},
                           {'type': 'VIEW_3D', 'sidebar': 'Tool', 'detached': True, 'tools': False}))
        areas.append(_area(0, 0, width, bottom, {'type': 'TIMELINE', 'header': True}))
    if companion is not None:
        areas.append(companion)
    if right:
        areas.append(_area(width - right, view_y, right, height - view_y,
                           {'type': 'PROPERTIES', 'header': True, 'navigation_right': True,
                            'properties_tool': False, 'common_page': True}))
    main = {'width': width, 'height': height, 'areas': areas}
    if key in {'MODELING_EXPERT', 'RENDERING_EXPERT'}:
        main['toolbox'] = False
    return {'main': main,
            'windows': [], 'menu': menu, 'shelf': shelf, 'builtin': key}
