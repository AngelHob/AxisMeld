# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Small draw helpers used only by UV viewport callbacks."""


def draw(kind, coords, color):
    if not coords:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader

    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    batch = batch_for_shader(shader, kind, {'pos': coords})
    blend = gpu.state.blend_get()
    try:
        gpu.state.blend_set('ALPHA')
        shader.bind()
        shader.uniform_float('color', color)
        batch.draw(shader)
    finally:
        gpu.state.blend_set(blend)


def square(center, radius):
    x, y = center
    a, b = (x - radius, y - radius), (x + radius, y - radius)
    c, d = (x + radius, y + radius), (x - radius, y + radius)
    return a, b, c, c, d, a
