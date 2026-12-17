# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Graph Editor transform searches using the existing per-editor display-name filter."""

AXES = {'location': 'XYZ', 'rotation_euler': 'XYZ', 'rotation_quaternion': 'WXYZ', 'scale': 'XYZ'}


def search(sheet):
    return sheet.filter_fcurve_name, sheet.use_filter_invert, sheet.use_multi_word_filter


def _write(sheet, values):
    sheet.filter_fcurve_name, sheet.use_filter_invert, sheet.use_multi_word_filter = values


def matches(curve, prop, axis):
    path = curve.data_path
    return ((path == prop or (path.startswith('pose.bones["') and path.endswith('"].' + prop))) and
            (not axis or curve.array_index == AXES[prop].index(axis)))


def apply(sheet, prop, axis, label, visible, frame):
    """Try a native search and frame its results. Roll back even if the operator raises."""
    if prop not in AXES or (axis and (len(axis) != 1 or axis not in AXES[prop])):
        return False
    previous = search(sheet)
    success = False
    try:
        _write(sheet, ((axis + ' ' if axis else '') + label, False, False))
        curves = visible()
        # The editor uses substring matching. A bone name can match an unrelated
        # attribute, so validate the actual filtered RNA paths before framing.
        if curves and all(matches(fc, prop, axis) for fc in curves):
            success = frame()
        return success
    finally:
        if not success:
            _write(sheet, previous)


def restore(sheet, saved, visible, frame):
    _write(sheet, saved)
    # Empty searches are valid user state. Do not frame Blender's fallback bounds.
    if visible():
        frame()
