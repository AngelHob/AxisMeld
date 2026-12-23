# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object H policy and one-shot inclusion of the last locally hidden batch."""

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty

from .custom_axis import text


_RULES = (
    ('GROUP', 'Hide Together, Show Together', '整组隐藏，再次显示'),
    ('EACH', 'Invert Each Object', '逐物体反转'),
    ('ACTIVE', 'Use Active Object for All', '按活动物体统一反转'),
)
_rule = 'GROUP'
_MAX_NAMES = 8


@persistent
def _clear(_unused):
    from . import modeling_common_ops as display
    display._hidden_batches.clear()
    display._pending_toggle = None


def _previous(context, selected):
    from . import modeling_common_ops as display
    if not display._pending_toggle:
        return ()
    (owner, uids), active_uid = display._pending_toggle
    if owner != display._hide_scope(context):
        return ()
    layer = context.view_layer
    if selected:
        if len(uids) > _MAX_NAMES:
            return ()
    else:
        active = layer.objects.active
        if not active or active.session_uid != active_uid or active_uid not in uids:
            return ()
    batch = tuple(obj for obj in layer.objects if obj.session_uid in uids)
    if len(batch) != len(uids) or any(obj in selected or not obj.is_editable or
                                     not obj.hide_get(view_layer=layer) for obj in batch):
        return ()
    return batch


def _targets(context, *, options=False):
    from . import modeling_common_ops as display
    if not display._object_mode(context):
        return (), ()
    selected = display._selected_flags(context)
    if not selected:
        return (), _previous(context, ())
    if not display._editable(selected):
        return (), ()
    return selected, _previous(context, selected) if options else ()


def available(context):
    selected, previous = _targets(context)
    return bool(previous or (selected and (_rule != 'ACTIVE' or context.view_layer.objects.active in selected)))


def _stamp(context, selected, previous):
    from . import menubar_runtime, modeling_common_ops as display
    token = menubar_runtime.source_token(context)
    if not token or not (selected or previous):
        return None
    layer = context.view_layer
    active = layer.objects.active

    def state(objects):
        return tuple((obj.session_uid, obj.name, obj.hide_get(view_layer=layer)) for obj in objects)

    return (token, display._hide_scope(context), active.session_uid if active else None,
            state(selected), state(previous), _rule)


def _apply(context, operator, rule, selected, previous, *, remember=False):
    global _rule
    from . import modeling_common_ops as display
    layer = context.view_layer
    active = layer.objects.active
    objects = selected + previous
    if not objects or (rule == 'ACTIVE' and active not in objects):
        operator.report({'WARNING'}, text(context, 'Select an active object in the target group',
                                         '请在目标组中选择活动物体'))
        return {'CANCELLED'}
    before = {obj: obj.hide_get(view_layer=layer) for obj in objects}
    hide = not (before[active] if rule == 'ACTIVE' else all(before.values()))
    changes = {obj: not old for obj, old in before.items() if rule == 'EACH' or old != hide}
    try:
        for obj, value in changes.items():
            obj.hide_set(value, view_layer=layer)
        if any(obj.hide_get(view_layer=layer) != value for obj, value in changes.items()):
            raise RuntimeError
        # Blender clears BASE_SELECTED on hide. Reselect the whole group only when
        # H brings it back with no intervening selection and all members selectable.
        if previous and not selected and not hide:
            layer.update()
            if (layer.objects.active == active and not display._selected_flags(context) and
                    set(previous).issubset(context.selectable_objects)):
                for obj in previous:
                    obj.select_set(True, view_layer=layer)
                if set(display._selected_flags(context)) != set(previous):
                    raise RuntimeError
    except (ReferenceError, RuntimeError, TypeError, ValueError):
        try:
            for obj in changes:
                if obj.hide_get(view_layer=layer) != before[obj]:
                    obj.hide_set(before[obj], view_layer=layer)
            layer.update()
            for obj in selected:
                if not obj.select_get(view_layer=layer):
                    obj.select_set(True, view_layer=layer)
            if layer.objects.active != active:
                layer.objects.active = active
            if (any(obj.hide_get(view_layer=layer) != old for obj, old in before.items()) or
                    set(display._selected_flags(context)) != set(selected)):
                raise RuntimeError
        except (ReferenceError, RuntimeError, TypeError, ValueError):
            operator.report({'ERROR'}, text(context, 'Incomplete rollback. Undo this operation.',
                                           '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        operator.report({'WARNING'}, text(context, 'Could not change visibility', '无法更改可见性'))
        return {'CANCELLED'}
    display._remember_hidden(context, {obj.session_uid for obj, hidden in changes.items() if hidden},
                             toggle=True, active=active)
    if remember:
        _rule = rule
    return {'FINISHED'}


def toggle(context, operator):
    return _apply(context, operator, _rule, *_targets(context))


class VIEW3D_OT_axismeld_visibility_options(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_visibility_options'
    bl_label = 'Toggle Show/Hide Options'
    bl_options = {'INTERNAL', 'UNDO'}

    rule: EnumProperty(items=tuple((key, en, '') for key, en, _ in _RULES), options={'SKIP_SAVE'})
    include_previous: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        if _clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(_clear)

    @classmethod
    def unregister(cls):
        global _rule
        _rule = 'GROUP'
        _clear(None)
        if _clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(_clear)

    @classmethod
    def poll(cls, context):
        return any(_targets(context))

    def invoke(self, context, event):
        selected, previous = _targets(context, options=True)
        self._original = _stamp(context, selected, previous)
        if not self._original:
            return {'CANCELLED'}
        self.rule = _rule
        self.include_previous = False
        self._active = context.view_layer.objects.active.name if context.view_layer.objects.active else ''
        return context.window_manager.invoke_props_dialog(
            self, width=410, title=text(context, 'Toggle Show/Hide Options', '切换显示与隐藏选项'),
            translate=False, confirm_text=text(context, 'Apply and Remember', '应用并记住规则'))

    def draw(self, context):
        layout = self.layout
        selected, previous = self._original[3:5]
        layout.label(text=text(context, 'H in this session', '本次会话的 H 键规则'), translate=False)
        col = layout.column(align=True)
        for key, en, zh in _RULES:
            col.prop_enum(self, 'rule', key, text=text(context, en, zh), translate=False)
        if self.rule == 'ACTIVE':
            layout.label(text=text(context, 'Active instead of first selected', '用活动物体代替首选物体') +
                         ' · ' + (self._active or '—'), translate=False)
        if selected:
            layout.label(text=text(context, 'Selected', '当前选择') + f' · {len(selected)}', translate=False)
        if previous:
            box = layout.box()
            if selected:
                label = text(context, 'Include last H batch this time only', '仅本次加入上次 H 隐藏的物体')
                box.prop(self, 'include_previous', text=f'{label} ({len(previous)})', translate=False)
            else:
                label = text(context, 'Show last H batch without selecting', '显示上次 H 隐藏的物体，不重新选择')
                box.label(text=f'{label} ({len(previous)})', translate=False)
            for _, name, _ in previous[:_MAX_NAMES]:
                box.label(text=name, translate=False)
            if len(previous) > _MAX_NAMES:
                box.label(text=f'… +{len(previous) - _MAX_NAMES}', translate=False)

    def execute(self, context):
        from . import menubar_runtime
        stamp = getattr(self, '_original', None)
        source = menubar_runtime._from_token(context, stamp[0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                selected, previous = _targets(ctx, options=True)
                if stamp == _stamp(ctx, selected, previous):
                    if selected and not self.include_previous:
                        previous = ()
                    return _apply(ctx, self, self.rule, selected, previous, remember=True)
        self.report({'WARNING'}, text(context, 'View, selection or visibility changed. Confirm again.',
                                      '视图、选择或可见性已变化，请重新确认。'))
        return {'CANCELLED'}


COMMAND_POLLS = {'display.toggle_visibility.options': VIEW3D_OT_axismeld_visibility_options.poll}
classes = (VIEW3D_OT_axismeld_visibility_options,)
