# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Restricted edit-mesh replay for a face region and an optional edge bevel."""

from math import isfinite
from typing import NamedTuple

import bmesh
from mathutils.bvhtree import BVHTree

from . import construction_history_data as data
from .construction_history_data import require
from .smart_extrude_geometry import _check_layers, _check_sculpt_grids, _mesh, _wall_uv


def _number(value):
    return type(value) in {int, float} and isfinite(value) and abs(value) <= 1e8


def _index(value, size):
    return type(value) is int and 0 <= value < size


def _bounds(bm):
    require(0 < len(bm.verts) <= 32768 and len(bm.edges) <= 65536 and
            0 < len(bm.faces) <= 32768 and len(bm.loops.layers.uv) <= 8 and
            all(len(f.verts) <= 256 for f in bm.faces) and
            sum(len(f.verts) for f in bm.faces) * max(1, len(bm.loops.layers.uv)) <= 131072,
            'Mesh too large for construction history', '网格超过建模历史容量')


def _target(context):
    obj = context.edit_object
    require(obj and context.mode == 'EDIT_MESH' and len(context.objects_in_mode) == 1,
            'Edit a single mesh', '请单独编辑一个网格')
    mesh = obj.data
    require(mesh.users == 1 and len(obj.users_scene) == 1 and obj.visible_get() and
            context.scene.is_editable and all(o.is_editable and not o.library and not o.override_library
                                              for o in (obj, mesh)),
            'Use a local single-user mesh', '请使用本地独占网格')
    return mesh, bmesh.from_edit_mesh(mesh)


def _supported(obj, bm):
    _check_sculpt_grids(obj.data)
    require(not (obj.animation_data or obj.data.animation_data or obj.data.shape_keys or
                 obj.vertex_groups or bm.verts.layers.deform or obj.modifiers or obj.constraints or
                 obj.data.has_custom_normals or
                 any(c.parent_type in {'VERTEX', 'VERTEX_3'} for c in obj.children)),
            'History requires a static mesh without keys, weights, animation, modifiers or custom normals',
            '仅支持无形态键、权重、动画、修改器和自定义法线的静态网格')
    require(not any(item.hide for group in (bm.verts, bm.edges, bm.faces) for item in group),
            'Reveal hidden components first', '请先显示全部隐藏组件')
    _bounds(bm)
    probe = bm.copy()
    name = data.header(probe)
    if name:
        data.strip(probe, name)
    _check_layers(probe)


def snapshot(bm):
    ids = {v: i for i, v in enumerate(bm.verts)}
    uv = bm.loops.layers.uv.values()
    return [list(bm.loops.layers.uv.keys()), [list(v.co) for v in bm.verts],
            [[ids[e.verts[0]], ids[e.verts[1]], e.seam, e.smooth] for e in bm.edges],
            [[f.material_index, f.smooth,
              [[ids[l.vert], *[[*l[layer].uv, l[layer].pin_uv] for layer in uv]] for l in f.loops]]
             for f in bm.faces]]


def _restore(base, mesh):
    require(type(base) is list and len(base) == 4 and all(type(x) is list for x in base))
    names, points, edges, faces = base
    require(names == list(mesh.uv_layers.keys()) and len(names) <= 8 and
            0 < len(points) <= 16384 and len(edges) <= 32768 and 0 < len(faces) <= 16384)
    bm = bmesh.new()
    uv = [bm.loops.layers.uv.new(name) for name in names]
    vs = []
    for co in points:
        require(type(co) is list and len(co) == 3 and all(map(_number, co)))
        vs.append(bm.verts.new(co))
    for a, b, seam, smooth in edges:
        require(_index(a, len(vs)) and _index(b, len(vs)) and a != b and
                type(seam) is bool and type(smooth) is bool)
        edge = bm.edges.new((vs[a], vs[b]))
        edge.seam, edge.smooth = seam, smooth
    for mat, smooth, loops in faces:
        require(_index(mat, max(1, len(mesh.materials))) and type(smooth) is bool and
                type(loops) is list and 3 <= len(loops) <= 256)
        ids = [l[0] for l in loops]
        require(all(_index(i, len(vs)) for i in ids) and len(set(ids)) == len(ids))
        face = bm.faces.new([vs[i] for i in ids])
        face.material_index, face.smooth = mat, smooth
        for l, values in zip(face.loops, loops):
            require(len(values) == len(uv) + 1)
            for layer, (u, v, pin) in zip(uv, values[1:]):
                require(_number(u) and _number(v) and type(pin) is bool)
                l[layer].uv = u, v
                l[layer].pin_uv = pin
    _bounds(bm)
    require(snapshot(bm) == base, 'Cannot reconstruct original mesh', '初始网格无法准确重建')
    _validate(bm)
    return bm


def _validate(bm):
    _bounds(bm)
    bm.normal_update()
    require(all(v.is_manifold for v in bm.verts) and
            all(e.calc_length() > 0 and (e.is_boundary or e.is_contiguous) for e in bm.edges)
            and all(f.calc_area() > 0 for f in bm.faces),
            'Degenerate or non-manifold mesh', '发现退化或非流形网格')
    bm.faces.index_update()
    tree = BVHTree.FromBMesh(bm)
    intersects = getattr(tree, 'axismeld_intersects_self', None)
    require(callable(intersects), 'Bounded self-intersection check unavailable. Update AxisMeld',
            '当前程序缺少有界自交检查，请更新 AxisMeld')
    require(not intersects(),
            'Intersecting faces. Check height or width', '存在相交面，请检查高度或宽度')


def _extrude(bm, node, identity):
    require(type(node) is list and len(node) == 2)
    indices, height = node
    require(type(indices) is list and 0 < len(indices) <= len(bm.faces) and
            all(_index(i, len(bm.faces)) for i in indices) and sorted(set(indices)) == indices)
    require(_number(height) and abs(height) > 1e-7, 'Enter a nonzero height', '请输入非零高度')
    bm.faces.ensure_lookup_table()
    faces = [bm.faces[i] for i in indices]
    normal = faces[0].normal.copy()
    origin = faces[0].verts[0].co
    vertices = {v for f in faces for v in f.verts}
    edges = {e for f in faces for e in f.edges}
    extent = max((v.co - origin).length for v in vertices)
    require(all(normal.dot(f.normal) > .99999 for f in faces) and
            all(abs((v.co - origin).dot(normal)) <= extent * 1e-5 for v in vertices),
            'Select coplanar faces with matching normals', '请选择共面同向的面')
    geom = [*faces, *(e for e in bm.edges if e in edges), *(v for v in bm.verts if v in vertices)]
    output = bmesh.ops.extrude_face_region(bm, geom=geom)['geom']
    cap = {v for v in output if isinstance(v, bmesh.types.BMVert)}
    require(len(cap) == len(vertices))
    for v in cap:
        v[identity] *= -1
        v.co += normal * height
    old = set(bm.verts) - cap
    for f in bm.faces:
        if all(v in cap for v in f.verts):
            f.select_set(True)
            bm.faces.active = f
        elif any(v in cap for v in f.verts):
            _wall_uv(f, old, bm.loops.layers.uv.values())
    require(len(set(v[identity] for v in bm.verts)) == len(bm.verts),
            'Ambiguous extrusion sources', '挤出后的顶点来源不唯一')
    _validate(bm)


def _ordered_cap(bm, mesh, identity):
    # Native extrusion visits boundary edges in hash order. Rebuild its
    # edges and faces deterministically before beveling or hashing a result.
    ids = [v[identity] for v in bm.verts]
    base = snapshot(bm)
    for edge in base[2]:
        edge[:2] = sorted(edge[:2])
    base[2].sort()
    base[3].sort(key=lambda f: [l[0] for l in f[2]])
    bm = _restore(base, mesh)
    identity = bm.verts.layers.int.new('.axmh_source')
    for v, source in zip(bm.verts, ids):
        v[identity] = source
    for f in bm.faces:
        if all(v[identity] < 0 for v in f.verts):
            f.select_set(True)
            bm.faces.active = f
    return bm, identity


def _bevel(bm, node, identity):
    require(type(node) is list and len(node) == 3)
    pairs, width, segments = node
    require(type(pairs) is list and 0 < len(pairs) <= 2048 and
            all(type(p) is list and len(p) == 2 and all(type(i) is int for i in p) for p in pairs)
            and sorted(pairs) == pairs and len({tuple(p) for p in pairs}) == len(pairs))
    require(_number(width) and width > 1e-7 and _index(segments, 33) and segments >= 1 and
            len(pairs) * (segments + 1) ** 2 <= 32768,
            'Check bevel width, segments or selection size', '请检查倒角宽度、段数或选边数量')
    lookup = {tuple(sorted(v[identity] for v in e.verts)): e for e in bm.edges}
    edges = [lookup.get(tuple(p)) for p in pairs]
    require(all(e and e.is_contiguous for e in edges),
            'Bevel edge reference is missing', '倒角边引用已断开')
    require(width < min(edge.calc_length() for e in edges for v in e.verts for edge in v.link_edges),
            'Bevel exceeds a neighboring edge', '倒角宽度超过邻边长度')
    # Integer layers blend numerically. Interpolate sparse unit basis vectors
    # instead, then read the actual native per-point coefficients.
    weights = bm.verts.layers.deform.verify()
    ids = [v[identity] for v in bm.verts]
    for i, v in enumerate(bm.verts):
        v[weights][i] = 1.0
    for seq in (bm.faces, bm.edges, bm.verts):
        for elem in seq:
            elem.select = False
    result = bmesh.ops.bevel(bm, geom=edges, offset=width, segments=segments, affect='EDGES',
                             profile=.5, clamp_overlap=False)
    require(result['faces'], 'No valid bevel', '没有生成有效倒角')
    _validate(bm)
    generated = set(result['verts'])
    sources = []
    for v in bm.verts:
        values = sorted([ids[i], weight] for i, weight in v[weights].items() if weight)
        require(values and all(0 < w <= 1.00001 for _, w in values) and
                abs(sum(w for _, w in values) - 1) <= 1e-4,
                'Cannot verify bevel interpolation', '无法验证倒角来源插值')
        sources.append([v in generated, values])
    bm.verts.layers.deform.remove(weights)
    for face in result['faces']:
        face.select_set(True)
    bm.faces.active = result['faces'][0]
    return sources


def replay(recipe, mesh):
    bm = _restore(recipe['base'], mesh)
    identity = bm.verts.layers.int.new('.axmh_source')
    for i, v in enumerate(bm.verts):
        v[identity] = i + 1
    if recipe['extrude'] is not None:
        _extrude(bm, recipe['extrude'], identity)
        bm, identity = _ordered_cap(bm, mesh, identity)
    if recipe['bevel'] is not None:
        require(recipe['extrude'])
        sources = _bevel(bm, recipe['bevel'], identity)
    else:
        sources = [[False, [[v[identity], 1.0]]] for v in bm.verts]
    bm.verts.layers.int.remove(identity)
    return bm, sources


def _equivalent(a, b):
    # Bevel may sum its loop UV contributions in a different order. Only
    # compare the recomputed UVs within float precision; the live mesh digest
    # is always exact, so even a tiny user edit still blocks replacement.
    if a[:3] != b[:3] or len(a[3]) != len(b[3]):
        return False
    for fa, fb in zip(a[3], b[3]):
        if fa[:2] != fb[:2] or len(fa[2]) != len(fb[2]):
            return False
        for la, lb in zip(fa[2], fb[2]):
            if la[0] != lb[0]:
                return False
            for ua, ub in zip(la[1:], lb[1:]):
                if ua[2] != ub[2] or any(abs(x - y) > max(1, abs(x), abs(y)) * 1e-6
                                          for x, y in zip(ua[:2], ub[:2])):
                    return False
    return True


def _verified(mesh, live, name, actual, digest):
    recipe = data.load(mesh, live, name)
    require(recipe['result'] == digest,
            'Mesh changed outside history. Clear history to keep current shape',
            '网格在历史之外发生了变化，请清除历史以保留当前造型')
    check, sources = replay(recipe, mesh)
    require(_equivalent(snapshot(check), actual) and sources == recipe['sources'],
            'Source or result does not match the recorded history', '来源或重放结果与记录不符')
    return recipe


def _references(live, sources):
    ids = {v: s[1][0][0] for v, s in zip(live.verts, sources)}
    edges = [e for e in live.edges if e.select and sum(f.select for f in e.link_faces) < 2]
    require(edges, 'Select edges or a region boundary', '请选择边或区域边界')
    return sorted(sorted(ids[v] for v in e.verts) for e in edges)


def _commit(mesh, live, result, pending):
    mode = live.select_mode

    def replace(src):
        live.clear()
        live.from_mesh(src)
        live.select_mode = mode
        live.normal_update()
        bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=True)

    with _mesh(result) as output, _mesh(live.copy()) as backup:
        require(not output.validate(clean_customdata=False), 'Invalid mesh output', '结果网格无效')
        if output.uv_layers:
            output.uv_layers.active_index = mesh.uv_layers.active_index
            for old, new in zip(mesh.uv_layers, output.uv_layers):
                if old.active_render:
                    new.active_render = True
                if old.active_clone:
                    new.active_clone = True
        try:
            replace(output)
            data.publish(pending)
        except Exception:
            replace(backup)
            raise


def _fresh(live, mesh, actual):
    recipe = dict(version=1, base=actual, extrude=None, bevel=None, sources=[], result='')
    _restore(recipe['base'], mesh)
    recipe['sources'] = [[False, [[i + 1, 1.0]]] for i in range(len(live.verts))]
    return recipe


def owner(obj, live):
    return obj.session_uid, obj.data.session_uid, data.header(live)


class _Origin(NamedTuple):
    target: tuple
    world: tuple
    settings: tuple
    selection: tuple
    digest: str


def _settings(obj):
    uv = obj.data.uv_layers
    return (tuple((slot.link, slot.material.session_uid if slot.material else None)
                  for slot in obj.material_slots),
            uv.active_index, tuple((layer.active_render, layer.active_clone) for layer in uv))


def _selection(live):
    return (frozenset(live.select_mode), bytes(v.select for v in live.verts),
            bytes(e.select for e in live.edges), bytes(f.select for f in live.faces),
            bytes(f.uv_select for f in live.faces),
            bytes(l.uv_select_vert | l.uv_select_edge << 1 for f in live.faces for l in f.loops))


def origin(context):
    """Only immutable values survive the dialog. No borrowed BMesh or material references."""
    _, live = _target(context)
    _bounds(live)
    obj = context.edit_object
    return _Origin(owner(obj, live), tuple(map(tuple, obj.matrix_world)), _settings(obj),
                   _selection(live), data.digest(snapshot(live)))


def prepare(context, action, op, *, expected=None, preview=None):
    mesh, live = _target(context)
    name = data.header(live)
    if expected is not None:
        require(expected.target == owner(context.edit_object, live),
                'Object or history changed. Reopen the tool', '物体或历史已变，请重新打开工具')
        require(expected.world == tuple(map(tuple, context.edit_object.matrix_world)) and
                expected.settings == _settings(context.edit_object),
                'Transform, materials or UV layers changed. Reopen the tool',
                '变换、材质或 UV 层已变，请重新打开工具')
    _supported(context.edit_object, live)
    require(not name or action != 'enable', 'History already enabled', '已开启建模历史')
    require(name or action in {'enable', 'extrude'}, 'Enable history first', '请先开启历史')
    saved = bool(name and data.unpack(name)[0])
    actual = snapshot(live)
    digest = data.digest(actual) if name or expected is not None else None
    if expected is not None:
        require(expected.selection == _selection(live),
                'Selection changed. Reopen the tool', '选择已变，请重新打开工具')
        require(expected.digest == digest, 'Mesh or UVs changed. Reopen the tool',
                '网格或 UV 已变，请重新打开工具')
    recipe = _verified(mesh, live, name, actual, digest) if name else _fresh(live, mesh, actual)
    if action in {'enable', 'store'}:
        result = live.copy()
        if action == 'store':
            require(saved != op.save_in_file, 'Storage mode already active', '当前已是此保存模式')
            data.strip(result, name)
            saved = op.save_in_file
    else:
        if action == 'extrude':
            require(not recipe['extrude'], 'Edit the existing extrusion', '请编辑已有的挤出')
            indices = [i for i, f in enumerate(live.faces) if f.select]
            require(indices, 'Select faces first', '请先选择面')
            recipe['extrude'] = [indices, op.height]
        elif action == 'bevel':
            require(recipe['extrude'] and not recipe['bevel'],
                    'Add one extrusion before the bevel', '请先添加一次带历史的挤出')
            recipe['bevel'] = [_references(live, recipe['sources']), op.width, op.segments]
        else:
            require(action == 'edit' and recipe['extrude'], 'No extrusion to edit', '没有可编辑的挤出')
            if op.properties.is_property_set('height'):
                recipe['extrude'][1] = op.height
            if recipe['bevel']:
                if op.properties.is_property_set('width'):
                    recipe['bevel'][1] = op.width
                if op.properties.is_property_set('segments'):
                    recipe['bevel'][2] = op.segments
        result, recipe['sources'] = replay(recipe, mesh)
    if saved and recipe['base'][0]:
        require(not any(edge[2] for edge in recipe['base'][2]) and not any(e.seam for e in result.edges),
                'Use session history for meshes with UV seams. File saves may strip seams',
                '带 UV 接缝的网格请使用会话历史，保存工程时可能清除接缝')
    recipe['result'] = data.digest(snapshot(result))
    pending = data.attach(mesh, result, recipe, saved)
    if preview is not None:
        preview(live, result, len(recipe['extrude'][0]), len(recipe['bevel'][0]) if recipe['bevel'] else 0, saved)
    return mesh, live, result, pending


def clear(context, expected=None):
    mesh, live = _target(context)
    name = data.header(live)
    require(expected is None or expected == owner(context.edit_object, live),
            'Object or history changed. Nothing cleared', '物体或历史已变，未清除记录')
    require(name, 'No history to clear', '没有可清除的历史')
    # Do not replace geometry here. The mesh may have gained unsupported
    # layers after the history was created. Back up just the owned data.
    saved, _, token = data.unpack(name)
    layers = live.verts.layers
    payload = layers.string.get(data.PREFIX + token) if saved else None
    identity = layers.float_vector[name]
    values = [tuple(v[identity]) for v in live.verts]
    chunks = [v[payload] for v in live.verts] if payload else []
    try:
        data.strip(live, name)
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    except Exception:
        identity = layers.float_vector.get(name) or layers.float_vector.new(name)
        for v, value in zip(live.verts, values):
            v[identity] = value
        if chunks:
            key = data.PREFIX + token
            payload = layers.string.get(key) or layers.string.new(key)
            for v, chunk in zip(live.verts, chunks):
                v[payload] = chunk
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        raise
