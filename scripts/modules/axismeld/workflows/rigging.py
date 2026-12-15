# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Rigging contributions to the Maya workspace. No bpy or registration side effects."""

MENU_SET = ('RIGGING', 'Rigging', '绑定', 'Show Skeleton, Skin, Constrain and Control in the 3D View')

ROOTS = (
    'menubar.rigging.skeleton',
    'menubar.rigging.skin',
    'modeling.deform',
    'menubar.rigging.constrain',
    'menubar.rigging.control',
    'menubar.rigging.bifrost_rigging',
)

SHELVES = {
    60: ('Rigging', '绑定', 'bone empty | @DRIVERS'),
}

PRIMITIVES = {
    'bone': ('Armature', '骨架', 'ARMATURE_DATA', 'object.armature_add'),
    'empty': ('Empty', '空物体', 'EMPTY_DATA', 'object.empty_add'),
}

CREATES = {
    60: ('armature', 'Armature', 'armature_add', {}, 'Rigging', 'OUTLINER_OB_ARMATURE', ''),
}
