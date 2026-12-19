# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Share object selection between the channel navigator and the object relationship browser."""


def select_peer(ctx, active, peer, selectable, *, extend=False, require_active=True):
    layer = ctx.view_layer
    selected = set(ctx.selected_objects)
    if ((require_active and active not in selected) or peer not in selectable or
            (not extend and not selected.issubset(selectable))):
        return False
    touched = []
    try:
        for obj in ((peer,) if extend else (peer, *(selected - {peer}))):
            touched.append(obj)
            obj.select_set(obj == peer, view_layer=layer)
            if obj.select_get(view_layer=layer) != (obj == peer):
                raise RuntimeError
        layer.objects.active = peer
        if layer.objects.active != peer:
            raise RuntimeError
    except (RuntimeError, ReferenceError, TypeError):
        for obj in reversed(touched):
            try:
                obj.select_set(obj in selected, view_layer=layer)
            except (RuntimeError, ReferenceError, TypeError):
                continue
        try:
            layer.objects.active = active
        except (RuntimeError, ReferenceError, TypeError):
            pass
        return False
    return True
