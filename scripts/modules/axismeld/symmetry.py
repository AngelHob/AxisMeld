# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mesh mirror settings and the per-view transform override shared by Q/W/E/R."""

_AXES = ('x', 'y', 'z')
_TOPOLOGY = 'use_mirror_topology'
_FIELDS = {**{'symmetry.' + axis: 'use_mirror_' + axis for axis in _AXES},
           'symmetry.object': _TOPOLOGY, 'symmetry.topology': _TOPOLOGY}
OPTIONS = 'symmetry.options'
WORLD = 'symmetry.world'
_VIEW_AXIS = 'axismeld_world_mirror_axis'
_AXIS_KEYS = {'symmetry.' + axis: axis.upper() for axis in _AXES}
COMMANDS = frozenset((*_FIELDS, WORLD, OPTIONS))
_ROOTS = tuple('tools.' + tool + '.symmetry.' for tool in ('select', 'move', 'rotate', 'scale'))
ROWS = {root + command.split('.')[1]: command for root in _ROOTS for command in COMMANDS}
_SUMMARY = frozenset(root + 'options' for root in _ROOTS)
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


def _world(context):
    view = getattr(context, 'space_data', None)
    value = getattr(view, _VIEW_AXIS, 'LOCAL')
    return value if value in {'X', 'Y', 'Z'} else ''


def _world_target(context):
    if (getattr(context, 'mode', '') != 'EDIT_MESH' or
            not hasattr(getattr(context, 'space_data', None), _VIEW_AXIS)):
        return False
    obj = getattr(context, 'edit_object', None)
    return bool(obj and obj.type == 'MESH' and tuple(context.objects_in_mode) == (obj,) and
                obj.data.users == 1 and all(data.is_editable and not data.library and not data.override_library
                                            for data in (obj, obj.data)))


def _available(context, command, reading):
    world = _world(context)
    if (world and command in {WORLD, OPTIONS} and
            getattr(getattr(context, 'area', None), 'type', '') == 'VIEW_3D' and
            getattr(getattr(context, 'region', None), 'type', '') == 'WINDOW'):
        return True, ''
    if not reading or command not in COMMANDS:
        return False, _text(context, 'Requires Mesh Edit Mode in a 3D view', '需要在三维视图编辑网格')
    if command == WORLD or (world and command in _AXIS_KEYS):
        if not _world_target(context):
            return False, _text(context, 'Edit one local, single-user mesh to use world symmetry',
                                '请编辑单个本地且未共享的网格，再启用世界对称')
        return True, ''
    fields = reading if command == OPTIONS else (_FIELDS[command],)
    if not all(reading[field][1] for field in fields):
        return False, _text(context, 'Every edited mesh must be locally writable', '所有编辑网格都必须在本地可写')
    return True, ''


def available(context, command):
    return _available(context, command, _read(context))


def _checked(command, values):
    return not any(values) if command == 'symmetry.object' else all(values)


def state(context, command):
    world = _world(context)
    if command == WORLD:
        return 'checkbox', bool(world)
    if world and command in _FIELDS:
        return 'checkbox', _AXIS_KEYS.get(command) == world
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
    if not command:
        return False
    world = _world(context)
    if 'symmetry' not in cache:
        cache['symmetry'] = _read(context)
    reading = cache['symmetry']
    if identifier in _SUMMARY:
        enabled, reason = _available(context, OPTIONS, reading)
        node.update(enabled=enabled, reason=reason, label=_text(context, 'Mirror Options…', '镜像选项…'))
        if world:
            node['label'] += _text(context, ' · World ', ' · 世界 ') + world
        elif reading:
            axes = [reading['use_mirror_' + axis][0] for axis in _AXES]
            suffix = (_text(context, 'Mixed', '混合') if any(map(_mixed, axes)) else
                      '+'.join(axis.upper() for axis, values in zip(_AXES, axes) if all(values)) or
                      _text(context, 'Off', '关闭'))
            node['label'] += ' · ' + suffix
        if enabled:
            node['reason'] = _text(context, 'Choose this view’s transform override or mesh mirror settings',
                                   '设置本视区的变换对称，或逐网格设置局部镜像与拓扑配对')
        return True
    enabled, reason = _available(context, command, reading)
    node.update(enabled=enabled, reason=reason, indicator='checkbox', checked=False)
    if command == WORLD:
        node['label'] = _text(context, 'World (Transform)', '世界（变换）')
        node['checked'] = bool(world)
        if enabled:
            node['reason'] = (_text(context, 'Turn off world symmetry and restore mesh settings',
                                    '关闭世界对称，恢复网格原有设置') if world else
                              _text(context, 'Reflect Move, Rotate and Scale across a world plane in this view',
                                    '仅本视区的移动、旋转和缩放按世界坐标平面对称'))
        return True
    if world:
        node['checked'] = _AXIS_KEYS.get(command) == world
        if enabled:
            node['reason'] = (_text(context, 'Select one world axis for Move, Rotate and Scale',
                                    '为移动、旋转和缩放选择一根世界轴') if command in _AXIS_KEYS else
                              _text(context, 'Leave world symmetry and choose the mesh pairing method',
                                    '退出世界对称并设置网格配对方式'))
        return True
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
    world = _world(context)
    if world or _world_target(context):
        layout.use_property_decorate = False
        layout.label(text=_text(context, 'This View · Transform Symmetry', '本视区 · 变换对称'), translate=False)
        row = layout.row(align=True)
        row.prop_enum(context.space_data, _VIEW_AXIS, 'LOCAL',
                      text=_text(context, 'Mesh Settings', '网格设置'), translate=False)
        axes = row.row(align=True)
        axes.enabled = _world_target(context)
        for name in ('X', 'Y', 'Z'):
            axes.prop_enum(context.space_data, _VIEW_AXIS, name,
                           text=_text(context, 'World ', '世界 ') + name, translate=False)
        if world:
            layout.label(text=_text(context, 'Only Move, Rotate and Scale. Selection stays unchanged.',
                                    '仅移动、旋转和缩放生效，保留当前选择。'), translate=False, icon='INFO')
            layout.label(text=_text(context, 'Turn off soft selection, auto merge and local view.',
                                    '请关闭软选择、自动合并和局部视图。'), translate=False)
        layout.separator()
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
    world = _world(context)
    if command == WORLD or (world and command in _AXIS_KEYS):
        if not available(context, command)[0]:
            return {'CANCELLED'}
        try:
            if command in _AXIS_KEYS:
                value = _AXIS_KEYS[command]
            elif world:
                value = 'LOCAL'
            else:
                mesh = context.edit_object.data
                axes = [axis.upper() for axis in _AXES if getattr(mesh, 'use_mirror_' + axis)]
                value = axes[0] if len(axes) == 1 else 'X'
            setattr(context.space_data, _VIEW_AXIS, value)
            return {'FINISHED'} if getattr(context.space_data, _VIEW_AXIS) == value else {'CANCELLED'}
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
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
        if world:
            setattr(context.space_data, _VIEW_AXIS, 'LOCAL')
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
