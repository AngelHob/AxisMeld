# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya 2026 tool menu content; unavailable Maya state is never inferred."""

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


def current_tool_root(context):
    """Read the existing workspace tool; opening its menu must never select a tool."""
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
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
SELECTION_TOOLS = {'selection.marquee': 'builtin.select_box',
                   'selection.lasso': 'builtin.select_lasso',
                   'selection.paint': 'builtin.select_circle'}
MENU_COMMANDS = frozenset({*TOOL_ROOTS, *ORIENTATIONS, *SELECTION_TOOLS, 'selection.clear'})
_TOOLS = ('select', 'move', 'rotate', 'scale')
COMPANION_ROOTS = {f'tools.{tool}': f'tools.{tool}_menu' for tool in _TOOLS}
COMPANION_ROOTS.update({f'tools.{tool}.select': f'tools.{tool}.select_menu' for tool in _TOOLS})
COMPANION_ROOTS['tools.move.snap'] = 'tools.move.snap_menu'

# Exact fixed IDs only. Empty checkbox/radio means unavailable, not Maya's current state.
UNAVAILABLE_INDICATORS = {}
for _tool in _TOOLS:
    _p = 'tools.' + _tool
    for _suffix in ('symmetry.options', 'symmetry.world', 'symmetry.object', 'symmetry.topology',
                    'symmetry.x', 'symmetry.y', 'symmetry.z', 'select.options', 'select.closest',
                    'select.backfaces', 'select.container', 'select.camera', 'select.soft.object',
                    'select.soft.toggle', 'select.soft.volume', 'select.soft.surface',
                    'select.soft.global', 'select.soft.color', 'select_menu.automatic'):
        UNAVAILABLE_INDICATORS[_p + '.' + _suffix] = 'checkbox'
    _menu = _p + '_menu'
    for _suffix in ('off', 'angle', 'border', 'loop', 'ring', 'shell', 'uv_loop'):
        UNAVAILABLE_INDICATORS[_menu + '.selection_constraints.' + _suffix] = 'radio'
    for _suffix in ('off', 'edge', 'surface'):
        UNAVAILABLE_INDICATORS[_menu + '.transform_constraints.' + _suffix] = 'radio'
    UNAVAILABLE_INDICATORS[_menu + '.transform_constraints.normals'] = 'checkbox'
    if _tool != 'select':
        for _suffix in (('axis.custom',) if _tool == 'rotate' else
                        ('axis.normal', 'axis.parent', 'axis.rotation', 'axis.live', 'axis.custom.custom')):
            UNAVAILABLE_INDICATORS[_p + '.' + _suffix] = 'checkbox'
        for _suffix in (('spacing', 'snap.options', 'snap.vertex', 'snap.face')
                        if _tool == 'move' else ('discrete',) if _tool == 'rotate'
                        else ('discrete', 'relative')):
            UNAVAILABLE_INDICATORS[_p + '.' + _suffix] = 'checkbox'
        for _suffix in ('extrude', 'duplicate', 'preserve_uv', 'preserve_children', 'tweak',
                        *({'move': ('update_triad',), 'rotate': ('free_rotate', 'relative'),
                           'scale': ('negative',)}[_tool])):
            UNAVAILABLE_INDICATORS[_menu + '.' + _suffix] = 'checkbox'
        if _tool != 'move':
            for _suffix in ('default', 'object', 'manip', *(('selection',) if _tool == 'rotate' else ())):
                UNAVAILABLE_INDICATORS[_menu + '.center.' + _suffix] = 'radio'

UNAVAILABLE_INDICATORS['tools.move.snap_menu.relative'] = 'checkbox'


# M1 tool plan, section 4. Paths are relative to each tool ring or companion.
# Specific rows take precedence over their group, e.g. UV Edge Loop is P09.
_DISABLED_REASONS = {
    'symmetry': 'M1-P01: Maya symmetry settings are unavailable here',
    'select.camera': 'M1-P03: Camera-based selection is unavailable here',
    'select_menu.automatic': 'M1-P03: Automatic camera-based selection is unavailable here',
    'spacing': 'M1-P04: Preserving spacing while snapping is unavailable',
    'discrete': 'M1-P05: Per-tool snap increments are unavailable here',
    'snap': 'M1-P05: Move tool snapping is unavailable in this menu',
    'relative': 'M1-P05: Relative snapping is unavailable in this menu',
    'axis': 'M1-P06: Maya axis alignment is unavailable here',
    'select': 'M1-P07: Preselection highlighting is unavailable here',
    'select.container': 'M1-P07: Asset-centric selection is unavailable here',
    'select.soft': 'M1-P07: Maya soft selection is unavailable here',
    'selection_constraints': 'M1-P08: Maya selection constraints are unavailable here',
    'transform_constraints': 'M1-P08: Maya transform constraints are unavailable here',
    'center': 'M1-P08: Maya pivot settings are unavailable here',
    'extrude': 'M1-P08: Shift-drag extrusion is unavailable here',
    'duplicate': 'M1-P08: Shift-drag duplication is unavailable here',
    'preserve_children': 'M1-P08: Preserving child positions is unavailable in this menu',
    'tweak': 'M1-P08: Maya Tweak Mode is unavailable here',
    'update_triad': 'M1-P08: Live triad updates are unavailable here',
    'free_rotate': 'M1-P08: Maya free rotation is unavailable here',
    'negative': 'M1-P08: This menu cannot prevent negative scale',
    'preserve_uv': 'M1-P09: Preserving UVs is unavailable in this menu',
    'selection_constraints.uv_loop': 'M1-P09: UV edge loop selection is unavailable in this menu',
}
_DISABLED_REASONS['snap.options'] = _DISABLED_REASONS['discrete']
_DISABLED_REASONS['snap_menu.relative'] = _DISABLED_REASONS['relative']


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


def tool_menus(node):
    def action(p, name, label, command, direction):
        return node(p + '.' + name, 'command', label, command=command, direction=direction)

    def pending(p, entries):
        return [_disabled(node, p + '.' + name, label, direction) for name, label, direction in entries]

    def radial(p, name, label, direction, children):
        return node(p + '.' + name, 'menu', label, children=children,
                    direction=direction, presentation='radial')

    def custom(p):
        return pending(p, (('custom', 'Custom', 'E'), ('component', 'Set to Component', 'W'),
                           ('point', 'Set To Point', 'SW'), ('edge', 'Set To Edge', 'S'),
                           ('face', 'Set To Face', 'SE'), ('object', 'Set To Object', 'N'),
                           ('reset', 'Reset', 'NW')))

    roots = []
    for tool in _TOOLS:
        p = 'tools.' + tool
        children = [
            radial(p, 'symmetry', 'Symmetry', 'N', pending(p + '.symmetry', (
                ('options', 'Symmetry', 'N'), ('world', 'World', 'W'), ('object', 'Object', 'E'),
                ('topology', 'Topology', 'NE'), ('x', 'X Axis', 'SW'),
                ('y', 'Y Axis', 'S'), ('z', 'Z Axis', 'SE')))),
            radial(p, 'select', 'Select', 'S', [
                *pending(p + '.select', (('options', 'Preselection Highlight', 'N'),
                    ('closest', 'Highlight Nearest Component', 'NE'),
                    ('backfaces', 'Highlight Backfaces', 'E'), ('container', 'Asset Centric', 'SE'))),
                action(p + '.select', 'marquee', 'Marquee', 'selection.marquee', 'NW'),
                _disabled(node, p + '.select.camera', 'Camera-Based Selection', 'W'),
                action(p + '.select', 'clear', 'Clear Selection', 'selection.clear', 'SW'),
                radial(p + '.select', 'soft', 'Soft Select', 'S', pending(p + '.select.soft', (
                    ('object', 'Object', 'N'), ('toggle', 'Soft Select', 'S'), ('volume', 'Volume', 'SW'),
                    ('surface', 'Surface', 'W'), ('global', 'Global', 'NW'), ('color', 'Color Feedback', 'E'))))]),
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
                *pending(axis, (('normal', 'Normal', 'NW'), ('parent', 'Parent', 'W'),
                    ('rotation', 'Along Rotation Axis', 'NE'), ('live', 'Live Object Axis', 'N'))),
                radial(axis, 'custom', 'Custom', 'SW', custom(axis + '.custom'))]
            children.append(radial(p, 'axis', 'Custom' if tool == 'rotate' else 'Axis', 'SW', axis_children))
            if tool == 'rotate':
                children.append(action(p, 'gimbal', 'Gimbal', 'orientation.rotate.gimbal', 'E'))
                children += pending(p, (('discrete', 'Discrete Rotate', 'SE'),))
            elif tool == 'move':
                children.append(radial(p, 'snap', 'Snap', 'E', pending(p + '.snap', (
                    ('options', 'Discrete Move', 'E'), ('vertex', 'Vertex', 'SE'),
                    ('face', 'Face Center', 'SW')))))
                children += pending(p, (('spacing', 'Keep Spacing', 'SE'),))
            else:
                children += pending(p, (('discrete', 'Snap Scale', 'E'), ('relative', 'Relative', 'SE')))
        roots.append(node(p, 'menu', tool.title() + ' Tool', children=children, presentation='radial'))
    return roots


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
        return [menu(p, 'selection_constraints', 'Selection Constraints', [
            disabled(selection, name, label) for name, label in (
                ('off', 'Off'), ('angle', 'Angle'), ('border', 'Border'), ('loop', 'Edge Loop'),
                ('ring', 'Edge Ring'), ('shell', 'Shell'), ('uv_loop', 'UV Edge Loop'))]),
            menu(p, 'transform_constraints', 'Transform Constraints', [
                disabled(transform, 'off', 'Off'), disabled(transform, 'edge', 'Edge Slide'),
                disabled(transform, 'surface', 'Surface Slide'), sep(transform, 'normals'),
                disabled(transform, 'normals', 'Along Normals')])]

    roots = []
    for tool in _TOOLS:
        p = 'tools.' + tool + '_menu'
        children = constraints(p)
        if tool != 'select':
            children += [sep(p, 'shift'), disabled(p, 'extrude', 'Shift Extrude'),
                         disabled(p, 'duplicate', 'Shift Duplicate'), sep(p, 'settings')]
            if tool != 'move':
                choices = [('default', 'Default'), ('object', 'Object'), ('manip', 'Manip')]
                if tool == 'rotate':
                    choices.append(('selection', 'Selection'))
                children.append(menu(p, 'center', tool.title() + ' Center', [
                    disabled(p + '.center', name, label) for name, label in choices]))
                name, label = ('free_rotate', 'Free Rotate') if tool == 'rotate' else ('negative', 'Prevent Negative Scale')
                children.append(disabled(p, name, label))
            children += [disabled(p, 'preserve_uv', 'Preserve UVs'),
                         disabled(p, 'preserve_children', 'Preserve Children'), disabled(p, 'tweak', 'Tweak Mode')]
            if tool == 'move':
                children.append(disabled(p, 'update_triad', 'Update Triad'))
            elif tool == 'rotate':
                children.append(disabled(p, 'relative', 'Relative'))
            children += [sep(p, 'options'),
                         node(p + '.options', 'command', tool.title() + ' Options', command=TOOL_SETTINGS)]
        roots.append(node(p, 'menu', tool.title() + ' Tool Menu', children=children, presentation='list'))
    for tool in _TOOLS:
        p = 'tools.' + tool + '.select_menu'
        roots.append(node(p, 'menu', 'Select Menu', presentation='list',
                          children=[disabled(p, 'automatic', 'Automatic Camera-Based Selection')]))
    # Maya2026 translateMarkingMenuImpl.mel:133-138: ordinary lower row,
    # unlike the three Snap directions. No fabricated South direction.
    roots.append(node('tools.move.snap_menu', 'menu', 'Snap Menu', presentation='list',
                      children=[disabled('tools.move.snap_menu', 'relative', 'Relative Mode')]))
    return roots
