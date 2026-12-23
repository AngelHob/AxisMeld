# SPDX-License-Identifier: GPL-2.0-or-later
"""Share or split active Grease Pencil material references, preserving slot ownership."""

from collections import Counter

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import context_view, layer_cleanup, menubar_runtime, set_management
from .brush_presets import _text
from .generate_strokes import _require


SHARE = 'share_one_brush'
UNSHARE = 'remove_brush_sharing'
SUPPORTED = frozenset((SHARE, UNSHARE))
COMMANDS = frozenset('generate.' + suffix for suffix in SUPPORTED)
_ERRORS = (AttributeError, IndexError, KeyError, MemoryError, ReferenceError, RuntimeError, TypeError, ValueError)
_PAGE = 6


def _real_users(owner):
    return owner.users - int(owner.use_fake_user)


def _slot(obj):
    slots = obj.material_slots
    index = obj.active_material_index
    _require(0 <= index < len(slots) == len(obj.data.materials),
             'Every object needs an active material slot', '每个物体都需要有效的活动材质槽')
    slot = slots[index]
    mat = slot.material
    style = mat.grease_pencil if mat else None
    _require(style and not style.hide and not style.lock and style.show_stroke and
             style.color[3] > 0 and set_management.writable(mat) and not mat.asset_data and
             _real_users(mat) > 0 and not mat.animation_data and
             not (mat.node_tree and mat.node_tree.animation_data),
             'Use visible unlocked local stroke materials without animation or asset marks',
             '请使用可见、未锁定、无动画及资产标记的本地笔画材质')
    return index, slot.link, mat


def _plan(ctx, suffix, *, full=False):
    from .hotbox_generate import _view

    undo = ctx.preferences.edit
    _require(suffix in SUPPORTED and _view(ctx) and ctx.mode == 'OBJECT' and
             undo.use_global_undo and undo.undo_steps and set_management.writable(ctx.scene),
             'Use an idle local Maya viewport in Object Mode with Global Undo enabled',
             '请在空闲的本地 Maya 视区使用物体模式并启用全局撤销')
    active = ctx.active_object
    selected = tuple(ctx.selected_objects)
    _require(active in selected and (suffix == UNSHARE or len(selected) >= 2),
             'Select the active source and at least one other Grease Pencil object',
             '请选中活动来源和至少一个其他蜡笔物体')
    selectable = context_view.selectable(ctx)
    rows = []
    for obj in sorted(selected, key=lambda ob: (ob != active, ob.name)):
        _require(obj.type == 'GREASEPENCIL' and obj.mode == 'OBJECT' and
                 set_management.writable(obj) and set_management.writable(obj.data) and
                 obj in selectable and obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data)
                 and not obj.is_instancer and not obj.asset_data and not obj.data.asset_data,
                 'Select only visible editable local Grease Pencil objects',
                 '请只选择可见可编辑的本地蜡笔物体')
        rows.append((obj, *_slot(obj)))
    source = rows[0][3]
    changes = []
    for obj, index, link, mat in rows:
        if (mat == source if suffix == SHARE else _real_users(mat) <= 1):
            continue
        _require(link in {'OBJECT', 'DATA'} and not obj.material_slots[index].is_property_readonly('material')
                 and (link == 'OBJECT' or _real_users(obj.data) == 1),
                 'Data-linked target slots need single-user Grease Pencil data',
                 '数据槽目标必须使用单用户蜡笔数据')
        _require(not any(layer.hide or layer.lock or layer.lock_frame for layer in obj.data.layers)
                 and not any(group.hide or group.lock for group in obj.data.layer_groups),
                 'Show and unlock all target layers and groups first', '请先显示并解锁目标的全部图层和层组')
        changes.append((obj, index, link, mat))
    _require(changes, 'The active slots already share this material' if suffix == SHARE else
             'No active material has multiple real users',
             '活动槽已共享此材质' if suffix == SHARE else '没有活动材质被多个真实用户共用')
    losses = Counter(row[3] for row in changes)
    protect = []
    for mat, count in losses.items():
        _require(count <= _real_users(mat), 'Ambiguous material ownership', '材质归属不明确')
        if count == _real_users(mat) and not mat.use_fake_user:
            _require(not mat.is_property_readonly('use_fake_user'),
                     'Cannot preserve the replaced material', '无法保留被替换的材质')
            protect.append(mat)
    if full:
        _require(not layer_cleanup._shared(ctx, {row[0] for row in changes}),
                 'Targets shared across scenes or collection instances are protected',
                 '目标由其他场景或集合实例共用，不能更改')
    stamp = (suffix, ctx.window.as_pointer(), ctx.workspace.session_uid, ctx.scene.session_uid,
             ctx.view_layer.as_pointer(), ctx.space_data.as_pointer(), ctx.scene.frame_current_final,
             active.session_uid, tuple((o.session_uid, o.name, o.data.session_uid, o.data.users,
                                        len(o.material_slots), i, link, m.session_uid, m.name,
                                        m.users, m.use_fake_user) for o, i, link, m in rows))
    return stamp, source, changes, protect


def available(context, suffix, *, cache=None):
    try:
        _plan(context, suffix.removeprefix('generate.'))
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _text(
            'Grease Pencil material slots are unavailable', '无法使用蜡笔材质槽')


def target(context, suffix, *, cache=None):
    try:
        return _plan(context, suffix.removeprefix('generate.'))[0]
    except _ERRORS:
        return None


def run(context, suffix, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    stamp = target(context, suffix)
    if not stamp:
        return {'CANCELLED'}

    def open_dialog(ctx, _token):
        if ctx.window.modal_operators or target(ctx, stamp[0]) != stamp:
            return {'CANCELLED'}
        return bpy.ops.grease_pencil.axismeld_ink_sharing('INVOKE_DEFAULT', True, suffix=stamp[0])

    return _after_hotbox_release(context, open_dialog, defer=True)


def _apply(op, source, changes, protect):
    copies, touched, flags = [], [], []
    try:
        if op.suffix == UNSHARE:
            for _, _, _, old in changes:
                mat = old.copy()
                copies.append(mat)
                if mat == old or not mat.grease_pencil or mat.asset_data:
                    raise RuntimeError
                if mat.use_fake_user:
                    mat.use_fake_user = False
        for mat in protect:
            flags.append(mat)
            mat.use_fake_user = True
            if not mat.use_fake_user:
                raise RuntimeError
        for n, row in enumerate(changes):
            obj, index, link, old = row
            slot = obj.material_slots[index]
            if slot.link != link or slot.material != old:
                raise RuntimeError
            new = copies[n] if copies else source
            touched.append(row)
            slot.material = new
            slot = obj.material_slots[index]
            if slot.link != link or slot.material != new or obj.active_material_index != index:
                raise RuntimeError
        return {'FINISHED'}
    except _ERRORS:
        incomplete = False
        for obj, index, link, old in reversed(touched):
            try:
                slot = obj.material_slots[index]
                if slot.link != link:
                    raise RuntimeError
                if slot.material != old:
                    slot.material = old
                if obj.material_slots[index].material != old:
                    raise RuntimeError
            except _ERRORS:
                incomplete = True
        for mat in reversed(flags):
            try:
                if _real_users(mat) < 1:
                    raise RuntimeError
                mat.use_fake_user = False
                if mat.use_fake_user:
                    raise RuntimeError
            except _ERRORS:
                incomplete = True
        for mat in reversed(copies):
            try:
                if mat.users:
                    raise RuntimeError
                bpy.data.materials.remove(mat, do_unlink=False)
            except _ERRORS:
                incomplete = True
        if incomplete:
            op.report({'WARNING'}, _text('Incomplete recovery. Undo this operation.', '恢复不完整，请撤销本次操作。'))
            return {'FINISHED'}
        op.report({'WARNING'}, _text('Material assignment failed. Original slots restored.',
                                    '材质指派失败，原槽已恢复。'))
        return {'CANCELLED'}


class GREASE_PENCIL_OT_axismeld_ink_sharing(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_ink_sharing'
    bl_label = 'Grease Pencil Material Sharing'
    bl_options = {'INTERNAL', 'UNDO'}

    suffix: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})
    confirm: BoolProperty(default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, source, changes, protect = _plan(context, self.suffix, full=True)
            self._source_name = context.active_object.name + ' · ' + source.name
            protected = set(protect)
            self._rows = tuple((obj.name, index, link, mat.name, mat in protected)
                               for obj, index, link, mat in changes)
        except _ERRORS as exc:
            if isinstance(exc, ValueError):
                self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        self.page = 1
        self.confirm = False
        title = (_text('Share Active Grease Pencil Material Slots', '共享蜡笔活动槽材质') if self.suffix == SHARE else
                 _text('Make Active Grease Pencil Materials Single User', '蜡笔活动槽材质独立化'))
        return context.window_manager.invoke_props_dialog(
            self, width=485, title=title, confirm_text=_text('Apply', '应用'), translate=False)

    def draw(self, context):
        layout = self.layout
        if self.suffix == SHARE:
            layout.label(text=_text('Source · ', '来源 · ') + self._source_name, icon='MATERIAL', translate=False)
            layout.label(text=_text('Later edits to this material affect all its users.',
                                    '以后编辑此材质会影响它的所有用户。'), translate=False)
        else:
            layout.label(text=_text('One copy per changed slot. Referenced images remain shared.',
                                    '每个变更槽独立复制材质，引用图像仍共享。'), translate=False)
        layout.label(text=_text('All layers and frames using each slot. No brush changes.',
                                '影响各槽对应的全部图层和帧，不改笔刷。'), icon='INFO', translate=False)
        total = len(self._rows)
        pages = (total + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_text('Page', '页') + f' (1–{pages})', translate=False)
        first = (min(self.page, pages) - 1) * _PAGE
        box = layout.box().column(align=True)
        for name, index, link, material, keep in self._rows[first:first + _PAGE]:
            kind = _text('Object', '物体') if link == 'OBJECT' else _text('Data', '数据')
            box.label(text=f'{name} · {kind} {index + 1} · {material}',
                      icon='FAKE_USER_ON' if keep else 'MATERIAL', translate=False)
        if any(row[-1] for row in self._rows):
            layout.label(text=_text('Enable Fake User for marked materials losing their last user.',
                                    '标记材质将失去最后一个用户，启用伪用户保留。'),
                         icon='FAKE_USER_ON', translate=False)
        layout.prop(self, 'confirm', text=_text('Change listed active slots', '更改清单内活动槽') + f' ({total})',
                    translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source or not self.confirm:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            try:
                stamp, material, changes, protect = _plan(bpy.context, self.suffix, full=True)
            except _ERRORS:
                stamp = None
            if stamp and stamp == self._stamp:
                return _apply(self, material, changes, protect)
        self.report({'WARNING'}, _text('Selection or material slots changed. Reopen the command.',
                                      '选择或材质槽已变化，请重新打开。'))
        return {'CANCELLED'}


classes = (GREASE_PENCIL_OT_axismeld_ink_sharing,)
