# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-local edit mesh mirror settings shared by the Q/W/E/R menus."""

_AXES = ('x', 'y', 'z')
_TOPOLOGY = 'use_mirror_topology'
_FIELDS = {**{'symmetry.' + axis: 'use_mirror_' + axis for axis in _AXES},
           'symmetry.object': _TOPOLOGY, 'symmetry.topology': _TOPOLOGY}
OPTIONS = 'symmetry.options'
COMMANDS = frozenset((*_FIELDS, OPTIONS))
_ROOTS = tuple('tools.' + tool + '.symmetry.' for tool in ('select', 'move', 'rotate', 'scale'))
ROWS = {root + command.split('.')[1]: command for root in _ROOTS for command in COMMANDS}
_SUMMARY = frozenset(root + 'options' for root in _ROOTS)
_WORLD = frozenset(root + 'world' for root in _ROOTS)
_LABELS = {'symmetry.object': ('Object', '物体'), 'symmetry.topology': ('Topology', '拓扑'),
           **{'symmetry.' + axis: (axis.upper() + ' Axis', axis.upper() + ' 轴') for axis in _AXES}}


def _text(context, english, chinese):
    prefs = getattr(getattr(context, 'preferences', None), 'view', None)
    return chinese if (getattr(prefs, 'use_translate_interface', False) and
                       getattr(prefs, 'language', '').startswith('zh')) else english


def _edited_meshes(context):
    if (getattr(context, 'mode', None) != 'EDIT_MESH' or
            getattr(getattr(context, 'area', None), 'type', '') != 'VIEW_3D'):
        return ()
    return tuple(obj.data for obj in context.objects_in_mode_unique_data if obj.type == 'MESH')


def _targets(context):
    return _edited_meshes(context) if getattr(getattr(context, 'region', None), 'type', '') == 'WINDOW' else ()


def _writable(mesh, field):
    return (mesh.is_editmode and mesh.is_editable and not mesh.library and not mesh.override_library
            and not mesh.is_property_readonly(field))


def _read(context):
    """Cache only plain values for the current snapshot. Never cache RNA pointers."""
    try:
        meshes = _targets(context)
        if not meshes:
            return {}
        return {field: (tuple(getattr(mesh, field) for mesh in meshes),
                        all(_writable(mesh, field) for mesh in meshes))
                for field in set(_FIELDS.values())}
    except (AttributeError, ReferenceError, RuntimeError):
        return {}


def _available(context, command, reading):
    if not reading or command not in COMMANDS:
        return False, _text(context, 'Requires Mesh Edit Mode in a 3D view', '需要在三维视图编辑网格')
    fields = reading if command == OPTIONS else (_FIELDS[command],)
    if not all(reading[field][1] for field in fields):
        return False, _text(context, 'Every edited mesh must be locally writable', '所有编辑网格都必须在本地可写')
    return True, ''


def available(context, command):
    return _available(context, command, _read(context))


def _checked(command, values):
    return not any(values) if command == 'symmetry.object' else all(values)


def state(context, command):
    reading = _read(context)
    if not reading or command not in _FIELDS:
        return None
    return 'checkbox', _checked(command, reading[_FIELDS[command]][0])


def _mixed(values):
    return any(values) and not all(values)


def decorate(context, node, cache):
    """Fill a single fixed tool row in a fresh hotbox tree."""
    identifier = node.get('id')
    command = ROWS.get(identifier)
    if not command and identifier not in _SUMMARY and identifier not in _WORLD:
        return False
    if identifier in _WORLD:
        node['reason'] = _text(context, 'Mesh symmetry uses object axes only', '网格镜像仅使用物体局部轴')
        return True
    if 'symmetry' not in cache:
        cache['symmetry'] = _read(context)
    reading = cache['symmetry']
    if identifier in _SUMMARY:
        enabled, reason = _available(context, OPTIONS, reading)
        node.update(enabled=enabled, reason=reason, label=_text(context, 'Mirror Options…', '镜像选项…'))
        if reading:
            axes = [reading['use_mirror_' + axis][0] for axis in _AXES]
            suffix = (_text(context, 'Mixed', '混合') if any(map(_mixed, axes)) else
                      '+'.join(axis.upper() for axis, values in zip(_AXES, axes) if all(values)) or
                      _text(context, 'Off', '关闭'))
            node['label'] += ' · ' + suffix
        if enabled:
            node['reason'] = _text(context, 'Set local mirror axes and topology matching per mesh',
                                   '逐网格设置局部镜像轴和拓扑配对方式')
        return True
    enabled, reason = _available(context, command, reading)
    node.update(enabled=enabled, reason=reason, indicator='checkbox', checked=False)
    if not reading:
        return True
    values = reading[_FIELDS[command]][0]
    node['checked'] = _checked(command, values)
    if _mixed(values):
        node['label'] = _text(context, *_LABELS[command]) + _text(context, ' · Mixed', ' · 混合')
    if enabled:
        if command == 'symmetry.object':
            reason = _text(context, 'Match by local coordinates. Keep all axes.', '按物体局部坐标配对，保留各轴设置。')
        elif command == 'symmetry.topology':
            reason = _text(context, 'Match by unique topology. Keep all axes.', '按可唯一匹配的拓扑配对，保留各轴设置。')
        elif _mixed(values):
            reason = _text(context, 'Enable this local axis on all edited meshes', '为全部编辑网格开启此局部轴')
        else:
            reason = _text(context, 'Toggle only this object-local mirror axis', '仅切换当前物体局部镜像轴')
        node['reason'] = reason
    return True


def draw_options(context, layout):
    # The popover owns its own region. Only the invoking command requires WINDOW.
    meshes = _edited_meshes(context)
    if not meshes or not all(_writable(mesh, field) for mesh in meshes for field in set(_FIELDS.values())):
        layout.label(text=_text(context, 'Requires locally writable edit meshes', '需要本地可写的编辑网格'),
                     icon='INFO', translate=False)
        return
    layout.use_property_decorate = False
    layout.label(text=_text(context, 'Mesh Mirror · Local Axes', '网格镜像 · 物体局部轴'), translate=False)
    layout.label(text=_text(context, 'Objects sharing a mesh share its settings', '共用同一网格的物体共享设置'),
                 icon='INFO', translate=False)
    layout.label(text=_text(context, 'Topology requires unique matching sides', '拓扑镜像要求两侧拓扑能唯一配对'),
                 translate=False)
    for mesh in meshes:
        layout.separator()
        layout.label(text=mesh.name, icon='MESH_DATA', translate=False)
        row = layout.row(align=True)
        for axis in _AXES:
            row.prop(mesh, 'use_mirror_' + axis, text=axis.upper(), toggle=True, translate=False)
        topology = row.row(align=True)
        topology.active = any(getattr(mesh, 'use_mirror_' + axis) for axis in _AXES)
        topology.prop(mesh, _TOPOLOGY, text=_text(context, 'Topology', '拓扑'), toggle=True, translate=False)


def run(context, command):
    if command == OPTIONS:
        if not available(context, command)[0]:
            return {'CANCELLED'}
        import bpy
        status = bpy.ops.wm.call_panel('EXEC_DEFAULT', name='VIEW3D_PT_axismeld_mesh_mirror', keep_open=True)
        return {'FINISHED'} if 'INTERFACE' in status else status
    if command not in COMMANDS:
        return {'CANCELLED'}
    field = _FIELDS[command]
    changed = []
    try:
        meshes = _targets(context)
        if not meshes or not all(_writable(mesh, field) for mesh in meshes):
            return {'CANCELLED'}
        old = tuple(getattr(mesh, field) for mesh in meshes)
        # Object and Topology choose a pairing method. Neither is a master switch.
        value = command == 'symmetry.topology' if field == _TOPOLOGY else not all(old)
        for mesh, previous in zip(meshes, old):
            if previous != value:
                changed.append((mesh, previous))
                setattr(mesh, field, value)
        if any(getattr(mesh, field) != value for mesh in meshes):
            raise RuntimeError('Mirror setting rejected')
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        for mesh, previous in reversed(changed):
            try:
                setattr(mesh, field, previous)
            except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
                pass
        return {'CANCELLED'}
    # Topology Mirror has no RNA redraw callback.
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
    return {'FINISHED'}
