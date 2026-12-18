# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Custom orientations in the native per-tool slots. No bpy import during catalog construction."""
from math import isfinite

SLOTS = {'move': 1, 'rotate': 2, 'scale': 3}
_ACTIONS = {
    'custom': ('Custom', 'Choose an orientation for this tool in the current scene',
               '自定义', '为当前场景中的此工具选择变换方向'),
    'component': ('Vertex Normal…', 'Name an orientation from one selected vertex normal',
                  '顶点法线…', '用一个已选顶点的法线创建命名方向'),
    'edge': ('Set To Edge…', 'Name an orientation from one selected edge',
             '沿所选边…', '用一条已选边创建命名方向'),
    'face': ('Set To Face…', 'Name an orientation from one selected face',
             '沿所选面…', '用一个已选面创建命名方向'),
    'object': ('Set To Object…', 'Name an orientation from the selected active object',
               '按所选物体…', '用唯一已选活动物体创建命名方向'),
    'reset': ('Reset to Scene', 'Use the scene orientation without deleting any custom orientations',
              '恢复场景方向', '恢复继承场景方向，保留已保存的自定义方向'),
}
ROWS = {
    'tools.' + tool + ('.axis.' if tool == 'rotate' else '.axis.custom.') + action:
    'custom_axis.' + tool + '.' + action for tool in SLOTS for action in _ACTIONS
}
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
    # Reject singular, reflected and sheared frames before Blender normalizes the columns.
    basis = ob.matrix_world.to_3x3().normalized()
    det = basis.determinant()
    if not isfinite(det) or abs(det - 1) > 1e-6:
        return None
    if action == 'object':
        return ob if context.mode == 'OBJECT' and tuple(context.selected_objects) == (ob,) else None
    if (context.mode != 'EDIT_MESH' or ob.type != 'MESH' or tuple(context.objects_in_mode) != (ob,)):
        return None
    mesh = ob.data
    domain = tuple(context.tool_settings.mesh_select_mode)
    counts = (mesh.total_vert_sel, mesh.total_edge_sel, mesh.total_face_sel)
    if ((action == 'component' and domain == (True, False, False) and counts == (1, 0, 0)) or
            (action == 'edge' and domain == (False, True, False) and counts == (2, 1, 0)) or
            (action == 'face' and domain == (False, False, True) and counts[2] == 1)):
        return ob
    return None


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
        if not slot.use or not slot.custom_orientation:
            return False, text(context, 'This tool has no custom override', '此工具未单独指定自定义方向')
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
    return bpy.ops.axismeld.custom_axis_name('INVOKE_DEFAULT', command=command)
