# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Detach reviewed mesh materials, preserving slot order, face indices and material IDs."""

from collections import Counter
from hashlib import blake2b

import bpy
from bpy.props import BoolProperty, BoolVectorProperty, IntProperty, StringProperty

from . import context_materials as materials, context_view, layer_cleanup as layer, menubar_runtime
from .cleanup_selection import _text
from .translations import iface


KEY = 'edit.detach_selected_materials'
COMMANDS = frozenset((KEY,))
_LIMIT = 32
_PAGE = 4
_PICK = 'Select visible independent local meshes with data-linked material slots'
_UNSAFE = 'Animated, shared, linked, instanced or modified meshes are protected'
_MATERIAL = 'Use editable local materials with known mesh slot users and no animation or drivers'
_STALE = 'The selection, slot assignments or material users changed. Reopen the command.'
_ERRORS = layer._ERRORS + (IndexError, MemoryError, OverflowError)


def _static(item):
    return materials._local(item) and not item.asset_data and not item.animation_data and not item.is_evaluated


def _scope(ctx, command):
    reason = layer._reason(ctx, layer.PATHS)
    if reason:
        raise ValueError(reason)
    if (command != KEY or not materials._active(ctx) or ctx.tool_settings.use_keyframe_insert_auto or
            ctx.screen.is_scrubbing or bpy.app.is_job_running('RENDER') or bpy.app.is_job_running('OBJECT_BAKE')):
        raise ValueError(_PICK)
    objects = tuple(sorted(ctx.selected_objects, key=lambda o: o.session_uid))
    if not 1 <= len(objects) <= _LIMIT or set(ctx.selected_editable_objects) != set(objects):
        raise ValueError(_PICK)
    count = 0
    owners = []
    for obj in objects:
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.hide_select or obj.data.users != 1 or
                obj.data.is_editmode or not obj.data.polygons or not obj.material_slots or
                len(obj.material_slots) != len(obj.data.materials) or
                not obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or
                context_view.camera_hidden(ctx, obj)):
            raise ValueError(_PICK)
        if (not _static(obj) or not _static(obj.data) or obj.modifiers or obj.data.shape_keys or
                obj.parent or obj.constraints or obj.particle_systems or obj.is_instancer or
                obj.instance_collection or obj.rigid_body or obj.rigid_body_constraint):
            raise ValueError(_UNSAFE)
        slots = []
        for slot in obj.material_slots:
            if slot.link != 'DATA' or slot.is_property_readonly('material'):
                raise ValueError(_PICK)
            mat = slot.material
            if mat:
                count += 1
                if count > _LIMIT:
                    raise ValueError('Select at most 32 occupied material slots')
                if (not _static(mat) or mat.use_extra_user or mat.is_grease_pencil or
                        (not mat.use_fake_user and mat.is_property_readonly('use_fake_user')) or
                        (mat.node_tree and mat.node_tree.animation_data)):
                    raise ValueError(_MATERIAL)
            slots.append((layer._id(mat), mat.users, mat.use_fake_user) if mat else ())
        if not any(slots):
            raise ValueError(_PICK)
        owners.append((layer._id(obj), layer._id(obj.data), obj.active_material_index, tuple(slots)))
    token = menubar_runtime.source_token(ctx)
    if not token:
        raise ValueError(_STALE)
    return (command, token, ctx.workspace.session_uid, layer._id(ctx.scene), ctx.view_layer.as_pointer(),
            ctx.space_data.as_pointer(), ctx.scene.frame_current_final, ctx.active_object.session_uid,
            tuple(owners)), objects


def available(context, command=KEY):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _PICK


def target(context, command=KEY):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def _faces(mesh):
    values = materials._indices(mesh)
    if values is None:
        return (len(mesh.polygons), None), Counter({0: len(mesh.polygons)})
    counts = Counter(values)
    if any(not 0 <= index < len(mesh.materials) for index in counts):
        raise ValueError(_PICK)
    return (len(values), blake2b(values, digest_size=24).digest()), counts


def _users(ctx, objects, mats):
    selected = set(objects)
    if (materials._targets(ctx) != objects or not selected.issubset(context_view.selectable(ctx)) or
            layer._shared(ctx, selected)):
        raise ValueError(_UNSAFE)
    regular = {ctx.scene.collection, *ctx.scene.collection.children_recursive}
    users = bpy.data.user_map(subset=selected | {o.data for o in objects} | mats)
    for obj in objects:
        if users[obj.data] - {obj}:
            raise ValueError(_UNSAFE)
        for owner in users[obj]:
            if (layer._reads_driver(owner, obj) or
                    layer._reads_driver(getattr(owner, 'node_tree', None), obj)):
                raise ValueError(_UNSAFE)
            if owner == ctx.scene:
                continue
            if owner not in regular or owner.objects.get(obj.name) != obj:
                raise ValueError(_UNSAFE)

    # Count distinct DATA slots, never objects sharing the same mesh.
    refs = {mat: [] for mat in mats}
    seen = set()
    for owner in ctx.scene.objects:
        if owner.type != 'MESH' or owner.data in seen:
            continue
        mesh = owner.data
        seen.add(mesh)
        for index, mat in enumerate(mesh.materials):
            if mat in refs:
                refs[mat].append((mesh.session_uid, index))
    for mat, slots in refs.items():
        if (not slots or mat.users - int(mat.use_fake_user) != len(slots) or
                any(not isinstance(user, bpy.types.Mesh) or user not in seen for user in users[mat])):
            raise ValueError(_MATERIAL)
    return tuple(sorted((mat.session_uid, tuple(sorted(slots))) for mat, slots in refs.items()))


def _plan(ctx, command):
    source, objects = _scope(ctx, command)
    mats = {mat for obj in objects for mat in obj.data.materials if mat}
    refs = _users(ctx, objects, mats)
    faces, rows, bindings = [], [], []
    for obj in objects:
        stamp, counts = _faces(obj.data)
        faces.append(stamp)
        for index, mat in enumerate(obj.data.materials):
            if not mat:
                continue
            if obj.material_slots[index].material != mat:
                raise ValueError(_STALE)
            rows.append((obj.name, index, mat.name, counts[index], mat.session_uid,
                         mat.users - int(mat.use_fake_user), mat.use_fake_user))
            bindings.append((obj, index, mat))
    return (source, refs, tuple(faces), tuple(rows)), objects, bindings


def _last(rows, flags):
    pending = Counter(row[4] for row, chosen in zip(rows, flags) if chosen)
    return {uid for _, _, _, _, uid, users, _ in rows if pending[uid] == users}


def _commit(op, ctx, stamp, objects, bindings, last):
    changes = [entry for entry, chosen in zip(bindings, op.flags) if chosen]
    totals = Counter(mat for _, _, mat in changes)
    initial = {mat: mat.users for mat in totals}
    protection, touched = [], []
    try:
        for mat in totals:
            if mat.session_uid in last and not mat.use_fake_user:
                if not op.keep:
                    raise ValueError
                protection.append(mat)
                mat.use_fake_user = True
                if not mat.use_fake_user:
                    raise ValueError
        for obj, index, mat in changes:
            slot = obj.material_slots[index]
            if slot.material != mat or slot.link != 'DATA' or mat.users <= 1:
                raise ValueError
            touched.append((obj, index, mat))
            slot.material = None
            if obj.data.materials[index] is not None or obj.material_slots[index].material is not None:
                raise ValueError
        if any(m.users != initial[m] - n + int(m in protection) for m, n in totals.items()):
            raise ValueError
        for obj, record, faces in zip(objects, stamp[0][-1], stamp[2]):
            if (len(obj.material_slots) != len(record[3]) or obj.active_material_index != record[2] or
                    _faces(obj.data)[0] != faces):
                raise ValueError
    except Exception:
        incomplete = False
        for obj, index, mat in reversed(touched):
            try:
                slot = obj.material_slots[index]
                if slot.material is None and slot.link == 'DATA':
                    slot.material = mat
                incomplete |= obj.data.materials[index] != mat
            except Exception:
                incomplete = True
        for mat in reversed(protection):
            try:
                if mat.use_fake_user and mat.users > 1 and mat.users == initial[mat] + 1:
                    mat.use_fake_user = False
                incomplete |= mat.use_fake_user
            except Exception:
                incomplete = True
        if incomplete:
            op.report({'ERROR'}, _text(ctx, 'Incomplete restoration. Undo this operation.',
                                       '恢复不完整，请撤销本次操作。'))
            return {'FINISHED'}
        op.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}
    return {'FINISHED'}


def _reset(self, _context):
    self.keep = False
    self.confirm = False


def _unconfirm(self, _context):
    self.confirm = False


def _label(layout, label, name):
    for offset in range(0, len(name), 27):
        layout.label(text=(label if not offset else '    ') + name[offset:offset + 27], translate=False)


class MATERIAL_OT_axismeld_material_detach(bpy.types.Operator):
    bl_idname = 'material.axismeld_material_detach'
    bl_label = 'Detach Selected Mesh Materials'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(default=KEY, options={'HIDDEN', 'SKIP_SAVE'})
    flags: BoolVectorProperty(size=_LIMIT, options={'SKIP_SAVE'}, update=_reset)
    page: IntProperty(default=1, min=1, max=_LIMIT // _PAGE, options={'SKIP_SAVE'})
    keep: BoolProperty(default=False, options={'SKIP_SAVE'}, update=_unconfirm)
    confirm: BoolProperty(default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp = _plan(context, self.command)[0]
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _PICK))
            return {'CANCELLED'}
        self.flags = (False,) * _LIMIT
        self.page = 1
        self.keep = self.confirm = False
        return context.window_manager.invoke_props_dialog(
            self, width=610, title=_text(context, 'Detach Selected Mesh Materials', '解除所选网格材质绑定'),
            confirm_text=_text(context, 'Detach', '解除绑定'), translate=False)

    def check(self, context):
        self.page = min(self.page, (len(self._stamp[-1]) + _PAGE - 1) // _PAGE)
        return True

    def draw(self, context):
        rows = self._stamp[-1]
        last = _last(rows, self.flags)
        protect = {r[4] for r in rows if r[4] in last and not r[6]}
        layout = self.layout
        pages = (len(rows) + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页') + f' (1–{pages})', translate=False)
        start = (min(self.page, pages) - 1) * _PAGE
        for i in range(start, min(start + _PAGE, len(rows))):
            obj, index, mat, faces, uid, users, fake = rows[i]
            col = layout.box().column(align=True)
            _label(col, _text(context, 'Mesh · ', '网格 · '), obj)
            _label(col, _text(context, 'Material · ', '材质 · '), mat)
            title = _text(context, f'Slot {index + 1} · {faces:,} faces · {users} references',
                          f'槽 {index + 1} · {faces:,} 个面 · {users} 处引用')
            col.prop(self, 'flags', index=i, text=title, translate=False)
            if uid in last:
                warning = (_text(context, 'Last reference · Fake User already enabled',
                                 '最后引用 · 已启用假用户') if fake else
                           _text(context, 'Last reference · Fake User required', '最后引用 · 需要启用假用户'))
                col.label(text=warning, icon='INFO' if fake else 'ERROR', translate=False)
        count = sum(self.flags[:len(rows)])
        if protect:
            n = len(protect)
            layout.prop(self, 'keep', text=_text(context,
                        f'Enable Fake User on the {n} marked materials losing their last reference',
                        f'为清单内将失去最后引用的 {n} 个未保护材质启用假用户'), translate=False)
        layout.label(text=_text(context, 'Keep materials, empty slots and face indices. Appearance may change.',
                                '保留材质、空槽及面索引，外观可能变化。'), translate=False)
        confirm = layout.row()
        confirm.enabled = count > 0 and (not protect or self.keep)
        confirm.prop(self, 'confirm', text=_text(context,
                     f'Detach {count} checked slots across all pages. Affects viewport and rendering.',
                     f'解除所有页勾选的 {count} 处绑定，影响视口和渲染。'), translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if (not stamp or not self.confirm or self.command != KEY or
                not any(self.flags[:len(stamp[-1])])):
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, stamp[0][1], True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                try:
                    actual, objects, bindings = _plan(ctx, self.command)
                    if actual == stamp:
                        last = _last(actual[-1], self.flags)
                        if not self.keep and any(row[4] in last and not row[6] for row in actual[-1]):
                            return {'CANCELLED'}
                        return _commit(self, ctx, stamp, objects, bindings, last)
                except _ERRORS as exc:
                    self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
                    return {'CANCELLED'}
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.material.axismeld_material_detach('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {KEY: lambda context: available(context, KEY)[0]}
classes = (MATERIAL_OT_axismeld_material_detach,)
