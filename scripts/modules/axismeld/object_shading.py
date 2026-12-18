# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object marking-menu edge shading. Do not enter Edit Mode or replace the Mesh ID."""
from math import isfinite, pi

_FIELDS = (('sharp_face', 'FACE'), ('sharp_edge', 'EDGE'))


def allowed(obj):
    if not obj or obj.type != 'MESH' or obj.mode != 'OBJECT':
        return False
    mesh = obj.data
    return bool(obj.is_editable and not obj.library and not obj.override_library and
                mesh.is_editable and not mesh.library and not mesh.override_library and
                mesh.users == 1 and not mesh.is_editmode and not mesh.has_custom_normals and
                len(mesh.polygons) and not mesh.animation_data)


def _read(mesh, name, domain):
    attr = mesh.attributes.get(name)
    if not attr:
        return None
    if attr.domain != domain or attr.data_type != 'BOOLEAN':
        raise ValueError('Incompatible mesh attribute: ' + name)
    data = bytearray(len(attr.data))
    attr.data.foreach_get('value', memoryview(data).cast('?'))
    return data


def _set(mesh, name, domain, values):
    attr = mesh.attributes.get(name)
    if values is None:
        if attr is not None:
            mesh.attributes.remove(attr)
        return
    if attr is None:
        attr = mesh.attributes.new(name=name, type='BOOLEAN', domain=domain)
    if attr.name != name or attr.domain != domain or len(attr.data) != len(values):
        raise RuntimeError('Unable to write mesh shading attribute: ' + name)
    attr.data.foreach_set('value', memoryview(values).cast('?'))


def _active(mesh, name):
    if name:
        index = mesh.attributes.find(name)
        if index >= 0:
            mesh.attributes.active_index = index


def run(context, obj, operator, mode, angle):
    from bl_ui.space_axismeld_layout import _t
    if not allowed(obj) or mode not in {'HARD', 'SOFT', 'ANGLE'} or not isfinite(angle) or not 0 <= angle <= pi:
        operator.report({'WARNING'}, _t(context, 'Use a single local mesh without custom normals',
                                      '请使用单个无自定义法线的本地网格'))
        return {'CANCELLED'}
    mesh = obj.data
    try:
        for name, domain in (('.hide_vert', 'POINT'), ('.hide_edge', 'EDGE'), ('.hide_poly', 'FACE')):
            hidden = _read(mesh, name, domain)
            if hidden and any(hidden):
                operator.report({'WARNING'}, _t(context, 'Reveal all mesh components before shading',
                                               '请先显示网格的全部组件再调整软硬边'))
                return {'CANCELLED'}
        before = {name: _read(mesh, name, domain) for name, domain in _FIELDS}
        active = mesh.attributes.active
        active_name = active.name if active else ''
    except (ValueError, TypeError, AttributeError, RuntimeError, MemoryError) as exc:
        operator.report({'WARNING'}, str(exc))
        return {'CANCELLED'}

    try:
        if mode == 'ANGLE' and 0 < angle < pi:
            # Blender resets sharp_face and sharp_edge, then marks the manifold
            # edges whose adjacent face normals exceed the requested angle.
            mesh.set_sharp_from_angle(angle=angle)
            for name, domain in _FIELDS:
                if before[name] is not None and mesh.attributes.get(name) is None:
                    _set(mesh, name, domain, bytearray(len(before[name])))
        else:
            sharp = mode == 'HARD' or (mode == 'ANGLE' and angle <= 0)
            if before['sharp_face'] is not None:
                _set(mesh, 'sharp_face', 'FACE', bytearray(len(mesh.polygons)))
            if before['sharp_edge'] is not None or sharp:
                _set(mesh, 'sharp_edge', 'EDGE', bytearray([int(sharp)]) * len(mesh.edges))
        _active(mesh, active_name)
        mesh.update()
    except (RuntimeError, TypeError, ValueError, ReferenceError, AttributeError, MemoryError) as exc:
        try:
            for name, domain in _FIELDS:
                _set(mesh, name, domain, before[name])
            _active(mesh, active_name)
            mesh.update()
        except (RuntimeError, TypeError, ValueError, ReferenceError, AttributeError, MemoryError) as restore:
            # Keep an undo step if Blender rejected the rollback too.
            operator.report({'ERROR'}, _t(context, 'Undo to restore shading: ', '请撤销以还原着色。') + str(restore))
            return {'FINISHED'}
        operator.report({'WARNING'}, str(exc))
        return {'CANCELLED'}
    return {'FINISHED'}
