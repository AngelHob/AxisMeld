# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Main-thread structured access. Only the trusted session supplies edit and full.

Restricted reads project known native fields, never enumerate descriptors or custom
properties. Editing is limited to three whole transform vectors on the active object.
Full access follows explicit public paths and may invoke arbitrary application code.
"""
import json
import math
import re

_FIELDS = {'get': {'path', 'offset', 'limit'}, 'set': {'path', 'value'}, 'method': {'path', 'args', 'kwargs'}}
_VECTORS = ('location', 'rotation_euler', 'scale')
_OBJECT = ('name', 'type', 'mode')
_MESH = {
    'vertices': ('index', 'select', 'hide', 'co'),
    'edges': ('index', 'select', 'hide', 'vertices', 'use_edge_sharp'),
    'polygons': ('index', 'select', 'hide', 'vertices', 'use_smooth', 'material_index'),
}
# Distinguish .member from ["data name"]. No Python expression parser or normalization.
_STEP = re.compile(r'\.([^\W\d_]\w*)|\[(0|[1-9][0-9]{0,9})\]|\[("(?:[^"\\]|\\.)*")\]')


def _parse(path):
    if type(path) is not str or not path.startswith('bpy.') or len(path) > 1024:
        raise ValueError('Expected a public bpy.context or bpy.data path')
    pos = 3
    parts = []
    while pos < len(path):
        match = _STEP.match(path, pos)
        if not match or len(parts) >= 64:
            raise ValueError('Expected .member, [index] or ["name"]')
        member, index, quoted = match.groups()
        if member:
            parts.append(member)
        elif quoted:
            key = json.loads(quoted)
            if key.startswith('_') or '\0' in key:
                raise ValueError('Expected a public data key')
            key.encode('utf8')
            parts.append((key,))
        else:
            if int(index) > 2147483647:
                raise ValueError('Index out of range')
            parts.append(int(index))
        pos = match.end()
    if parts[0] not in ('context', 'data'):
        raise ValueError('Only bpy.context and bpy.data paths are supported')
    return tuple(parts)


def _read(owner, part):
    try:
        if type(part) is str:
            return getattr(owner, part)
        return owner[part[0] if type(part) is tuple else part]
    except (AttributeError, IndexError, KeyError, ReferenceError, TypeError):
        raise LookupError('Property or item not found') from None


def _page(items, params, convert):
    offset = params.get('offset', 0)
    limit = params.get('limit', 100)
    total = len(items)
    end = min(total, offset + limit)
    return dict(value=[convert(items[i]) for i in range(offset, end)],
                offset=offset, limit=limit, total=total, next_offset=end if end < total else None)


def _object(obj):
    return {key: getattr(obj, key) for key in _OBJECT} if obj is not None else None


def _component(item, fields):
    result = {}
    for field in fields:
        value = getattr(item, field)
        if field == 'vertices' and len(value) > 1000:
            # Large n-gons have a separate paged .vertices path.
            result['vertex_count'] = len(value)
        else:
            result[field] = list(value) if field in ('vertices', 'co') else value
    return result


def _vector(value, tail):
    if not tail:
        return dict(value=list(value))
    if len(tail) == 1 and type(tail[0]) is int:
        return dict(value=_read(value, tail[0]))
    raise PermissionError('Expected a vector or one component index')


def _restricted_get(context, parts, params):
    if parts == ('context', 'mode'):
        return dict(value=context.mode)
    if parts == ('context', 'scene', 'name'):
        return dict(value=_read(context.scene, 'name'))
    if parts[:2] == ('context', 'selected_objects'):
        if len(parts) == 2:
            return _page(context.selected_objects, params, _object)
        if type(parts[2]) is not int:
            raise PermissionError('Use an integer selection index')
        obj = _read(context.selected_objects, parts[2])
        tail = parts[3:]
    elif parts[:2] in (('context', 'active_object'), ('context', 'object')):
        obj = context.active_object
        tail = parts[2:]
    else:
        raise PermissionError('Path outside the public scene selection')
    if not tail:
        return dict(value=_object(obj))
    if obj is None:
        raise LookupError('No active object')
    field = tail[0]
    if len(tail) == 1 and field in _OBJECT:
        return dict(value=getattr(obj, field))
    if field in _VECTORS:
        return _vector(getattr(obj, field), tail[1:])
    if field != 'data' or (len(tail) > 1 and tail[1] not in _MESH):
        raise PermissionError('Only object metadata, transforms and mesh geometry are readable')
    if obj.type != 'MESH' or obj.data is None:
        raise LookupError('Expected a mesh object')
    mesh = obj.data
    if mesh.is_editmode:
        raise ValueError('Use scene for live Edit Mode counts; Mesh RNA may be stale')
    if len(tail) == 1:
        return dict(value={key: len(getattr(mesh, key)) for key in _MESH})
    group = tail[1]
    fields = _MESH[group]
    items = getattr(mesh, group)
    if len(tail) == 2:
        return _page(items, params, lambda item: _component(item, fields))
    if type(tail[2]) is not int:
        raise PermissionError('Mesh indices must be integers')
    item = _read(items, tail[2])
    if len(tail) == 3:
        return dict(value=_component(item, fields))
    field = tail[3]
    if field in fields:
        if field == 'vertices' and len(tail) == 4:
            return _page(item.vertices, params, int)
        if field == 'co' or field == 'vertices':
            return _vector(getattr(item, field), tail[4:])
        if len(tail) == 4:
            return dict(value=getattr(item, field))
    raise PermissionError('Unsupported mesh property')


def _restricted_set(context, parts, value):
    if len(parts) != 3 or parts[:2] != ('context', 'active_object') or parts[2] not in _VECTORS:
        raise PermissionError('Only whole active object transform vectors can be set')
    if (type(value) is not list or len(value) != 3 or
            not all(type(n) in (int, float) and -3.4028234e38 <= n <= 3.4028234e38 for n in value)):
        raise ValueError('Expected three finite single-precision numbers')
    obj = context.active_object
    if obj is None:
        raise LookupError('No active object')
    if context.mode != 'OBJECT' or not obj.is_editable or obj.library or obj.override_library:
        raise PermissionError('Expected a local editable active object in Object Mode')
    field = parts[2]
    locks = getattr(obj, 'lock_rotation' if field == 'rotation_euler' else 'lock_' + field)
    if any(locks):
        raise PermissionError('Transform has locked components')
    setattr(obj, field, value)
    return dict(value=list(getattr(obj, field)))


def _json(value, depth=0):
    if depth > 12:
        raise ValueError('Result nesting too deep')
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float:
        return value if math.isfinite(value) else str(value)
    if isinstance(value, bytes):
        return {'hex': value.hex()}
    if isinstance(value, dict):
        return {str(k): _json(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (set, frozenset)):
        value = sorted(value)
    # Blender's native mathutils types include unqualified names such as Vector.
    if isinstance(value, (tuple, list)) or type(value).__name__ in (
            'Vector', 'Col', 'Color', 'Quaternion', 'Matrix', 'Euler',
            'bpy_prop_array', 'bpy_prop_collection', 'bpy_prop_collection_idprop'):
        if len(value) > 65536:
            raise ValueError('Result too large; request a collection page instead')
        return [_json(v, depth + 1) for v in value]
    if callable(value):
        raise ValueError('Use method to invoke a public function')
    if hasattr(value, 'bl_rna'):
        kind = value.bl_rna.identifier
        if kind == 'Object':
            return _object(value)
        for group, name in (('vertices', 'MeshVertex'), ('edges', 'MeshEdge'), ('polygons', 'MeshPolygon')):
            if kind == name:
                return _component(value, _MESH[group])
        return dict(rna_type=kind, name=getattr(value, 'name', None))
    raise ValueError('Unsupported result type')


def rna_input(context, prop, value):
    """Convert typed JSON arguments only after the host has granted full access."""
    if prop is None:
        return value
    if prop.type == 'ENUM' and prop.is_enum_flag and type(value) is list:
        return set(value)
    if prop.type == 'POINTER' and type(value) is dict and set(value) == {'$rna'}:
        parts = _parse(value['$rna'])
        if parts[0] == 'context':
            target = context
        else:
            import bpy
            target = bpy.data
        for part in parts[1:]:
            target = _read(target, part)
            if callable(target):
                raise ValueError('RNA references cannot invoke methods')
        if not hasattr(target, 'bl_rna'):
            raise ValueError('Expected a reference to an RNA instance')
        return target
    return value


def _full(context, action, parts, params):
    if parts[0] == 'context':
        owner = context
    else:
        import bpy
        owner = bpy.data
    if len(parts) == 1 and action != 'get':
        raise ValueError('A property or method is required')
    for part in parts[1:-1]:
        owner = _read(owner, part)
        if callable(owner):
            raise ValueError('Method must be the last path component')
    final = parts[-1]
    if action == 'method':
        if type(final) is not str:
            raise ValueError('Expected a named method')
        method = _read(owner, final)
        if not callable(method):
            raise ValueError('Expected a callable method')
        args, kwargs = list(params.get('args', [])), dict(params.get('kwargs', {}))
        rna = getattr(owner, 'bl_rna', None)
        function = rna.functions.get(final) if rna else None
        if function is not None:
            inputs = (p for p in function.parameters if not p.is_output)
            for index, prop in enumerate(inputs):
                if index < len(args):
                    args[index] = rna_input(context, prop, args[index])
                if prop.identifier in kwargs:
                    kwargs[prop.identifier] = rna_input(context, prop, kwargs[prop.identifier])
        return dict(value=_json(method(*args, **kwargs)))
    if action == 'set':
        if type(final) is str:
            _read(owner, final)
            rna = getattr(owner, 'bl_rna', None)
            prop = rna.properties.get(final) if rna else None
            setattr(owner, final, rna_input(context, prop, params['value']))
        else:
            owner[final[0] if type(final) is tuple else final] = params['value']
    value = owner if len(parts) == 1 else _read(owner, final)
    if action == 'get' and (isinstance(value, (tuple, list)) or
                            type(value).__name__ in ('bpy_prop_collection', 'bpy_prop_collection_idprop',
                                                     'bpy_prop_array')):
        return _page(value, params, _json)
    return dict(value=_json(value))


def dispatch(context, action, params, *, edit=False, full=False):
    """Dispatch a validated JSON request in the current main-thread area override."""
    if type(action) is not str or action not in _FIELDS:
        raise ValueError('Unknown access action')
    if type(params) is not dict or params.keys() - _FIELDS[action]:
        raise ValueError('Unexpected parameters')
    parts = _parse(params.get('path'))
    if action == 'get':
        offset, limit = params.get('offset', 0), params.get('limit', 100)
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError('offset must be non-negative and limit must be 1..1000')
    elif action == 'set':
        if 'value' not in params:
            raise ValueError('Missing value')
        if full is not True and edit is not True:
            raise PermissionError('Edit permission required')
    else:
        if full is not True:
            raise PermissionError('Full permission required for methods')
        kwargs = params.get('kwargs', {})
        if (type(params.get('args', [])) is not list or type(kwargs) is not dict or
                not all(type(k) is str and k.isidentifier() and not k.startswith('_') for k in kwargs)):
            raise ValueError('Expected args array and public kwargs object')
    if full is True:
        return _full(context, action, parts, params)
    if action == 'set':
        return _restricted_set(context, parts, params['value'])
    return _json(_restricted_get(context, parts, params))
