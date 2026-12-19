# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One set of native time actions for the timeline and Maya modeling viewports."""

# Command, Maya name, timeline action, shortcut, Alt, Shift, English caption.
BINDINGS = (
    ('time.prev_key', 'PreviousKey', 'PREV_KEY', 'COMMA', False, False, 'Previous Keyframe'),
    ('time.next_key', 'NextKey', 'NEXT_KEY', 'PERIOD', False, False, 'Next Keyframe'),
    ('time.prev_frame', 'PreviousFrame', 'PREV_FRAME', 'COMMA', True, False, 'Previous Frame'),
    ('time.next_frame', 'NextFrame', 'NEXT_FRAME', 'PERIOD', True, False, 'Next Frame'),
    ('time.play_pause', 'PlaybackToggle', 'PLAY', 'V', True, False, 'Play or Pause'),
    ('time.start', 'GoToMinFrame', 'START', 'V', True, True, 'Jump to Playback Start'),
)
ACTIONS = {rule[0]: rule[2] for rule in BINDINGS}
PIES = {
    'view.orientations_pie': ('VIEW3D_MT_orientations_pie', 'Transform Orientation Pie', 'ORIENTATION_GLOBAL'),
    'view.pivot_pie': ('VIEW3D_MT_pivot_pie', 'Pivot Point Pie', 'PIVOT_MEDIAN'),
}
REPEAT = frozenset(key for key, action in ACTIONS.items() if action not in {'START', 'PLAY'})
HINT = 'Use the current scene and playback range in the Maya viewport.'


def _native(context, action):
    from bpy import ops
    screen = ops.screen
    if action == 'PLAY':
        return (screen.animation_pause if context.screen.is_animation_playing else screen.animation_play), {}
    if action == 'START':
        return screen.frame_jump, {'end': False}
    if action in {'PREV_KEY', 'NEXT_KEY'}:
        return screen.keyframe_jump, {'next': action == 'NEXT_KEY'}
    if action in {'PREV_FRAME', 'NEXT_FRAME'}:
        return screen.frame_offset, {'delta': 1 if action == 'NEXT_FRAME' else -1}
    return None, {}


def run_action(context, action):
    operator, parameters = _native(context, action)
    return operator(**parameters) if operator and operator.poll() else {'CANCELLED'}


def available(context, key):
    if key in PIES:
        import bpy
        if hasattr(bpy.types, PIES[key][0]) and bpy.ops.wm.call_menu_pie.poll():
            return True, ''
        return False, 'Native operation is unavailable'
    operator, _ = _native(context, ACTIONS.get(key))
    if operator and not context.window_manager.is_interface_locked and operator.poll():
        return True, ''
    return False, 'Time navigation is unavailable here'


def run(context, key):
    if key in PIES:
        import bpy
        result = bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', False, name=PIES[key][0])
        return {'FINISHED'} if 'INTERFACE' in result else result
    return run_action(context, ACTIONS.get(key))
