# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One explicitly owned, serial Surface Deform layer after a registered initial bind."""

from array import array
from hashlib import blake2b
from math import isfinite
from secrets import token_hex

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty

from .translations import iface


_issued = {}


@persistent
def _clear(_):
    _issued.clear()


def _mesh(obj, driver=False):
    if (not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.parent or obj.constraints or
            obj.rigid_body or obj.instance_type != 'NONE' or obj.data.shape_keys or obj.data.users != 1 or
            any(not item.is_editable or item.library or item.override_library or item.animation_data
                for item in (obj, obj.data)) or (driver and (obj.modifiers or not obj.data.polygons))):
        return False
    mesh = obj.data
    det = obj.matrix_world.determinant()
    return (isfinite(det) and abs(det) > 1e-9 and 0 < len(mesh.vertices) <= 65536 and
            len(mesh.edges) <= 131072 and len(mesh.loops) <= 262144)


def _identity(obj):
    return obj.session_uid, obj.data.session_uid


def _signature(mod):
    return (mod.as_pointer(), mod.persistent_uid, mod.name, _identity(mod.target), mod.is_bound,
            mod.falloff, mod.strength, mod.use_sparse_bind, mod.vertex_group, mod.invert_vertex_group,
            mod.show_viewport, mod.show_render, mod.show_in_editmode, mod.show_on_cage)


def _topology(obj):
    mesh = obj.data
    digest = blake2b(digest_size=16)
    for items, field, size in ((mesh.edges, 'vertices', 2), (mesh.loops, 'vertex_index', 1),
                               (mesh.polygons, 'loop_start', 1)):
        values = array('i', [0]) * (len(items) * size)
        items.foreach_get(field, values)
        digest.update(values)
    return len(mesh.vertices), len(mesh.edges), len(mesh.loops), len(mesh.polygons), digest.digest()


def _pose(obj):
    coords = array('f', [0]) * (len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get('co', coords)
    matrix = tuple(map(tuple, obj.matrix_world))
    if not all(map(isfinite, coords)) or not all(isfinite(v) for row in matrix for v in row):
        raise ValueError('Non-finite mesh coordinates')
    return obj.name, matrix, blake2b(coords, digest_size=16).digest()


def remember(context, obj, mod):
    """Never adopt an existing modifier, including one rebound by the native UI."""
    try:
        if (not _mesh(obj) or len(obj.modifiers) != 1 or obj.modifiers[0] != mod or
                mod.type != 'SURFACE_DEFORM' or not mod.is_bound or not _mesh(mod.target, True) or
                any(item.users_scene != (context.scene,) for item in (obj, mod.target))):
            return
        entry = (context.scene.session_uid, _identity(obj), _signature(mod),
                 _topology(obj), _topology(mod.target), None)
        _issued.pop(obj.session_uid, None)
        _issued[obj.session_uid] = entry
        if len(_issued) > 128:
            _issued.pop(next(iter(_issued)))
    except (AttributeError, ValueError, RuntimeError, TypeError, ReferenceError, OverflowError):
        # Registration is optional and cannot roll back an otherwise successful original bind.
        return


def _selection(context, remove):
    obj = context.active_object
    view = context.space_data
    if (context.mode != 'OBJECT' or not obj or obj.session_uid not in _issued or
            obj != context.view_layer.objects.active or not _mesh(obj) or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or view.use_local_collections or
            not context.scene.is_editable or len(obj.modifiers) != (2 if remove else 1)):
        return None
    record = _issued[obj.session_uid]
    first = obj.modifiers[0]
    if (record[:2] != (context.scene.session_uid, _identity(obj)) or
            first.type != 'SURFACE_DEFORM' or not _mesh(first.target, True) or
            record[2] != _signature(first)):
        return None
    selected = context.selected_objects
    if len(selected) != 2 or obj not in selected:
        return None
    driver = next(item for item in selected if item != obj)
    if (driver == first.target or not _mesh(driver, True) or
            any(not item.visible_get(view_layer=context.view_layer, viewport=view)
                for item in (obj, driver))):
        return None
    if remove:
        tail = obj.modifiers[1]
        if (not record[5] or tail.type != 'SURFACE_DEFORM' or tail.target != driver or
                not tail.is_bound or _signature(tail) != record[5][0]):
            return None
    return obj, first.target, driver


def _snapshot(context, remove):
    selection = _selection(context, remove)
    if not selection or not bpy.ops.object.surfacedeform_bind.poll():
        return None
    obj, original, driver = selection
    if any(item.users_scene != (context.scene,) for item in selection):
        return None
    record = _issued[obj.session_uid]
    topology = tuple(map(_topology, selection))
    if topology[:2] != record[3:5] or (remove and topology[2] != record[5][1]):
        return None
    return record, _identity(driver), topology, tuple(map(_pose, selection))


def _bind(mod):
    return bpy.ops.object.surfacedeform_bind('EXEC_DEFAULT', False, modifier=mod.name)


def _append(op, context, obj, driver, state):
    stack = obj.modifiers
    previous = stack.active
    extra = None
    try:
        extra = stack.new('Serial Wrap ' + token_hex(6), 'SURFACE_DEFORM')
        extra.target = driver
        context.view_layer.update()
        if (len(stack) != 2 or stack[1] != extra or extra.target != driver or extra.is_bound or
                _bind(extra) != {'FINISHED'} or not extra.is_bound):
            raise RuntimeError('Could not bind the additional Surface Deform layer')
        context.view_layer.update()
        if (len(stack) != 2 or stack[1] != extra or not extra.is_bound or extra.target != driver or
                _signature(stack[0]) != state[0][2]):
            raise RuntimeError('Surface Deform stack changed during binding')
        if previous:
            stack.active = previous
        _issued[obj.session_uid] = (*state[0][:5], (_signature(extra), state[2][2]))
        return {'FINISHED'}
    except Exception as error:
        try:
            if extra is not None:
                stack.remove(extra)
            if previous:
                stack.active = previous
        except Exception:
            op.report({'WARNING'}, iface('Surface Deform cleanup incomplete. Undo this operation.'))
            return {'FINISHED'}
        op.report({'WARNING'}, str(error))
        return {'CANCELLED'}


def _unbind(op, obj):
    # A successful unbind frees native bind data. It must be the final mutation.
    tail = obj.modifiers[1]
    try:
        status = _bind(tail)
    except RuntimeError:
        status = {'CANCELLED'}
    if tail.is_bound:
        op.report({'WARNING'}, iface('The additional Surface Deform layer is still bound'))
        return {'CANCELLED'}
    record = _issued.get(obj.session_uid)
    if record:
        _issued[obj.session_uid] = (*record[:5], None)
    if status != {'FINISHED'}:
        op.report({'WARNING'}, iface('Binding changed unexpectedly. Undo this operation.'))
    return {'FINISHED'}


class OBJECT_OT_axismeld_wrap_influence(bpy.types.Operator):
    bl_idname = 'object.axismeld_wrap_influence'
    bl_label = 'Serial Surface Deform'
    bl_options = {'INTERNAL', 'UNDO'}

    remove: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def register(cls):
        for handlers in (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
            if _clear not in handlers:
                handlers.append(_clear)

    @classmethod
    def unregister(cls):
        _issued.clear()
        for handlers in (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
            if _clear in handlers:
                handlers.remove(_clear)

    @classmethod
    def poll(cls, context):
        return bool(context.mode == 'OBJECT' and context.active_object and
                    context.active_object.session_uid in _issued)

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        self._remove = self.remove
        try:
            self._state = _snapshot(context, self.remove)
        except (RuntimeError, ValueError, ReferenceError):
            self._state = None
        if not self._source or not self._state:
            self.report({'WARNING'}, iface('Select the original bound mesh as active and one eligible driver'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=470)

    def draw(self, context):
        layout = self.layout
        for role, row in zip(('Driven Mesh', 'First Driver', 'Additional Driver'), self._state[3]):
            layout.label(text=iface(role) + ' · ' + row[0], translate=False)
        layout.label(text='Two sequential Surface Deform layers, without Maya weight blending')
        if self.remove:
            layout.label(text='Unbind only the second layer. Keep both modifiers and targets.')
        else:
            layout.label(text='Bind one additional modifier after the existing layer.')

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source or self.remove != getattr(self, '_remove', None):
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                state = _snapshot(bpy.context, self.remove)
            except (RuntimeError, ValueError, ReferenceError):
                state = None
            if not state or state != self._state:
                self.report({'WARNING'}, iface('Surface Deform source or driver changed. Reopen the menu.'))
                return {'CANCELLED'}
            obj, _, driver = _selection(bpy.context, self.remove)
            if self.remove:
                return _unbind(self, obj)
            return _append(self, bpy.context, obj, driver, state)


COMMAND_POLLS = {
    'deform.wrap_add_influence': lambda context: _selection(context, False) is not None,
    'deform.wrap_remove_influence': lambda context: _selection(context, True) is not None,
}
classes = (OBJECT_OT_axismeld_wrap_influence,)
