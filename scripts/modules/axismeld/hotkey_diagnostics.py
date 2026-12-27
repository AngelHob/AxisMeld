# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inspect one chord on demand. No event listeners, operator polling or keymap writes."""

from dataclasses import dataclass, replace
from types import SimpleNamespace

from . import hotkey_keyboard as keys, hotkey_occupancy as occupancy, keymap
from .custom_axis import text
from .translations import iface


@dataclass(frozen=True)
class Binding:
    token: tuple
    group: str
    map_name: str
    order: int
    title: str
    event: str
    source: str
    reason: str
    overlap: bool
    uv_reserved: bool = False


def row_token(km, item):
    # Never hold live RNA across a keymap rebuild. A numeric ID may be reused.
    return keymap.conflict_row(km, item), item.as_pointer(), item.active, keymap.binding_declaration(km, item)


def matches(token, km, item):
    return token[0] == keymap.conflict_row(km, item) and token == row_token(km, item)


def exists(configs, token):
    name, space, region, modal, _ = token[0]
    # find(name) may return a different map with the same name and another space.
    for base in configs.user.keymaps:
        if (base.name, base.space_type, base.region_type, base.is_modal) == (name, space, region, modal):
            km = base.active()
            return any(matches(token, km, item) for item in km.keymap_items)
    return False


def _running(wm):
    active = {}
    for window in wm.windows:
        for operator in window.modal_operators:
            name = getattr(operator, 'bl_idname', '')
            km = wm.keyconfigs.user.keymaps.find_modal(name) if name else None
            if km:
                active.setdefault(km.name, set()).add(name)
    return {name: ', '.join(sorted(owners)) for name, owners in active.items()}


def _addon_index(configs, key):
    result = set()
    for km in getattr(configs.addon, 'keymaps', ()):
        for item in km.keymap_items:
            if item.type == key or item.key_modifier == key:
                result.add(keymap.binding_declaration(km, item))
    return result


def _source(context, item, addon):
    result = []
    if keys.edited_item(item):
        result.append(text(context, 'User edit', '个人修改'))
    if addon:
        result.append(text(context, 'Add-on match', '匹配插件声明'))
    if item.idname.startswith('axismeld.') or '.axismeld_' in item.idname:
        result.append('AxisMeld')
    return ' · '.join(result) or text(context, 'Keymap', '原有键表')


def _event(context, item):
    phase = item.bl_rna.properties['value'].enum_items.get(item.value)
    parts = [item.to_string() or item.type, iface(phase.name, 'WindowManager') if phase else item.value]
    if item.key_modifier != 'NONE':
        parts.append(text(context, 'Prefix ', '前置键 ') + item.key_modifier)
    if item.any:
        parts.append(text(context, 'Any modifiers', '任意修饰键'))
    else:
        parts.extend(mod + ' ±' for mod in ('Ctrl', 'Shift', 'Alt', 'OSKey', 'Hyper')
                     if getattr(item, mod.lower()) == -1)
    return ' · '.join(parts)


def _group(km, item, mode, modes, running):
    if not item.active:
        return 'OFF'
    if km.is_modal:
        return 'RUNNING' if km.name in running else 'MODAL'
    if item.idname.startswith('uv.') or km.space_type == 'IMAGE_EDITOR' or km.name == 'UV Editor':
        return 'UV'
    if km.name.startswith('3D View Tool:'):
        return 'TOOL'
    if modes:
        return 'VIEW' if mode in modes else 'MODE'
    return 'OTHER'


def _reason(context, km, item, group, modes, running):
    if group == 'OFF':
        return text(context, 'Disabled. Enable this row in the native keymap.', '此行已停用，可在原生键表中重新勾选。')
    if km.is_modal:
        if (km.name == 'Transform Modal Map' and item.value == 'PRESS' and not item.any and
                item.key_modifier == 'NONE' and not any((item.ctrl, item.shift, item.alt, item.oskey, item.hyper))):
            if (item.type, item.propvalue) == ('X', 'AXIS_X'):
                return text(context, '3D transforms with axis lock: tap X to constrain, hold and drag for grid snap.',
                            '支持锁轴的 3D 变换中，轻按 X 锁轴，按住并拖动临时吸附网格。')
            if (item.type, item.propvalue) == ('C', 'CONS_OFF'):
                return text(context, '3D transforms: tap C to clear constraints, hold and drag for curve snap.',
                            '支持约束的 3D 变换中，轻按 C 清除约束，按住并拖动临时吸附曲线。')
        return running.get(km.name) or text(context, 'Only used while its tool is running.', '仅对应工具运行时使用。')
    if item.idname == 'uv.axismeld_uv_shortcut':
        if not context.window_manager.axismeld_uv_fields.use_shortcuts:
            return text(context, 'UV shortcuts are turned off in the UV editor.', 'UV 编辑器的快捷键总开关已关闭。')
        if item.properties.object_frame:
            return text(context, 'Object mode in UV. Requires the same enabled UV key. Otherwise passes through.',
                        'UV 窗口的物体模式依赖同键的 UV 主绑定。主绑定停用或换键时继续传递。')
        return text(context, 'UV editor in mesh edit mode. Check selection and UV sync.', '在 UV 编辑器的网格编辑模式下使用。检查选区和 UV 同步。')
    if group == 'TOOL':
        return text(context, 'Requires the named tool and matching mode.', '仅在相应工具和模式下使用。')
    if group == 'MODE':
        return text(context, 'Check 3D mode · ', '请核对 3D 模式 · ') + ', '.join(sorted(modes))
    if item.key_modifier != 'NONE':
        return text(context, 'A prefix requires a second key. A plain press can consume its start.',
                    '前置键需要与另一键配合，单键操作可能先收到按下事件。')
    if group == 'VIEW':
        return text(context, '3D candidate. Check the pointer, selection and active tool.',
                    '3D 候选。检查鼠标所在区域、当前选择与活动工具。')
    return text(context, 'Only in the indicated keymap and context.', '只在对应键表和上下文中生效。')


def _uv_reservations(context, key, modifiers, found, found_uv_rows):
    # The UV dispatcher also yields to effective custom rows in Image, Frames
    # and global maps. These overlaps do not imply a conflict in the 3D view.
    from .uv_editor.shortcuts import reservations
    ctrl, shift, alt = modifiers
    event = SimpleNamespace(type=key, ctrl=ctrl, shift=shift, alt=alt, oskey=False, hyper=False)
    peers = {keymap.conflict_row(km, item) for km, item in reservations(context, event)}
    if peers:
        for i, row in enumerate(found):
            if row.token[0] in peers or row.token[0] in found_uv_rows:
                found[i] = replace(row, overlap=True, uv_reserved=True)


def inspect(context, key, modifiers):
    """Map order is meaningful inside a keymap. Different handlers may pass through."""
    wm = context.window_manager
    configs = wm.keyconfigs
    mode = keymap.interaction_mode(context.mode)
    running = _running(wm)
    addons = _addon_index(configs, key)
    locations = {}
    keymap.live_conflicts(configs, locations=locations)
    overlaps = {loc for rows in locations.values() for loc in rows}
    found = []
    uv_rows = set()
    for base in configs.user.keymaps:
        km = base.active()
        for index, item in enumerate(km.keymap_items, 1):
            if not occupancy.matches_chord(item, key, modifiers):
                continue
            command = keys.binding_command(km, item)
            modes = occupancy._scope(km, item, command.id, configs) if command else None
            modes = modes or keymap._map_modes(km)
            group = _group(km, item, mode, modes, running)
            token = row_token(km, item)
            addon = token[-1] in addons and '.axismeld_' not in item.idname
            title = keys.binding_title(command) if command else (item.propvalue if km.is_modal else item.idname)
            if item.idname == 'uv.axismeld_uv_shortcut':
                from .workflows import uv
                if item.active and item.type == key and item.key_modifier == 'NONE':
                    uv_rows.add(token[0])
                action = item.properties.action
                entry = uv.EDITOR_ACTIONS.get(action) or uv.TOOLKIT_ACTIONS.get(action)
                title = text(context, *entry[:2]) if entry else action
                if item.properties.object_frame:
                    title += text(context, ' · Object', ' · 物体')
            found.append(Binding(token, group, km.name, index, title, _event(context, item),
                                 _source(context, item, addon),
                                 _reason(context, km, item, group, modes, running),
                                 keymap.conflict_row(km, item) in overlaps))
    if uv_rows and wm.axismeld_uv_fields.use_shortcuts:
        _uv_reservations(context, key, modifiers, found, uv_rows)
    order = ('RUNNING', 'VIEW', 'UV', 'TOOL', 'MODE', 'OTHER', 'MODAL', 'OFF')
    return sorted(found, key=lambda row: order.index(row.group))
