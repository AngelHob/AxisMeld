# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Named color and face-material transfer between two meshes with identical index topology."""

from hashlib import blake2s

import bpy
from bpy.props import BoolProperty, EnumProperty

from . import menubar_runtime, set_management, transfer_attributes
from .translations import iface


def _pair(context):
    view = context.space_data
    src = context.active_object
    selected = context.selected_objects
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            not context.scene or not set_management.writable(context.scene) or len(selected) != 2 or
            src not in selected or set(context.selected_editable_objects) != set(selected)):
        return ()
    for ob in selected:
        if (ob.type != 'MESH' or ob.mode != 'OBJECT' or ob.modifiers or ob.is_instancer or
                ob.animation_data or ob.data.animation_data or not ob.data.polygons or ob.data.users != 1 or
                ob.data.is_editmode or not set_management.writable(ob) or not set_management.writable(ob.data) or
                not ob.visible_get(view_layer=context.view_layer, viewport=view)):
            return ()
    return src, next(ob for ob in selected if ob != src)


def _colors(obj):
    return {layer.name: layer for layer in obj.data.color_attributes
            if layer.domain in {'POINT', 'CORNER'} and layer.data_type in {'BYTE_COLOR', 'FLOAT_COLOR'}
            and not layer.name.startswith('.')}


def _color_signature(obj):
    colors = obj.data.color_attributes
    layers = []
    for name, layer in _colors(obj).items():
        prop = 'color_srgb' if layer.data_type == 'BYTE_COLOR' else 'color'
        digest = blake2s(transfer_attributes._read(layer, prop)).digest()
        layers.append((name, layer.domain, layer.data_type, digest))
    return colors.active_color_name, colors.default_color_name, tuple(layers)


def _indices(mesh):
    import numpy as np
    values = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get('material_index', values)
    return values


def _material_signature(obj):
    if any(slot.link != 'DATA' for slot in obj.material_slots):
        raise ValueError(iface('Use data-linked material slots only'))
    import numpy as np
    slots = tuple(m.session_uid if m else 0 for m in obj.data.materials)
    indices = _indices(obj.data)
    used = frozenset(slots[int(i)] if 0 <= i < len(slots) else 0 for i in np.unique(indices))
    return (slots, obj.active_material_index, blake2s(indices).digest(),
            obj.data.attributes.get('material_index') is not None, len(indices), used)


def _read(context, materials):
    pair = _pair(context)
    if not pair or any(tuple(ob.users_scene) != (context.scene,) for ob in pair):
        raise ValueError(iface('Select two independent static meshes in one scene'))
    topology = transfer_attributes._topology(pair[0].data)
    if not topology or topology != transfer_attributes._topology(pair[1].data):
        raise ValueError(iface('Reveal all components and match indexed topology'))
    signature = _material_signature if materials else _color_signature
    state = tuple((ob.session_uid, ob.data.session_uid, ob.name, signature(ob)) for ob in pair)
    return pair, (context.scene.session_uid, context.workspace.session_uid, topology, state)


def _color_names(source, target, all_colors):
    a, b = source[3], target[3]
    names = [item[0] for item in a[2]] if all_colors else [a[0]]
    left, right = ({name: (domain, kind) for name, domain, kind, _ in side[2]} for side in (a, b))
    if not names or any(not name or name not in left or left[name] != right.get(name) for name in names):
        return ()
    return tuple(names)


def _copy_colors(src, dst, names):
    import numpy as np
    if not names:
        raise ValueError(iface('Match color names, domains and storage types on both meshes'))
    source, target = _colors(src), _colors(dst)
    changed = []
    try:
        for name in names:
            left, right = source[name], target[name]
            prop = 'color_srgb' if left.data_type == 'BYTE_COLOR' else 'color'
            values, saved = (transfer_attributes._read(layer, prop) for layer in (left, right))
            if not np.isfinite(values).all() or not np.isfinite(saved).all():
                raise ValueError(iface('Invalid color values'))
            if np.array_equal(values, saved):
                continue
            changed.append((name, prop, saved))
            right.data.foreach_set(prop, values)
            if not np.array_equal(values, transfer_attributes._read(right, prop)):
                raise ValueError(iface('The destination cannot store the selected colors exactly'))
        if not changed:
            raise ValueError(iface('Colors already match'))
        dst.data.update()
    except Exception:
        for name, prop, saved in reversed(changed):
            dst.data.color_attributes[name].data.foreach_set(prop, saved)
        if changed:
            dst.data.update()
        raise


def _copy_materials(src, dst, append):
    import numpy as np
    mesh = dst.data
    source_indices = _indices(src.data)
    saved = _indices(mesh)
    had_index = mesh.attributes.get('material_index') is not None
    slots = mesh.materials
    original = len(slots)
    if (not src.data.materials or source_indices.min() < 0 or
            source_indices.max() >= len(src.data.materials) or
            saved.min() < 0 or saved.max() >= max(1, original)):
        raise ValueError(iface('Assign valid materials before transferring face assignments'))
    existing = {}
    for i, mat in enumerate(slots):
        if mat:
            existing[mat] = i if mat not in existing else None
    add = []
    mapping = np.zeros(len(src.data.materials), dtype=np.int32)
    for i in np.unique(source_indices):
        mat = src.data.materials[int(i)]
        if not mat:
            raise ValueError(iface('Assign valid materials before transferring face assignments'))
        if mat not in existing:
            if not append:
                raise ValueError(iface('A source material is missing. Enable Append Missing Materials.'))
            existing[mat] = original + len(add)
            add.append(mat)
        if existing[mat] is None:
            raise ValueError(iface('The same material occurs in multiple destination slots'))
        mapping[i] = existing[mat]
    result = mapping[source_indices]
    if not add and np.array_equal(result, saved):
        raise ValueError(iface('Face materials already match'))
    if original + len(add) > 32767:
        raise ValueError(iface('Too many material slots'))
    active = dst.active_material_index
    wrote = False
    try:
        for mat in add:
            slots.append(mat)
        if add and tuple(slots)[original:] != tuple(add):
            raise ValueError(iface('Could not append the material slots'))
        if not np.array_equal(result, saved):
            wrote = True
            mesh.polygons.foreach_set('material_index', result)
        mesh.update()
        if not np.array_equal(result, _indices(mesh)):
            raise ValueError(iface('Could not transfer face materials'))
    except Exception:
        if wrote:
            mesh.polygons.foreach_set('material_index', saved)
        while len(slots) > original:
            slots.pop(index=len(slots) - 1)
        if not had_index and (attr := mesh.attributes.get('material_index')) is not None:
            mesh.attributes.remove(attr)
        if original:
            dst.active_material_index = active
        mesh.update()
        raise


class OBJECT_OT_axismeld_mesh_transfer_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_mesh_transfer_options'
    bl_label = 'Mesh Transfer Options'
    bl_options = {'INTERNAL', 'UNDO'}

    materials: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    reverse: BoolProperty(name='Swap Source and Destination', options={'SKIP_SAVE'})
    append_missing: BoolProperty(name='Append Missing Materials', options={'SKIP_SAVE'})
    layers: EnumProperty(name='Color Sets', items=(('ACTIVE', 'Active Color Set', ''),
                                                   ('ALL', 'All Color Sets', '')), options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(_pair(context))

    def invoke(self, context, _event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp = _read(context, self.materials)[1]
        except (TypeError, ValueError, RuntimeError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        title = 'Transfer Shading Sets Options' if self.materials else 'Transfer Attributes Options'
        return context.window_manager.invoke_props_dialog(
            self, width=445, title=iface(title), confirm_text=iface('Transfer'), translate=False)

    def draw(self, context):
        layout = self.layout
        source, target = self._stamp[-1][::(-1 if self.reverse else 1)]
        layout.label(text=iface('Source') + '    ' + source[2], icon='MESH_DATA', translate=False)
        layout.label(text=iface('Destination') + '    ' + target[2], icon='OBJECT_DATA', translate=False)
        layout.prop(self, 'reverse')
        layout.separator()
        if self.materials:
            count, used = source[3][-2:]
            missing = used.difference(target[3][0], {0})
            layout.label(text=f"{iface('Faces')}  {count}    {iface('Materials')}  {len(used - {0})}"
                              f"    {iface('Missing')}  {len(missing)}", translate=False)
            layout.prop(self, 'append_missing')
            if 0 in used:
                layout.label(text='Assign valid materials before transferring face assignments', icon='ERROR')
            elif missing and not self.append_missing:
                layout.label(text='A source material is missing. Enable Append Missing Materials.', icon='ERROR')
            else:
                layout.label(text='Use the same polygon indices. Keep existing slots.', icon='INFO')
        else:
            layout.row(align=True).prop(self, 'layers', expand=True)
            names = _color_names(source, target, self.layers == 'ALL')
            if names:
                for name in names[:4]:
                    layout.label(icon='GROUP_VCOL', text=name, translate=False)
                if len(names) > 4:
                    layout.label(text=f' + {len(names) - 4}', translate=False)
                layout.label(text='Replace matching colors only. UVs are unchanged.', icon='INFO')
            else:
                layout.label(text='Match color names, domains and storage types on both meshes', icon='ERROR')

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not owner:
            return {'CANCELLED'}
        self._token = ''
        try:
            with menubar_runtime._override(owner):
                pair, stamp = _read(bpy.context, self.materials)
                if stamp != self._stamp:
                    raise ValueError(iface('Transfer inputs changed'))
                step = -1 if self.reverse else 1
                src, dst = pair[::step]
                if self.materials:
                    _copy_materials(src, dst, self.append_missing)
                else:
                    source, target = stamp[-1][::step]
                    _copy_colors(src, dst, _color_names(source, target, self.layers == 'ALL'))
        except (RuntimeError, TypeError, ValueError, KeyError, ReferenceError, AttributeError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


def _can_transfer_colors(context):
    pair = _pair(context)
    return bool(pair and all(ob.data.color_attributes for ob in pair))


def _can_transfer_faces(context):
    pair = _pair(context)
    return bool(pair and any(ob.material_slots for ob in pair))


COMMAND_POLLS = {'mesh.transfer_attributes.options': _can_transfer_colors,
                 'mesh.transfer_materials.options': _can_transfer_faces}
classes = (OBJECT_OT_axismeld_mesh_transfer_options,)
