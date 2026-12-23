# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-only receipts for pausing static modeling stacks on selected meshes."""

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, IntProperty

from . import context_history as history, menubar_runtime, smooth_display, smooth_proxy
from .cleanup_selection import _text


_TYPES = frozenset({
    'ARRAY', 'BEVEL', 'CAST', 'DECIMATE', 'EDGE_SPLIT', 'LAPLACIANSMOOTH', 'MIRROR',
    'SCREW', 'SIMPLE_DEFORM', 'SMOOTH', 'SOLIDIFY', 'SUBSURF', 'TRIANGULATE',
    'WEIGHTED_NORMAL', 'WELD', 'WIREFRAME',
})
_PENDING = {}
_PAGE = 9
_ERRORS = history._ERRORS + (LookupError, ArithmeticError)
_epoch = 0


@persistent
def _reset(_):
    global _epoch
    _epoch += 1
    _PENDING.clear()


@persistent
def _changed(_scene, graph):
    if not _PENDING:
        return
    # Once an external operation resumes any part of a batch for this owner,
    # do not revive an old authorization if the user subsequently hides it.
    for update in graph.updates:
        obj = update.id.original
        if isinstance(obj, bpy.types.Object) and obj.session_uid in _PENDING:
            if any(m.show_viewport for m in obj.modifiers):
                _PENDING.pop(obj.session_uid, None)


@persistent
def _undo(_):
    global _epoch
    _epoch += 1
    if _PENDING:
        for obj in bpy.data.objects:
            if obj.session_uid in _PENDING and any(m.show_viewport for m in obj.modifiers):
                _PENDING.pop(obj.session_uid, None)


def _hooks():
    h = bpy.app.handlers
    return ((h.load_pre, _reset), (h.depsgraph_update_post, _changed),
            (h.undo_post, _undo), (h.redo_post, _undo))


def _selected(context):
    undo = context.preferences.edit
    view = context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or view.use_local_collections or not context.scene.is_editable or
            context.screen.is_animation_playing or context.window_manager.is_interface_locked or
            not undo.use_global_undo or not undo.undo_steps or context.tool_settings.use_keyframe_insert_auto):
        return ()
    objects = tuple(context.selected_objects)
    if (not 1 <= len(objects) <= 32 or context.active_object not in objects or
            any(o.type != 'MESH' or o.mode != 'OBJECT' for o in objects) or
            sum(len(o.modifiers) for o in objects) > 128):
        return ()
    return tuple(sorted(objects, key=lambda obj: obj.session_uid))


def _safe(obj):
    if (obj.session_uid in smooth_display._owned or obj.session_uid in smooth_proxy._pairs or
            obj.hide_select or obj.is_evaluated or obj.data.users != 1 or obj.data.shape_keys or
            obj.parent or obj.constraints or obj.rigid_body or obj.rigid_body_constraint or
            obj.instance_type != 'NONE' or obj.particle_systems or
            any(not block.is_editable or block.library or block.override_library or block.animation_data
                for block in (obj, obj.data))):
        return False
    return all(m.type in _TYPES and m.persistent_uid > 0 and not m.is_property_readonly('show_viewport')
               and not any(getattr(m, prop, None) for prop in history._SLOTS.get(m.type, ()))
               for m in obj.modifiers)


def available(context, restore):
    objects = _selected(context)
    if not objects or not all(_safe(o) for o in objects):
        return False
    if restore:
        return any(o.session_uid in _PENDING for o in objects)
    return any(o.session_uid not in _PENDING and any(m.show_viewport for m in o.modifiers)
               for o in objects)


def _independent(context, objects):
    # Reject object and collection consumers such as simulation inputs, drivers,
    # collection instances and node groups, including indirect parent collections.
    refs = bpy.data.user_map(subset={block for o in objects for block in (o, o.data)})
    parents = set()
    for obj in objects:
        if (tuple(obj.users_scene) != (context.scene,) or refs[obj.data] - {obj} or
                refs[obj] - set(obj.users_collection) - {context.scene}):
            return False
        parents.update(obj.users_collection)
    checked = set()
    while parents:
        if len(checked) + len(parents) > 256:
            return False
        checked.update(parents)
        users = bpy.data.user_map(subset=parents)
        parents = set()
        for collection, owners in users.items():
            if getattr(collection, 'animation_data', None):
                return False
            for owner in owners:
                if owner == context.scene:
                    continue
                if not isinstance(owner, bpy.types.Collection):
                    return False
                if owner not in checked:
                    parents.add(owner)
    anim = context.scene.animation_data
    return not anim or not anim.drivers


def _signature(obj):
    # persistent_uid can repeat when recreating a same-named modifier.
    stack = []
    for mod in obj.modifiers:
        settings = []
        for prop in mod.bl_rna.properties:
            key = prop.identifier
            if (prop.is_readonly or key in {'show_viewport', 'show_expanded', 'is_active'} or
                    prop.type not in {'BOOLEAN', 'INT', 'FLOAT', 'ENUM', 'STRING'}):
                continue
            value = getattr(mod, key)
            if getattr(prop, 'is_array', False):
                value = tuple(value)
            elif isinstance(value, set):
                value = frozenset(value)
            settings.append((key, value))
        stack.append((mod.type, mod.name, mod.persistent_uid, mod.as_pointer(),
                      mod.show_render, tuple(settings)))
    return history._identity(obj), tuple(stack)


def _plan(context, restore):
    objects = _selected(context)
    if (not objects or not all(_safe(o) for o in objects) or
            set(objects) != {o for o in context.view_layer.objects if o.select_get(view_layer=context.view_layer)} or
            not set(objects).issubset(context.selectable_objects) or not _independent(context, objects)):
        raise ValueError
    snapshot, labels, targets, records = [], [], [], {}
    for obj in objects:
        uid = obj.session_uid
        signature = _signature(obj)
        flags = tuple(m.show_viewport for m in obj.modifiers)
        pending = _PENDING.get(uid)
        snapshot.append((signature, flags, pending))
        if pending and (pending[0] != signature or any(flags)):
            raise ValueError
        if restore:
            if not pending:
                continue
            mask = pending[1]
        elif pending or not any(flags):
            continue
        else:
            mask = flags
        records[uid] = (signature, mask)
        for modifier, include in zip(obj.modifiers, mask):
            if include:
                targets.append(modifier)
                labels.append((obj.name, modifier.name))
    if not targets:
        raise ValueError
    stamp = (_epoch, context.workspace.session_uid, context.active_object.session_uid,
             restore, tuple(snapshot), tuple(labels))
    return stamp, targets, records


class NODE_OT_axismeld_node_evaluation(bpy.types.Operator):
    bl_idname = 'node.axismeld_node_evaluation'
    bl_label = 'Selected Viewport Modifiers'
    bl_options = {'INTERNAL', 'UNDO'}

    restore: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        for hooks, fn in _hooks():
            if fn not in hooks:
                hooks.append(fn)

    @classmethod
    def unregister(cls):
        _reset(None)
        for hooks, fn in _hooks():
            if fn in hooks:
                hooks.remove(fn)

    def _reject(self, context):
        self.report({'WARNING'}, _text(context, 'Unsafe or changed selection or stack. Check Modifier Properties.',
                                      '选区或修改器栈已变化或不适用，请检查修改器属性。'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return self._reject(context)
        try:
            self._snapshot = _plan(context, self.restore)[0]
        except _ERRORS:
            return self._reject(context)
        self._pages = (len(self._snapshot[-1]) + _PAGE - 1) // _PAGE
        action = _text(context, 'Restore', '恢复') if self.restore else _text(context, 'Pause', '暂停')
        return context.window_manager.invoke_props_dialog(
            self, width=485, title=_text(context, 'Selected Viewport Modifiers', '所选物体的视窗修改器'),
            confirm_text=action, translate=False)

    def check(self, context):
        if self.page > self._pages:
            self.page = self._pages
        return True

    def draw(self, context):
        ui = self.layout
        labels = self._snapshot[-1]
        action = (_text(context, 'Restore only previously paused modifiers', '仅恢复此前由本工具暂停的修改器')
                  if self.restore else _text(context, 'Pause currently enabled modifiers', '暂停当前已开启的修改器'))
        ui.label(text=f'{action} ({len(labels)})', translate=False)
        ui.label(text=_text(context, 'Affects evaluated geometry in all views. Render switches stay unchanged.',
                            '影响所有视窗的求值几何，渲染开关不变。'), translate=False)
        ui.label(text=_text(context, 'Switches save with the file. Restore before changing the stack or reopening.',
                            '开关随文件保存。请在改栈或重开前恢复。'), translate=False, icon='INFO')
        if self._pages > 1:
            ui.prop(self, 'page', text=_text(context, 'Page', '页码') + f' / {self._pages}', translate=False)
        start = (min(self.page, self._pages) - 1) * _PAGE
        for owner, name in labels[start:start + _PAGE]:
            row = ui.split(factor=0.5)
            row.label(text=owner, translate=False)
            row.label(text=name, translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not hasattr(self, '_snapshot'):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                current, targets, records = _plan(context, self.restore)
                if current != self._snapshot:
                    return self._reject(context)
                result = history._bulk_apply(self, context, targets, self.restore)
                if 'FINISHED' in result and all(m.show_viewport == self.restore for m in targets):
                    if self.restore:
                        for uid in records:
                            _PENDING.pop(uid, None)
                    else:
                        _PENDING.update(records)
                return result
        except _ERRORS:
            return self._reject(context)


classes = (NODE_OT_axismeld_node_evaluation,)
