# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Main-thread MCP metadata queries. Never evaluate client text or walk Python objects."""

from collections import Counter
import math

_FIELDS = {
    'scene': (),
    'catalog': ('category', 'prefix', 'offset', 'limit'),
    'describe': ('path', 'member'),
    'poll': ('path',),
}


def _public(name):
    return type(name) is str and name.isidentifier() and not name.startswith('_')


def _operators():
    # bpy.ops.__dir__ calls this same native registry once per submodule.
    from _bpy import ops
    for identifier in ops.dir():
        module, separator, command = identifier.partition('_OT_')
        if separator and _public(module) and _public(command):
            yield module.lower() + '.' + command


def _types():
    import bpy
    # bpy_types_module_dir appends the module dictionary to the RNA names.
    # Subtract the extra occurrences, including pure Python helper types.
    counts = Counter(dir(bpy.types))
    counts.subtract(vars(bpy.types).keys())
    return (name for name, count in counts.items() if count > 0 and _public(name))


def _catalog(category='operators', prefix='', offset=0, limit=100):
    if type(category) is not str or category not in ('operators', 'types'):
        raise ValueError('category must be operators or types')
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('offset must be non-negative and limit must be 1..1000')
    if type(prefix) is not str or len(prefix) > 256:
        raise ValueError('prefix must be a string of at most 256 characters')
    root = 'bpy.ops.' if category == 'operators' else 'bpy.types.'
    relative = prefix.removeprefix(root)
    if relative and not all(_public(part) for part in relative.removesuffix('.').split('.')):
        raise ValueError('Expected a public name prefix')
    names = _operators() if category == 'operators' else _types()
    matches = sorted(name for name in names if name.startswith(relative))
    end = offset + limit
    return dict(category=category, prefix=prefix, offset=offset, limit=limit, total=len(matches),
                next_offset=end if end < len(matches) else None,
                items=[root + name for name in matches[offset:end]])


def _resolve(path, *, operator_only=False):
    if type(path) is not str or len(path) > 512:
        raise ValueError('Expected an RNA path')
    parts = path.split('.')
    if not all(_public(part) for part in parts):
        raise ValueError('Only public RNA identifiers are supported')
    if len(parts) == 4 and parts[:2] == ['bpy', 'ops']:
        from _bpy import ops
        module, command = parts[2:]
        # Match the actual registry, not a legacy redirect or a generated Python attribute.
        if module != module.lower() or module.upper() + '_OT_' + command not in ops.dir():
            raise LookupError(path)
        op = ops.create_function(module, command)
        return op.get_rna_type(), op
    if operator_only:
        raise ValueError('poll requires bpy.ops.<module>.<operator>')
    import bpy
    if path == 'bpy.context':
        return bpy.context.bl_rna, None
    if path == 'bpy.data':
        return bpy.data.bl_rna, None
    if len(parts) == 3 and parts[:2] == ['bpy', 'types']:
        name = parts[2]
        # A module-dictionary helper is not an RNA type. The native resolver
        # does an indexed RNA lookup, avoiding a full list scan per describe.
        if name in vars(bpy.types) and name not in _types():
            raise LookupError(path)
        # Native registry lookup only. Read the type dictionary without running
        # custom descriptors on the application class or an instance.
        try:
            cls = bpy.types.__getattr__(name)
        except AttributeError:
            raise LookupError(path) from None
        rna = type.__getattribute__(cls, '__dict__').get('bl_rna')
        if rna is None or rna.identifier != name:
            raise LookupError(path)
        return rna, None
    raise ValueError('Expected an operator, RNA type, bpy.data or bpy.context')


def _scalar(value):
    if type(value) is float and not math.isfinite(value):
        return str(value)
    if isinstance(value, bytes):
        return {'hex': value.hex()}
    return value


# These native definitions store unit bits without a corresponding public
# subtype enum. Accessing .subtype returns an empty ID and emits an RNA warning.
# See RNA_types.hh, rna_curve.cc, rna_meta.cc, rna_rigidbody.cc, rna_space.cc
# and rna_userdef.cc. Keep the raw code visible and leave other units intact.
_UNMAPPED = {
    ('PAINT_OT_vertex_color_dirt', 'ROTATION'): (5 << 16, {'clean_angle', 'dirt_angle'}),
    ('SpaceView3D', 'CAMERA'): (10 << 16, {'lens'}),
    ('MetaElement', 'LENGTH'): ((1 << 16) | 13, {'radius'}),  # PROP_UNSIGNED | PROP_UNIT_LENGTH
    ('WalkNavigation', 'LENGTH'): (1 << 16, {'view_height', 'jump_height'}),
    ('RigidBodyObject', 'LENGTH'): (1 << 16, {'collision_margin'}),
    ('RigidBodyObject', 'VELOCITY'): (8 << 16, {'deactivate_linear_velocity', 'deactivate_angular_velocity'}),
    ('RigidBodyConstraint', 'VELOCITY'): (8 << 16, {'motor_lin_target_velocity'}),
    ('RigidBodyConstraint', 'LENGTH'): (1 << 16, {f'limit_lin_{axis}_{bound}'
                                                 for axis in 'xyz' for bound in ('lower', 'upper')}),
    **{(owner, 'LENGTH'): (1 << 16, {'offset', 'extrude', 'bevel_depth'})
       for owner in ('Curve', 'SurfaceCurve', 'TextCurve')},
}


def _property(p, owner=None):
    unit = p.unit
    raw = None
    if p.type == 'FLOAT':
        code, names = _UNMAPPED.get((owner, unit), (None, ()))
        if p.identifier in names:
            raw = code
    elif p.type == 'POINTER' and unit == 'MASS':
        # Legacy RNA pointer declarations put PROP_NEVER_NULL in this field.
        raw = 4 << 16
    subtype = None if raw is not None else (p.subtype or None)
    srna = p.srna
    row = dict(identifier=p.identifier, name=p.name, description=p.description,
               type=p.type, unit=unit, subtype=subtype,
               srna=srna.identifier if srna else None, is_readonly=p.is_readonly,
               is_required=p.is_required, is_argument_optional=p.is_argument_optional,
               is_output=p.is_output, is_hidden=p.is_hidden, is_never_none=p.is_never_none)
    if subtype is None:
        row['subtype_reason'] = 'No matching RNA subtype identifier for this unit/subtype combination'
        if raw is not None:
            row['subtype_raw'] = raw
    if p.type in ('INT', 'FLOAT', 'BOOLEAN'):
        row.update(is_array=p.is_array, array_length=p.array_length,
                   array_dimensions=[n for n in p.array_dimensions if n],
                   default=[_scalar(v) for v in p.default_array] if p.is_array else _scalar(p.default))
        if p.type != 'BOOLEAN':
            row.update(hard_min=_scalar(p.hard_min), hard_max=_scalar(p.hard_max),
                       soft_min=_scalar(p.soft_min), soft_max=_scalar(p.soft_max))
    elif p.type == 'STRING':
        row.update(default=_scalar(p.default), length_max=p.length_max)
    elif p.type == 'ENUM':
        # Dynamic item providers can execute arbitrary Python. Only describe
        # static entries. No static entries means the default is unresolved.
        items = [dict(identifier=i.identifier, name=i.name, description=i.description, value=i.value)
                 for i in p.enum_items_static if i.identifier]
        if (owner == 'OBJECT_OT_datalayout_transfer' and p.identifier == 'data_type'
                and not any(i['value'] == 0 for i in items)):
            # object_data_transfer.cc declares 0, absent from DT_layer_items.
            default = None
            row.update(default_raw=0, default_reason='Declared default has no static enum identifier')
        else:
            default = (sorted(p.default_flag) if p.is_enum_flag else p.default) if items else None
            if not items:
                row['default_reason'] = 'No static enum entries'
        row.update(enum_items_static=items, is_enum_flag=p.is_enum_flag, default=default)
    elif p.type in ('POINTER', 'COLLECTION'):
        fixed = p.fixed_type
        row['fixed_type'] = fixed.identifier if fixed else None
    return row


def _function(f):
    return dict(identifier=f.identifier, description=f.description,
                use_self=f.use_self, use_self_type=f.use_self_type,
                parameters=[_property(p) for p in f.parameters])


def _describe(path, member):
    if member is not None and not _public(member):
        raise ValueError('member must be one public RNA identifier')
    rna, op = _resolve(path)

    def read(collection, convert):
        return [convert(item) for item in collection if _public(item.identifier)
                and (member is None or item.identifier == member)]

    properties = read(rna.properties, lambda p: _property(p, rna.identifier))
    functions = read(rna.functions, _function)
    if member and not (properties or functions):
        raise LookupError(path + '.' + member)
    return dict(path=path, kind='operator' if op is not None else 'type',
                identifier=rna.identifier, name=rna.name, description=rna.description,
                properties=properties, functions=functions)


def _scene(context):
    selected = []
    for ob in context.selected_objects:
        entry = dict(name=ob.name, type=ob.type, mode=ob.mode)
        if ob.type == 'MESH':
            mesh = ob.data
            if mesh.is_editmode:
                import bmesh
                bm = bmesh.from_edit_mesh(mesh)
                entry.update(vertices=len(bm.verts), edges=len(bm.edges), faces=len(bm.faces))
            else:
                entry.update(vertices=len(mesh.vertices), edges=len(mesh.edges), faces=len(mesh.polygons))
        selected.append(entry)
    active = context.active_object
    return dict(mode=context.mode, scene=context.scene.name if context.scene else None,
                active=active.name if active else None, selected_count=len(selected), selected=selected)


def _poll(context, path):
    import bpy
    if context is not bpy.context:
        raise ValueError('Operator polling requires the current bpy.context')
    _, op = _resolve(path, operator_only=True)
    allowed = op.poll()
    area = context.area.type if context.area else None
    reason = ''
    if not allowed:
        # Python exposes the poll boolean, not the custom poll message.
        reason = (f'poll() returned false in mode={context.mode}, area={area}, '
                  f'active={context.active_object is not None}, selected={len(context.selected_objects)}')
    return dict(path=path, allowed=allowed, reason=reason, mode=context.mode, area=area)


def dispatch(context, action: str, params: dict, *, allow_poll=False) -> dict:
    """allow_poll belongs to the trusted host, never the request payload."""
    if type(action) is not str or action not in _FIELDS:
        raise ValueError('Unknown catalog action')
    if type(params) is not dict or any(k not in _FIELDS[action] for k in params):
        raise ValueError('Unexpected parameters')
    if action == 'scene':
        return _scene(context)
    if action == 'catalog':
        return _catalog(**params)
    if action == 'describe':
        return _describe(params.get('path'), params.get('member'))
    if allow_poll is not True:
        raise PermissionError('Polling may invoke registered Python callbacks and requires authorization')
    return _poll(context, params.get('path'))
