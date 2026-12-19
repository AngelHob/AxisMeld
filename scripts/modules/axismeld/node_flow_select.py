# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Extend selection along physical links in the current node editor's edit tree."""

_TREES = ('ShaderNodeTree', 'GeometryNodeTree', 'CompositorNodeTree')
_ACTIONS = ('UPSTREAM', 'DOWNSTREAM', 'BOTH')
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _tree(context, action):
    if action not in _ACTIONS:
        return None
    area, space = context.area, context.space_data
    if (not area or area.type != 'NODE_EDITOR' or not space or space != area.spaces.active or
            not context.region or context.region.type not in {'WINDOW', 'HEADER'}):
        return None
    tree = space.edit_tree
    if (not tree or tree.bl_idname not in _TREES or tree.bl_idname != space.tree_type or
            not tree.is_editable):
        return None
    return tree


def _seeds(tree):
    return (node for node in tree.nodes if node.select and node.bl_idname != 'NodeFrame')


def available(context, action):
    try:
        tree = _tree(context, action)
        return tree is not None and any(_seeds(tree))
    except _ERRORS:
        return False


def _reachable(seeds, links):
    seen = set(seeds)
    pending = list(seeds)
    while pending:
        for node in links.get(pending.pop(), ()):
            if node not in seen:
                seen.add(node)
                pending.append(node)
    return seen


def _additions(tree, seeds, action):
    upstream, downstream = {}, {}
    for link in tree.links:
        # Match Select Linked From/To: physical links, including muted ones,
        # between available sockets. Do not follow frame parents or group trees.
        source, dest = link.from_node, link.to_node
        output, input_socket = link.from_socket, link.to_socket
        if (not source or not dest or not output or not input_socket or
                output.is_unavailable or input_socket.is_unavailable):
            continue
        if action != 'DOWNSTREAM':
            upstream.setdefault(dest, []).append(source)
        if action != 'UPSTREAM':
            downstream.setdefault(source, []).append(dest)

    # Never use newly selected nodes as roots for the other direction.
    result = set()
    if upstream:
        result.update(_reachable(seeds, upstream))
    if downstream:
        result.update(_reachable(seeds, downstream))
    return result.difference(seeds)


def run(context, action):
    changed = []
    try:
        tree = _tree(context, action)
        if tree is None:
            return {'CANCELLED'}
        seeds = tuple(_seeds(tree))
        if not seeds:
            return {'CANCELLED'}
        additions = _additions(tree, seeds, action)
        if not additions or any(node.is_property_readonly('select') for node in additions):
            return {'CANCELLED'}
        for node in additions:
            changed.append(node)
            node.select = True
        return {'FINISHED'}
    except _ERRORS:
        incomplete = False
        for node in reversed(changed):
            try:
                if node.select:
                    # NodeSocket.select is read-only. Deselecting its parent would clear it.
                    if any(socket.select for group in (node.inputs, node.outputs) for socket in group):
                        incomplete = True
                    else:
                        node.select = False
            except _ERRORS:
                incomplete = True
        # Preserve the caller's undo step if native data disappeared mid-write.
        return {'FINISHED'} if incomplete else {'CANCELLED'}
