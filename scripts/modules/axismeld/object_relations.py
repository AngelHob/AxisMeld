# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot read-only view-layer snapshots. No retained Blender pointers."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from .custom_axis import text


@dataclass(frozen=True, slots=True)
class Edge:
    uid: int
    label: str
    detail: str


@dataclass(frozen=True, slots=True)
class Graph:
    names: Mapping[int, str]
    types: Mapping[int, str]
    sources: Mapping[int, tuple[Edge, ...]]
    destinations: Mapping[int, tuple[Edge, ...]]


_MAX_OBJECTS = 50_000
_MAX_PAIRS = 100_000
_MAX_ROWS = 200_000
_MAX_DETAILS = 6


def _short(value):
    value = ' '.join(value.split())
    return value if len(value) <= 144 else value[:143] + '…'


class _Limit(ValueError):
    pass


def _read(context, kind, zh):
    objects = {}
    names = {}
    for obj in context.view_layer.objects:
        if len(objects) >= _MAX_OBJECTS:
            raise _Limit
        uid = obj.session_uid
        if uid <= 0 or uid in objects:
            raise ValueError
        objects[uid] = obj
        names[uid] = obj.name_full

    order = sorted(names, key=lambda uid: (names[uid].casefold(), uid))
    names = {uid: names[uid] for uid in order}
    types = {uid: objects[uid].type for uid in order}
    labels = (('父级', '子级'), ('修改器目标', '修改器使用者'), ('约束目标', '受约束物体'),
              ('驱动输入', '被驱动物体')) if zh else (
                  ('Parent', 'Child'), ('Modifier target', 'Modifier owner'),
                  ('Constraint target', 'Constrained object'), ('Driver input', 'Driven object'))

    pairs = {}
    fields = {}
    remaining = _MAX_ROWS

    def rows(items):
        nonlocal remaining
        for item in items:
            if not remaining:
                raise _Limit
            remaining -= 1
            yield item

    def add(target, owner, relation, description):
        if target is None or target.session_uid not in names:
            return
        pair = (target.session_uid, owner)
        entry = pairs.get(pair)
        if entry is None:
            if len(pairs) >= _MAX_PAIRS:
                raise _Limit
            entry = pairs[pair] = [relation, 0, []]
        entry[1] += 1
        if len(entry[2]) < _MAX_DETAILS:
            entry[2].append(_short(description))

    for uid, obj in objects.items():
        if obj.parent:
            info = '父子层级' if zh else 'Parenting'
            if obj.parent_type == 'BONE':
                info += ' · ' + obj.parent_bone
            add(obj.parent, uid, 0, info)
        if kind == 'HIERARCHY':
            continue

        for relation, stack in ((1, obj.modifiers), (2, obj.constraints)):
            for item in rows(stack):
                identifier = item.bl_rna.identifier
                if identifier not in fields:
                    fields[identifier] = tuple(
                        prop.identifier for prop in item.bl_rna.properties
                        if prop.type == 'POINTER' and prop.fixed_type and prop.fixed_type.identifier == 'Object')
                prefix = ('修改器' if relation == 1 else '约束') if zh else (
                    'Modifier' if relation == 1 else 'Constraint')
                title = f'{prefix} · {item.name}'
                for key in fields[identifier]:
                    if item.type == 'BOOLEAN' and key == 'object' and item.operand_type != 'OBJECT':
                        continue
                    add(getattr(item, key), uid, relation, f'{title} · {key}')
                if relation == 2 and item.type == 'ARMATURE':
                    for i, entry in enumerate(rows(item.targets), 1):
                        add(entry.target, uid, relation, f'{title} · #{i} {entry.subtarget}')

        animation = obj.animation_data
        if not animation:
            continue
        for curve in rows(animation.drivers):
            if not curve.driver:
                continue
            for variable in rows(curve.driver.variables):
                # RNA exposes exactly num_targets, at most two per driver variable.
                for i, slot in enumerate(variable.targets, 1):
                    if slot.id_type != 'OBJECT' or slot.id is None:
                        continue
                    prefix = '驱动' if zh else 'Driver'
                    source = slot.data_path if variable.type == 'SINGLE_PROP' else (
                        slot.bone_target or variable.type)
                    prop = f'{curve.data_path}[{curve.array_index}]'
                    add(slot.id, uid, 3, f'{prefix} · {variable.name} #{i} · {source} → {prop}')

    inputs = {}
    outputs = {}
    for (origin, owner), (relation, count, lines) in pairs.items():
        if count > len(lines):
            left = count - len(lines)
            lines.append(f'另有 {left} 条' if zh else f'{left} more')
        detail = '\n'.join(lines)
        suffix = f' +{count - 1}' if count > 1 else ''
        incoming, outgoing = labels[relation]
        inputs.setdefault(owner, []).append(Edge(origin, incoming + suffix, detail))
        outputs.setdefault(origin, []).append(Edge(owner, outgoing + suffix, detail))

    rank = {uid: i for i, uid in enumerate(order)}

    def freeze(table):
        return MappingProxyType({uid: tuple(sorted(table.get(uid, ()), key=lambda e: rank[e.uid]))
                                 for uid in order})

    return Graph(MappingProxyType(names), MappingProxyType(types), freeze(inputs), freeze(outputs))


def snapshot(context, kind):
    """Read explicit Object references in this layer, independent of selection and visibility."""
    if kind not in ('HIERARCHY', 'CONNECTIONS') or getattr(context, 'mode', None) != 'OBJECT':
        raise ValueError(text(context, 'Choose Hierarchy or Connections in Object Mode',
                              '请在物体模式下选择层级或连接视图'))
    zh = text(context, False, True)
    try:
        return _read(context, kind, zh)
    except _Limit:
        raise ValueError('视层关系过多，请使用范围更小的视图层' if zh else
                         'Too many relationships. Use a smaller view layer.') from None
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, MemoryError):
        raise ValueError('无法读取完整的物体关系，请重新打开' if zh else
                         'Cannot read all object relationships. Reopen the browser.') from None
