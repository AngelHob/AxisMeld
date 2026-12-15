# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Animation contributions to the Maya workspace. No bpy or registration side effects."""

MENU_SET = ('ANIMATION', 'Animation', '动画', 'Show Key, Playback, Audio and Visualize in the 3D View')

ROOTS = (
    'menubar.animation.key',
    'menubar.animation.playback',
    'menubar.animation.audio',
    'menubar.animation.visualize',
    'modeling.deform',
    'menubar.rigging.constrain',
    'menubar.mash',
)

SHELVES = {
    70: ('Animation', '动画', 'key | @TIMELINE @GRAPH_EDITOR @DOPESHEET_EDITOR @NLA_EDITOR'),
}

PRIMITIVES = {
    'key': ('Set Key', '设置关键帧', 'KEY_HLT', 'anim.keyframe_insert'),
}

CREATES = {
    100: ('speaker', 'Speaker', 'speaker_add', {}, 'Audio', 'OUTLINER_OB_SPEAKER', ''),
}

EDITORS = {
    50: ('graph', 'Graph Editor', 'GRAPH_EDITOR', None, 'GRAPH'),
    60: ('dopesheet', 'Dope Sheet', 'DOPESHEET_EDITOR', None, 'ACTION'),
    70: ('nla', 'Nonlinear Animation', 'NLA_EDITOR', None, 'NLA'),
}

NATIVE_MENUS = {
    'menubar.animation.key': ({'POSE', 'OBJECT'}, 'VIEW3D_MT_object_animation', 'Animation (Blender)', 'ANIM_DATA'),
    'menubar.animation.visualize': ({'POSE'}, 'VIEW3D_MT_pose_motion', 'Motion Paths (Blender)', 'CURVE_PATH'),
}
