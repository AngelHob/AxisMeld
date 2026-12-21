# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya 2026 tool menu content; unavailable Maya state is never inferred."""
from . import asset_picking, custom_axis, preselection, selection_constraints, selection_depth, soft_selection, surface_axis, symmetry, tool_snap, transform_gestures

TOOL_ROOTS = {'tool.select': 'tools.select', 'transform.move': 'tools.move',
              'transform.rotate': 'tools.rotate', 'transform.scale': 'tools.scale'}
CURRENT_TOOL_HOTBOX = 'context.tool_hotbox'

# Only these three Modify rows have tool-setting actions.
TRANSFORM_OPTIONS = {
    'transform.move.options': ('transform.move', 'maya.common.modify.transformation_tools.move_tool.options', 'MoveTool'),
    'transform.rotate.options': ('transform.rotate', 'maya.common.modify.transformation_tools.rotate_tool.options', 'RotateTool'),
    'transform.scale.options': ('transform.scale', 'maya.common.modify.transformation_tools.scale_tool.options', 'ScaleTool'),
}
OPTION_ROWS = {row: key for key, (_, row, _) in TRANSFORM_OPTIONS.items()}
OPTION_REASON = 'Activate this tool and show its settings in the sidebar'


def transform_option(reference, command):
    options = reference.get('options') or {}
    key = OPTION_ROWS.get(options.get('id'))
    if key:
        body, row, rtc = TRANSFORM_OPTIONS[key]
        if (command == body and reference.get('id') == row.removesuffix('.options') and
                reference.get('maya_command') == rtc and options.get('maya_command') == rtc + 'Options'):
            return key
    return None


TOOL_SETTINGS = 'view.tool_settings'
TOOL_SETTINGS_ITEMS = {
    'tools.move_menu.options': ('tools.move', 'Activate the Move tool first'),
    'tools.rotate_menu.options': ('tools.rotate', 'Activate the Rotate tool first'),
    'tools.scale_menu.options': ('tools.scale', 'Activate the Scale tool first'),
}


DIRECT_TOOL_MENUS = {
    'builtin.knife': 'tools.knife',
    'builtin.loop_cut': 'tools.loopcut',
    'builtin.offset_edge_loop_cut': 'tools.offset_loop',
    'builtin.edge_slide': 'tools.edge_slide',
    'builtin.axismeld_quad_draw': 'tools.quad_draw',
    'builtin.axismeld_connect': 'tools.connect',
    'builtin.axismeld_target_weld': 'tools.target_weld',
    'builtin.axismeld_crease': 'tools.crease',
    'builtin.bevel': 'tools.bevel',
    'builtin.inset_faces': 'tools.inset',
    'builtin.axismeld_append': 'tools.append',
    'builtin.extrude_region': 'tools.extrude',
    'builtin.extrude_manifold': 'tools.extrude',
    'builtin.extrude_along_normals': 'tools.extrude',
    'builtin.extrude_individual': 'tools.extrude',
    'builtin.extrude_to_cursor': 'tools.extrude',
}


def current_tool_root(context):
    """Read the existing workspace tool; opening its menu must never select a tool."""
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    if (tool and tool.idname in DIRECT_TOOL_MENUS and context.mode == 'EDIT_MESH' and
            not context.preferences.view.use_axismeld_blender_ui):
        return DIRECT_TOOL_MENUS[tool.idname]
    return {'builtin.select_box': 'tools.select', 'builtin.select_lasso': 'tools.select',
            'builtin.select_circle': 'tools.select', 'builtin.select': 'tools.select',
            'builtin.move': 'tools.move', 'builtin.rotate': 'tools.rotate',
            'builtin.scale': 'tools.scale'}.get(tool.idname if tool else '')

DIRECTIONS = frozenset({'N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'})
ORIENTATIONS = {f'orientation.{tool}.{name}': (slot, value)
                for tool, slot in (('move', 1), ('rotate', 2), ('scale', 3))
                for name, value in (('world', 'GLOBAL'), ('object', 'LOCAL'),
                                     ('normal', 'NORMAL'), ('view', 'VIEW'),
                                     *((('gimbal', 'GIMBAL'),) if tool == 'rotate' else ()))}
AXIS_ORIENTATIONS = {f'orientation.{tool}.{name}': (slot, value)
                     for tool, slot in (('move', 1), ('scale', 3))
                     for name, value in (('parent', 'PARENT'), ('gimbal', 'GIMBAL'))}
ORIENTATIONS.update(AXIS_ORIENTATIONS)
SELECTION_TOOLS = {'selection.marquee': 'builtin.select_box',
                   'selection.lasso': 'builtin.select_lasso',
                   'selection.paint': 'builtin.select_circle'}
MENU_COMMANDS = frozenset({*TOOL_ROOTS, *ORIENTATIONS, *SELECTION_TOOLS, 'selection.clear'})
_TOOLS = ('select', 'move', 'rotate', 'scale')
COMPANION_ROOTS = {f'tools.{tool}': f'tools.{tool}_menu' for tool in _TOOLS}
COMPANION_ROOTS.update({f'tools.{tool}.select': f'tools.{tool}.select_menu' for tool in _TOOLS})
COMPANION_ROOTS['tools.move.snap'] = 'tools.move.snap_menu'
ANGLE_OPTIONS = selection_constraints.PICK_ROWS['angle'] + '.options'
ANGLE_OPTION_ROWS = frozenset(f'tools.{tool}_menu.selection_constraints.angle.options' for tool in _TOOLS)

# Exact fixed IDs only. Empty checkbox/radio means unavailable, not Maya's current state.
UNAVAILABLE_INDICATORS = {}
for _tool in _TOOLS:
    _p = 'tools.' + _tool
    _menu = _p + '_menu'
    UNAVAILABLE_INDICATORS[_menu + '.selection_constraints.uv_loop'] = 'radio'
    if _tool != 'select':
        UNAVAILABLE_INDICATORS[_menu + '.preserve_children'] = 'checkbox'

# M1 tool plan, section 4. Paths are relative to each tool ring or companion.
# Specific rows take precedence over their group, e.g. UV Edge Loop is P09.
_DISABLED_REASONS = {
    'symmetry': 'M1-P01: Maya symmetry settings are unavailable here',
    'axis': 'M1-P06: Maya axis alignment is unavailable here',
    'select': 'M1-P07: Preselection highlighting is unavailable here',
    'transform_constraints': 'M1-P08: Maya transform constraints are unavailable here',
    'preserve_children': 'M1-P08: Preserving child positions is unavailable in this menu',
    'selection_constraints.uv_loop': 'M1-P09: UV edge loop selection is unavailable in this menu',
}


def _disabled_reason(identifier):
    path = identifier.split('.', 2)[2]
    while path:
        if path in _DISABLED_REASONS:
            return _DISABLED_REASONS[path]
        path = path.rpartition('.')[0]
    raise KeyError(identifier)


def _disabled(node, identifier, label, direction=None):
    indicator = UNAVAILABLE_INDICATORS.get(identifier)
    result = node(identifier, 'disabled', label, enabled=False, direction=direction,
                  reason=_disabled_reason(identifier))
    if indicator:
        result.update(indicator=indicator, checked=False)
    return result


def _snap(node, prefix, name, command, direction=None):
    label, hint = tool_snap.COMMANDS[command]
    identifier = prefix + '.' + name
    item = node(identifier, 'command', label, command=command, direction=direction, reason=hint)
    if identifier in tool_snap.VIEW_ROWS:
        item.update(indicator='checkbox', checked=False)
    return item


def tool_menus(node):
    def action(p, name, label, command, direction):
        return node(p + '.' + name, 'command', label, command=command, direction=direction)

    def radial(p, name, label, direction, children):
        return node(p + '.' + name, 'menu', label, children=children,
                    direction=direction, presentation='radial')

    def mirror(p):
        root = p + '.symmetry'
        children = [action(root, 'options', 'Mirror Options…', symmetry.OPTIONS, 'N')]
        for suffix, title, direction in (('world', 'World (Transform)', 'W'),
                                         ('object', 'Object', 'E'), ('topology', 'Topology', 'NE'),
                                         ('x', 'X Axis', 'SW'), ('y', 'Y Axis', 'S'), ('z', 'Z Axis', 'SE')):
            command = symmetry.ROWS[root + '.' + suffix]
            item = action(root, suffix, title, command, direction)
            item.update(indicator='checkbox', checked=False)
            children.append(item)
        return radial(p, 'symmetry', 'Symmetry', 'N', children)

    def custom(p):
        children = []
        for suffix, direction in (('custom', 'E'), ('component', 'W'), ('point', 'SW'),
                                  ('edge', 'S'), ('face', 'SE'), ('object', 'N'), ('reset', 'NW')):
            key = custom_axis.ROWS[p + '.' + suffix]
            label, reason = custom_axis.COMMANDS[key]
            item = node(p + '.' + suffix, 'command', label, command=key, reason=reason, direction=direction)
            if suffix == 'custom':
                item.update(indicator='checkbox', checked=False)
            children.append(item)
        return children

    roots = []
    for tool in _TOOLS:
        p = 'tools.' + tool
        children = [
            mirror(p),
            radial(p, 'select', 'Select', 'S', [
                action(p + '.select', 'options', 'Preselection Highlight', preselection.TOGGLE, 'N'),
                action(p + '.select', 'closest', 'Highlight Nearest Component', preselection.CLOSEST, 'NE'),
                action(p + '.select', 'backfaces', 'Highlight Backfaces', preselection.BACKFACES, 'E'),
                action(p + '.select', 'container', asset_picking.LABEL, asset_picking.KEY, 'SE'),
                action(p + '.select', 'marquee', 'Marquee', 'selection.marquee', 'NW'),
                action(p + '.select', 'camera', selection_depth.COMMANDS[selection_depth.TOGGLE][0],
                       selection_depth.TOGGLE, 'W'),
                action(p + '.select', 'clear', 'Clear Selection', 'selection.clear', 'SW'),
                radial(p + '.select', 'soft', 'Soft Select', 'S', [
                    action(p + '.select.soft', name, label, soft_selection.ROWS[name], direction)
                    for name, label, direction in (('object', 'Object', 'N'), ('toggle', 'Soft Select', 'S'),
                                                   ('volume', 'Volume', 'SW'), ('surface', 'Surface', 'W'),
                                                   ('color', 'Color Feedback', 'E'), ('global', 'Global', 'NW'))])]),
        ]
        if tool == 'select':
            # Maya 2026.2 selectToolOptionsPopup: Marquee and Clear live under Select.
            children += [action(p, 'paint', 'Paint Select', 'selection.paint', 'W'),
                         action(p, 'lasso', 'Lasso', 'selection.lasso', 'E')]
        else:
            children += [action(p, name, title, f'orientation.{tool}.{name}', direction)
                         for name, title, direction in (('world', 'World', 'W'),
                             ('object', 'Object', 'NW'), ('normal', 'Component', 'NE'))]
            axis = p + '.axis'
            axis_children = custom(axis) if tool == 'rotate' else [
                (action(axis, 'normal', 'Surface U/V/Normal (Single CV)', surface_axis.NORMAL, 'NW')
                 if tool == 'move' else
                 action(axis, 'normal', 'Surface U/V/Normal (Active CV)', surface_axis.SCALE, 'NW')),
                action(axis, 'parent', 'Parent', f'orientation.{tool}.parent', 'W'),
                action(axis, 'rotation', 'Along Rotation Axis (Gimbal)', f'orientation.{tool}.gimbal', 'NE'),
                action(axis, 'live', 'Capture Live Object Axis…', f'custom_axis.{tool}.live', 'N'),
                radial(axis, 'custom', 'Custom', 'SW', custom(axis + '.custom'))]
            children.append(radial(p, 'axis', 'Custom' if tool == 'rotate' else 'Axis', 'SW', axis_children))
            if tool == 'rotate':
                children.append(action(p, 'gimbal', 'Gimbal', 'orientation.rotate.gimbal', 'E'))
                children.append(_snap(node, p, 'discrete', tool_snap.ROTATE, 'SE'))
            elif tool == 'move':
                children.append(radial(p, 'snap', 'Snap', 'E', [
                    _snap(node, p + '.snap', 'options', tool_snap.GRID, 'E'),
                    _snap(node, p + '.snap', 'vertex', tool_snap.VERTEX, 'SE'),
                    _snap(node, p + '.snap', 'face', tool_snap.FACE_CENTER, 'SW'),
                ]))
                children.append(action(p, 'spacing', 'Keep Spacing (X Grid)', selection_constraints.SPACING, 'SE'))
            else:
                children.append(_snap(node, p, 'discrete', tool_snap.SCALE, 'E'))
                children.append(_snap(node, p, 'relative', tool_snap.SCALE_RELATIVE, 'SE'))
        roots.append(node(p, 'menu', tool.title() + ' Tool', children=children, presentation='radial'))
    return roots


# Preserve the original row IDs while naming Blender's shared pivot modes explicitly.
_CENTERS = (
    ('default', 'Median Point', 'pivot.median'),
    ('object', 'Individual Origins', 'pivot.individual'),
    ('manip', '3D Cursor', 'pivot.cursor'),
    ('selection', 'Bounding Box Center', 'pivot.bounds'),
    ('active', 'Active Element', 'pivot.active'),
)


def tool_companions(node):
    """Native lower lists for Q/W/E/R, the shared Select submenu and Move Snap."""
    def disabled(p, name, label):
        return _disabled(node, p + '.' + name, label)

    def sep(p, name):
        return node(p + '.separator.' + name, 'separator', '', enabled=False)

    def menu(p, name, label, children):
        return node(p + '.' + name, 'menu', label, children=children, presentation='list')

    def constraints(p):
        selection = p + '.selection_constraints'
        transform = p + '.transform_constraints'

        def pick(name, command):
            item = node(selection + '.' + name, 'command', selection_constraints.COMMANDS[command][0],
                        command=command)
            item.update(indicator='radio', checked=False)
            if name == 'angle':
                item['children'] = [node(selection + '.angle.options', 'command', 'Options',
                                         command=ANGLE_OPTIONS)]
            return item

        def slide(name, command):
            return node(transform + '.' + name, 'command', selection_constraints.COMMANDS[command][0],
                        command=command)

        return [menu(p, 'selection_constraints', 'Selection Constraints', [
            *(pick(name, command) for name, command in selection_constraints.PICK_ROWS.items()),
            disabled(selection, 'uv_loop', 'UV Edge Loop')]),
            menu(p, 'transform_constraints', 'Transform Constraints', [
                slide('off', selection_constraints.SLIDE_OFF),
                slide('edge', selection_constraints.SLIDE_EDGE),
                slide('surface', selection_constraints.SLIDE_SURFACE), sep(transform, 'normals'),
                slide('normals', selection_constraints.NORMALS)])]

    roots = []
    for tool in _TOOLS:
        p = 'tools.' + tool + '_menu'
        children = constraints(p)
        if tool != 'select':
            children += [sep(p, 'shift'),
                         node(p + '.extrude', 'command', 'Shift Extrude', command=transform_gestures.EXTRUDE),
                         node(p + '.duplicate', 'command', 'Shift Duplicate', command=transform_gestures.DUPLICATE),
                         sep(p, 'settings')]
            if tool != 'move':
                title = 'Rotate Center (Shared Tool Settings)' if tool == 'rotate' else 'Scale Center (Shared Tool Settings)'
                children.append(menu(p, 'center', title, [
                    node(p + '.center.' + name, 'command', label, command=command)
                    for name, label, command in _CENTERS]))
                name, switch = (('free_rotate', transform_gestures.TRACKBALL) if tool == 'rotate' else
                                ('negative', transform_gestures.POSITIVE))
                children.append(node(p + '.' + name, 'command', transform_gestures.COMMANDS[switch][0],
                                     command=switch))
            uv = node(p + '.preserve_uv', 'command', 'Preserve UVs', command=transform_gestures.PRESERVE_UV)
            uv.update(indicator='checkbox', checked=False)
            children += [uv,
                         disabled(p, 'preserve_children', 'Preserve Children'),
                         node(p + '.tweak', 'command', 'Tweak Mode', command=transform_gestures.TWEAK)]
            if tool == 'move':
                children.append(node(p + '.update_triad', 'command', 'Update Triad',
                                     command=surface_axis.UPDATE))
            elif tool == 'rotate':
                children.append(_snap(node, p, 'relative', tool_snap.ROTATE_RELATIVE))
            step = _snap(node, p, 'step', tool_snap.STEPS[tool])
            children += [sep(p, 'options'), step,
                         node(p + '.options', 'command', tool.title() + ' Options', command=TOOL_SETTINGS)]
        roots.append(node(p, 'menu', tool.title() + ' Tool Menu', children=children, presentation='list'))
    for tool in _TOOLS:
        p = 'tools.' + tool + '.select_menu'
        roots.append(node(p, 'menu', 'Select Menu', presentation='list',
                          children=[node(p + '.automatic', 'command',
                                         selection_depth.COMMANDS[selection_depth.AUTOMATIC][0],
                                         command=selection_depth.AUTOMATIC),
                                    node(p + '.drag', 'command', selection_depth.COMMANDS[selection_depth.DRAG][0],
                                         command=selection_depth.DRAG)]))
    # Maya2026 translateMarkingMenuImpl.mel:133-138: ordinary lower row,
    # unlike the three Snap directions. No fabricated South direction.
    p = 'tools.move.snap_menu'
    roots.append(node(p, 'menu', 'Snap Menu', presentation='list', children=[
        _snap(node, p, 'relative', tool_snap.INCREMENT),
        node(p + '.enabled', 'command', 'Shared Snapping', command='snap.enabled'),
        _snap(node, p, 'translate', tool_snap.TRANSLATE),
        sep(p, 'current_view'),
        _snap(node, p, 'view_grid', tool_snap.VIEW_GRID),
        _snap(node, p, 'view_curve', tool_snap.VIEW_CURVE),
        _snap(node, p, 'view_vertex', tool_snap.VIEW_VERTEX),
        _snap(node, p, 'view_center', tool_snap.VIEW_CENTER),
    ]))
    return roots
