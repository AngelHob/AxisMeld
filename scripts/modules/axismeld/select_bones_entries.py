# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Common menu entries for native bone selection and name display."""
from .modeling_schema import op


BONES = 'selection.visible_bones'
TARGETS = 'selection.ik_targets'
NAMES = 'display.bone_names'
_SOURCE = 'scripts/modules/axismeld/select_bones.py'

SPECS = (
    op(BONES, 'Visible Bones', 'Select', 'pose.axismeld_select_visible_bones',
       modes=('POSE', 'EDIT_ARMATURE'), section=('All by Type',), maya=('SelectAllJoints',),
       difference='Select visible, selectable bones in Pose Mode or while editing one armature.',
       source=_SOURCE, replayable=False),
    op(TARGETS, 'IK Target Objects', 'Select', 'pose.axismeld_select_ik_targets',
       section=('All by Type',), maya=('SelectAllIKHandles',),
       difference='Select available object targets of active bone IK constraints in this view layer. '
                  'Exclude bone subtargets and pole targets.',
       source=_SOURCE, replayable=False),
    op(NAMES, 'Active Armature Bone Names', 'Display', 'pose.axismeld_toggle_bone_names',
       modes=('OBJECT', 'POSE'), section=('Animation',), maya=('ToggleJointLabels',),
       difference='Toggle names for the entire local single-user armature in all views. '
                  'Saved with the armature. Requires bone and text overlays.',
       source=_SOURCE, replayable=False),
)
