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
    # Space is evaluated in Frames before UV Editor. Image and Image Generic
    # are later in the chain. Check them too, so this adapter never masks an
    # explicit shortcut defined on a different applicable map.
    names = ('UV Editor', 'Image', 'Image Generic', 'Frames', 'Screen', 'Window')
    for config in (configs.user, configs.addon):
        if not config:
            continue
        for name in names:
            km = config.keymaps.get(name)
            if not km:
                continue
            for item in km.keymap_items:
                if (item.type != event.type or item.idname in {'axismeld.uv_shortcut', 'axismeld.uv_marking'}
                        or item.key_modifier not in {'NONE', held}):
                    continue
                if not item.any and any(getattr(item, k) not in {-1, getattr(event, k)}
                                        for k in ('shift', 'ctrl', 'alt', 'oskey')):
                    continue
                if (config == configs.addon and item.active) or item.is_user_defined or item.is_user_modified:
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
        if self.action == 'slide_vertex':
            tool = context.workspace.tools.from_space_image_mode('UV', create=False)
            mask = buttons.active_mask(context.tool_settings)
            if (not tool or tool.idname not in {'builtin.move', 'builtin.rotate', 'builtin.scale', 'builtin.transform'}
                    or mask not in {'uv', 'vertex', 'edge'}):
                return {'PASS_THROUGH'}
            op = bpy.ops.transform.edge_slide if mask == 'edge' else bpy.ops.transform.vert_slide
            if not op.poll():
                return {'PASS_THROUGH'}
            result = op('INVOKE_REGION_WIN', True, release_confirm=True)
            return {'FINISHED'} if 'RUNNING_MODAL' in result else result
        if self.action in {'checker_more', 'checker_less'} and not display.state(context).get('checker'):
            return {'PASS_THROUGH'}
        return run(context, self.action, direct=self.action != 'context_menu')


def show_reference(context):
    def draw(menu, ctx):
        col = menu.layout.column(align=True)
        col.label(text=t(ctx, 'Default UV Hotkeys', '默认 UV 快捷键'), icon='EVENT_K', translate=False)
        col.separator()
        if not enabled(ctx):
            col.label(text=t(ctx, 'Requires the Maya preset, mesh Edit Mode and the option below',
                             '需启用 Maya 预设、网格编辑模式及下方选项'), icon='INFO', translate=False)
        for key, en, zh in (
                ('Q / W / E / R', 'Select / Move / Rotate / Scale', '选择 / 移动 / 旋转 / 缩放'),
                ('Q/W/E/R + LMB', 'Hold a tool key and click for its menu', '按住工具键再点左键打开工具热盒'),
                ('RMB', 'Components', '切换点、边、面、UV、UV 壳'),
                ('Ctrl + RMB', 'Convert selection', '转换选择，悬停进入下一级'),
                ('Shift + RMB', 'Tools for the current component', '当前组件的常用操作'),
                ('Space', 'UV menus', 'UV 菜单热盒'),
                ('Menu', 'UV context menu', 'UV 上下文菜单'),
                (None, '', ''),
                ('A / F', 'Frame all shells / selection', '框显全部可见壳 / 当前选择'),
                ('[ / ]', 'Undo / redo view change', '撤消 / 重做视图更改'),
                ('4 / 5 / 6 / 7', 'Wire / Shade / Texture / Distortion', '线框 / 着色 / 纹理 / 扭曲'),
                ('Ctrl + ↑ / ↓', 'Finer / coarser checker map', '加密 / 放大棋盘格'),
                (None, '', ''),
                ('Ctrl + Shift + A / I', 'Select all / Invert', '全选 / 反选'),
                ('Ctrl + , / .', 'Shrink / Grow', '收缩 / 扩选'),
                ('Ctrl + Shift + LMB', 'Drag with a transform tool to slide', '使用变换工具拖动，沿边滑动点或边'),
                ('Ctrl + C / V', 'Copy / Paste UVs', '复制 / 粘贴 UV'),
                ('Ctrl + Shift + X', 'Create UV shell', '创建 UV 壳'),
                ('Shift + X / S', 'Cut / Sew', '切割 / 缝合'),
                ('Ctrl + U / L', 'Unfold / Layout', '展开 / 排布')):
            if not key:
                col.separator()
                continue
            row = col.split(factor=.36)
            label = key.replace('LMB', '左键').replace('RMB', '右键').replace('Space', '空格')
            row.label(text=t(ctx, key, label), translate=False)
            row.label(text=t(ctx, en, zh), translate=False)
        col.separator()
        col.prop(ctx.window_manager.axismeld_uv_fields, 'use_shortcuts',
                 text=t(ctx, 'Maya UV Hotkeys and Marking Menus', 'Maya UV 快捷键和热盒'), translate=False)
    context.window_manager.popover(draw, ui_units_x=22)


def register():
    addon = bpy.context.window_manager.keyconfigs.addon
    if not addon or _items:
        return
    km = addon.keymaps.new(name='UV Editor', space_type='EMPTY', region_type='WINDOW')
    for key, mods, action in uv.SHORTCUTS:
        event = 'CLICK_DRAG' if key == 'LEFTMOUSE' else 'PRESS'
        item = km.keymap_items.new(AXISMELD_OT_uv_shortcut.bl_idname, key, event,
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
