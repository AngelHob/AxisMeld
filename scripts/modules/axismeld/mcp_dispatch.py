# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve requests on the main thread, using the session's local access level."""

from . import mcp_access, mcp_catalog
from .mcp_bridge import ContextUnavailable

ACCESS = ('READ', 'EDIT', 'FULL')
_OBJECT_MODEL = 'bpy.ops.object.axismeld_object_modeling_action'
# These entries are capabilities granted to scene editors. Full, explicitly
# trusted sessions use the live registry, including later add-on registrations.
_EDIT_OPERATORS = frozenset({
    _OBJECT_MODEL, 'bpy.ops.object.mode_set', 'bpy.ops.object.select_all',
    'bpy.ops.mesh.select_all', 'bpy.ops.mesh.subdivide', 'bpy.ops.mesh.axismeld_edge_shading',
    'bpy.ops.mesh.faces_shade_smooth', 'bpy.ops.mesh.faces_shade_flat', 'bpy.ops.mesh.mark_sharp',
    'bpy.ops.mesh.normals_make_consistent', 'bpy.ops.ed.undo', 'bpy.ops.ed.redo',
})
_MODEL_COMMANDS = frozenset({'object.modeling_soften_edges', 'object.modeling_harden_edges'})
_EXECUTION = frozenset(
    mode + '_' + region
    for mode in ('EXEC', 'INVOKE')
    for region in ('DEFAULT', 'REGION_WIN', 'REGION_CHANNELS', 'REGION_PREVIEW', 'AREA', 'SCREEN')
)


def _check_operator(path, access):
    if access == 'READ':
        raise PermissionError('Editing or full access required')
    if type(path) is not str:
        raise ValueError('Expected a bpy.ops path')
    if access == 'EDIT' and path not in _EDIT_OPERATORS:
        raise PermissionError('This operation is outside the local scene-edit grant')


def _operator(context, params, access):
    if params.keys() - {'path', 'execution', 'undo', 'kwargs'}:
        raise ValueError('Unexpected operator parameters')
    path = params.get('path')
    _check_operator(path, access)
    kwargs = params.get('kwargs', {})
    execution = params.get('execution', 'EXEC_DEFAULT')
    if (type(kwargs) is not dict or type(execution) is not str or execution not in _EXECUTION or
            type(params.get('undo', False)) is not bool):
        raise ValueError('Expected operator kwargs, a valid execution context and a boolean undo flag')
    if access == 'EDIT':
        if execution != 'EXEC_DEFAULT':
            raise PermissionError('Scene editing only permits EXEC_DEFAULT')
        if path == _OBJECT_MODEL:
            if set(kwargs) != {'command'} or kwargs['command'] not in _MODEL_COMMANDS:
                raise PermissionError('Only the selection-based soften/harden edge commands are enabled')
            if context.mode != 'OBJECT' or not any(ob.type == 'MESH' for ob in context.selected_objects):
                raise ContextUnavailable('Select an editable mesh in Object Mode')
    rna, op = mcp_catalog._resolve(path, operator_only=True)
    if not op.poll(execution):
        area = context.area.type if context.area else None
        raise ContextUnavailable(f'{path}.poll() returned false in mode={context.mode}, '
                                 f'area={area}, selected={len(context.selected_objects)}')
    arguments = dict(kwargs)
    for name, value in kwargs.items():
        prop = rna.properties.get(name)
        if access == 'FULL':
            arguments[name] = mcp_access.rna_input(context, prop, value)
        elif prop is not None and prop.type == 'ENUM' and prop.is_enum_flag and type(value) is list:
            arguments[name] = set(value)
    # Omitted undo and operator defaults must follow bpy, not an invented default.
    positional = (execution, params['undo']) if 'undo' in params else (execution,)
    return {'path': path, 'state': sorted(op(*positional, **arguments))}


def _script(params, access):
    if access != 'FULL':
        raise PermissionError('Python requires a separate full-access session')
    if set(params) != {'code'} or type(params['code']) is not str:
        raise ValueError('Expected a Python code string')
    import bpy
    # Explicit full access means arbitrary local Python. There is no sandbox.
    # A new namespace prevents previous requests leaving accidental globals.
    namespace = {'bpy': bpy, '__name__': '__main__'}
    exec(compile(params['code'], '<AxisMeld MCP>', 'exec'), namespace)
    return {'value': namespace.get('result')}


def dispatch(context, action, params, access):
    if access not in ACCESS:
        raise PermissionError('No active local authorization')
    if action in {'scene', 'catalog', 'describe', 'poll'}:
        if action == 'poll':
            _check_operator(params.get('path'), access)
        return mcp_catalog.dispatch(context, action, params, allow_poll=access != 'READ')
    if action in {'get', 'set', 'method'}:
        return mcp_access.dispatch(context, action, params, edit=access == 'EDIT', full=access == 'FULL')
    if action == 'operator':
        return _operator(context, params, access)
    if action == 'python':
        return _script(params, access)
    raise ValueError('Unknown AxisMeld MCP action')
