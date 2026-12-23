# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Channel-aware color edits and native color attribute initialization."""

import bmesh
import bpy
from bpy.props import BoolProperty, BoolVectorProperty, EnumProperty, FloatVectorProperty, StringProperty
from mathutils import Color

from . import corner_colors, menubar_runtime
from .context_colors import paintable
from .normal_options import selection_signature
from .translations import iface


def _target(context):
    obj = context.active_object
    view = context.space_data
    if (not obj or obj != context.object or obj.type != 'MESH' or
            getattr(view, 'type', '') != 'VIEW_3D' or not context.scene.is_editable or
            not obj.select_get() or not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            obj.data.users != 1 or len(obj.users_scene) != 1 or
            any(not item.is_editable or item.library or item.override_library for item in (obj, obj.data))):
        return None
    return obj


def _create(context):
    return bool(context.mode == 'OBJECT' and _target(context) and bpy.ops.mesh.axismeld_m3_color_add.poll())


def _apply(context):
    if context.mode not in {'OBJECT', 'EDIT_MESH'}:
        return False
    obj = _target(context)
    if not obj or not paintable(obj.data.color_attributes.active_color):
        return False
    if context.mode == 'OBJECT':
        return bool(len(obj.data.color_attributes.active_color.data))
    view = context.space_data
    modes = context.tool_settings.mesh_select_mode
    mesh = obj.data
    return (tuple(context.objects_in_mode) == (obj,) and sum(modes) == 1 and
            not (view.local_view is not None and view.axismeld_isolate_counts()) and
            (mesh.total_vert_sel, mesh.total_edge_sel, mesh.total_face_sel)[tuple(modes).index(True)] > 0)


def _stamp(context, poll):
    if not poll(context):
        return None
    obj = context.active_object
    mesh = obj.data
    attr = mesh.color_attributes.active_color
    source = (attr.name, attr.domain, attr.data_type) if paintable(attr) else None
    shape = (selection_signature(context, 'color.set_value.options') if context.mode == 'EDIT_MESH'
             else (len(mesh.vertices), len(mesh.loops), len(mesh.polygons)))
    return obj.session_uid, mesh.session_uid, obj.name, context.mode, source, shape


def _color():
    return FloatVectorProperty(name='Color', subtype='COLOR', size=4, min=0, max=1,
                               default=(1, 1, 1, 1), options={'SKIP_SAVE'})


class _ColorOptions:
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return cls.allowed(context)

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._stamp = _stamp(context, self.allowed)
        if not self._source or not self._stamp:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=380)

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner:
            return {'CANCELLED'}
        self._source = ''
        with menubar_runtime._override(owner):
            if self._stamp != _stamp(bpy.context, self.allowed):
                self.report({'WARNING'}, iface('Selection or color attribute changed. Reopen the options.'))
                return {'CANCELLED'}
            return self.apply(bpy.context)


class MESH_OT_axismeld_create_color_set_options(_ColorOptions, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_create_color_set_options'
    bl_label = 'Create Color Attribute Options'
    allowed = staticmethod(_create)

    duplicate: BoolProperty(name='Copy Active Colors', options={'SKIP_SAVE'})
    name: StringProperty(name='Name', default='Color', options={'SKIP_SAVE'})
    domain: EnumProperty(name='Domain', items=(('POINT', 'Vertex', ''), ('CORNER', 'Face Corner', '')),
                         default='CORNER', options={'SKIP_SAVE'})
    data_type: EnumProperty(name='Storage', items=(('FLOAT_COLOR', 'Float Color', ''),
                                                  ('BYTE_COLOR', 'Byte Color', '')), options={'SKIP_SAVE'})
    color: _color()

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._stamp[2], translate=False, icon='MESH_DATA')
        if self._stamp[4]:
            layout.prop(self, 'duplicate')
            if self.duplicate:
                layout.label(text=' · '.join(self._stamp[4]), translate=False)
                layout.label(text='Keep domain and storage. Generate a unique name.', icon='INFO')
                return
        for field in ('name', 'domain', 'data_type', 'color'):
            layout.prop(self, field)

    def apply(self, context):
        if self.duplicate:
            op = bpy.ops.geometry.color_attribute_duplicate
            if not self._stamp[4] or not op.poll():
                return {'CANCELLED'}
            return op('EXEC_DEFAULT', False)
        if not self.name.strip() or self.name.strip().startswith('.'):
            self.report({'WARNING'}, iface('Enter a public color attribute name.'))
            return {'CANCELLED'}
        return bpy.ops.mesh.axismeld_m3_color_add('EXEC_DEFAULT', False, name=self.name.strip(),
                                             domain=self.domain, data_type=self.data_type,
                                             color=tuple(self.color))


def _elements(bm, domain, mode):
    if domain == 'POINT':
        for vert in bm.verts:
            if vert.select and not vert.hide:
                yield vert
        return
    for face in bm.faces:
        if face.hide or (mode[2] and not face.select):
            continue
        for loop in face.loops:
            if (corner_colors._visible(loop) and
                    (mode[2] or (mode[0] and loop.vert.select) or
                     (mode[1] and (loop.edge.select or loop.link_loop_prev.edge.select)))):
                yield loop


def _set_edit(mesh, mode, source, channels, rgba):
    name, domain, storage = source
    bm = bmesh.from_edit_mesh(mesh)
    layers = (bm.verts if domain == 'POINT' else bm.loops).layers
    layer = (layers.color if storage == 'BYTE_COLOR' else layers.float_color).get(name)
    if layer is None:
        return False
    changes = []
    for element in _elements(bm, domain, mode):
        old = tuple(element[layer])
        new = tuple(value if on else original for value, on, original in zip(rgba, channels, old))
        if old != new:
            changes.append((element, old, new))
    if not changes:
        return False
    try:
        for element, _, new in changes:
            element[layer] = new
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    except Exception:
        for element, old, _ in changes:
            element[layer] = old
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        raise
    return True


def _set_object(mesh, channels, rgba):
    import numpy as np

    attr = mesh.color_attributes.active_color
    prop = 'color_srgb' if attr.data_type == 'BYTE_COLOR' else 'color'
    old = np.empty(len(attr.data) * 4, dtype=np.float32)
    attr.data.foreach_get(prop, old)
    new = old.copy()
    for index, on in enumerate(channels):
        if on:
            new[index::4] = rgba[index]
    if np.array_equal(new, old):
        return False
    try:
        attr.data.foreach_set(prop, new)
        mesh.update()
    except Exception:
        attr.data.foreach_set(prop, old)
        mesh.update()
        raise
    return True


class MATERIAL_OT_axismeld_apply_color_options(_ColorOptions, bpy.types.Operator):
    bl_idname = 'material.axismeld_apply_color_options'
    bl_label = 'Apply Color Options'
    allowed = staticmethod(_apply)

    channels: BoolVectorProperty(name='Channels', size=4, default=(True,) * 4, options={'SKIP_SAVE'})
    color: _color()

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._stamp[2], translate=False, icon='MESH_DATA')
        layout.label(text=' · '.join(self._stamp[4]), translate=False)
        layout.label(text='Entire active mesh' if self._stamp[3] == 'OBJECT' else 'Selected visible components')
        row = layout.row(align=True)
        for index, letter in enumerate('RGBA'):
            row.prop(self, 'channels', index=index, text=letter, toggle=True, translate=False)
        layout.prop(self, 'color')
        if self.channels[3]:
            layout.prop(self, 'color', index=3, text='Alpha', slider=True)

    def apply(self, context):
        if not any(self.channels):
            self.report({'WARNING'}, iface('Select at least one color channel.'))
            return {'CANCELLED'}
        mesh = context.active_object.data
        source = self._stamp[4]
        rgba = tuple(self.color)
        if source[2] == 'BYTE_COLOR':
            raw = (*Color(rgba[:3]).from_scene_linear_to_srgb(), rgba[3])
            rgba = tuple(int(max(0, min(1, v)) * 255 + 0.5) / 255 for v in raw)
        if context.mode == 'EDIT_MESH':
            changed = _set_edit(mesh, context.tool_settings.mesh_select_mode, source, self.channels, rgba)
        else:
            changed = _set_object(mesh, self.channels, rgba)
        if not changed:
            self.report({'INFO'}, iface('No visible color values to change.'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {'color.attribute_add.options': _create, 'color.set_value.options': _apply}
classes = (MESH_OT_axismeld_create_color_set_options, MATERIAL_OT_axismeld_apply_color_options)
