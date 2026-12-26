# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reuse the bundled offset arrow between redraw and the next handle lookup."""
from copy import deepcopy
from functools import wraps


def register(surfoffset, stack):
    cls = surfoffset.NPROTO_OT_offset_on_surface
    original = cls.drag_handles

    @wraps(original)
    def handles(tool):
        # drag_setup builds a new target and chains when the input changes.
        # Keep the identities alive to avoid pointer reuse across resets.
        state = vars(tool)
        key = tool._anchor.tobytes(), tool._p()
        last = state.get('_axismeld_offset_arrow')
        if last and last[0] is tool._tg and last[1] is tool._chains and last[2] == key:
            return deepcopy(last[3])
        state.pop('_axismeld_offset_arrow', None)
        result = original(tool)
        # The kernel also returns a provisional handle for an invalid walk.
        if result and 'path' in result[0]:
            state['_axismeld_offset_arrow'] = tool._tg, tool._chains, key, deepcopy(result)
        return result

    stack.callback(setattr, cls, 'drag_handles', original)
    cls.drag_handles = handles
