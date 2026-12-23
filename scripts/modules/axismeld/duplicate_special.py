# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A bounded object-mode Duplicate Special, with one undo and session-only defaults."""
from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty, IntProperty
from bpy.types import Operator

from . import duplicate_identity as identity, menubar_runtime, quick_sets, set_management as sets
from .translations import iface


_ZERO = (0.0, 0.0, 0.0)
_ONE = (1.0, 1.0, 1.0)
_last = ('COPY', 1, _ZERO, _ZERO, _ONE)


def _eligible(context):
    obj = context.active_object
    return (context.mode == 'OBJECT' and context.area and context.area.type == 'VIEW_3D'
            and context.space_data.local_view is None and obj and obj.type == 'MESH'
            and tuple(context.selected_objects) == (obj,) and not obj.hide_select
            and all(sets.writable(owner) for owner in (context.scene, obj, obj.data))
            and not obj.parent and not obj.modifiers and not obj.constraints and not obj.rigid_body
            and not obj.rigid_body_constraint and not obj.animation_data and not obj.data.animation_data
            and not obj.data.shape_keys and obj.instance_type == 'NONE' and obj.rotation_mode == 'XYZ'
            and tuple(obj.delta_location) == tuple(obj.delta_rotation_euler) == _ZERO
            and tuple(obj.delta_scale) == _ONE
            and not any((*obj.lock_location, *obj.lock_rotation, *obj.lock_scale)))


def _source(context):
    if _eligible(context):
        obj = context.active_object
        collections = obj.users_collection
        if (len(collections) == 1 and sets.writable(collections[0]) and
                tuple(obj.users_scene) == (context.scene,) and not obj.children):
            return obj, collections[0]
    raise ValueError(iface('Select one local root mesh in one collection', 'Operator'))


def _steps(obj, settings):
    _, count, move, rotate, scale = settings
    if any(not isfinite(value) or abs(value) < .001 for value in scale):
        raise ValueError(iface('Use non-zero scale factors of magnitude at least 0.001', 'Operator'))
    for step in range(1, count + 1):
        location = tuple(a + step * b for a, b in zip(obj.location, move))
        angles = tuple(a + step * b for a, b in zip(obj.rotation_euler, rotate))
        size = tuple(a * b ** step for a, b in zip(obj.scale, scale))
        if (not all(isfinite(v) and abs(v) <= 1e12 for v in (*location, *angles, *size))
                or any(abs(v) < 1e-12 for v in size)):
            raise ValueError(iface('The cumulative transform is out of range', 'Operator'))
        yield location, angles, size


def _publish(context, pairs, linked):
    from bl_ui.space_axismeld_layout import is_maya_panel
    scene = context.scene
    inherit = not (linked and is_maya_panel(context))
    # _memberships supports repeated source objects (as in Separate). The other
    # helpers take a mapping, so do not collapse distinct outputs into one key.
    identity._detach_all(pairs)
    changes = []
    for old, new in pairs:
        changes.extend(identity._components({old: new}))
    if not inherit:
        # _memberships removes the last copy's bookmarks itself.
        for old, new in pairs[:-1]:
            changes.extend(identity._bookmarks(scene, {old: new})[0])
    membership, _, pins = identity._memberships(bpy.data, scene, pairs, inherit)
    sets.replace([*changes, *membership])
    quick_sets._known.update(pins)


def _build(context, obj, collection, settings):
    linked = settings[0] == 'INSTANCE'
    steps = tuple(_steps(obj, settings))
    layer = context.view_layer
    outputs, meshes = [], []
    try:
        for location, angles, size in steps:
            new = obj.copy()
            outputs.append(new)
            if not linked:
                meshes.append(obj.data.copy())
                new.data = meshes[-1]
            new.location, new.rotation_euler, new.scale = location, angles, size
            collection.objects.link(new)
        layer.update()
        for new in outputs:
            new.select_set(new == outputs[-1], view_layer=layer)
        obj.select_set(False, view_layer=layer)
        layer.objects.active = outputs[-1]
        if layer.objects.active != outputs[-1] or tuple(context.selected_objects) != (outputs[-1],):
            raise RuntimeError(iface('Could not activate copy', 'Operator'))
        _publish(context, [(obj, new) for new in outputs], linked)
    except Exception as error:
        # Never guess outputs by name or clean unrelated orphan data.
        if not getattr(error, 'rollback_incomplete', False):
            try:
                for new in reversed(outputs):
                    bpy.data.objects.remove(new, do_unlink=True)
                for mesh in meshes:
                    if mesh.users:
                        raise RuntimeError('Copied mesh acquired another user')
                    bpy.data.meshes.remove(mesh)
                layer.update()
                obj.select_set(True, view_layer=layer)
                layer.objects.active = obj
            except Exception:
                error.rollback_incomplete = True
        raise


class OBJECT_OT_axismeld_m3_duplicate_special(Operator):
    bl_idname = 'object.axismeld_m3_duplicate_special'
    bl_label = 'Duplicate Special'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    use_last: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    geometry: EnumProperty(name='Geometry', items=(
        ('COPY', 'Copy', 'Copy mesh data'),
        ('INSTANCE', 'Instance', 'Share mesh data')), options={'SKIP_SAVE'})
    count: IntProperty(name='Number of Copies', default=1, min=1, max=32, options={'SKIP_SAVE'})
    offset: FloatVectorProperty(name='Translate', subtype='TRANSLATION', options={'SKIP_SAVE'})
    rotation: FloatVectorProperty(name='Rotate', subtype='EULER', options={'SKIP_SAVE'})
    factor: FloatVectorProperty(name='Scale', subtype='XYZ', min=-1000, max=1000,
                                default=_ONE, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(_eligible(context))

    def invoke(self, context, _event):
        self.use_last = False
        try:
            obj, collection = _source(context)
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        self._source_token = menubar_runtime.source_token(context)
        self._target = (obj.session_uid, obj.data.session_uid, collection.session_uid)
        self.geometry, self.count, self.offset, self.rotation, self.factor = _last
        return context.window_manager.invoke_props_dialog(self, width=350)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.prop(self, 'geometry', expand=True)
        layout.prop(self, 'count', text=_t(context, 'Number of Copies', '副本数'), translate=False)
        for field, english, chinese in (('offset', 'Translate', '移动'), ('rotation', 'Rotate', '旋转'),
                                        ('factor', 'Scale', '缩放')):
            row = layout.column(align=True)
            row.label(text=_t(context, english, chinese), translate=False)
            row.prop(self, field, text='')

    def execute(self, context):
        global _last
        if self.show_options and not hasattr(self, '_target'):
            return {'CANCELLED'}
        settings = _last if self.use_last else (
            self.geometry, self.count, tuple(self.offset), tuple(self.rotation), tuple(self.factor))
        token = getattr(self, '_source_token', None)
        if token is None:
            token = menubar_runtime.source_token(context)
        source = menubar_runtime._from_token(context, token, True)
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                obj, collection = _source(bpy.context)
                target = (obj.session_uid, obj.data.session_uid, collection.session_uid)
                if target != getattr(self, '_target', target):
                    raise ValueError(iface('The source object or collection changed', 'Operator'))
                _build(bpy.context, obj, collection, settings)
        except Exception as exc:
            if getattr(exc, 'rollback_incomplete', False):
                self.report({'WARNING'}, iface('Incomplete rollback, use Undo', 'Operator'))
                return {'FINISHED'}
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        _last = settings
        return {'FINISHED'}
