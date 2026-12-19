# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later

"""Set a display level on selected nodes. The caller owns operator undo."""

from itertools import chain


_TREES = {'ShaderNodeTree', 'GeometryNodeTree', 'CompositorNodeTree'}
_SKIP = {'NodeFrame', 'NodeReroute', 'NodeUndefined'}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _editable(data):
    return (data is not None and data.is_editable and not data.is_evaluated and
            data.library is None and data.override_library is None)


def _nodes(context, action):
    if action not in {'COLLAPSE', 'CONNECTED', 'ALL'}:
        return
    area = context.area
    space = context.space_data
    if (not area or area.type != 'NODE_EDITOR' or not space or area.spaces.active != space or
            context.window_manager.is_interface_locked):
        return
    tree = space.edit_tree
    if (not _editable(tree) or tree.bl_idname not in _TREES or
            (tree.is_embedded_data and not _editable(space.id))):
        return
    for node in tree.nodes:
        if node.select and node.bl_idname not in _SKIP and not node.is_property_readonly("hide"):
            yield node


def available(context, action):
    try:
        return next(_nodes(context, action), None) is not None
    except _ERRORS:
        return False


def _changes(context, action):
    collapse = action == 'COLLAPSE'
    connected = action == 'CONNECTED'
    for node in _nodes(context, action):
        if node.hide != collapse:
            yield node, node.hide, False
        if collapse:
            continue
        for socket in chain(node.inputs, node.outputs):
            # Linked sockets are protected by RNA. Virtual sockets add new interfaces.
            if (socket.hide != connected and socket.enabled and
                    socket.bl_idname != 'NodeSocketVirtual' and not socket.is_linked and
                    not socket.is_property_readonly("hide")):
                yield socket, socket.hide, socket.select


def run(context, action):
    applied = []
    try:
        changes = tuple(_changes(context, action))
        for item, previous, socket_selected in changes:
            applied.append((item, previous, socket_selected))
            item.hide = not previous
            if item.hide == previous:
                raise RuntimeError("Node display state was not applied")
    except _ERRORS:
        # RNA clears the read-only socket selection bit when hiding an unused socket.
        # Keep the outer operator's undo step if a rollback cannot restore everything.
        incomplete = False
        for item, previous, socket_selected in reversed(applied):
            try:
                if item.hide != previous:
                    item.hide = previous
                incomplete |= item.hide != previous or (socket_selected and not item.select)
            except _ERRORS:
                incomplete = True
        return {'FINISHED'} if incomplete else {'CANCELLED'}
    return {'FINISHED'} if applied else {'CANCELLED'}
