# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""BMesh color samples and private integer membership. The caller owns the undo step."""

from array import array
from collections import Counter
from dataclasses import dataclass
from functools import wraps
from hashlib import sha256
import re
from struct import Struct
from types import MappingProxyType
from weakref import WeakKeyDictionary

import bmesh

from . import color_set_options, corner_colors


@dataclass(frozen=True, eq=False)
class Sample:
    name: str
    domain: str
    data_type: str
    counts: tuple
    indices: tuple
    colors: tuple
    marker: str
    slots: tuple
    totals: MappingProxyType
    stamp: tuple


# Only the original, still-live sample can authorize an uncommitted add's rollback.
_additions = WeakKeyDictionary()
_MARKER = re.compile(r'\.amvc_[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}')
_VERTEX = Struct('<3fBB').pack
_EDGE = Struct('<IIBB').pack
_FACE = Struct('<IBB').pack
_CORNER = Struct('<II').pack
_COLOR = Struct('<I4f').pack
_SLOT = Struct('<i').pack


def _guard(function):
    @wraps(function)
    def guarded(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except ValueError:
            raise
        except (AttributeError, RuntimeError, ReferenceError, TypeError, IndexError,
                KeyError, OverflowError, MemoryError) as exc:
            raise ValueError('Color key data unavailable / 顶点色关键帧数据不可用') from exc
    return guarded


def _target(context):
    if (context.mode != 'EDIT_MESH' or not color_set_options._apply(context) or
            context.edit_object != context.active_object):
        raise ValueError('Select visible components on one local edit mesh with an active color / '
                         '请在单一本地编辑网格上激活颜色属性并选择可见组件')
    obj = context.edit_object
    mesh = obj.data
    bm = bmesh.from_edit_mesh(mesh)
    attr = mesh.color_attributes.active_color
    return obj, mesh, bm, (attr.name, attr.domain, attr.data_type)


def _layers(bm, domain):
    return (bm.verts if domain == 'POINT' else bm.loops).layers


def _elements(bm, domain):
    if domain == 'POINT':
        return iter(bm.verts)
    return (loop for face in bm.faces for loop in face.loops)


def _marker_layer(obj, bm, domain, marker, *, create=False):
    if not _MARKER.fullmatch(marker) or obj.vertex_groups.get(marker) is not None:
        raise ValueError('Invalid or conflicting color key name / 顶点色标记名称无效或冲突')
    matches = [(a.domain, a.data_type) for a in obj.data.attributes if a.name == marker]
    layer = _layers(bm, domain).int.get(marker)
    if create:
        if not matches and layer is None:
            return None
    elif matches == [(domain, 'INT')] and layer is not None:
        return layer
    raise ValueError('Missing or conflicting color key attribute / 顶点色标记缺失、域错误或重名')


def _geometry(bm):
    # Iteration positions must agree with _elements, including hidden faces and loose geometry.
    digest = sha256()
    vertices = {}
    for i, vert in enumerate(bm.verts):
        vertices[vert] = i
        digest.update(_VERTEX(*vert.co, vert.select, vert.hide))
    edges = {}
    for i, edge in enumerate(bm.edges):
        edges[edge] = i
        digest.update(_EDGE(vertices[edge.verts[0]], vertices[edge.verts[1]], edge.select, edge.hide))
    corners = 0
    for face in bm.faces:
        corners += len(face.loops)
        digest.update(_FACE(len(face.loops), face.select, face.hide))
        for loop in face.loops:
            digest.update(_CORNER(vertices[loop.vert], edges[loop.edge]))
    return (len(vertices), len(edges), len(bm.faces), corners), digest.digest()


@_guard
def sample(context, marker=''):
    obj, mesh, bm, source = _target(context)
    name, domain, storage = source
    byte = storage == 'BYTE_COLOR'
    layers = _layers(bm, domain)
    color = (layers.color if byte else layers.float_color).get(name)
    if color is None:
        raise ValueError('Active color unavailable / 无法读取活动颜色属性')
    marked = _marker_layer(obj, bm, domain, marker) if marker != '' else None
    mode = tuple(context.tool_settings.mesh_select_mode)
    counts, geometry = _geometry(bm)
    selected = color_set_options._elements(bm, domain, mode)
    current = next(selected, None)
    indices, colors, slots = [], [], []
    totals = Counter()
    values, membership = sha256(), sha256()
    for index, element in enumerate(_elements(bm, domain)):
        if marked is not None:
            slot = element[marked]
            if slot < 0:
                raise ValueError('Negative color key slot / 顶点色标记包含负编号')
            membership.update(_SLOT(slot))
            if slot:
                totals[slot] += 1
        if element == current:
            rgba = corner_colors._linear(corner_colors._rgba(tuple(element[color])), byte)
            values.update(_COLOR(index, *rgba))
            indices.append(index)
            colors.append(rgba)
            if marked is not None:
                slots.append(slot)
            current = next(selected, None)
    if not indices or current is not None:
        raise ValueError('No usable color selection / 没有可用的颜色选区')
    if marked is not None and not totals:
        raise ValueError('Empty color key attribute / 顶点色标记没有成员')
    stamp = (context.scene.session_uid, context.view_layer.as_pointer(), context.area.as_pointer(),
             obj.session_uid, mesh.session_uid, mode, source, counts, geometry, values.digest(),
             marker, membership.digest())
    return Sample(*source, counts, tuple(indices), tuple(colors), marker, tuple(slots),
                  MappingProxyType(dict(totals)), stamp)


def _check(context, previous):
    if not isinstance(previous, Sample) or sample(context, previous.marker).stamp != previous.stamp:
        raise ValueError('Color key source changed / 顶点色关键帧来源已改变')
    return _target(context)


def _refresh(mesh, active):
    # CustomData insertion/removal can shift the active attribute index across domains.
    if getattr(mesh.attributes.active, 'name', None) != active:
        mesh.attributes.active = mesh.attributes[active] if active else None
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def _rollback_error(exc):
    error = ValueError('Color key rollback incomplete. Undo this step / 顶点色标记未完全恢复，请撤销本步')
    error.rollback_incomplete = True
    raise error from exc


@_guard
def add(context, sample, marker, slots):
    """Write one new layer. A later failure in the same operation may remove it using sample."""
    slots = tuple(slots)
    if (sample.marker or len(slots) != len(sample.indices) or
            any(type(value) is not int or not 0 < value <= 0x7fffffff for value in slots)):
        raise ValueError('Expected one positive integer per color / 每个所选颜色元素须有一个正整数编号')
    obj, mesh, bm, (_, domain, _) = _check(context, sample)
    _marker_layer(obj, bm, domain, marker, create=True)
    active = getattr(mesh.attributes.active, 'name', None)
    layers = _layers(bm, domain).int
    count = len(layers)
    layer = None
    try:
        layer = layers.new(marker)
        if len(layers) != count + 1 or layer.name != marker:
            raise ValueError('Cannot create a unique color key attribute / 无法新建唯一的顶点色标记')
        pending = iter(zip(sample.indices, slots))
        index, value = next(pending)
        membership = sha256()
        for i, element in enumerate(_elements(bm, domain)):
            slot = 0
            if index == i:
                slot = value
                index, value = next(pending, (None, None))
            element[layer] = slot
            membership.update(_SLOT(slot))
        if index is not None:
            raise ValueError('Color selection changed / 颜色选区已改变')
        _refresh(mesh, active)
        _additions[sample] = (marker, membership.digest())
    except Exception:
        try:
            if len(layers) != count:
                if layer is None or len(layers) != count + 1:
                    raise RuntimeError
                layers.remove(layer)
                _refresh(mesh, active)
        except Exception as exc:
            _rollback_error(exc)
        raise


@_guard
def remove(context, sample, marker):
    """Remove a sampled track or roll back the exact layer added for this unmarked sample."""
    obj, mesh, bm, (_, domain, _) = _check(context, sample)
    layer = _marker_layer(obj, bm, domain, marker)
    original = array('i', (element[layer] for element in _elements(bm, domain)))
    if sample.marker:
        if sample.marker != marker:
            raise ValueError('Different color key attribute / 顶点色标记不匹配')
    else:
        membership = sha256()
        for slot in original:
            membership.update(_SLOT(slot))
        if _additions.get(sample) != (marker, membership.digest()):
            raise ValueError('Color key rollback target changed / 待回滚的顶点色标记已改变')
    active = getattr(mesh.attributes.active, 'name', None)
    layers = _layers(bm, domain).int
    layers.remove(layer)
    try:
        _refresh(mesh, active)
    except Exception:
        try:
            restored = layers.new(marker)
            if restored.name != marker:
                raise RuntimeError
            for element, slot in zip(_elements(bm, domain), original, strict=True):
                element[restored] = slot
            _refresh(mesh, active)
        except Exception as exc:
            _rollback_error(exc)
        raise
    _additions.pop(sample, None)


def _coverage(component, point, mode):
    """Inverse candidates for color_set_options._elements, before editing selection."""
    if component.hide:
        return ()
    if mode[0]:
        if point:
            return (component,)
        return tuple(loop for loop in component.link_loops
                     if not loop.face.hide and corner_colors._visible(loop))
    if any(v.hide for v in component.verts):
        return ()
    if mode[1]:
        if point:
            return tuple(component.verts)
        return tuple(corner for loop in component.link_loops if not loop.face.hide
                     for corner in (loop, loop.link_loop_next) if corner_colors._visible(corner))
    if any(e.hide for e in component.edges):
        return ()
    return tuple(component.verts if point else component.loops)


def _recover(bm, domain, mode, layer):
    point = domain == 'POINT'
    wanted = set()
    for element in _elements(bm, domain):
        if not element[layer]:
            continue
        if (element.hide if point else element.face.hide or not corner_colors._visible(element)):
            raise ValueError('Reveal hidden color track members first / 请先取消隐藏颜色轨道成员')
        wanted.add(element)

    counts = Counter()
    targets = []
    for item in (bm.verts, bm.edges, bm.faces)[mode.index(True)]:
        covered = _coverage(item, point, mode)
        if covered and wanted.issuperset(covered):
            targets.append(item)
            counts.update(covered)
    # Every candidate must have a private member. Otherwise removing it still covers
    # exactly the same colors and the original selection cannot be inferred uniquely.
    if not targets or len(counts) != len(wanted) or any(
            not any(counts[element] == 1 for element in _coverage(item, point, mode))
            for item in targets):
        raise ValueError('Cannot recover a unique selection. Change selection mode or unhide components / '
                         '无法唯一选回成员，请切换选择域或取消隐藏组件')
    return targets, wanted


def _clear_selection(bm):
    bm.select_history.clear()
    bm.faces.active = None
    for elements in (bm.faces, bm.edges, bm.verts):
        for item in elements:
            if item.select:
                item.select_set(False)


@_guard
def reselect(context, sample):
    """Select all marked colors exactly in the existing mode. The caller checks track counts."""
    if not sample.marker or context.space_data.local_view is not None:
        raise ValueError('Select a color track outside local view / 请退出局部视图并选择颜色轨道')
    obj, mesh, bm, (_, domain, _) = _check(context, sample)
    mode = tuple(context.tool_settings.mesh_select_mode)
    if bm.select_mode != {('VERT', 'EDGE', 'FACE')[mode.index(True)]}:
        raise ValueError('Selection mode changed / 选择域已变化')
    groups = (bm.verts, bm.edges, bm.faces)
    previous = tuple(tuple(item for item in group if item.select) for group in groups)
    if any(item.hide for group in previous for item in group):
        raise ValueError('Reveal hidden selections first / 请先取消隐藏选中的组件')
    layer = _marker_layer(obj, bm, domain, sample.marker)
    targets, wanted = _recover(bm, domain, mode, layer)
    if (tuple(targets) == previous[mode.index(True)] and len(sample.slots) == len(wanted)
            and all(sample.slots)):
        return
    history, active = tuple(bm.select_history), bm.faces.active
    try:
        _clear_selection(bm)
        for item in targets:
            item.select_set(True)
        bm.select_flush_mode()
        if (set(color_set_options._elements(bm, domain, mode)) != wanted or
                any(item.select and item.hide for group in groups for item in group)):
            raise ValueError('Cannot select exactly these colors / 无法精确选回这些颜色成员')
        last = history[-1] if history and history[-1] in targets else targets[-1]
        bm.select_history.add(last)
        if mode[2]:
            bm.faces.active = last
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    except Exception:
        try:
            _clear_selection(bm)
            for group in previous:
                for item in group:
                    item.select_set(True)
            bm.faces.active = active
            for item in history:
                bm.select_history.add(item)
            bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
            if any(tuple(item for item in group if item.select) != old
                   for group, old in zip(groups, previous)):
                raise RuntimeError
        except Exception as exc:
            _rollback_error(exc)
        raise
