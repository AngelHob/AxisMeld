# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Declarative AxisMeld hotbox menu catalog without Blender dependencies."""
from copy import deepcopy
from .context_hotbox import component_menu, component_companion, empty_menu
from .context_conversion_hotbox import conversion_menus
from .context_modeling_hotbox import modeling_menus, modeling_companions
from .object_modeling_hotbox import object_modeling_menu, object_modeling_companion
from .creation_hotbox import CREATE_COMMANDS, creation_menu, creation_companion
from .tool_hotbox import MENU_COMMANDS, tool_menus, tool_companions
from .history_hotbox import history_menu


_VIEW_REPLAYABLE = frozenset({
    'view.perspective', 'view.side', 'view.bottom', 'view.front', 'view.back',
    'view.top', 'view.left', 'view.focus_selected', 'view.frame_all',
    'view.wireframe', 'view.shaded',
})
_CLOSE_REPLAYABLE = frozenset({
    *CREATE_COMMANDS,
    'mode.object', 'view.toggle_quad', 'selection.toggle_component', 'selection.vertex_mode',
    'selection.edge_mode', 'selection.face_mode', 'selection.select_all',
    'selection.grow', 'selection.shrink', 'transform.move',
    'transform.rotate', 'transform.scale',
})


def command_policy(command):
    """Return the fixed ``(close_before, replayable)`` command policy."""
    from .modeling_registry import SPECS
    if command in SPECS:
        return True, SPECS[command].replayable
    if command in _VIEW_REPLAYABLE:
        return False, True
    if command in _CLOSE_REPLAYABLE or (command in MENU_COMMANDS and command != 'tool.select'):
        return True, True
    return True, False


def _node(identifier, kind, label, *, command='', enabled=True, reason='', children=(), value=None,
          direction=None, presentation=None):
    node = {
        'id': identifier,
        'kind': kind,
        'label': label,
        'command': command,
        'enabled': enabled,
        'reason': reason,
        'children': list(children),
    }
    if value is not None:
        node['value'] = value
    if direction is not None:
        node['direction'] = direction
    if presentation is not None:
        node['presentation'] = presentation
    return node


def _menu(identifier, label, children):
    return _node(identifier, 'menu', label, children=children)


def _command(identifier, label, command, *, enabled=True, reason=''):
    return _node(identifier, 'command', label, command=command, enabled=enabled, reason=reason)


def _disabled(identifier, label, reason='Not implemented'):
    return _node(identifier, 'disabled', label, enabled=False, reason=reason)


def _separator(identifier):
    return _node(identifier, 'separator', '', enabled=False)


def _setting(identifier, label, setting, value):
    return _node(identifier, 'setting', label, command=setting, value=value)


def _view_items(prefix):
    items = (
        ('perspective', 'Perspective View', 'view.perspective', True),
        ('side', 'Side View', 'view.side', True),
        ('bottom', 'Bottom View', 'view.bottom', True),
        ('front', 'Front View', 'view.front', True),
        ('back', 'Back View', 'view.back', True),
        ('top', 'Top View', 'view.top', True),
        ('left', 'Left View', 'view.left', True),
    )
    return [_command(f'{prefix}.{suffix}', label, command, enabled=operational,
                     reason='' if operational else 'Adapter not implemented')
            for suffix, label, command, operational in items]


def _style_menu(prefix, *, controls=False):
    children = [
        _setting(f'{prefix}.rows', 'Zones and Menu Rows', 'style', 'rows'),
        _setting(f'{prefix}.zones', 'Zones Only', 'style', 'zones'),
        _setting(f'{prefix}.center', 'Center Zone Only', 'style', 'center'),
    ]
    if controls:
        children += [_separator(prefix + '.separator.popups'),
                     _setting(prefix + '.rmb_popups', 'Center Zone RMB Popups', 'center_rmb_popups', 'toggle')]
    return _node(prefix, 'menu', 'Hotbox Style', children=children, presentation='list')


CONTROL_UNAVAILABLE_INDICATORS = {}


def _controls_menu():
    p = 'center.controls'

    def menu_set(domain):
        title = 'FX' if domain == 'fx' else domain.title()
        prefix = p + '.' + domain
        toggle = p + '.rows.modeling' if domain == 'modeling' else prefix + '.toggle'
        return _node(prefix, 'menu', 'Show ' + title, presentation='list', children=(
            _setting(prefix + '.only', title + ' Only', 'row.' + domain, 'only'),
            _setting(toggle, 'Show/Hide ' + title, 'row.' + domain, 'toggle')))

    children = [menu_set(domain) for domain in ('modeling', 'rigging', 'animation', 'fx')]
    children += [_setting(p + '.show_all', 'Show All', 'row.sets', 'all'),
                 _setting(p + '.hide_all', 'Hide All', 'row.sets', 'none'),
                 menu_set('rendering'),
                 _node(p + '.restore_sets', 'setting', 'Restore Previous Menu Set Rows',
                       command='row.sets', value='restore', enabled=False, reason='No previous menu rows'),
                 _setting(p + '.rows.common', 'Show Common Menus', 'row.common', 'toggle'),
                 _setting(p + '.rows.pane', 'Show Pane Specific Menus', 'row.pane', 'toggle'),
                 _setting(p + '.custom', 'Show Custom Menu Set Menus', 'row.custom', 'toggle'),
                 _node(p + '.transparency', 'menu', 'Set Transparency', presentation='list', children=tuple(
                     _setting(f'{p}.transparency.{value}', f'{value}%', 'transparency', str(value))
                     for value in (0, 25, 50, 75, 100))),
                 _style_menu(p + '.style', controls=True), _separator(p + '.separator.window'),
                 _node(p + '.window', 'menu', 'Window Options', presentation='list', children=(
                     _command(p + '.window.main', 'Show Main Menubar', 'window.main_menubar'),
                     _command(p + '.window.pane', 'Show Pane Menubars', 'window.pane_menubars'),
                     _command(p + '.window.model', 'Show Model Editor Icon Bars', 'window.model_bars'))),
                 _separator(p + '.separator.axismeld'),
                 _node(p + '.buttons', 'menu', 'AxisMeld Center Mouse Buttons', presentation='list', children=(
                     _center_button_menu('LEFTMOUSE', 'Left Mouse Button'),
                     _center_button_menu('MIDDLEMOUSE', 'Middle Mouse Button'),
                     _center_button_menu('RIGHTMOUSE', 'Right Mouse Button')))]
    return _node(p, 'menu', 'Hotbox Controls', children=children, presentation='list')


_CENTER_MENU_CHOICES = (
    (None, 'Disabled'),
    ('views', 'AxisMeld Views'),
    ('center.recent', 'Recent Commands'),
    ('center.controls', 'Hotbox Controls'),
    ('common', 'Common'),
    ('common.select', 'Select'),
    ('common.modify', 'Modify'),
    ('pane', 'Current Pane'),
    ('pane.view', 'Pane View'),
    ('pane.shading', 'Pane Shading'),
    ('pane.panels', 'Panels'),
    ('pane.panels.views', 'Panel Views'),
    ('modeling', 'Modeling'),
)


def center_menu_choices():
    """Return stable option strings used by Preferences and the Controls menu."""
    return tuple(('none' if identifier is None else identifier, label)
                 for identifier, label in _CENTER_MENU_CHOICES)


def _center_button_menu(button, label):
    prefix = f'center.controls.buttons.{button.lower()}'
    return _menu(prefix, label, tuple(
        _setting(f'{prefix}.{value.replace(".", "_")}', option_label,
                 f'center.{button}', value)
        for value, option_label in center_menu_choices()
    ))


def _catalog():
    common = _menu('common', 'Common', (
        _disabled('common.file', 'File'),
        _disabled('common.edit', 'Edit'),
        _node('common.create', 'menu', 'Create', children=(creation_menu(_node),), presentation='list'),
        _menu('common.select', 'Select', (
            component_menu(_node),
            _command('common.select.object_component', 'Object / Component',
                     'selection.toggle_component'),
            _command('common.select.vertex', 'Vertex', 'selection.vertex_mode'),
            _command('common.select.edge', 'Edge', 'selection.edge_mode'),
            _command('common.select.face', 'Face', 'selection.face_mode'),
            _command('common.select.all', 'Select All', 'selection.select_all'),
            _command('common.select.grow', 'Grow Selection', 'selection.grow'),
            _command('common.select.shrink', 'Shrink Selection', 'selection.shrink'),
            *modeling_menus(_node),
            object_modeling_menu(_node),
        )),
        _menu('common.modify', 'Modify', (
            _command('common.modify.move', 'Move Tool', 'transform.move'),
            _command('common.modify.rotate', 'Rotate Tool', 'transform.rotate'),
            _command('common.modify.scale', 'Scale Tool', 'transform.scale'),
            _node('common.modify.tools', 'menu', 'Tool Settings',
                  children=tool_menus(_node), presentation='list'),
            _node('common.modify.view_orientations', 'menu', 'Blender View Orientations',
                  presentation='list', children=tuple(
                      _command(f'common.modify.view_orientations.{tool}', title + ' View Orientation',
                               f'orientation.{tool}.view')
                      for tool, title in (('move', 'Move'), ('rotate', 'Rotate'), ('scale', 'Scale')))),
        )),
        _disabled('common.display', 'Display'),
        _disabled('common.windows', 'Windows'),
    ))

    pane_views = _menu('pane.panels.views', 'Views', _view_items('pane.panels'))
    pane = _menu('pane', 'Current Pane', (
        _menu('pane.view', 'View', (
            _command('pane.view.frame_selected', 'Frame Selected', 'view.focus_selected'),
            _command('pane.view.frame_all', 'Frame All', 'view.frame_all'),
        )),
        _menu('pane.shading', 'Shading', (
            _command('pane.shading.wireframe', 'Wireframe', 'view.wireframe'),
            _command('pane.shading.solid', 'Solid', 'view.shaded'),
        )),
        _disabled('pane.lighting', 'Lighting'),
        _disabled('pane.show', 'Show'),
        _disabled('pane.renderer', 'Renderer'),
        _menu('pane.panels', 'Panels', (
            pane_views,
            _separator('pane.panels.separator.layout'),
            _command('pane.panels.toggle_quad', 'Single / Quad View', 'view.toggle_quad'),
        )),
    ))

    views_children = _view_items('views')
    views_children.append(_style_menu('views.style'))
    controls = _controls_menu()
    center = _menu('center', 'Center', (
        _menu('center.recent', 'Recent Commands', ()),
        _menu('views', 'AxisMeld', views_children),
        controls,
    ))

    modeling = _menu('modeling', 'Modeling', tuple(
        _disabled(identifier, label) for identifier, label in (
            ('modeling.mesh', 'Mesh'),
            ('modeling.edit_mesh', 'Edit Mesh'),
            ('modeling.mesh_tools', 'Mesh Tools'),
            ('modeling.mesh_display', 'Mesh Display'),
            ('modeling.curves', 'Curves'),
            ('modeling.surfaces', 'Surfaces'),
            ('modeling.deform', 'Deform'),
            ('modeling.uv', 'UV'),
            ('modeling.generate', 'Generate'),
        )
    ))
    from .modeling_catalog import extend_catalog
    from .maya_menu_catalog import rebuild_maya_menus
    legacy = extend_catalog((common, pane, center, modeling, object_modeling_companion(_node),
                             creation_companion(_node), component_companion(_node),
                             *modeling_companions(_node), *tool_companions(_node)), _node)
    result = list(rebuild_maya_menus(legacy, _node))
    conversion, companion = conversion_menus(_node)
    result[-1]['children'][0]['children'].append(conversion)
    result[-1]['children'][0]['children'].append(history_menu(_node))
    result.insert(-1, companion)
    return tuple(result)


_DEFAULT_CATALOG = _catalog()


def direct_catalog(root, companion, *, include_empty_rmb=False):
    """Isolate a single marking menu while preserving the native group order.

    Only the catalog templates are shared. Mutable choices, option cells and
    capability state are private to one press. Bezier adds its dynamic rows later.
    """
    menus = []
    for group in _DEFAULT_CATALOG:
        children = []
        if group['id'] == companion or (isinstance(companion, tuple) and group['id'] in companion):
            children = [_copy_template(child) for child in group['children']]
        elif group['id'] == 'center':
            views = next(i for i in group['children'] if i['id'] == 'views')
            children = [dict(views, children=[])]
        elif group['id'] == 'internal' and root is not None:
            marking = next(i for i in group['children'] if i['id'] == 'internal.marking')
            ring = next(i for i in marking['children'] if i['id'] == root)
            rings = [_copy_template(ring)]
            if include_empty_rmb:
                rings.append(empty_menu(_node))
            children = [dict(marking, children=rings)]
        menus.append(dict(group, children=children))
    return menus


def _copy_template(node):
    # Static catalog fields are strings and booleans except for children.
    # Only use this on the template, never on user-supplied or runtime nodes.
    return dict(node, children=[_copy_template(child) for child in node['children']])


def default_catalog(*, include_empty_rmb=False):
    """Return an independent tree, with the background ring only for RMB picking."""
    menus = tuple(_copy_template(group) for group in _DEFAULT_CATALOG)
    if include_empty_rmb:
        # Preferences and custom center mappings may expose internal.marking.
        # Keep the pointer-only ring out of their shared catalog altogether.
        internal = next(root for root in menus if root['id'] == 'internal')
        marking = next(node for node in internal['children'] if node['id'] == 'internal.marking')
        marking['children'].append(empty_menu(_node))
    return menus


def registered_menu_choices():
    """Return every valid center target in stable tree order for Preferences."""
    from .marking_profile import MENU_LABELS
    result = [('none', 'Disabled')]
    pending = list(default_catalog())
    while pending:
        node = pending.pop(0)
        if node['kind'] == 'menu':
            result.append((node['id'], node['label']))
        pending[0:0] = node['children']
    result.extend(MENU_LABELS.items())
    return tuple(result)
