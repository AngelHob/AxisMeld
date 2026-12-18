# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV bindings. Leave existing items, keymaps and key configuration files intact."""
import bpy
from bpy.props import StringProperty
from bpy.types import Operator

from axismeld.commands import PRESET_NAME
from axismeld.workflows import uv
from . import buttons, can_edit, display, translate as t

_items = []


def enabled(context):
    wm = context.window_manager
    return (context.region and context.region.type == 'WINDOW' and
            wm.keyconfigs.active and wm.keyconfigs.active.name == PRESET_NAME and
            wm.axismeld_uv_fields.use_shortcuts and can_edit(context))


def reserved(context, event, held='NONE'):
    # Add-on items are prepended by Blender. Yield to explicit custom shortcuts.
    configs = context.window_manager.keyconfigs
    name = 'Frames' if event.type == 'SPACE' else 'UV Editor'
    for config in (configs.user, configs.addon):
        km = config.keymaps.get(name) if config else None
        if not km:
            continue
        for item in km.keymap_items:
            if (not item.active or item.idname in {'axismeld.uv_shortcut', 'axismeld.uv_marking'} or
                    item.type != event.type or item.value not in {'ANY', 'PRESS', 'CLICK', 'CLICK_DRAG'} or
                    item.key_modifier not in {'NONE', held}):
                continue
            if not item.any and any(getattr(item, k) not in {-1, getattr(event, k)}
                                    for k in ('shift', 'ctrl', 'alt', 'oskey')):
                continue
            if config == configs.addon or item.is_user_defined or item.is_user_modified:
                return True
    return False


def run(context, key, *, direct=False, value=0):
    if key.startswith('/'):
        return bpy.ops.wm.call_menu(name='IMAGE_MT_axismeld_uv_' + key[1:])
    name, args = buttons.route(key, value)
    domain, method = name.split('.')
    op = getattr(getattr(bpy.ops, domain), method)
    if not op.poll():
        return {'CANCELLED'}
    invoke = key in buttons.INVOKE and not direct
    # Outside a button press, bpy.ops nested calls suppress undo unless explicitly
    # requested. Let the underlying operator (never this adapter) own the step.
    return op('INVOKE_REGION_WIN' if invoke else 'EXEC_REGION_WIN', True, **args)


class AXISMELD_OT_uv_shortcut(Operator):
    bl_idname = 'axismeld.uv_shortcut'
    bl_label = 'UV Toolkit'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}
    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(enabled(context))

    @classmethod
    def description(cls, context, properties):
        entry = uv.EDITOR_ACTIONS.get(properties.action) or uv.TOOLKIT_ACTIONS.get(properties.action)
        return t(context, *entry[:2]) if entry else ''

    def invoke(self, context, event):
        if reserved(context, event) or self.action not in {key for _, _, key in uv.SHORTCUTS}:
            return {'PASS_THROUGH'}
        if self.action in {'checker_more', 'checker_less'} and not display.state(context).get('checker'):
            return {'PASS_THROUGH'}
        return run(context, self.action, direct=True)


def register():
    addon = bpy.context.window_manager.keyconfigs.addon
    if not addon or _items:
        return
    km = addon.keymaps.new(name='UV Editor', space_type='EMPTY', region_type='WINDOW')
    for key, mods, action in uv.SHORTCUTS:
        item = km.keymap_items.new(AXISMELD_OT_uv_shortcut.bl_idname, key, 'PRESS',
                                   ctrl='C' in mods, shift='S' in mods)
        _items.append((km, item))
        item.properties.action = action
    for key, mods, held, root in uv.MARKING_KEYS:
        # The image region runs Frames before UV Editor. Add a polled Space
        # binding there, never remove or edit the native playback shortcut.
        target = addon.keymaps.new(name='Frames') if key == 'SPACE' else km
        item = target.keymap_items.new('axismeld.uv_marking', held if held != 'NONE' else key, 'PRESS',
                                       ctrl='C' in mods, shift='S' in mods)
        _items.append((target, item))
        item.properties.root = root


def clear():
    while _items:
        km, item = _items.pop()
        try:
            km.keymap_items.remove(item)
        except ReferenceError:
            pass
