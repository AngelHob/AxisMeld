# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate fresh, data-only workspace layouts in screen coordinates."""


PRESETS = {
    'GENERAL': ('General', '常规'),
    'MODELING': ('Modeling - Standard', '建模 - 标准'),
    'UV': ('UV Editing', 'UV 编辑'),
    'ANIMATION': ('Animation', '动画'),
    'FX': ('FX', '特效'),
    'RENDERING': ('Rendering - Standard', '渲染 - 标准'),
    'SCULPT': ('Sculpting', '雕刻'),
    'TEXTURE_PAINT': ('Texture Paint', '纹理绘制'),
    'SHADING': ('Shading', '着色'),
    'COMPOSITING': ('Compositing', '合成'),
    'GEOMETRY_NODES': ('Geometry Nodes', '几何节点'),
    'SCRIPTING': ('Scripting', '脚本'),
    'ANIMATION_2D': ('2D Animation', '二维动画'),
    'FULL_CANVAS_2D': ('2D Full Canvas', '二维全画布'),
    'STORYBOARDING': ('Storyboarding', '分镜'),
    'MOTION_TRACKING': ('Motion Tracking', '运动追踪'),
    'MASKING': ('Masking', '遮罩'),
    'VIDEO_EDITING': ('Video Editing', '视频剪辑'),
}

# Old project workspaces and saved command IDs still resolve their own layouts.
LEGACY = {
    'MODELING_EXPERT': ('Modeling - Expert', '建模 - 专家'),
    'RIGGING': ('Rigging', '绑定'),
    'RENDERING_EXPERT': ('Rendering - Expert', '渲染 - 专家'),
    'HAIR_CURVES': ('Hair Curves (Shading and Data)', '毛发曲线（着色与数据）'),
    'HAIR_GROOM': ('Hair Grooming', '毛发梳理'),
    'INSTANCING': ('Instances and Distribution', '实例与分布'),
    'SIMULATION': ('Simulation (Nodes and Graph)', '模拟（节点与曲线图）'),
    'MOTION_GRAPHICS': ('Motion Graphics (Shader and Graph)', '运动图形（着色器与曲线图）'),
}
ALL_PRESETS = {**PRESETS, **LEGACY}
WORKSPACE_MENU = 'maya.common.windows.workspaces'
RETIRED_PRESETS = ('SCULPTING', 'POSE_SCULPTING')
RETIRED_ROWS = frozenset(WORKSPACE_MENU + '.' + key.lower() for key in RETIRED_PRESETS)
WORKSPACE_FILES = ('workspace.import_workspace_files', 'workspace.export_workspace_file')
MENU_LINK_PRESETS = frozenset(PRESETS) - {'UV', 'FX'}
_SUFFIXES = {
    'MODELING': 'modeling_standard', 'UV': 'uv_editing', 'RENDERING': 'rendering_standard',
    'HAIR_CURVES': 'xgen', 'HAIR_GROOM': 'xgen_interactive_groom',
    'INSTANCING': 'mash', 'SIMULATION': 'bifrost_fluids',
}


def _rows(keys):
    return {WORKSPACE_MENU + '.' + _SUFFIXES.get(key, key.lower()): ('PRESET', key) for key in keys}


_FACTORY = _rows(PRESETS)
LEGACY_ROWS = _rows(LEGACY)
WORKSPACE_ROWS = {
    **{WORKSPACE_MENU + '.' + key.split('.')[1]: ('FILE', key) for key in WORKSPACE_FILES},
    **_FACTORY,
    WORKSPACE_MENU + '.reset_current_workspace_to_factory_default': ('RESET', ''),
    WORKSPACE_MENU + '.save_current_workspace_as': ('SAVE', ''),
    WORKSPACE_MENU + '.disable_docking_undocking': ('LOCK', ''),
}
WORKSPACE_COMMANDS = {'workspace.' + row.rsplit('.', 1)[-1]: row for row in (*WORKSPACE_ROWS, *LEGACY_ROWS)}
# The Windows menu acts only on the saved record backing this window's current layout.
# The separate workspace picker can still manage other, non-current records.
REMOVE_CURRENT = 'workspace.delete_current_workspace'
WORKSPACE_COMMANDS[REMOVE_CURRENT] = WORKSPACE_MENU + '.delete_current_workspace'
WORKSPACE_ROWS[WORKSPACE_COMMANDS[REMOVE_CURRENT]] = ('DELETE_CURRENT', '')


def _file_rows(nodes):
    # Preserve the Maya import row, and insert our single-file export only at runtime.
    source, target = (WORKSPACE_COMMANDS[key] for key in WORKSPACE_FILES)
    result = [node for node in nodes if node['id'] != target and node['id'] not in RETIRED_ROWS]
    for index, node in enumerate(result):
        if node['id'] == source:
            result.insert(index + 1, dict(id=target, kind='command', label='Export Saved Workspace…',
                                          children=[]))
            break
    return result


def window_items(nodes):
    """Render the same ordered presets as the picker without changing the source catalog."""
    nodes = _file_rows(nodes)
    originals = {node['id']: node for node in nodes}
    rows = []
    for identifier, (_, key) in _FACTORY.items():
        node = originals.get(identifier, {})
        rows.append(dict(node, id=identifier, kind='command', label=PRESETS[key][0],
                         indicator='radio', children=[], origin='axismeld'))
    result = []
    for node in nodes:
        identifier = node['id']
        if identifier in _FACTORY or identifier in LEGACY_ROWS or identifier == WORKSPACE_MENU + '.module_workspaces':
            continue
        if node.get('kind') == 'separator' and not node.get('label'):
            continue
        result.append(node)
        if identifier == WORKSPACE_MENU + '.factory_workspaces':
            result.extend(rows)
    return result


# Stable menu, shelf, 3D sidebar and companion editor IDs. Labels never serve as IDs.
_LAYOUTS = {
    'GENERAL': ('MODELING', 'Poly Modeling', 'Channel Box', ()),
    'MODELING': ('MODELING', 'Poly Modeling', 'Modeling Toolkit', ()),
    'MODELING_EXPERT': ('MODELING', 'Poly Modeling', '', ()),
    'HAIR_CURVES': ('MODELING', 'FX', 'Attribute Editor', ('ShaderNodeTree', 'PROPERTIES', 'SPREADSHEET')),
    'HAIR_GROOM': ('MODELING', 'Curves', 'Channel Box', ('ASSETS', 'PROPERTIES')),
    'INSTANCING': ('MODELING', 'Poly Modeling', 'Modeling Toolkit', ('GeometryNodeTree', 'ASSETS', 'SPREADSHEET')),
    'SIMULATION': ('FX', 'FX', 'Attribute Editor', ('GeometryNodeTree', 'GRAPH_EDITOR', 'PROPERTIES')),
    'MOTION_GRAPHICS': ('ANIMATION', 'Animation', 'Attribute Editor', ('ShaderNodeTree', 'ASSETS', 'GRAPH_EDITOR')),
    'UV': ('MODELING', 'UV Editing', '', ('UV', 'IMAGE_EDITOR')),
    'RIGGING': ('RIGGING', 'Rigging', 'Channel Box', ('DRIVERS', 'PROPERTIES')),
    'ANIMATION': ('ANIMATION', 'Animation', 'Channel Box', ('GRAPH_EDITOR', 'DOPESHEET_EDITOR', 'NLA_EDITOR')),
    'FX': ('FX', 'FX', 'Attribute Editor', ('GeometryNodeTree', 'GRAPH_EDITOR', 'SPREADSHEET', 'PROPERTIES')),
    'SCULPT': ('MODELING', 'Poly Modeling', 'Tool', ('ASSETS',)),
    'TEXTURE_PAINT': ('RENDERING', 'Rendering', 'Tool', ('IMAGE_EDITOR',)),
    'SHADING': ('RENDERING', 'Rendering', 'Attribute Editor', ('ShaderNodeTree', 'IMAGE_EDITOR')),
    'COMPOSITING': ('RENDERING', 'Rendering', 'Attribute Editor', ('CompositorNodeTree', 'IMAGE_EDITOR')),
    'GEOMETRY_NODES': ('MODELING', 'Poly Modeling', 'Attribute Editor', ('GeometryNodeTree', 'SPREADSHEET')),
    'SCRIPTING': ('MODELING', 'Poly Modeling', '', ('TEXT_EDITOR', 'CONSOLE', 'INFO')),
    'ANIMATION_2D': ('ANIMATION', 'Animation', 'Tool', ('DOPESHEET_EDITOR',)),
    'FULL_CANVAS_2D': ('ANIMATION', 'Animation', '', ()),
    'STORYBOARDING': ('ANIMATION', 'Animation', '', ('SEQUENCE_EDITOR', 'DOPESHEET_EDITOR')),
    'MOTION_TRACKING': ('ANIMATION', 'Animation', '', ('CLIP_EDITOR', 'GRAPH_EDITOR')),
    'MASKING': ('ANIMATION', 'Animation', '', ('CLIP_EDITOR', 'DOPESHEET_EDITOR')),
    'VIDEO_EDITING': ('ANIMATION', 'Animation', '', ('SEQUENCE_EDITOR', 'FILE_BROWSER')),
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
    if key in {'MODELING_EXPERT', 'FULL_CANVAS_2D'}:
        left = bottom = 0
    elif key == 'MODELING':
        bottom = 0
    body_w, body_h = width - left, height - bottom
    view_w, view_y = body_w, bottom
    outline_y = bottom
    companion = secondary = None
    tabs = [{'type': editor, 'header': True} for editor in editors]

    if key == 'TEXTURE_PAINT':
        tabs[0].update(image_paint=True, tools=True)
    elif key == 'MASKING':
        tabs[0].update(clip_mask=True, tools=True)
    elif key == 'MOTION_TRACKING':
        tabs[0].update(tools=True)
    elif key in {'ANIMATION_2D', 'STORYBOARDING'}:
        tabs[-1].update(grease_pencil=True, channels=True)
    if key in {'STORYBOARDING', 'VIDEO_EDITING'}:
        tabs[0].update(sequencer_view='SEQUENCER_PREVIEW', preview_height=200)
    if key == 'FX':
        tabs[-1].update(physics_page=True)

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

    # A large editing surface alongside the live scene. Stack on narrow displays.
    if key in {'SCRIPTING', 'MOTION_TRACKING', 'MASKING', 'VIDEO_EDITING'} and body_w >= 840 * scale:
        view_w = round(body_w * 0.34)
        if key != 'VIDEO_EDITING' and body_h >= 520 * scale:
            lower = round(body_h * 0.30)
            secondary = _area(left + view_w, bottom, body_w - view_w, lower, *tabs[1:])
            companion = _area(left + view_w, bottom + lower, body_w - view_w, body_h - lower, tabs[0])
        else:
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
        ratio = {'UV': 0.45, 'HAIR_GROOM': 0.24, 'INSTANCING': 0.40, 'SIMULATION': 0.40,
                 'FX': 0.40, 'SCULPT': 0.22, 'TEXTURE_PAINT': 0.45, 'SHADING': 0.43,
                 'GEOMETRY_NODES': 0.46, 'COMPOSITING': 0.56, 'SCRIPTING': 0.52,
                 'STORYBOARDING': 0.46, 'MOTION_TRACKING': 0.55, 'MASKING': 0.55, 'VIDEO_EDITING': 0.65}
        lower = round(body_h * ratio.get(key, 0.32))
        view_y += lower
        # Keep a usable independent Outliner above a full-width graph.
        start = left
        if key == 'ANIMATION' and height - view_y >= 424 * scale:
            start = 0
            outline_y = view_y
        if key in {'SHADING', 'COMPOSITING', 'GEOMETRY_NODES'} and body_w >= 1000 * scale:
            node_width = round(body_w * 0.65)
            companion = _area(start, bottom, node_width, lower, tabs[0])
            secondary = _area(start + node_width, bottom, body_w - node_width, lower, tabs[1])
        else:
            companion = _area(start, bottom, width - start, lower, *tabs)

    view = {'type': 'VIEW_3D', 'tools': False, 'header': True, 'tool_header': True,
            'sidebar': sidebar, 'sidebar_width': sidebar_width}
    if key in {'SCULPT', 'TEXTURE_PAINT', 'ANIMATION_2D', 'STORYBOARDING'}:
        view['tools'] = True
    if key in {'ANIMATION_2D', 'FULL_CANVAS_2D', 'STORYBOARDING'}:
        # RV3D_VIEW_FRONT, without locking rotation or touching the scene camera.
        view['views'] = [dict(axis=1, roll=0, locks=0, ortho=True)]
    # Short screens keep every companion as a tab beside the active viewport.
    view_tabs = tabs if companion is None else []
    areas = [_area(left, view_y, view_w, height - view_y, view, *view_tabs)]
    if left:
        areas.append(_area(0, outline_y, left, height - outline_y,
                           {'type': 'OUTLINER', 'header': True},
                           {'type': 'VIEW_3D', 'sidebar': 'Tool', 'detached': True, 'tools': False}))
    if bottom:
        areas.append(_area(0, 0, width, bottom, {'type': 'TIMELINE', 'header': True}))
    if companion is not None:
        areas.append(companion)
    if secondary is not None:
        areas.append(secondary)
    if right:
        areas.append(_area(width - right, view_y, right, height - view_y,
                           {'type': 'PROPERTIES', 'header': True, 'navigation_right': True,
                            'properties_tool': False, 'common_page': True}))
        properties = areas[-1]['spaces'][0]
        if key == 'FX':
            properties.update(common_page=False, physics_page=True)
        elif page == 'Tool':
            properties.update(common_page=False, properties_tool=True)
    main = {'width': width, 'height': height, 'areas': areas}
    if key in {'MODELING_EXPERT', 'RENDERING_EXPERT'}:
        main['toolbox'] = False
    return {'main': main,
            'windows': [], 'menu': menu, 'shelf': shelf, 'builtin': key}
