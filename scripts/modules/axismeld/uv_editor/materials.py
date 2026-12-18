# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""3ds Max-style one-based IDs backed solely by Blender material slots."""
from bpy.types import Menu

from . import can_edit, in_editor, material_filter, translate as t
from .material_filter import filter_id
from .geometry import maps
from .selection import select_mask


def _pick(context, index):
    obj = context.active_object
    if not obj or obj.type != 'MESH' or not 0 <= index < len(obj.material_slots):
        raise ValueError(t(context, 'No such material slot on the active mesh', '活动网格没有该材质槽'))
    obj.active_material_index = index
    fields = context.window_manager.axismeld_uv_fields
    fields.select_id = fields.assign_id = index + 1
    return {'FINISHED'}


def active(context, key, value):
    return _pick(context, value)


def _targets(context, index, expand, clear):
    result = {}
    found = False
    for m in maps(context):
        chosen = set()
        if index < len(m.obj.material_slots):
            chosen = {f for f in m.faces if f.material_index == index}
        if chosen:
            found = True
            if expand:
                chosen = {l.face for shell in m.shells if any(p.face in chosen for p in shell) for l in shell}
        if not clear:
            chosen.update(f for f in m.faces if m.face(f))
        # Changing the selection mode can invalidate BMesh references.
        result[m.obj.data.session_uid] = {i for i, f in enumerate(m.bm.faces) if f in chosen}
    if not found:
        raise ValueError(t(context, 'No visible UV faces with this ID', '没有此 ID 的可见 UV 面'))
    return result


def select(context, key, value):
    fields = context.window_manager.axismeld_uv_fields
    index = fields.select_id - 1
    if key == 'mat_shells' and filter_id(context):
        # A single UV shell may span several IDs. Expand across the filter,
        # without revealing faces the user had hidden beforehand.
        if fields.select_id not in material_filter.used(context):
            raise ValueError(t(context, 'No visible UV faces with this ID', '没有此 ID 的可见 UV 面'))
        material_filter.apply(context, 'mat_filter', 0)
    targets = _targets(context, index, key == 'mat_shells', fields.clear_mat_selection)
    if select_mask(context, 'face', 0) != {'FINISHED'}:
        return {'CANCELLED'}
    for m in maps(context):
        selected = targets[m.obj.data.session_uid]
        m.select(faces=[f for i, f in enumerate(m.bm.faces) if i in selected])
    return {'FINISHED'}


def assign(context, key, value):
    # object.material_slot_assign consumes the *mesh* selection, which may
    # include every visible face when UV sync is off. Use the same native
    # face field with the UV selection and validate every target before edits.
    targets = [(m, [f for f in m.faces if m.face(f)]) for m in maps(context)]
    targets = [(m, faces) for m, faces in targets if faces]
    if not targets:
        raise ValueError(t(context, 'Select complete UV faces', '请选择完整的 UV 面'))
    if key == 'mat_pick':
        indices = {f.material_index for _, faces in targets for f in faces}
        if len(indices) != 1 or any(not m.obj.material_slots for m, _ in targets):
            raise ValueError(t(context, 'Select faces with one material ID', '请选择具有同一材质 ID 的面'))
        return _pick(context, indices.pop())

    index = context.window_manager.axismeld_uv_fields.assign_id - 1
    for m, _ in targets:
        if index >= len(m.obj.material_slots) or not m.obj.data.is_editable:
            raise ValueError(t(context, 'Check the material slot and mesh permissions', '请先添加对应材质槽，确认网格可写') +
                             ' · ' + m.obj.name)
    filtered = filter_id(context)
    for m, faces in targets:
        for f in faces:
            f.material_index = index
        m.obj.active_material_index = index
        m.update()
    if filtered and filtered != index + 1:
        material_filter.apply(context, 'mat_filter', 0)
    return {'FINISHED'}


COMMANDS = {'mat_shells': select, 'mat_faces': select, 'mat_assign': assign, 'mat_pick': assign,
            'mat_filter': material_filter.apply}
VIEWS = {'mat_active': active}


def slot_name(context, obj, index):
    if not 0 <= index < len(obj.material_slots):
        return t(context, 'No material slot', '无材质槽')
    slot = obj.material_slots[index]
    return f'{index + 1}  ·  ' + (slot.name or t(context, 'Empty slot', '空材质槽'))


class IMAGE_MT_axismeld_uv_materials(Menu):
    bl_label = 'Mat ID'
    bl_translation_context = 'AxisMeldUV'

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return in_editor(context) and obj and obj.type == 'MESH'

    def draw(self, context):
        from .buttons import button
        obj = context.active_object
        selected = context.window_manager.axismeld_uv_fields.select_id - 1
        for i in range(len(obj.material_slots)):
            button(self.layout, context, 'mat_active', value=i, text=slot_name(context, obj, i),
                   icon='CHECKMARK' if i == selected else 'MATERIAL')


def filter_bar(layout, context):
    from .buttons import button
    current = filter_id(context)
    title = f'ID {current}' if current else t(context, 'All IDs', '全部 ID')
    row = layout.row(align=True)
    row.enabled = can_edit(context)
    row.ui_units_x = 5
    row.menu('IMAGE_MT_axismeld_uv_id_filter', icon='FILTER_FILLED' if current else 'FILTER',
             text=title, translate=False)
    if current:
        button(row, context, 'mat_filter', value=0, text='', icon='X')


class IMAGE_MT_axismeld_uv_id_filter(Menu):
    bl_label = 'Filter by Material ID'
    bl_translation_context = 'AxisMeldUV'

    @classmethod
    def poll(cls, context):
        return can_edit(context)

    def draw(self, context):
        from .buttons import button
        layout = self.layout
        active_id = filter_id(context)
        button(layout, context, 'mat_filter', text=t(context, 'All IDs', '全部 ID'),
               icon='CHECKMARK' if not active_id else 'BLANK1')
        for number, label in sorted(material_filter.used(context).items()):
            title = f'{number}  ·  {label}' if label else f'ID {number}'
            button(layout, context, 'mat_filter', text=title, value=number,
                   icon='CHECKMARK' if number == active_id else 'BLANK1')
        layout.separator()
        layout.label(text=t(context, 'UV + 3D visibility', 'UV 和 3D 同步显示'), icon='INFO', translate=False)
        button(layout, context, 'manage_materials', text=t(context, 'Select / Set ID…', '选择或指定 ID…'))
