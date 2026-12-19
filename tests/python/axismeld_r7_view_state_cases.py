# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Navigation history must not share bits with editable point visibility."""


def _state(api):
    area, _ = api['loc']()
    space = area.spaces.active
    props = ('axismeld_view_history', 'axismeld_surface_cvs', 'axismeld_lattice_points',
             'axismeld_transform_center', 'axismeld_viewport_hud')

    def read():
        return tuple(getattr(space, name) for name in props)

    original = read()
    assert original[:3] == (True, True, True) and original[4] is True
    expected = list(original)
    try:
        for i in (0, 2, 0, 1, 4, 3, 4, 0, 2, 1, 3, 0):
            expected[i] = not expected[i]
            setattr(space, props[i], expected[i])
            assert read() == tuple(expected), (props[i], read(), expected)
            area.tag_redraw()
            yield from api['wait'](4)
            assert read() == tuple(expected), ('redraw', props[i], read(), expected)
        assert read() == original
    finally:
        for name, value in zip(props, original):
            setattr(space, name, value)


def cases():
    return [('view_state', _state)]
