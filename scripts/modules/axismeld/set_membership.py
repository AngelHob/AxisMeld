# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Remove an explicit member from one parent without changing the current selection."""
from array import array
from dataclasses import dataclass
from hashlib import sha256

from . import component_sets, quick_sets, set_management as sets


_epoch = 0


@dataclass(frozen=True, slots=True)
class Plan:
    """Session-only confirmation data. No RNA or BMesh references survive preparation."""
    scope: tuple
    parent: str | int
    owner: int
    domain: str
    subset: tuple[int, ...] | None
    stamp: bytes
    count: int


@dataclass(frozen=True, slots=True)
class Result:
    token: str | None
    count: int
    warning: str = ''


def invalidate(*_args):
    """Discard pending confirmations on file load and undo/redo."""
    global _epoch
    _epoch += 1


def _require(condition, reason='MISSING'):
    if not condition:
        raise sets.SetError(reason)


def _scope(context):
    view = tuple(item.as_pointer() if item else 0 for item in
                 (context.window, context.screen, context.area, context.region, context.view_layer))
    owners = component_sets.signature(context) if context.mode == 'EDIT_MESH' else ''
    return _epoch, view, context.scene.session_uid, context.mode, owners


def _one(matches):
    first = next(matches, None)
    _require(first is not None)
    _require(next(matches, None) is None, 'AMBIGUOUS')
    return first


def _digest(value):
    return sha256(repr(value).encode('utf8')).digest()


def _object(context, token, uid):
    _require(context.mode == 'OBJECT' and sets.valid_token(token))
    scene = context.scene
    members = quick_sets.members(scene, token)
    obj = _one(o for o in members if o.session_uid == uid)
    _require(len(members) > 1, 'LAST')
    _require(all(sets.writable(o) for o in members), 'READ_ONLY')
    name = sets.find(quick_sets.rows(scene), token)[1]

    def commit():
        import bpy
        return quick_sets.edit(bpy.data, scene, 'REMOVE', token=token, members=(obj,))

    return _digest((name, [(o.session_uid, o.name) for o in members])), 1, commit


def _bone(context, parent, uid):
    arm = context.object
    _require(context.mode == 'POSE' and arm and arm.type == 'ARMATURE')
    _require(sets.writable(arm) and sets.writable(arm.data), 'READ_ONLY')
    group = _one(g for g in arm.selection_sets if g.as_pointer() == parent)
    names = tuple(b.name for b in group.bone_ids)
    _require(len(set(names)) == len(names), 'AMBIGUOUS')
    bones = tuple(arm.data.bones.get(name) for name in names)
    _require(all(bones), 'INCOMPLETE')
    identities = tuple(b.as_pointer() for b in bones)
    index = _one(i for i, address in enumerate(identities) if address == uid)
    _require(len(names) > 1, 'LAST')

    def commit():
        group.bone_ids.remove(index)

    return _digest((arm.session_uid, arm.data.session_uid, group.name, names, identities)), 1, commit


def _mesh_stamp(parts, meshes, members, owner, domain, subset):
    digest = sha256()
    for obj, domains in members.items():
        bm = meshes[obj.data]
        digest.update(_digest((obj.session_uid, obj.data.session_uid, obj.name, parts[obj][1], hash(bm))))
        for kind, indices in domains.items():
            digest.update(_digest((kind, len(indices))))
            digest.update(array('I', indices))

    if subset is not None:
        # Only a partial row uses specific indices. Bind these to the same live
        # elements and vertices even when the whole domain still has the same size.
        bm = meshes[owner.data]
        elems = component_sets._elements(bm, domain)
        elems.ensure_lookup_table()
        for index in subset:
            elem = elems[index]
            verts = (elem,) if domain == 'POINT' else elem.verts
            digest.update(_digest((index, hash(elem), [(hash(v), tuple(v.co)) for v in verts])))
    return digest.digest()


def _components(context, token, uid, domain, subset):
    _require(context.mode == 'EDIT_MESH' and sets.valid_token(token))
    _require(domain in (*component_sets._DOMAINS, 'ALL'))
    records, groups = component_sets._catalog(component_sets._owners(context))
    parts = component_sets._group(groups, token)
    owner = _one(o for o in parts if o.session_uid == uid)
    _require(all(sets.writable(o) and sets.writable(o.data) for o in parts), 'READ_ONLY')
    meshes = component_sets._meshes(parts)
    current = component_sets._members(parts, token, meshes)
    if domain == 'ALL':
        remove = current[owner]
    else:
        old = current[owner].get(domain)
        _require(old)
        if subset is not None:
            missing = set(subset)
            missing.difference_update(old)
            _require(not missing)
        remove = {domain: old if subset is None else subset}
    count = sum(map(len, remove.values()))
    _require(count < sum(len(ids) for domains in current.values() for ids in domains.values()), 'LAST')
    stamp = _mesh_stamp(parts, meshes, current, owner, domain, subset)

    def commit():
        remaining = component_sets._combine(current, {owner: remove}, 'REMOVE')
        _require(remaining)
        for obj, item in parts.items():
            records[obj].remove(item)
        return component_sets._commit(records, parts, remaining, parts[owner][1], meshes)

    return stamp, count, commit


def _resolve(context, parent, uid, domain, subset):
    scope = _scope(context)
    _require(sets.writable(context.scene), 'READ_ONLY')
    if subset is not None:
        _require(domain in component_sets._DOMAINS and subset and all(type(i) is int and i >= 0 for i in subset))
    if domain == 'OBJECT':
        stamp, count, commit = _object(context, parent, uid)
    elif domain == 'BONE':
        stamp, count, commit = _bone(context, parent, uid)
    else:
        stamp, count, commit = _components(context, parent, uid, domain, subset)
    stamp = _digest((parent, uid, domain, stamp))
    return Plan(scope, parent, uid, domain, subset, stamp, count), commit


def prepare(context, parent, owner, domain, *, subset=None):
    """Bind one object, bone, whole mesh owner (ALL), domain, or explicit domain subset.

    Pass a set token and Object, or a native SelectionSet and Bone/PoseBone.
    Supply only indices from the current resolved domain, never a saved page.
    """
    import bpy
    if domain == 'BONE':
        _require(context.mode == 'POSE' and parent and getattr(parent, 'id_data', None) == context.object)
        if isinstance(owner, bpy.types.PoseBone):
            _require(owner.id_data == context.object)
            owner = owner.bone
        _require(isinstance(owner, bpy.types.Bone))
        parent, uid = parent.as_pointer(), owner.as_pointer()
    else:
        _require(isinstance(owner, bpy.types.Object))
        uid = owner.session_uid
    if subset is not None:
        _require(domain in component_sets._DOMAINS)
        values = tuple(subset)
        _require(all(type(i) is int and i >= 0 for i in values))
        subset = tuple(dict.fromkeys(values))
    return _resolve(context, parent, uid, domain, subset)[0]


def apply(context, plan):
    """Revalidate and commit once inside the caller's undo-enabled operator."""
    _require(isinstance(plan, Plan) and _scope(context) == plan.scope)
    live, commit = _resolve(context, plan.parent, plan.owner, plan.domain, plan.subset)
    _require(live == plan)
    try:
        return Result(commit(), plan.count)
    except component_sets.CleanupWarning as warning:
        # The directory has changed. Preserve the undo step even if old layers remain.
        return Result(warning.token, plan.count, 'CLEANUP')
