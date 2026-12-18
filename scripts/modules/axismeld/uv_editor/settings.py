# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transient UV tool fields. Nothing here belongs to a mesh, scene or .blend file."""
from bpy.props import BoolProperty, BoolVectorProperty, CollectionProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty
from bpy.types import PropertyGroup

from .checker import size_changed
from .display import dim_changed
from .overlay import redraw


def _choice(name, options, default):
    return EnumProperty(name=name, items=[(key, en, '') for key, en, _ in options],
                        default=default, translation_context='AxisMeldUV')


SYMMETRY = (('OFF', 'Off', '禁用'), ('U', 'U', 'U'), ('V', 'V', 'V'))
LIMIT = (
    ('OFF', 'Off', '禁用'), ('BACK', 'Back-Facing', '背面'), ('FRONT', 'Front-Facing', '前面'),
    ('GEOMETRY', 'Geometry Borders', '几何体边界'), ('BORDER', 'Texture Borders', '纹理边界'),
    ('SHELL', 'UV Shell', 'UV 壳'),
)
MOVE_AXIS = (('OFF', 'Off', '禁用'), ('U', 'U', 'U'), ('V', 'V', 'V'))
MEASURE = (('PIXEL', 'Pixel Distance', '像素距离'), ('UV', 'UV Distance', 'UV 距离'),
           ('WORLD', 'World Distance', '世界距离'), ('U', 'U Distance', 'U 距离'),
           ('V', 'V Distance', 'V 距离'), ('ANGLE', 'Angle Between', '夹角'))
SNAP = (('OFF', 'Off', '禁用'), ('STEP', 'Relative', '相对'), ('ABS', 'Absolute', '绝对'))
AXES = (('BOTH', 'UV', 'UV'), ('U', 'U', 'U'), ('V', 'V', 'V'))
RECT_AXIS = (('AUTO', 'Auto', '自动'), ('U', 'U', 'U'), ('V', 'V', 'V'))
RECT_SPACING = (('LENGTH', 'Length', '按边长'), ('EVEN', 'Even', '等间距'))
TEXT = {('AxisMeldUV', en): zh for group in (SYMMETRY, LIMIT, MEASURE, SNAP, AXES, RECT_AXIS, RECT_SPACING)
        for _, en, zh in group if en != zh}


class AXISMELD_PG_uv_row(PropertyGroup):
    """Index for one line of the virtualized tool list."""


class AXISMELD_PG_uv_fields(PropertyGroup):
    tool_rows: CollectionProperty(type=AXISMELD_PG_uv_row, options={'SKIP_SAVE'})
    tool_index: IntProperty(default=-1)
    object_index: IntProperty(default=-1)
    expanded: BoolVectorProperty(size=12, default=(True,) + (False,) * 10 + (True,))
    use_shortcuts: BoolProperty(default=True)
    symmetry: _choice('Symmetry', SYMMETRY, 'OFF')
    limit: _choice('Selection Constraint', LIMIT, 'OFF')
    axis: _choice('Transform Constraint', MOVE_AXIS, 'OFF')
    custom_pivot: BoolProperty(default=False)
    pivot_region: BoolProperty(default=False)
    pivot: IntProperty(default=4, min=0, max=8)
    region_u: FloatVectorProperty(size=2, default=(0, 1), precision=3)
    region_v: FloatVectorProperty(size=2, default=(0, 1), precision=3)
    move_step: FloatProperty(default=.1, precision=4, min=0)
    absolute: BoolProperty(default=True)
    position: FloatVectorProperty(size=2, precision=4)
    move_snap: _choice('Step Snap', SNAP, 'OFF')
    move_increment: FloatProperty(default=.1, min=.00001, precision=4)
    keep_spacing: BoolProperty(default=True)
    angle: FloatProperty(default=90, precision=3, soft_min=0, soft_max=360)
    angle_snap: _choice('Step Snap', SNAP, 'OFF')
    angle_increment: FloatProperty(default=15, min=.001)
    scale: FloatProperty(default=2, soft_min=-10, soft_max=10, precision=4)
    scale_snap: _choice('Step Snap', SNAP, 'OFF')
    scale_increment: FloatProperty(default=1, min=.001, precision=4)
    prevent_negative: BoolProperty(default=True)
    texture_size: IntProperty(default=512, min=16, max=65536)
    density: FloatProperty(default=32, min=.0001, precision=4)
    surface_radius: IntProperty(default=72, min=4, max=256)
    surface_strength: FloatProperty(default=1., min=.01, max=1., subtype='FACTOR')
    edge_radius: IntProperty(default=10, min=2, max=36)
    checker_size: IntProperty(default=16, min=2, max=256, update=size_changed)
    project_angle: FloatProperty(default=66, min=1, max=89, precision=1)
    project_margin: FloatProperty(default=.001, precision=5, min=0, max=.5)
    project_scale: BoolProperty(default=True)
    project_aspect: BoolProperty(default=True)
    project_clip: BoolProperty(default=False)
    project_turn: BoolProperty(default=False)
    merge_threshold: FloatProperty(default=.0001, min=.000001, max=1, precision=6)
    show_uv_seams: BoolProperty(default=True, update=redraw)
    seam_angle: FloatProperty(default=60, min=0, max=180, precision=1)
    cut_gap: FloatProperty(default=.00001, min=.000001, max=.1, precision=6)
    tolerance: FloatProperty(default=30, min=0, max=90)
    rect_axis: _choice('Long Side', RECT_AXIS, 'AUTO')
    rect_corners: BoolProperty(default=False)
    rect_spacing: _choice('Spacing', RECT_SPACING, 'LENGTH')
    straight_axis: _choice('Straighten', AXES, 'BOTH')
    normalize_axis: _choice('Normalize', AXES, 'BOTH')
    fill_square: BoolProperty(default=False)
    grid_steps: IntProperty(default=10, min=1, max=65536)
    match_distance: FloatProperty(default=.01, precision=5, min=.000001, max=1)
    snap_u: FloatVectorProperty(size=2, default=(0, 1), precision=3)
    snap_v: FloatVectorProperty(size=2, default=(0, 1), precision=3)
    gap: FloatProperty(default=0, precision=4)
    measure_mode: _choice('Measure', MEASURE, 'PIXEL')
    select_id: IntProperty(name='Select ID', default=1, min=1, max=32766)
    assign_id: IntProperty(name='Set ID', default=1, min=1, max=32766)
    clear_mat_selection: BoolProperty(default=True)
    auto_load: BoolProperty(default=False)
    distance: FloatProperty(default=0, precision=4)
    image_dim: FloatProperty(default=.5, min=0, max=1, subtype='FACTOR', update=dim_changed)
