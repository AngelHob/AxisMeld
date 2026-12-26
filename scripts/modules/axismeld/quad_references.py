# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve the current view's ordered Quad Draw sources without changing selection."""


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
