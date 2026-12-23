# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use a native relative shape key to switch between two stored NURBS nets."""
from hashlib import sha256
from struct import pack

import bpy

from . import menubar_runtime as runtime


COMMAND = 'surface.evaluate_stitch'
_MARK = '_axismeld_stitch_v1'
_KEY_NAME = 'AxisMeld Stitch'
_ERRORS = (AttributeError, RuntimeError, KeyError, TypeError, ReferenceError, ValueError, OverflowError)


def _fingerprint(spline, keys):
    digest = sha256()
    digest.update(pack('<4I', spline.point_count_u, spline.point_count_v, spline.order_u, spline.order_v))
    for block in keys.key_blocks:
        for point in block.data:
            digest.update(pack('<3f', *point.co))
    for point in spline.points:
        digest.update(pack('<4f', *point.co[:3], point.weight))
    return digest.hexdigest()


def store(obj, net):
    """A newly-created copy already contains the pre-stitch net in world coordinates."""
    basis = obj.shape_key_add(name='Basis', from_mix=False)
    target = obj.shape_key_add(name=_KEY_NAME, from_mix=False)
    keys = obj.data.shape_keys
    if not keys or not basis or not target or len(target.data) != len(net):
        raise ValueError('Cannot store a matching NURBS stitch shape key')
    target.relative_key = basis
    for point, location in zip(target.data, net):
        point.co = location
        if tuple(point.co) != tuple(location):
            raise ValueError('Cannot store stitched control positions')
    target.value = 1.0
    target.mute = False
    keys[_MARK] = _fingerprint(obj.data.splines[0], keys)


def _targets(context, *, full=False):
    view = context.space_data
    if (context.mode != 'OBJECT' or not view or view.type != 'VIEW_3D' or
            not context.scene.is_editable):
        return ()
    group = tuple(context.selected_objects)
    if (not 1 <= len(group) <= 16 or context.active_object not in group or
            context.active_object != context.view_layer.objects.active):
        return ()
    output = []
    total = 0
    for obj in sorted(group, key=lambda item: item.session_uid):
        if (obj.type != 'SURFACE' or obj.mode != 'OBJECT' or obj.hide_select or
                obj.show_only_shape_key or obj.is_instancer or obj.modifiers or
                not obj.visible_get(view_layer=context.view_layer, viewport=view)):
            return ()
        data = obj.data
        keys = data.shape_keys
        if (not keys or data.users != 1 or len(data.splines) != 1 or not keys.use_relative or
                len(keys.key_blocks) != 2 or any(not block.is_editable or block.animation_data or
                                                block.library or block.override_library
                                                for block in (obj, data, keys))):
            return ()
        basis, target = keys.key_blocks
        spline = data.splines[0]
        tag = keys.get(_MARK)
        total += len(spline.points)
        if (not isinstance(tag, str) or len(tag) != 64 or total > 16384 or
                spline.type != 'NURBS' or spline.hide or spline.use_cyclic_u or spline.use_cyclic_v or
                spline.use_bezier_u or spline.use_bezier_v or not spline.use_endpoint_u or
                not spline.use_endpoint_v or keys.reference_key != basis or basis.name != 'Basis' or
                target.name != _KEY_NAME or target.relative_key != basis or target.vertex_group or
                target.lock_shape or basis.lock_shape or target.value != 1.0 or
                target.is_property_readonly('mute') or len(basis.data) != len(spline.points) or
                len(target.data) != len(spline.points)):
            return ()
        if full and tag != _fingerprint(spline, keys):
            return ()
        output.append((obj, target, tag))
    return output


def state(context):
    targets = _targets(context)
    return ('checkbox', not any(key.mute for _, key, _ in targets)) if targets else None


def _stamp(context, targets):
    return (context.workspace.session_uid, context.active_object.session_uid,
            tuple((obj.session_uid, obj.data.session_uid, key.id_data.session_uid, key.as_pointer(),
                   obj.name, key.mute, tag) for obj, key, tag in targets))


class OBJECT_OT_axismeld_stitch_evaluation(bpy.types.Operator):
    bl_idname = 'object.axismeld_stitch_evaluation'
    bl_label = 'Stitch Shape Keys on Selected Copies'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(_targets(context))

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        self._source = runtime.source_token(context)
        targets = _targets(context, full=True)
        if not self._source or not targets:
            self.report({'WARNING'}, _t(context, 'Use original batch stitch keys or edit them in Properties',
                                        '请选择未修改的批量缝合形态键，或在属性中编辑'))
            return {'CANCELLED'}
        self._stamp = _stamp(context, targets)
        self._enable = any(key.mute for _, key, _ in targets)
        title = (_t(context, 'Enable Stored Stitch', '启用已保存的缝合') if self._enable else
                 _t(context, 'Disable Stored Stitch', '停用已保存的缝合'))
        return context.window_manager.invoke_props_dialog(self, title=title, translate=False, width=390)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        for record in self._stamp[2]:
            layout.label(text=record[4], translate=False, icon='SURFACE_DATA')
        layout.label(text=_t(context, 'Affects the viewport and render. Originals stay unchanged.',
                             '同时影响视窗与渲染。原曲面不变。'), translate=False, icon='INFO')

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            targets = _targets(bpy.context, full=True)
            if not targets or _stamp(bpy.context, targets) != getattr(self, '_stamp', None):
                self.report({'WARNING'}, _t(context, 'Selection or keys changed. Reopen the command.',
                                            '选区或形态键已变化，请重新打开命令。'))
                return {'CANCELLED'}
            changed = []
            try:
                for _obj, key, _tag in targets:
                    if key.mute == self._enable:
                        changed.append((key, key.mute))
                        key.mute = not self._enable
                        if key.mute == self._enable:
                            raise RuntimeError('Shape key mute rejected')
            except _ERRORS:
                failed = False
                for key, old in reversed(changed):
                    try:
                        key.mute = old
                        failed |= key.mute != old
                    except _ERRORS:
                        failed = True
                if failed:
                    self.report({'ERROR'}, _t(context, 'Incomplete recovery. Use Undo.', '未能完全恢复，请撤销。'))
                    return {'FINISHED'}
                self.report({'WARNING'}, _t(context, 'Cannot change shape key state', '无法切换形态键状态'))
                return {'CANCELLED'}
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_stitch_evaluation,)
