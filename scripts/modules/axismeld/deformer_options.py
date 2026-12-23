# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Deform option rows. No bpy dependency."""

from .modeling_schema import op


# Existing body suffix, Maya row suffix and RTC, native label, Chinese dialog title.
KINDS = {
    'BEND': ('bend', 'nonlinear.bend', 'Bend', 'Bend', '弯曲'),
    'TWIST': ('twist', 'nonlinear.twist', 'Twist', 'Twist', '扭转'),
    'TAPER': ('taper', 'nonlinear.flare', 'Flare', 'Linear Taper', '线性收尖'),
    'STRETCH': ('stretch', 'nonlinear.squash', 'Squash', 'Stretch', '拉伸'),
    'WAVE': ('wave', 'nonlinear.wave', 'Wave', 'Static XY Wave', '静态 XY 波浪'),
    'LATTICE': ('lattice', 'lattice', 'CreateLattice', 'Enclosing Lattice', '包围晶格'),
    'SHRINKWRAP': ('shrinkwrap', 'shrinkwrap', 'CreateShrinkWrap', 'Shrinkwrap', '缩裹'),
    'CURVE': ('curve', 'wire', 'WireTool', 'Curve Deform', '曲线变形'),
    'SURFACE_DEFORM': ('surface_bind', 'wrap', 'CreateWrap', 'Surface Deform', '表面变形'),
    'MESH_DEFORM': ('mesh_bind', 'proximity_wrap', 'ProximityWrap', 'Mesh Deform Cage', '网格变形笼'),
    'CORRECTIVE_SMOOTH': ('corrective_smooth', 'delta_mush', 'DeltaMush', 'Corrective Smooth', '校正平滑'),
    'DISPLACE': ('displace', 'texture', 'CreateTextureDeformer', 'Clouds Displace', '云纹理置换'),
}
OPTIONS = {
    'deform.' + key + '.options': ('deform.' + key, 'maya.modeling.deform.' + row, rtc)
    for key, row, rtc, _label, _zh in KINDS.values()
}
SINE_OPTION = ('deform.wave', 'maya.modeling.deform.nonlinear.sine', 'Sine')
SPECS = tuple(
    op('deform.' + key + '.options', label + ' Options', 'Deform', 'object.axismeld_m3_deform',
       kwargs={'kind': kind, 'show_options': True}, requires='mesh', invoke=True, replayable=False,
       section=('Targets and Binding',) if kind in {
           'CURVE', 'LATTICE', 'SHRINKWRAP', 'MESH_DEFORM', 'SURFACE_DEFORM'} else ('Nonlinear and Smooth',),
       maya=('WaveOptions', 'SineOptions') if kind == 'WAVE' else (rtc + 'Options',),
       difference='Configure the native ' + label + ' modifier before creation on the active mesh.',
       source='scripts/modules/axismeld/modeling_shapes_ops.py')
    for kind, (key, _row, rtc, label, _zh) in KINDS.items()
)
