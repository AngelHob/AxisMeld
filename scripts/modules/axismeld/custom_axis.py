# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Custom orientations in the native per-tool slots. No bpy import during catalog construction."""
from math import isfinite

SLOTS = {'move': 1, 'rotate': 2, 'scale': 3}
_ACTIONS = {
    'live': ('Capture Live Object Axis…', 'Name a copy of the unselected live mesh axes',
             '提取活动吸附物体轴向…', '为未选中的吸附目标创建命名轴向，方向不随物体更新'),
    'custom': ('Custom', 'Choose an orientation for this tool in the current scene',
               '自定义', '为当前场景中的此工具选择变换方向'),
    'component': ('Vertex Normal…', 'Name an orientation from one selected vertex normal',
                  '顶点法线…', '用一个已选顶点的法线创建命名方向'),
    'point': ('Aim X at Last Vertex…', 'Select two vertices in order. Aim +X from the first to the last',
              '朝向所选点…', '依次点选两个顶点，正 X 轴从首点指向末点'),
    'edge': ('Set To Edge…', 'Name an orientation from one selected edge',
             '沿所选边…', '用一条已选边创建命名方向'),
    'face': ('Set To Face…', 'Name an orientation from one selected face',
             '沿所选面…', '用一个已选面创建命名方向'),
    'object': ('Set To Object…', 'Name an orientation from the selected active object',
               '按所选物体…', '用唯一已选活动物体创建命名方向'),
    'reset': ('Reset to Scene', 'Follow the scene orientation for this tool in all views of this scene. Keep named axes',
              '恢复场景方向', '本场景所有视区中的此工具恢复继承场景方向，保留命名轴向'),
}
ROWS = {
    'tools.' + tool + ('.axis.' if tool == 'rotate' else '.axis.custom.') + action:
    'custom_axis.' + tool + '.' + action for tool in SLOTS for action in _ACTIONS if action != 'live'
}
ROWS.update({f'tools.{tool}.axis.live': f'custom_axis.{tool}.live' for tool in ('move', 'scale')})
COMMANDS = {key: _ACTIONS[key.split('.')[2]][:2] for key in ROWS.values()}


def text(context, en, zh):
    view = getattr(getattr(context, 'preferences', None), 'view', None)
    return zh if getattr(view, 'use_translate_interface', False) and view.language.startswith('zh') else en


def label(context, command):
    en, _, zh, _ = _ACTIONS[command.split('.')[2]]
    return text(context, en, zh)


def hint(context, command):
    _, en, _, zh = _ACTIONS[command.split('.')[2]]
    return text(context, en, zh)


def _slots(context):
    if (getattr(context, 'mode', None) not in {'OBJECT', 'EDIT_MESH'} or
            getattr(getattr(context, 'area', None), 'type', '') != 'VIEW_3D' or
            getattr(getattr(context, 'region', None), 'type', '') != 'WINDOW'):
        return None
    scene = context.scene
    if scene.is_editable and not scene.library and not scene.override_library:
        return scene.transform_orientation_slots
    return None


def _source(context, action):
    ob = context.active_object
    if not ob or not ob.visible_get(view_layer=context.view_layer, viewport=context.space_data):
        return None
    if action == 'live':
        getter = getattr(context.space_data, 'axismeld_live_object', None)
        if not getter or not ob.select_get(view_layer=context.view_layer):
            return None
        if context.mode == 'EDIT_MESH' and any(
                mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z
                for mesh in (item.data for item in context.objects_in_mode_unique_data)):
            return None
        ob = getter()
        if not ob:
            return None
    # Reject singular, reflected and sheared frames before Blender normalizes the columns.
    basis = ob.matrix_world.to_3x3().normalized()
    det = basis.determinant()
    if not isfinite(det) or abs(det - 1) > 1e-6:
        return None
    if action == 'live':
        return ob
    if action == 'object':
        return ob if context.mode == 'OBJECT' and tuple(context.selected_objects) == (ob,) else None
    if (context.mode != 'EDIT_MESH' or ob.type != 'MESH' or tuple(context.objects_in_mode) != (ob,)):
        return None
    mesh = ob.data
    domain = tuple(context.tool_settings.mesh_select_mode)
    counts = (mesh.total_vert_sel, mesh.total_edge_sel, mesh.total_face_sel)
    if action == 'point':
        if (domain != (True, False, False) or counts not in {(2, 0, 0), (2, 1, 0)}
                or (context.space_data.local_view and context.space_data.axismeld_isolate_counts())):
            return None
        return ob if ordered_pair(ob) else None
    if ((action == 'component' and domain == (True, False, False) and counts == (1, 0, 0)) or
            (action == 'edge' and domain == (False, True, False) and counts == (2, 1, 0)) or
            (action == 'face' and domain == (False, False, True) and counts[2] == 1)):
        return ob
    return None


def ordered_pair(ob):
    import bmesh
    history = bmesh.from_edit_mesh(ob.data).select_history
    if len(history) != 2:
        return None
    pair = tuple(history)
    if any(not isinstance(v, bmesh.types.BMVert) or not v.select or v.hide for v in pair):
        return None
    delta = ob.matrix_world.to_3x3() @ (pair[1].co - pair[0].co)
    return pair if isfinite(delta.length_squared) and delta.length_squared > 1e-14 else None


def available(context, command):
    slots = _slots(context)
    if not slots or command not in COMMANDS:
        return False, text(context, 'Use Object or Mesh Edit Mode in a local editable scene',
                           '需要本地可编辑场景中的对象或网格编辑模式')
    _, tool, action = command.split('.')
    if action == 'custom':
        return True, ''
    if action == 'reset':
        slot = slots[SLOTS[tool]]
        if not slot.use:
            return False, text(context, 'This tool already follows the scene orientation', '此工具已在继承场景方向')
    elif not _source(context, action):
        return False, hint(context, command)
    elif not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps:
        return False, text(context, 'Enable Global Undo first', '请先启用全局撤销')
    return True, ''


def state(context, command):
    if command not in COMMANDS or not command.endswith('.custom'):
        return None
    slots = _slots(context)
    if not slots:
        return 'checkbox', False
    slot = slots[SLOTS[command.split('.')[1]]]
    return 'checkbox', (slot if slot.use else slots[0]).custom_orientation is not None


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    _, tool, action = command.split('.')
    index = SLOTS[tool]
    if action == 'reset':
        context.scene.transform_orientation_slots[index].use = False
        return {'FINISHED'}
    if action == 'custom':
        from .menubar_runtime import source_token
        if not source_token(context):
            return {'CANCELLED'}
        scene = context.scene

        def draw(menu, ctx):
            if ctx.scene == scene:
                menu.layout.prop(scene.transform_orientation_slots[index], 'type', expand=True)

        title = text(context, tool.title() + ' Orientation',
                     {'move': '移动方向', 'rotate': '旋转方向', 'scale': '缩放方向'}[tool])
        context.window_manager.popup_menu(draw, title=title)
        return {'FINISHED'}
    import bpy
    return bpy.ops.transform.axismeld_custom_axis_name('INVOKE_DEFAULT', command=command)
