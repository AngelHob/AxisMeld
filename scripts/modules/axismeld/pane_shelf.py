# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Space pane rows that can travel as plain, source-resolved shelf commands."""
from . import pane_renderer

# These same commands can have a less restrictive route in the main menu.
# Keep their viewport-specific checks local to the copied panel button.
DIRECT = frozenset({'view.focus_selected', 'view.frame_all', 'view.wireframe', 'view.shaded',
                    'display.wire_overlay', 'display.xray', 'display.backface_culling',
                    pane_renderer.MENU})


def available(context, command):
    if command not in DIRECT:
        return False, 'Unknown viewport command'
    if command == pane_renderer.MENU:
        return pane_renderer.available(context, command)
    from . import adapter, viewport_actions
    blocked = viewport_actions.shading_block(context, command)
    return (False, blocked) if blocked else adapter.available(context, command)


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    if command == pane_renderer.MENU:
        import bpy
        return bpy.ops.wm.call_menu('INVOKE_DEFAULT', False, name=pane_renderer._MENU_TYPE)
    from . import adapter
    return adapter.run(context, command, invoke=True)


def _roots(view, common, renderer, extra):
    # Positive lists by pane. No dynamic targets, shared camera writes, pane
    # replacements, global preferences, option boxes or release-only gestures.
    allowed = {
        'pane.view': {
            view.VIEW_HOME, view.VIEW_BACK, view.VIEW_FORWARD, view.UNDOABLE_MOVEMENT,
            view.PERSP_ORTHO, view.SEQUENCE_TIME, view.IGNORE_PAN_ZOOM, view.VIEW_CLIP,
            view.FRAME_CHILDREN, view.CENTER_SELECTED, view.LOOK_AT_SELECTION, view.ALIGN_TO_FACE,
            view.CYCLE_CAMERAS, view.SELECT_CAMERA, *view.AXIS_VIEWS, view.GATE_MASK,
            *view.FRAME_CHOICES, *view.VIEW_GUIDES, *view.FILM_FITS,
        },
        'pane.shading': {
            view.PREVIEW_MATERIAL, view.DEFAULT_MATERIAL, view.TEXTURES, view.XRAY_COMPONENTS,
            view.XRAY_JOINTS, view.CYCLE_RIG, view.BOUNDS, view.FLAT_MESH, *view.SELECTION_LABELS,
            view.FOG, view.DEPTH_OF_FIELD,
        },
        'pane.lighting': {
            view.SCENE_WORLD, view.TWO_SIDED, view.SCENE_LIGHTS, view.NO_SCENE_LIGHTS,
            view.SELECTED_LIGHTS, 'view.default_lighting', 'view.flat_lighting', 'view.shadows',
        },
        'pane.show': {
            view.VIEWPORT_HUD, view.ISOLATION_PREVIOUS, *view.AUTO_LOAD,
            *view.playblast_display.ROWS, 'display.isolate',
            *(key for key, _ in common.ISOLATE_ACTIONS.values()),
            *(key for _, key, _, _ in common.VIEWPORT_SETTINGS.values()),
            *('display.viewport_' + name.lower() for name in common.VIEWPORT_FILTERS),
        },
        'pane.panels': set(view.CAMERA_SEARCH),
        'pane.renderer': set(),
    }
    # Only enable these if the caller supplies the corresponding shelf backend
    # (including hotbox shading_block for the three original M3 switches).
    bound = set()
    for root, keys in (
            ('pane.view', {'view.frame_all', 'view.focus_selected'}),
            ('pane.shading', {'view.shaded', 'view.wireframe', 'display.wire_overlay',
                              'display.xray', 'display.backface_culling'}),
            ('pane.renderer', {renderer.MENU})):
        enabled = keys.intersection(extra)
        allowed[root].update(enabled)
        bound.update(enabled)
    return allowed, bound


def _static_rows(view, catalog, roots):
    """Read only direct children of actual list menus, never a command's children."""
    pane = next(group for group in catalog if group['id'] == 'pane')
    owners = {}
    authored = {}

    def visit(menu, root):
        parent = menu['id']
        if menu['kind'] != 'menu' or menu.get('presentation') != 'list':
            return
        owners[parent] = root
        for node in menu['children']:
            row = node['id']
            authored[row] = (parent, node['kind'])
            if node['kind'] == 'menu':
                yield from visit(node, root)
            elif (node['kind'] == 'command' and node['enabled'] and
                  node['command'] in roots[root] and not row.endswith('.options') and
                  'value' not in node):
                yield parent, row, node['command'], node['label'], node['reason']

    for menu in pane['children']:
        if menu['id'] in roots:
            yield from visit(menu, menu['id'])

    # Fixed insertions made by viewport_actions.insert_lists. Never instantiate
    # the live menu here: its contents depend on the user's objects and layout.
    for key in (*view._EXTRA_ROWS, view.VIEW_CLIP, *view.CAMERA_SEARCH, *view.playblast_display.ROWS):
        row, parent = view.VIEW_CONTROL_ROWS[key]
        root = owners.get(parent)
        if (root and key in roots[root] and
                (row not in authored or authored[row] == (parent, 'disabled'))):
            _, path, reason = view.COMMANDS[key]
            yield parent, row, key, path[-1], reason

    parent = 'maya.pane.view.camera_settings'
    for key in (*view.FRAME_CHOICES, *view.FILM_FITS, *view.VIEW_GUIDES):
        row = view.CAMERA_ROWS[key]
        if owners.get(parent) == 'pane.view' and authored.get(row) == (parent, 'disabled'):
            _, path, reason = view.COMMANDS[key]
            yield parent, row, key, path[-1], reason


def build(commands, extra=frozenset()):
    """Return row -> (direct owner, shelf key, command) and new shelf nodes.

    The input is the existing shelf command map. Do not mutate it or import
    the UI module while its allowlist is being constructed.
    """
    from . import hotbox_catalog, modeling_common, viewport_actions as view
    from .hotbox_runtime import SUPPORTED_COMMANDS
    from .modeling_registry import SPECS

    roots, extra = _roots(view, modeling_common, pane_renderer, frozenset(extra))
    existing = {}
    for key, node in commands.items():
        # Application rows are projections of existing actions. Considering them
        # here would rename persisted pane keys whenever a menu gains a link.
        if key.startswith('#application.'):
            continue
        if (node.get('kind') == 'command' and node.get('command') and
                key == '#' + node.get('id', '') and not key.endswith('.options') and
                not node.get('kwargs') and not node.get('properties') and 'value' not in node):
            existing.setdefault(node['command'], []).append(key)

    rows, additions = {}, {}
    for parent, row, command, label, reason in _static_rows(view, hotbox_catalog._DEFAULT_CATALOG, roots):
        if (command not in SUPPORTED_COMMANDS or command.endswith('.options') or
                (command not in view.COMMANDS and command not in SPECS and command not in extra)):
            continue
        # Match identifiers, never captions. Avoid choosing between different
        # menu aliases merely because they happen to have the same command.
        # The view-bound dispatch must not change an existing menubar action.
        candidates = () if command in extra else existing.get(command, ())
        if '#' + row in candidates:
            key = '#' + row
        elif len(candidates) == 1:
            key = candidates[0]
        else:
            identifier = 'axismeld.pane_shelf.' + command
            key = '#' + identifier
            if key in commands and key not in candidates:
                continue
            if key not in commands:
                kind = 'pane_shelf' if command in extra else 'command'
                additions.setdefault(key, dict(id=identifier, kind=kind, label=label,
                                               command=command, reason=reason, children=[],
                                               origin='maya'))
        rows[row] = (parent, key, command)
    return rows, additions
