# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only, context-specific shortcut help for the Modeling Toolkit."""

import bpy
from axismeld import keymap, tool_hotbox
from axismeld.hotkey_keyboard import binding_command
from .space_axismeld_layout import _t
from .space_toolsystem_common import item_from_id


_SWITCH = {
    'tool.select': ('Select', '选择'),
    'transform.move': ('Move', '移动'),
    'transform.rotate': ('Rotate', '旋转'),
    'transform.scale': ('Scale', '缩放'),
}
_SELECT = {
    'SET': ('Replace', '替换'),
    'ADD': ('Add', '添加'),
    'SUB': ('Subtract', '减选'),
    'XOR': ('Toggle', '切换'),
    'AND': ('Intersect', '相交'),
}
_MOUSE = {'LEFTMOUSE': ('LMB', '左键'), 'MIDDLEMOUSE': ('MMB', '中键'), 'RIGHTMOUSE': ('RMB', '右键')}
_QUAD = {
    # (Shift, Ctrl) -> LMB, MMB. QuadStroke dispatches on these actual modifiers.
    (False, False): (('Dot / drag to tweak', '放点 / 拖动微调'), ('Drag to tweak', '拖动微调')),
    (True, False): (('Fill / drag to relax', '补面 / 拖动松弛'), ('Relax selection', '松弛选区')),
    (False, True): (('Cut loop', '插入循环边'), ('Cut midpoint', '中点切环')),
    (True, True): (('Click to erase', '单击删除'), ('Drag loop', '拖动循环边')),
}
_CONNECT = 'builtin.axismeld_connect'
_QUAD_DRAW = 'builtin.axismeld_quad_draw'
_MESH_DRAGS = {
    'builtin.bevel': 'mesh.bevel',
    'builtin.inset_faces': 'mesh.inset',
    'builtin.extrude_region': 'mesh.extrude_context_move',
    'builtin.extrude_manifold': 'mesh.extrude_manifold',
    'builtin.extrude_along_normals': 'mesh.extrude_region_shrink_fatten',
    'builtin.extrude_individual': 'mesh.extrude_faces_move',
}


def _key(context, item):
    if item.type not in _MOUSE or item.any or item.key_modifier != 'NONE' or item.oskey or item.hyper:
        return item.to_string()
    if -1 in (item.shift, item.ctrl, item.alt):
        return item.to_string()
    return '+'.join([*(m.title() for m in ('ctrl', 'shift', 'alt') if getattr(item, m)),
                     _t(context, *_MOUSE[item.type])])


def _items(config, name):
    km = config.keymaps.get(name) if name else None
    if km and not km.is_modal and km.region_type == 'WINDOW':
        for item in km.keymap_items:
            if item.active and item.type != 'NONE' and item.value in {'PRESS', 'CLICK', 'CLICK_DRAG', 'ANY'}:
                yield km, item


def mesh_menu_shortcut(context, identifier, *, enters_mesh=False):
    """Shelf and recent tools use the same active Edit Mesh binding as the toolkit."""
    if (identifier not in tool_hotbox.DIRECT_TOOL_MENUS or context.preferences.view.use_axismeld_blender_ui or
            not (context.mode == 'EDIT_MESH' or (enters_mesh and context.mode == 'OBJECT'))):
        return ''
    configs = context.window_manager.keyconfigs
    if configs.user and getattr(configs.active, 'name', '') == keymap.PRESET_NAME:
        for km, item in _items(configs.user, 'Mesh'):
            command = binding_command(km, item)
            if command and command.id == tool_hotbox.CURRENT_TOOL_HOTBOX and item.value == 'PRESS':
                return _key(context, item)
    return ''


def _view_snap(context, command):
    from axismeld import menubar_runtime
    from .space_axismeld_status_snap import current

    source = menubar_runtime.resolve_source(context)
    if not source or source.area != context.area:
        return '', ''
    target = current(context, source)
    if context.mode == 'OBJECT' and context.tool_settings.use_transform_data_origin:
        return '', ''
    if target == 'CENTER' and command == 'transform.move':
        label = _t(context, 'Projected center', '投影中心')
    elif target in {'GRID', 'CURVE', 'VERTEX'}:
        label = _t(context, *{'GRID': ('Grid snap', '栅格吸附'),
                              'CURVE': ('Curve snap', '曲线吸附'),
                              'VERTEX': ('Point snap', '点吸附')}[target])
    else:
        return '', ''
    # The slide operator is separate. A Shift handle drag has its own transform entry.
    view = source.area.spaces.active
    slide = context.mode == 'EDIT_MESH' and (getattr(view, 'axismeld_move_surface_slide', False) or
                                              getattr(view, 'axismeld_move_edge_slide', False))
    return ('' if slide else label), ('' if target == 'CENTER' else label)



def _common(context, tool, configs):
    mode = 'Mesh' if context.mode == 'EDIT_MESH' else 'Object Mode'
    labels = _SWITCH.copy()
    labels['selection.soft'] = ('Soft Select', '软选择')
    if tool_hotbox.current_tool_root(context):
        labels[tool_hotbox.CURRENT_TOOL_HOTBOX] = ('Tool menu', '工具菜单')
    bindings = {}
    for km, item in _items(configs.user, mode):
        if (tool.idname == _CONNECT and item.idname == 'mesh.axismeld_connect_tool_commit' and
                item.value == 'PRESS' and not item.any and item.key_modifier == 'NONE' and
                not (item.ctrl or item.alt or item.shift or item.oskey or item.hyper) and
                keymap.connect_key_free(configs, item.type)):
            bindings.setdefault('commit', _key(context, item))
        command = binding_command(km, item)
        if command and command.id in labels:
            bindings.setdefault(command.id, _key(context, item))
    if 'commit' in bindings:
        labels['commit'] = ('Connect', '确认连接')
    active = {'builtin.move': 'transform.move', 'builtin.rotate': 'transform.rotate',
              'builtin.scale': 'transform.scale'}.get(tool.idname)
    snap, shift_snap = _view_snap(context, active) if active else ('', '')
    for key, label in labels.items():
        if bindings.get(key):
            title = _t(context, *label)
            yield bindings[key], title + ' · ' + snap if key == active and snap else title
            if key == 'selection.soft':
                yield bindings[key] + '+' + _t(context, 'LMB drag', '左拖'), _t(context, 'Adjust radius', '调整半径')
                yield bindings[key] + '+' + _t(context, 'MMB drag', '中拖'), _t(context, 'Set from zero', '从零调半径')

        elif key == active and snap:
            # A tool can be active from the toolbox even with its binding removed.
            yield _t(context, *label), snap

    if not active or context.window.parent or context.screen.is_fullscreen:
        return
    wm = context.window_manager
    if context.mode == 'OBJECT' and getattr(wm, 'axismeld_shift_duplicate', False):
        hint = _t(context, 'Drag to duplicate', '拖动手柄复制')
    elif (context.mode == 'EDIT_MESH' and getattr(wm, 'axismeld_shift_extrude', False) and
          tuple(context.tool_settings.mesh_select_mode) in {(False, True, False), (False, False, True)}):
        hint = _t(context, 'Drag to extrude', '拖动手柄挤出')
    else:
        return
    for _, item in _items(configs.user, 'Generic Gizmo Maybe Drag'):
        if (item.idname == 'transform.axismeld_shift_drag' and item.type == 'LEFTMOUSE' and
                item.value == 'CLICK_DRAG' and item.shift == 1 and item.key_modifier == 'NONE' and
                not (item.any or item.ctrl or item.alt or item.oskey or item.hyper)):
            yield _key(context, item), hint + ' · ' + shift_snap if shift_snap else hint
            break


_CONVERT = {
    'selection.convert_vert': (0, 'To vertices', '转为点'),
    'selection.convert_edge': (1, 'To edges', '转为边'),
    'selection.convert_face': (2, 'To faces', '转为面'),
}
_ARROWS = {'LEFT_ARROW': '←', 'RIGHT_ARROW': '→', 'UP_ARROW': '↑', 'DOWN_ARROW': '↓'}


def _mesh_bindings(configs, tool_map):
    """Use the live Mesh items. Reject colliding bindings in the current tool and view."""
    mesh = configs.user.keymaps.get('Mesh')
    if not mesh:
        return {}, {}
    choices = []
    arrows = {}
    for item in mesh.keymap_items:
        if (not item.active or item.type == 'NONE' or item.any or item.key_modifier != 'NONE' or
                -1 in (item.shift, item.ctrl, item.alt, item.hyper, item.oskey)):
            continue
        if item.idname == 'mesh.loop_select':
            props = item.properties
            if (item.type == 'LEFTMOUSE' and item.value == 'DOUBLE_CLICK' and
                    not (item.ctrl or item.alt or item.hyper or item.oskey) and
                    props.extend == bool(item.shift) and not (props.toggle or props.deselect) and
                    not any(props.is_property_set(k) for k in ('object_index', 'edge_index'))):
                choices.append(('span' if item.shift else 'loop', item))
        elif item.idname == 'mesh.axismeld_pick_walk_loop':
            if (item.type in _ARROWS and item.value == 'PRESS' and
                    not (item.ctrl or item.shift or item.alt or item.hyper or item.oskey)):
                arrows[item.type] = item
        elif item.map_type == 'KEYBOARD' and item.value in {'PRESS', 'CLICK'}:
            command = binding_command(mesh, item)
            if command and command.id in _CONVERT:
                choices.append((command.id, item))

    # Only inspect peers for the few keys we may display. A disabled preset is not a fallback.
    peers = {item.type: [] for _, item in choices}
    for km in configs.user.keymaps:
        if ('Mesh' not in keymap._map_modes(km) or
                (km.name.startswith('3D View Tool:') and km.name != tool_map)):
            continue
        for item in km.keymap_items:
            if item.type in peers and item.active:
                peers[item.type].append(item)
    bindings = {}
    for action, item in choices:
        if not any(other != item and item.compare(other) for other in peers[item.type]):
            bindings.setdefault(action, item)
    return bindings, arrows


def _walk_rows(context, domain, objects, selected, arrows):
    from axismeld import context_view, pick_walk

    obj = context.edit_object
    view = context.space_data
    if (not arrows or not pick_walk.MESH_OT_axismeld_pick_walk_loop.poll(context) or
            (len(objects) > 1 and not pick_walk._group_allowed(context, objects, obj))):
        return
    if domain != 1 and (view.axismeld_selection_constraint != 'OFF' or view.axismeld_isolate_session or
                        not view.overlay.show_overlays or obj.hide_select or
                        not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                        context_view.camera_hidden(context, obj)):
        return
    if domain == 0:
        if not bpy.ops.mesh.axismeld_walk_vertex.poll():
            return
        groups = [(tuple(_ARROWS), 'Walk vertices', '走选顶点')]
    elif domain == 1:
        if any(not mesh.total_edge_sel or mesh.total_face_sel for mesh in selected):
            return
        singles = {mesh.total_edge_sel == 1 for mesh in selected}
        if len(singles) != 1:
            return
        one = True in singles
        groups = [(('LEFT_ARROW', 'RIGHT_ARROW'), 'Select loop' if one else 'Walk loops',
                   '选循环边' if one else '走选循环边'),
                  (('UP_ARROW', 'DOWN_ARROW'), 'Select ring' if one else 'Walk rings',
                   '选并排边' if one else '走选并排边')]
    else:
        if any(mesh.total_face_sel < 2 for mesh in selected):
            return
        groups = [(('LEFT_ARROW', 'RIGHT_ARROW'), 'Face strip', '扩选或走选面带')]
    for directions, en, zh in groups:
        # The original select-more/less fallback on the vertical arrows is intentional.
        keys = ''.join(_ARROWS[d] for d in directions if d in arrows and pick_walk._free_key(context, arrows[d]))
        if keys:
            yield keys, _t(context, en, zh)


def _mesh_rows(context, configs, tool_map):
    from axismeld import modeling_adapter, pick_walk

    mode = tuple(context.tool_settings.mesh_select_mode)
    obj = context.edit_object
    if sum(mode) != 1 or not obj or obj != context.active_object or obj.type != 'MESH':
        return
    domain = mode.index(True)
    bindings, arrows = _mesh_bindings(configs, tool_map)
    click = _t(context, 'Double-click', '双击')
    if 'loop' in bindings:
        yield click, _t(context, 'Select loop', '选择循环')
    # editmesh_select.cc suspends constraints belonging to a different component domain.
    allowed = ({'OFF', 'ANGLE', 'BORDER', 'LOOP', 'RING'}, {'OFF', 'ANGLE'}, {'OFF', 'BORDER', 'LOOP', 'RING'})
    if 'span' in bindings and context.space_data.axismeld_selection_constraint in allowed[domain]:
        yield 'Shift+' + click, _t(context, 'From picked start', '从起点定向扩选')

    objects = tuple(context.objects_in_mode)
    selected = [o.data for o in objects if o.type == 'MESH' and pick_walk._has_selection(o)]
    if not selected:
        return
    yield from _walk_rows(context, domain, objects, selected, arrows)
    cache = {}
    for action, (target, en, zh) in _CONVERT.items():
        if (domain != target and action in bindings and
                modeling_adapter.available(context, action, cache=cache, panel_preview=True)[0]):
            key = _key(context, bindings[action])
            if key:
                yield key, _t(context, en, zh)


def _ring(context, tool, items):
    offset = tool.idname == 'builtin.offset_edge_loop_cut'
    macro = 'mesh.offset_edge_loops_slide' if offset else 'mesh.loopcut_slide'
    props = tool.operator_properties(macro)
    cut = props.MESH_OT_offset_edge_loops if offset else props.MESH_OT_loopcut
    mode = getattr(cut, 'axismeld_position', 'SLIDE')
    placed = False
    for _, item in items:
        if mode == 'SLIDE':
            if item.idname == macro:
                yield _key(context, item), _t(context, 'Native slide', '原生滑移')
            continue
        if (item.idname != 'mesh.loopcut' or not getattr(item.properties, 'axismeld_place', False) or
                bool(getattr(item.properties, 'axismeld_offset', False)) != offset or
                item.type != 'LEFTMOUSE' or item.value != 'PRESS' or item.ctrl or item.alt or item.any):
            continue
        if item.shift:
            if offset or (mode in {'RELATIVE', 'EQUAL'} and cut.number_cuts == 1):
                yield _key(context, item), _t(context, 'Edge flow', '边流')
        else:
            placed = True
            yield _key(context, item), (_t(context, 'Offset loop', '偏移循环边') if offset else
                                         _t(context, 'Insert loop', '插入循环边'))
    if placed and not getattr(cut, 'axismeld_auto_complete', True):
        yield _t(context, 'Double-click', '双击'), _t(context, 'Whole loop', '整环')
        yield 'Enter / Esc', _t(context, 'Apply / cancel', '确认 / 取消')


def _tool_rows(context, tool, items, configs):
    name = tool.idname
    t = lambda en, zh: _t(context, en, zh)
    if name in {'builtin.loop_cut', 'builtin.offset_edge_loop_cut'}:
        yield from _ring(context, tool, items)
        return
    for _, item in items:
        op = item.idname
        mouse = item.type
        key = _key(context, item)
        plain = not (item.any or item.ctrl or item.shift or item.alt or item.oskey or item.hyper)
        if not key or item.key_modifier != 'NONE':
            continue
        if item.value == 'CLICK_DRAG' and op in {'view3d.select_box', 'view3d.select_lasso'} and name in {
                'builtin.select_box', 'builtin.select_lasso', _CONNECT}:
            mode = item.properties.mode if item.properties.is_property_set('mode') else None
            if mode is None:
                mode = tool.operator_properties(op).mode
            if mode in _SELECT:
                if op == 'view3d.select_box' and context.mode == 'EDIT_MESH':
                    stroke = getattr(context.space_data, 'axismeld_drag_selection', False)
                    if stroke and mode == 'XOR' and item.shift == 1:
                        yield key, t('Add / subtract from start', '起点决定加减选')
                        continue
                    prefix = t('Stroke · ', '拖选 · ') if stroke else t('Box · ', '框选 · ')
                else:
                    prefix = t('Drag · ', '拖动 · ')
                yield key, prefix + t(*_SELECT[mode])
        elif op == 'screen.axismeld_tab_stroke' and item.value == 'PRESS' and plain:
            from axismeld import tab_stroke
            from axismeld import menubar_runtime
            source = menubar_runtime._from_token(context, menubar_runtime.source_token(context), True)
            if source and source.area == context.area:
                with menubar_runtime._override(source):
                    ready = tab_stroke._source(bpy.context) and tab_stroke._free(bpy.context, name)
                if ready:
                    yield key + '+' + t('LMB drag', '左拖'), t('Temporary Drag Select', '临时拖选')
        elif name in {'builtin.move', 'builtin.rotate', 'builtin.scale'}:
            if mouse == 'MIDDLEMOUSE' and item.value == 'PRESS':
                if op == 'transform.axismeld_axis_drag' and plain:
                    yield key, t('Drag on chosen axis', '沿选定轴拖动')
                elif (op == 'transform.axismeld_edge_drag' and context.mode == 'EDIT_MESH' and
                      item.ctrl == item.shift == 1 and not (item.alt or item.oskey or item.hyper)):
                    yield key, t('Temporary slide', '临时沿边滑移')
            elif op == 'transform.axismeld_axis_clear' and plain and mouse == 'ESC':
                yield key, t('Clear chosen axis', '清除选定轴')
        elif name == _CONNECT and op == 'mesh.axismeld_connect_drag':
            from axismeld import connect_drag, connect_tool
            if (plain and mouse == 'MIDDLEMOUSE' and item.value == 'CLICK_DRAG' and
                    connect_tool._domain(context) in {'EDGE', 'FACE'} and connect_drag._unclaimed(configs)):
                props = tool.operator_properties('mesh.axismeld_connect_tool_commit')
                if props.drag_mode != 'PINCH' or props.cuts >= 2:
                    yield key, {'PINCH': t('Drag pinch', '拖动收拢'), 'SEGMENTS': t('Drag segments', '拖动分段'),
                                'SLIDE': t('Drag slide', '拖动滑移')}[props.drag_mode]
        elif name == _QUAD_DRAW and op == 'mesh.axismeld_quad_draw' and item.value == 'PRESS':
            from axismeld import quad_guard
            if mouse == 'TAB' and plain and quad_guard.tab_free(context):
                yield key + '+' + t('LMB drag', '左拖'), t('Extend / strip', '延伸 / 画带')
                yield key + '+' + t('MMB drag', '中拖'), t('Loop / width', '环 / 带宽')
            elif mouse in {'LEFTMOUSE', 'MIDDLEMOUSE'} and not (item.any or item.alt or item.hyper or item.oskey):
                actions = _QUAD.get((item.shift, item.ctrl))
                if actions:
                    yield key, t(*actions[mouse == 'MIDDLEMOUSE'])
        elif name == 'builtin.knife' and op == 'mesh.knife_tool':
            props = item.properties
            loop = getattr(props, 'axismeld_insert_loop', '')
            if loop in {'POINTER', 'CENTER', 'STEP'}:
                yield key, {'POINTER': t('Insert loop', '插入循环边'), 'CENTER': t('Center loop', '中点切环'),
                            'STEP': t('Stepped loop', '步进切环')}[loop]
            elif getattr(props, 'axismeld_quick_slice', False):
                if mouse != 'MIDDLEMOUSE' or item.value != 'CLICK_DRAG':
                    continue
                yield key, t('Drag to slice', '拖动切片')
            elif getattr(props, 'axismeld_shift_slice', False):
                if (mouse != 'LEFTMOUSE' or item.value != 'CLICK_DRAG' or item.shift != 1 or
                        item.any or item.ctrl or item.alt or item.oskey or item.hyper):
                    continue
                yield key, t('Slice from face', '从面拖出切片')
            elif not props.wait_for_input:
                yield key, t('Start cut', '开始切割')
        elif plain and mouse == 'MIDDLEMOUSE' and item.value == 'PRESS' and op == _MESH_DRAGS.get(name):
            yield key, t('Drag to edit', '拖动编辑')
        elif (plain and mouse == 'MIDDLEMOUSE' and item.value == 'PRESS' and
              name == 'builtin.extrude_to_cursor' and op == 'mesh.dupli_extrude_cursor'):
            yield key, t('Extrude to cursor', '挤出到游标')
        elif op == 'mesh.axismeld_append_polygon' and plain and mouse == 'LEFTMOUSE' and item.value == 'PRESS':
            yield key, t('Start at boundary', '从边界起笔')
            yield 'Insert', t('Edit points', '编辑点')
            yield 'Backspace', t('Remove last', '退一点')
            yield 'Enter / Esc', t('Apply / cancel', '确认 / 取消')
        elif op == 'mesh.axismeld_target_weld' and mouse == 'LEFTMOUSE' and plain and item.value == 'CLICK_DRAG':
            yield key, t('Drag to weld', '拖动焊接')
        elif op == 'mesh.axismeld_crease_drag' and item.value == 'CLICK_DRAG':
            yield key, t('Drag crease', '拖动调折痕')
        elif op == 'transform.edge_slide' and name == 'builtin.edge_slide':
            yield key, t('Slide edge', '滑移边')


def _rows(layout, context, pairs):
    width = context.region.width / context.preferences.system.ui_scale
    column = layout.column(align=True)
    column.scale_y = 0.9
    for key, label in dict.fromkeys(pairs):
        # Give the two labels independent lines when the sidebar is narrow.
        units = sum(2 if ord(c) > 255 else 1 for c in key + label)
        if width < 62 + 7 * units:
            column.label(text=key, translate=False)
            sub = column.row()
            sub.alignment = 'RIGHT'
            sub.label(text=label, translate=False)
        else:
            row = column.row(align=True)
            row.label(text=key, translate=False)
            row.separator_spacer()
            row.label(text=label, translate=False)


def draw(layout, context):
    if context.mode not in {'OBJECT', 'EDIT_MESH'}:
        return
    header, body = layout.panel('AXISMELD_PT_toolkit_keys', default_closed=True)
    header.label(text=_t(context, 'Keyboard & Mouse', '键盘和鼠标快捷操作'), translate=False, icon='EVENT_K')
    if not body:
        return
    configs = context.window_manager.keyconfigs
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    if not tool or not configs.user or getattr(configs.active, 'name', None) != keymap.PRESET_NAME:
        body.label(text=_t(context, 'Use the AxisMeld keymap', '请使用 AxisMeld 键位'), translate=False)
        return
    definition = item_from_id(context, 'VIEW_3D', tool.idname)
    keymap_name = definition.keymap[0] if definition and definition.keymap else ''
    common = tuple(_common(context, tool, configs))
    if context.mode == 'EDIT_MESH' and tool_hotbox.current_tool_root(context) in {
            'tools.select', 'tools.move', 'tools.rotate', 'tools.scale'}:
        from axismeld import menubar_runtime
        from .space_axismeld_layout import is_maya_panel
        source = menubar_runtime.resolve_source(context)
        if source and source.area == context.area and is_maya_panel(context):
            # Resolve polls against this sidebar's own viewport, never a larger neighboring view.
            with menubar_runtime._override(source):
                common += tuple(_mesh_rows(bpy.context, configs, keymap_name))
    if common:
        _rows(body, context, common)
    if isinstance(keymap_name, str) and keymap_name:
        gestures = tuple(_tool_rows(context, tool, _items(configs.user, keymap_name), configs))
        if gestures:
            body.label(text=bpy.app.translations.pgettext_iface(definition.label), translate=False)
            _rows(body, context, gestures)
            return
    if not common:
        body.label(text=_t(context, 'No matching bindings', '没有匹配的绑定'), translate=False)
