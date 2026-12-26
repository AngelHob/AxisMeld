# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Share identical queries within one bundled CAD sketch preview."""
from functools import wraps


_MISSING = object()


def once_per_preview(cls, name, enabled, stack):
    """Keep only this invocation's result. Clicks and final geometry solve afresh."""
    original = cls._preview

    @wraps(original)
    def preview(tool, context, event):
        state = vars(tool)
        if name in state or not enabled(tool):
            return original(tool, context, event)

        query = getattr(tool, name)
        result = _MISSING

        def current(source, sample, *args, **kwargs):
            nonlocal result
            # Only the two argument preview call is identical. An explicit
            # final flag or any extra parameter must reach the real solver.
            if source is not context or sample is not event or args or kwargs:
                return query(source, sample, *args, **kwargs)
            if result is _MISSING:
                result = query(source, sample)
            return result

        state[name] = current
        try:
            return original(tool, context, event)
        finally:
            if state.get(name) is current:
                del state[name]

    stack.callback(setattr, cls, '_preview', original)
    cls._preview = preview


def register(drawshapes, stack):
    # Both the hover marker and the preview request the same sketch point.
    once_per_preview(drawshapes._ShapeTool, '_point', lambda tool: tool._pts, stack)
