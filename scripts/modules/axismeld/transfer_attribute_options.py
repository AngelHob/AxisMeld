# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transfer explicitly checked public scalar values from the active object."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, CollectionProperty, IntProperty, StringProperty

from . import menubar_runtime
from .translations import iface


COMMAND = 'object.transfer_scalar_properties.options'
_TYPES = {str: 'String', bool: 'Boolean', int: 'Integer', float: 'Float'}


def _objects(context):
    from . import modeling_common_ops as common
    undo = context.preferences.edit
    if (not common._object_mode(context) or not context.window or not undo.use_global_undo or
            not undo.undo_steps or context.screen.is_animation_playing or context.window_manager.is_interface_locked):
        return None
    selected = common._selected(context)
    source = context.active_object
    if (len(selected) < 2 or source not in selected or not common._editable(selected) or
            any(obj.library or obj.override_library or common._has_animation(obj) or
                obj.mode != 'OBJECT' for obj in selected)):
        return None
    return source, tuple(sorted((obj for obj in selected if obj != source), key=lambda obj: obj.name))


def _public(context, source, targets):
    from .modeling_common_ops import _custom_keys
    for key in _custom_keys(context):
        if (not key.strip() or key.startswith('.') or key.casefold().startswith('axismeld_') or
                key in source.bl_rna.properties):
            continue
        value = source[key]
        kind = type(value)
        if kind not in _TYPES or (kind is float and not isfinite(value)):
            continue
        for obj in targets:
            if key in obj:
                old = obj[key]
                if type(old) is not kind or (kind is float and not isfinite(old)):
                    break
        else:
            yield key


def available(context):
    objects = _objects(context)
    return bool(objects and next(_public(context, *objects), None) is not None)


def _snapshot(context):
    objects = _objects(context)
    if not objects:
        return None, ()
    source, targets = objects
    rows = tuple((key, type(source[key]), source[key], tuple(obj.get(key) for obj in targets))
                 for key in sorted(_public(context, source, targets)))
    if not rows:
        return None, ()
    identity = tuple((obj.session_uid, obj.name) for obj in (source, *targets))
    return (context.workspace.session_uid, context.screen.session_uid, context.scene.session_uid,
            identity, rows), targets


class AXISMELD_PG_transfer_scalar(bpy.types.PropertyGroup):
    include: BoolProperty(default=False)
    kind: StringProperty()
    missing: IntProperty()


class AXISMELD_UL_transfer_scalars(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, 'include', text='')
        row.label(text=item.name, translate=False)
        row.label(text=iface(item.kind), translate=False)
        row.label(text=iface('New on {count}').format(count=item.missing), translate=False)


class MESH_OT_axismeld_transfer_attribute_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_transfer_attribute_options'
    bl_label = 'Transfer Selected Custom Property Values'
    bl_options = {'UNDO', 'INTERNAL'}

    rows: CollectionProperty(type=AXISMELD_PG_transfer_scalar, options={'SKIP_SAVE'})
    index: IntProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _objects(context) is not None

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        self._state, _targets = _snapshot(context)
        if not self._state or not menubar_runtime._from_token(context, self._source, True):
            return {'CANCELLED'}
        self.rows.clear()
        for key, kind, _value, previous in self._state[-1]:
            row = self.rows.add()
            row.name = key
            row.kind = _TYPES[kind]
            row.missing = previous.count(None)
        return context.window_manager.invoke_props_dialog(
            self, width=540, title=iface(self.bl_label), confirm_text=iface('Transfer'), translate=False)

    def draw(self, context):
        layout = self.layout
        source, *targets = self._state[-2]
        layout.label(text=iface('Source: {name}').format(name=source[1]), translate=False, icon='OBJECT_DATA')
        layout.label(text=iface('Targets: {count}').format(count=len(targets)), translate=False)
        for _uid, name in targets[:4]:
            layout.label(text=name, translate=False, icon='FORWARD')
        if len(targets) > 4:
            layout.label(text=iface('And {count} more selected objects').format(count=len(targets) - 4),
                         translate=False)
        layout.label(text='Only compatible scalar properties are listed.')
        layout.template_list('AXISMELD_UL_transfer_scalars', '', self, 'rows', self, 'index',
                             rows=min(8, len(self.rows)))
        layout.label(text='Checked values replace matching values and create missing properties.', icon='INFO')

    def execute(self, context):
        state = getattr(self, '_state', None)
        if not state:
            return {'CANCELLED'}
        self._state = None
        source = menubar_runtime._from_token(context, self._source, True)
        if not source or tuple(row.name for row in self.rows) != tuple(row[0] for row in state[-1]):
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            current, targets = _snapshot(bpy.context)
            if current != state:
                self.report({'WARNING'}, iface('Selection or property values changed. Reopen Transfer.'))
                return {'CANCELLED'}
            changes = []
            try:
                for item, (key, kind, value, previous) in zip(self.rows, state[-1]):
                    if not item.include:
                        continue
                    for obj, old in zip(targets, previous):
                        if old == value:
                            continue
                        changes.append((obj, key, old))
                        obj[key] = value
                        if type(obj[key]) is not kind or obj[key] != value:
                            raise ValueError('Incompatible custom property storage')
                for obj in {entry[0] for entry in changes}:
                    obj.update_tag()
            except Exception as error:
                incomplete = False
                for obj, key, old in reversed(changes):
                    try:
                        if old is not None:
                            obj[key] = old
                        elif key in obj:
                            del obj[key]
                    except Exception:
                        incomplete = True
                if incomplete:
                    self.report({'ERROR'}, iface('Some changes could not be restored. Use Undo.'))
                    return {'FINISHED'}
                self.report({'ERROR'}, str(error))
                return {'CANCELLED'}
            if not changes:
                self.report({'INFO'}, iface('No differing values selected'))
                return {'CANCELLED'}
            return {'FINISHED'}


COMMAND_POLLS = {COMMAND: available}
classes = (AXISMELD_PG_transfer_scalar, AXISMELD_UL_transfer_scalars, MESH_OT_axismeld_transfer_attribute_options)
