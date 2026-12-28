# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV bindings. Leave existing items, keymaps and key configuration files intact."""
import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator

from axismeld.commands import PRESET_NAME
from axismeld.workflows import uv
from . import buttons, can_edit, display, in_editor, translate as t
from .navigation import FRAME_ACTIONS

_items = []
_paint_timers = {}
_paint_session = object()


def _active_preset(context):
    wm = context.window_manager
    return (context.region and context.region.type == 'WINDOW' and
            wm.keyconfigs.active and wm.keyconfigs.active.name == PRESET_NAME and
            wm.axismeld_uv_fields.use_shortcuts)


def enabled(context, *, owner=None):
    return _active_preset(context) and can_edit(context, owner=owner)


def _object_enabled(context):
    from .geometry import mesh_busy
    return context.mode == 'OBJECT' and _active_preset(context) and in_editor(context) and not mesh_busy(context)


def object_source(context):
    """Validate the object entry and snapshot identities without retaining RNA."""
    configs = context.window_manager.keyconfigs
    if not _object_enabled(context):
        return None
    # The Image binding must follow the user's original UV Editor binding.
    km = configs.user and configs.user.keymaps.get('UV Editor')
    if not km or not any(item.idname == 'uv.axismeld_uv_marking' and
                         item.properties.root == 'components' and item.active and
                         item.type == 'RIGHTMOUSE' and item.value == 'PRESS' and
                         item.key_modifier == 'NONE' and not item.any and
                         not (item.ctrl or item.shift or item.alt or item.oskey)
                         for item in km.keymap_items):
        return None
    active = context.active_object
    selected = context.selected_objects or ()
    if (not active or active.type != 'MESH' or active not in selected or
            not active.select_get() or not bpy.ops.object.mode_set.poll()):
        return None
    targets = []
    for ob in selected:
        if ob.type != 'MESH':
            continue
        mesh = ob.data
        if (ob.mode != 'OBJECT' or not ob.is_editable or not mesh or not mesh.is_editable or
                mesh.is_editmode or not mesh.polygons or not mesh.uv_layers.active):
            return None
        layer = mesh.uv_layers.active
        targets.append((ob.session_uid, mesh.session_uid, mesh.uv_layers.active_index,
                        layer.name, layer.as_pointer()))
    return (active.session_uid, tuple(sorted(ob.session_uid for ob in selected)), tuple(sorted(targets)))


def step_binding(context, key, tool_map=None):
    """Read the merged active map. The tool chord is only needed for a pre-held key."""
    config = context.window_manager.keyconfigs.user
    km = config and config.keymaps.get('UV Editor')
    if not km or not any(item.idname == 'uv.axismeld_uv_hold_step' and item.active and
                         item.type == key and item.value == 'PRESS' and item.key_modifier == 'NONE' and
                         not (item.any or item.alt or item.ctrl or item.shift or item.oskey or item.hyper)
                         for item in km.keymap_items):
        return False
    if not tool_map:
        return True
    km = config.keymaps.get(tool_map)
    return bool(km and any(item.idname == 'uv.axismeld_uv_precision' and item.active and
                           item.type == 'LEFTMOUSE' and item.value == 'CLICK_DRAG' and
                           item.key_modifier == key and item.properties.temporary and
                           not (item.any or item.alt or item.ctrl or item.shift or item.oskey or item.hyper)
                           for item in km.keymap_items))


def reservations(context, event, held='NONE', tool_map=None, *, snap=False):
    """Effective non-default rows that cause a UV handler to yield this chord."""
    from axismeld.keymap import binding_declaration

    configs = context.window_manager.keyconfigs
    if not configs.user:
        return
    # Space is evaluated in Frames before UV Editor. Check later Image maps
    # as well, without reviving a disabled/moved item from the add-on preset.
    names = ('UV Editor', 'Image', 'Image Generic', 'Frames', 'Screen', 'Screen Editing', 'Window',
             tool_map or 'Image Editor Tool: Uv, Select Box')
    if snap:
        names += ('Transform Modal Map',)
    for name in names:
        km = configs.user.keymaps.get(name)
        if not km:
            continue
        declarations = None
        for item in km.keymap_items:
            if not item.active or item.type != event.type or item.key_modifier not in {'NONE', held}:
                continue
            if item.idname == 'uv.axismeld_uv_hold_step' or (not snap and item.idname in {
                    'uv.axismeld_uv_shortcut', 'uv.axismeld_uv_marking', 'uv.axismeld_uv_pick',
                    'uv.axismeld_uv_precision', 'uv.axismeld_uv_double_select'}):
                continue
            if not item.any and any(getattr(item, k) not in {-1, getattr(event, k, False)}
                                    for k in ('shift', 'ctrl', 'alt', 'oskey', 'hyper')):
                continue
            if item.is_user_defined or item.is_user_modified:
                yield km, item
                continue
            # Only compare declaration parameters for a matching event.
            if declarations is None:
                addon = configs.addon and configs.addon.keymaps.get(name)
                declarations = {binding_declaration(addon, raw) for raw in addon.keymap_items
                                if raw.type == event.type} if addon else set()
            if declarations and binding_declaration(km, item) in declarations:
                yield km, item


def reserved(context, event, held='NONE', tool_map=None, *, snap=False):
    return next(reservations(context, event, held, tool_map, snap=snap), None) is not None


def run(context, key, *, direct=False, value=0):
    if key.startswith('/'):
        return bpy.ops.wm.call_menu(name='IMAGE_MT_axismeld_uv_' + key[1:])
    from .options import arguments
    if key in {'image_reload', 'save_image_as'}:
        from .image_view import release
        release(context.space_data)
    name, args = buttons.route(key, value)
    args = arguments(context, key, args)
    domain, method = name.split('.')
    op = getattr(getattr(bpy.ops, domain), method)
    if not op.poll():
        return {'CANCELLED'}
    invoke = key in buttons.INVOKE and not direct
    # Outside a button press, bpy.ops nested calls suppress undo unless explicitly
    # requested. Let the underlying operator (never this adapter) own the step.
    return op('INVOKE_REGION_WIN' if invoke else 'EXEC_REGION_WIN', True, **args)


class UV_OT_axismeld_uv_shortcut(Operator):
    bl_idname = 'uv.axismeld_uv_shortcut'
    bl_label = 'UV Toolkit'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}
    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    object_frame: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(enabled(context) or _object_enabled(context))

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'edit_pivot':
            from .pivot import description
            return description(context)
        entry = uv.EDITOR_ACTIONS.get(properties.action) or uv.TOOLKIT_ACTIONS.get(properties.action)
        return t(context, *entry[:2]) if entry else ''

    def invoke(self, context, event):
        if self.object_frame != (context.mode == 'OBJECT'):
            return {'PASS_THROUGH'}
        if self.object_frame:
            # Image is polled in object mode. Respect edits to the primary UV binding.
            km = context.window_manager.keyconfigs.user.keymaps.get('UV Editor')
            if self.action not in FRAME_ACTIONS or not km or not any(
                    item.idname == 'uv.axismeld_uv_shortcut' and item.active and item.properties.action == self.action
                    and item.type == event.type and item.value == 'PRESS' and item.key_modifier == 'NONE'
                    and not (item.any or item.shift or item.ctrl or item.alt or item.oskey or item.hyper)
                    for item in km.keymap_items):
                return {'PASS_THROUGH'}
        if reserved(context, event) or self.action not in {key for _, _, key in uv.SHORTCUTS}:
            return {'PASS_THROUGH'}
        if self.action == 'drag':
            # A tap switches Select styles. Starting a stroke while holding
            # Tab temporarily uses the other style, keeping the native brush.
            tool = context.workspace.tools.from_space_image_mode('UV', create=False)
            self.original = tool.idname if tool else 'builtin.select_box'
            self.temporary = 'pick' if self.original == buttons.TOOLS['drag'] else 'drag'
            self.region_id = context.region.as_pointer()
            self.painted = False
            self.timer_id = self.as_pointer()
            self.session = _paint_session
            if run(context, self.temporary) != {'FINISHED'}:
                return {'CANCELLED'}
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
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
        result = run(context, self.action, direct=self.action not in {'context_menu', 'unmap', 'find', 'edit_pivot'})
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result

    def cancel(self, context):
        _remove_paint_timer(self.timer_id)

    def modal(self, context, event):
        # A native selection stroke can own the mesh here. Test only interface
        # ownership, not can_edit(), and reject late releases after a round trip.
        if (self.session is not _paint_session or not _active_preset(context) or not in_editor(context) or
                context.region.as_pointer() != self.region_id or
                not context.area or context.area.ui_type != 'UV' or buttons.active_tool(context) != self.temporary):
            self.cancel(context)
            return {'CANCELLED', 'PASS_THROUGH'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS' and not self.painted:
            self.painted = True
            # The native brush may consume a Tab release during the stroke.
            # Resume the previous tool once the native modal has finished.
            wm = context.window_manager
            _paint_timers[self.timer_id] = wm.event_timer_add(.06, window=context.window)
            if _clear_paint_timers not in bpy.app.handlers.load_pre:
                bpy.app.handlers.load_pre.append(_clear_paint_timers)
        ended = (self.painted and event.type == 'TIMER' and self.timer_id in _paint_timers
                 and not any(o.bl_idname.startswith('UV_OT_select') for o in context.window.modal_operators))
        if ended or (event.type == 'TAB' and event.value == 'RELEASE') or event.type in {'WINDOW_DEACTIVATE', 'ESC'}:
            self.cancel(context)
            if self.painted or event.type != 'TAB':
                bpy.ops.wm.tool_set_by_id('EXEC_REGION_WIN', name=self.original, space_type='IMAGE_EDITOR')
            return {'FINISHED', 'PASS_THROUGH'}
        return {'PASS_THROUGH'}


def _remove_paint_timer(token):
    timer = _paint_timers.pop(token, None)
    if timer:
        try:
            bpy.context.window_manager.event_timer_remove(timer)
        except ReferenceError:
            pass
    if not _paint_timers and _clear_paint_timers in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_clear_paint_timers)


def _clear_paint_timers(*_):
    for token in tuple(_paint_timers):
        _remove_paint_timer(token)


def suspend():
    global _paint_session
    _paint_session = object()
    _clear_paint_timers()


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
                ('F9 / F10 / F11', 'Vertices / Edges / Faces', '点 / 边 / 面'),
                ('F12 / Alt + F12', 'UVs / UV shells', 'UV / UV 壳'),
                ('Ctrl + F12', 'Convert selection to UVs', '将所选转换为 UV'),
                ('Alt + D', 'Deselect all', '取消全选'),
                ('Double LMB', 'Box Select: shell, border or loop', '框选工具双击选壳、边界或循环'),
                ('Shift / Ctrl + Double LMB', 'Extend a row or remove a group', 'Shift 追加或选段，Ctrl 成组减选'),
                ('RMB', 'Components', '切换点、边、面、UV、UV 壳'),
                ('Ctrl + RMB', 'Convert selection', '转换选择，悬停进入下一级'),
                ('Shift + RMB', 'Tools for the current component', '当前组件的常用操作'),
                ('Space', 'UV menus', 'UV 菜单热盒'),
                ('Menu', 'UV context menu', 'UV 上下文菜单'),
                (None, '', ''),
                ('A / F', 'Frame all shells / selection', '框显全部可见壳 / 当前选择'),
                ('Alt + Z / Y   [ / ]', 'Undo / redo view change', '撤消 / 重做视图更改'),
                ('4 / 5 / 6 / 7', 'Wire / Shade / Texture / Distortion', '线框 / 着色 / 纹理 / 扭曲'),
                ('8 / 9   Ctrl + 1', 'Shell edges / Borders / Isolate', '壳边界 / 纹理边界 / 隔离'),
                ('Insert   Del', 'Drag pivot (X/V snap) / Delete UVs…', '拖动枢轴（X/V 吸附）/ 删除 UV…'),
                ('Ctrl + F   F1', 'Search / UV help', '搜索 / UV 帮助'),
                ('Ctrl + ↑ / ↓', 'Finer / coarser checker map', '加密 / 放大棋盘格'),
                (None, '', ''),
                ('Ctrl + Shift + A / I', 'Select all / Invert', '全选 / 反选'),
                ('< / >   Ctrl + < / >', 'Shrink / Grow, Ctrl along loops', '收缩 / 扩选，Ctrl 沿循环'),
                ('Tab', 'Switch marquee/drag, hold to paint', '切换框选和拖选，按住临时涂选'),
                ('J + LMB', 'Toggle step snap before dragging W/E/R tools', '先按 J 再拖动 W/E/R 工具以切换步进'),
                ('X / V / J', 'Hold while moving: grid / UV / step. J also steps rotation and scale',
                 '移动中按住，分别吸附网格、UV 点、步进。旋转缩放也可按 J 步进'),
                ('Ctrl + Shift + LMB', 'Drag with a transform tool to slide', '使用变换工具拖动，沿边滑动点或边'),
                ('Ctrl + C / V', 'Copy / Paste UVs', '复制 / 粘贴 UV'),
                ('Ctrl + Shift + X', 'Create UV shell', '创建 UV 壳'),
                ('Shift + X / S', 'Cut / Sew', '切割 / 缝合'),
                ('Ctrl + U / L', 'Unfold / Layout', '展开 / 排布')):
            if not key:
                col.separator()
                continue
            row = col.split(factor=.36)
            label = key.replace('Double LMB', '双击左键').replace('LMB', '左键').replace('RMB', '右键').replace('Space', '空格')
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
    box = addon.keymaps.new(name='Image Editor Tool: Uv, Select Box', space_type='IMAGE_EDITOR',
                            region_type='WINDOW', tool=True)
    for event, mods in (('CLICK', ''), ('CLICK', 'S'), ('CLICK_DRAG', ''), ('CLICK_DRAG', 'S'), ('CLICK_DRAG', 'C')):
        target = box if event == 'CLICK_DRAG' else km
        item = target.keymap_items.new('uv.axismeld_uv_pick', 'LEFTMOUSE', event, shift='S' in mods, ctrl='C' in mods)
        _items.append((target, item))
    for mods in ('', 'S', 'C'):
        item = km.keymap_items.new('uv.axismeld_uv_double_select', 'LEFTMOUSE', 'DOUBLE_CLICK',
                                   shift=mods == 'S', ctrl=mods == 'C')
        _items.append((km, item))
    from .precision import TOOLS
    _items.append((km, km.keymap_items.new('uv.axismeld_uv_hold_step', 'J', 'PRESS')))
    for name in TOOLS.values():
        target = addon.keymaps.new(name='Image Editor Tool: Uv, ' + name, space_type='IMAGE_EDITOR',
                                   region_type='WINDOW', tool=True)
        for held in ('NONE', 'J'):
            item = target.keymap_items.new('uv.axismeld_uv_precision', 'LEFTMOUSE', 'CLICK_DRAG', key_modifier=held)
            item.properties.temporary = held == 'J'
            _items.append((target, item))
    for key, mods, action in uv.SHORTCUTS:
        event = 'CLICK_DRAG' if key == 'LEFTMOUSE' else 'PRESS'
        # The default Alt F12 render action is dispatched before the UV map.
        # Like Space in Frames below, poll locally and preserve the host item.
        target = addon.keymaps.new(name='Screen Editing') if key == 'F12' and mods == 'A' else km
        item = target.keymap_items.new(UV_OT_axismeld_uv_shortcut.bl_idname, key, event,
                                       ctrl='C' in mods, shift='S' in mods, alt='A' in mods)
        _items.append((target, item))
        item.properties.action = action
    # UV Editor only polls in Edit Mode. Keep the object entry local to Image.
    image = addon.keymaps.new(name='Image', space_type='IMAGE_EDITOR', region_type='WINDOW')
    for key, mods, action in uv.SHORTCUTS:
        if action in FRAME_ACTIONS and not mods:
            item = image.keymap_items.new(UV_OT_axismeld_uv_shortcut.bl_idname, key, 'PRESS')
            item.properties.action = action
            item.properties.object_frame = True
            _items.append((image, item))
    item = image.keymap_items.new('uv.axismeld_uv_marking', 'RIGHTMOUSE', 'PRESS')
    item.properties.root = 'object_components'
    _items.append((image, item))
    for key, mods, held, root in uv.MARKING_KEYS:
        # The image region runs Frames before UV Editor. Add a polled Space
        # binding there, never remove or edit the native playback shortcut.
        target = addon.keymaps.new(name='Frames') if key == 'SPACE' else km
        item = target.keymap_items.new('uv.axismeld_uv_marking', held if held != 'NONE' else key, 'PRESS',
                                       ctrl='C' in mods, shift='S' in mods)
        _items.append((target, item))
        item.properties.root = root


def clear():
    suspend()
    while _items:
        km, item = _items.pop()
        try:
            km.keymap_items.remove(item)
        except ReferenceError:
            pass
