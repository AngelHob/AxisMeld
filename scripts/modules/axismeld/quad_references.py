# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve the current view's ordered Quad Draw sources without changing selection."""


def search_choices(objects):
    """Use the visible name for local meshes, and retain all linked namesakes."""
    choices = {}
    linked = []
    for obj in objects:
        key = (obj.session_uid, obj.data.session_uid)
        if obj.library:
            linked.append((obj.name_full, key))
        else:
            choices[obj.name] = key
    for label, key in linked:
        # A local object may itself be named like an ID from a library.
        while label in choices:
            label = f'{label} [{key[0]}]'
        choices[label] = key
    return choices


def resolve(context, *, validate=False, evaluate=False):
    """Return (references, graph). Empty means grid, None means a broken registration.

    Never skip an unavailable foreground object. Doing so could put the next
    vertex on another part or silently switch the stroke to the world grid.
    """
    view = context.space_data
    count = getattr(view, 'axismeld_quad_reference_count', None)
    size = count() if count is not None else 0
    read = getattr(view, 'axismeld_quad_reference', None)
    if not size:
        if read is not None:
            if not view.axismeld_quad_reference_active():
                return (), None
        elif not hasattr(view, 'axismeld_live_reference'):
            return (), None

    graph = context.evaluated_depsgraph_get() if validate or evaluate else None
    if size:
        if count() != size:
            return None, graph
        objects = tuple(view.axismeld_quad_reference_at(i, validate=validate) for i in range(size))
        if not (validate or evaluate or all(objects)):
            # Polling a menu after a layer reorder may encounter stale base indices.
            # Let the cheap listing relocate them once. Hover never scans the layer.
            refresh = getattr(view, 'axismeld_quad_references', None)
            if refresh is not None:
                refresh(validate=False)
                if count() != size:
                    return None, graph
                objects = tuple(view.axismeld_quad_reference_at(i, validate=False) for i in range(size))
    elif read is not None:
        objects = (read(validate=validate),)
    else:
        # Pre-Quad-Draw builds exposed only the live move target.
        live = view.axismeld_live_reference()
        if live is None:
            return (), graph
        if evaluate and view.axismeld_live_object() != live:
            return None, graph
        objects = (live,)
    return (objects if all(objects) else None), graph
