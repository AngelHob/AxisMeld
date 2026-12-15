# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""FX contributions to the Maya workspace. No bpy or registration side effects."""

MENU_SET = ('FX', 'FX', '特效', 'Show particles, fluids, fields and solvers in the 3D View')

ROOTS = (
    'menubar.fx.nparticles',
    'menubar.fx.fluids',
    'menubar.fx.ncloth',
    'menubar.fx.nhair',
    'menubar.fx.nconstraint',
    'menubar.fx.ncache',
    'menubar.fx.fields_solvers',
    'menubar.fx.effects',
    'menubar.mash',
)

SHELVES = {
    90: ('FX', '特效', '@GeometryNodeTree @SPREADSHEET @TextureNodeTree'),
}

CREATES = {
    80: ('volume', 'Empty Volume', 'volume_add', {}, 'Volumes', 'OUTLINER_OB_VOLUME', ''),
    110: ('force_field', 'Force Field (Force)', 'effector_add', {'type': 'FORCE'}, 'Force Fields', 'OUTLINER_OB_FORCE_FIELD', ''),
}

EDITORS = {
    30: ('geometry_nodes', 'Geometry Node Editor', 'NODE_EDITOR', 'GeometryNodeTree', 'GEOMETRY_NODES'),
}
