# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selection-sensitive Maya Shift-RMB for legacy Bezier curves."""

ANCHOR = 'context.bezier_anchor'
HANDLE = 'context.bezier_handle'
MENU = 'context.bezier_menu'
ROOTS = frozenset({ANCHOR, HANDLE, MENU})
_SLOTS = {
    ANCHOR: (('auto', 'N', 'Bezier (Automatic)'), ('free', 'W', 'Bezier Corner (Free)'),
             ('vector', 'E', 'Corner (Vector)')),
    HANDLE: (('aligned', 'N', 'Smooth (Aligned)'), ('free', 'S', 'Broken (Free)'),
             ('lock', 'W', 'Lock Equal Lengths'), ('unlock', 'E', 'Unlock Lengths')),
}
_SLOTS[MENU] = (('title', None, 'Tangent Options'), ('sep', None, '')) + tuple(
    (key, None, label) for key, _, label in _SLOTS[HANDLE])
_ACTIONS = {
    'auto': 'curve.handle_auto', 'free': 'curve.handle_free', 'vector': 'curve.handle_vector',
    'aligned': 'curve.handle_aligned', 'lock': 'curve.lock_anchor_tangents',
    'unlock': 'curve.unlock_anchor_tangents',
}
# Keep tangent states separate from the anchor presets, even when both use FREE_ALIGN.
_ANCHOR_LABELS = {key: label for key, _, label in _SLOTS[ANCHOR]}
_TANGENT_LABELS = {key: label for key, _, label in _SLOTS[HANDLE]}
MENU_LABELS = {
    'BezierPresetBezier': _ANCHOR_LABELS['auto'],
    'BezierPresetBezierCorner': _ANCHOR_LABELS['free'],
    'BezierPresetCorner': _ANCHOR_LABELS['vector'],
    'BezierSetAnchorSmooth': _TANGENT_LABELS['aligned'],
    'BezierSetAnchorBroken': _TANGENT_LABELS['free'],
    'BezierSetAnchorEven': _TANGENT_LABELS['lock'],
    'BezierSetAnchorUneven': _TANGENT_LABELS['unlock'],
}
COMMANDS = frozenset('bezier.' + key for key in _ACTIONS)
_ROWS = {parent + '.' + key: (parent, key, direction)
         for parent, entries in _SLOTS.items() for key, direction, _ in entries}


def valid_slot(node, parent, depth):
    identifier = node['id']
    if identifier in ROOTS:
        return (depth == 2 and parent == 'internal' and node['kind'] == 'menu' and
                node.get('presentation') == ('list' if identifier == MENU else 'radial') and
                len(node['children']) == len(_SLOTS[identifier]))
    if parent not in ROOTS:
        return not (identifier.startswith('context.bezier_') or node['command'].startswith('bezier.'))
    slot = _ROWS.get(identifier)
    if (depth != 3 or not slot or slot[0] != parent or node.get('direction') != slot[2] or
            'indicator' in node or node['children']):
        return False
    key = slot[1]
    if key in _ACTIONS:
        return node['kind'] == 'command' and node['command'] == 'bezier.' + key
    return node['kind'] == ('separator' if key == 'sep' else 'disabled')


def selection_root(context):
    """Knots own the preset menu. Hidden handles are never a gesture target."""
    from . import control_hotbox
    if (context.mode != 'EDIT_CURVE' or control_hotbox.domain(context) not in {'CURVE', 'BEZIER'} or
            tuple(context.objects_in_mode) != (context.edit_object,) or
            not context.space_data.overlay.show_overlays):
        return None
    handles = context.space_data.overlay.display_handle != 'NONE'
    knots = tangents = False
    for spline in context.edit_object.data.splines:
        if spline.type != 'BEZIER':
            if any(p.select for p in spline.points):
                return None
            continue
        for p in spline.bezier_points:
            if p.select_control_point:
                if p.hide or spline.hide:
                    return None
                knots = True
            elif handles and (p.select_left_handle or p.select_right_handle):
                if p.hide or spline.hide:
                    return None
                tangents = True
    return ANCHOR if knots else HANDLE if tangents else None


def _row(context, parent, key, direction, label):
    from .hotbox_catalog import _node
    from . import modeling_adapter
    identifier = parent + '.' + key
    if key == 'sep':
        return _node(identifier, 'separator', '', enabled=False)
    if key not in _ACTIONS:
        return _node(identifier, 'disabled', label, direction=direction, enabled=False,
                     reason='Blender handle constraints')
    enabled, reason = modeling_adapter.available(context, _ACTIONS[key])
    if key in {'lock', 'unlock'}:
        if enabled:
            from .modeling_registry import SPECS
            reason = SPECS[_ACTIONS[key]].difference
        elif reason == 'Native operation requires a valid target or selection':
            reason = ('Select an interior or cyclic anchor with two free or two aligned handles on one local static curve'
                      if key == 'lock' else 'Select an anchor or handle with an equal-length lock')
    elif enabled:
        reason = ''
    return _node(identifier, 'command', label, command='bezier.' + key, direction=direction,
                 enabled=enabled, reason=reason)


def attach(context, menus, root):
    from .hotbox_catalog import _node
    internal = next(node for node in menus if node['id'] == 'internal')
    for parent in ((ANCHOR, MENU) if root == ANCHOR else (HANDLE,)):
        rows = [_row(context, parent, *entry) for entry in _SLOTS[parent]]
        internal['children'].append(_node(
            parent, 'menu', 'Bezier Anchor' if parent == ANCHOR else 'Tangent Options',
            presentation='list' if parent == MENU else 'radial', children=rows))


def run(context, command, source):
    from . import modeling_adapter
    row = _ROWS.get(source)
    if not row or row[1] not in _ACTIONS or command != 'bezier.' + row[1]:
        return {'CANCELLED'}
    root = selection_root(context)
    if not root or (row[0] != root and not (root == ANCHOR and row[0] == MENU)):
        return {'CANCELLED'}
    return modeling_adapter.run(context, _ACTIONS[row[1]], invoke=False)
