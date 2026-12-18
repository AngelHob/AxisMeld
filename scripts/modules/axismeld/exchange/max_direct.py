# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native scene transfer in the dedicated 3ds Max process. No FBX plug-in required."""

from collections import ChainMap
import json
import math
import os
import time
from pathlib import Path

from pymxs import animate, attime, byref, redraw, runtime as rt

import max_named_sets as named_sets


_STANDARD = {'standard', 'standardmaterial', 'standard__legacy'}


_last_progress = ('', 0.0)


def _progress(stage, current=0, total=0):
    """A bounded, local checkpoint for the launcher. Never export a name or a file path."""
    global _last_progress
    now = time.monotonic()
    if stage == _last_progress[0] and now - _last_progress[1] < 1.0 and current != total:
        return
    _last_progress = stage, now
    folder = Path(__file__).parent
    if Path(os.environ.get('AXISMELD_EXCHANGE_JOB', '')) != folder / 'job.json':
        return
    try:
        checkpoint = folder / 'progress.tmp'
        with checkpoint.open('x', encoding='ascii') as stream:
            json.dump(dict(stage=stage, current=current, total=total), stream)
        checkpoint.replace(folder / 'progress.json')
    except OSError:
        # A diagnostic failure must not prevent an otherwise valid transfer.
        pass


def _kind(item):
    return str(rt.classOf(item)).lower()


def _scale():
    units = {'inches': 0.0254, 'feet': 0.3048, 'miles': 1609.344, 'millimeters': 0.001,
             'centimeters': 0.01, 'meters': 1.0, 'kilometers': 1000.0}
    return units[str(rt.units.SystemType).lower().strip('#')] * float(rt.units.SystemScale)


def _point(v, factor=1.0):
    return [float(v.x) * factor, float(v.y) * factor, float(v.z) * factor]


def _local(node):
    if node.parent is None:
        return node.transform
    return node.transform * rt.inverse(node.parent.transform)


def _matrix(m, scale):
    return [*_point(m.row1), 0.0, *_point(m.row2), 0.0, *_point(m.row3), 0.0, *_point(m.row4, scale), 1.0]


def _max_matrix(values, scale):
    return rt.matrix3(*(rt.point3(*values[i:i+3]) for i in (0, 4, 8)),
                      rt.point3(*(v / scale for v in values[12:15])))


def _color(value):
    return [float(x) / 255 for x in (value.r, value.g, value.b)]


def _max_color(rgb):
    return rt.color(*(v * 255.0 for v in rgb[:3]))


def _materials(node, table, warnings, *, preview=False):
    mat = node.material
    if mat is None:
        return [], {}
    slots = [(1, mat)]
    if _kind(mat) == 'multimaterial':
        slots = zip(mat.materialIDList, mat.materialList)
    names, indices = [], {}
    for mid, slot in slots:
        if slot is None:
            continue
        col = getattr(slot, 'base_color', None) or getattr(slot, 'diffuse', None)
        tex = getattr(slot, 'base_color_map', None) or getattr(slot, 'diffuseMap', None)
        image = str(getattr(tex, 'filename', '') or '')
        if image and not Path(image).is_absolute():
            if preview or rt.isKindOf(node, rt.XRefObject):
                # A global filename search cannot identify the bitmap loaded by this slot.
                # Keep the established master-relative hit for Object XRefs only.
                relative = Path(image)
                image = ''
                if not preview and not relative.anchor:
                    master = Path(rt.maxFilePath)
                    candidate = master / relative
                    try:
                        if master.is_absolute() and candidate.is_file():
                            image = str(candidate)
                    except (OSError, ValueError):
                        pass
                if not image:
                    warnings.add('Relative XRef bitmap omitted / 外部引用的相对贴图路径无法确认，已省略')
            else:
                image = str(Path(rt.maxFilePath) / image)
                if not Path(image).is_file():
                    warnings.add('Check relative texture links / 请检查相对贴图路径')
        opacity = getattr(slot, 'opacity', 100.0)
        alpha = max(0.0, min(1.0, opacity / 100.0)) if isinstance(opacity, (int, float)) else 1.0
        props = dict(color=(_color(col) if col is not None else [0.8] * 3) + [alpha], image=image)
        name = str(slot.name)
        if name in table and table[name] != props:
            name = f'{name}.{rt.getHandleByAnim(slot)}'
            if preview:
                while name in table and table[name] != props:
                    name += '.xref'
        table[name] = props
        indices[int(mid)] = len(names)
        names.append(name)
        if _kind(slot) not in _STANDARD or (tex and not image):
            warnings.add('Only base colors and bitmap paths transfer / 复杂材质仅传递基础色与位图路径')
    return names, indices


def _preview_normals(node, source, poly, mesh, offset, warnings):
    # No selection, Edit Normals or modifier panel on external nodes.
    verts, faces = mesh['vertices'], mesh['faces']
    corners = sum(map(len, faces))
    _require_ref(verts and all(math.isfinite(v) for p in verts for v in p))
    _require_ref(all(len(f) >= 3 and all(0 <= i < len(verts) for i in f) for f in faces))
    for layer in mesh['uvs']:
        _require_ref(len(layer['data']) == corners and
                     all(math.isfinite(x) for uv in layer['data'] for x in uv))
    try:
        if poly:
            import max_corner_normals
            values = max_corner_normals.read(rt, node, faces)
            normals = _mesh_normals(values, offset)
        else:
            normals = _normals(node, source, False, faces, offset, warnings)
        _require_ref(len(normals) == corners and all(math.isfinite(x) for n in normals for x in n))
        return normals
    except _REF_ERRORS + (ArithmeticError,):
        warnings.add('XRef Scene normals recalculated / 外部场景部分法线需重新计算')
        return []


def _geometry(node, scale, table, warnings, deferred):
    # Use object-space vertices. Preserve editable polygon corner ordering. Evaluated
    # primitives and modifier results use the native triangle mesh, never the FBX path.
    poly = not len(node.modifiers) and _kind(node.baseObject) == 'editable_poly'
    source = node.baseObject if poly else node.mesh
    op = rt.polyOp if poly else rt.meshOp
    get = rt.polyOp if poly else rt
    count = int(get.getNumFaces(source))
    vcount = int(get.getNumVerts(source))
    offset = node.objectTransform * rt.inverse(node.transform)
    verts = [_point(get.getVert(source, i) * offset, scale) for i in range(1, vcount + 1)]
    face_nums = range(1, count + 1)
    faces = [[int(v) - 1 for v in (op.getFaceVerts(source, i) if poly else rt.getFace(source, i))]
             for i in face_nums]
    if any(not f for f in faces):
        raise ValueError(f'{node.name}: dead polygons / 包含失效多边形')
    uvs = []
    for channel in range(1, int(op.getNumMaps(source))):
        if not op.getMapSupport(source, channel) or not op.getNumMapVerts(source, channel):
            continue
        data = [_point(op.getMapVert(source, channel, int(v)))[:2] for i in face_nums
                for v in op.getMapFace(source, channel, i)]
        uvs.append(dict(name=f'UVMap{channel}', data=data))
    slots, indices = _materials(node, table, warnings, preview=deferred is None)
    ids = [indices.get(int(get.getFaceMatID(source, i)), 0) for i in face_nums]
    if not poly:
        warnings.add('Evaluated Max geometry uses triangles / 求值网格按三角形传递，回写保留原生对象')
    mesh = dict(vertices=verts, faces=faces, uvs=uvs, materials=slots, material_indices=ids)
    if deferred is None:
        mesh['normals'] = _preview_normals(node, source, poly, mesh, offset, warnings)
    elif poly and _eligible(node):
        deferred.append((node, mesh, offset))
    else:
        mesh['normals'] = _normals(node, source, poly, faces, offset, warnings)
    return mesh


def _read_node(node, scale, table, warnings, deferred, *, xref=None):
    kind = str(rt.superClassOf(node)).lower()
    type_name = {'geometryclass': 'MESH', 'camera': 'CAMERA', 'light': 'LIGHT'}.get(kind, 'EMPTY')
    if xref is None:
        uid = str(node.handle)
        parent = str(node.parent.handle) if node.parent is not None else None
        local = _local(node)
    else:
        uid, parent, local = xref
    obj = dict(id=uid, name=str(node.name), type=type_name, parent=parent,
               matrix=_matrix(local, scale), samples=[])
    if type_name == 'MESH':
        obj['mesh'] = _geometry(node, scale, table, warnings, deferred)
    elif type_name == 'CAMERA':
        obj['camera'] = dict(lens=18 / math.tan(math.radians(node.fov) / 2))
    elif type_name == 'LIGHT':
        light = _kind(node)
        obj['light'] = dict(kind='SUN' if 'direct' in light else 'SPOT' if 'spot' in light else 'POINT',
                            color=_color(node.color), energy=float(getattr(node, 'multiplier', 1.0)))
    elif _kind(node) != 'dummy':
        warnings.add('Other node types are transform proxies / 其他节点以变换代理显示')
    return obj


_EXPANDED = 'Instances expanded into separate objects / 实例已展开为独立对象'


def _plain_instances(group):
    # getInstances includes References, even when they have no visible modifiers.
    # Check every sibling against one owner, without relying on private reference slots.
    first = group[0]
    try:
        if _kind(first.baseObject) not in {'editable_poly', 'editable_mesh'}:
            return False
        for node in group:
            if (len(node.modifiers) or rt.isSceneXrefNode(node) or rt.isKindOf(node, rt.XRefObject) or
                    node.material != first.material):
                return False
            if node is not first and not (rt.areNodesInstances(first, node) and rt.areNodesInstances(node, first)):
                return False
        return True
    except (RuntimeError, ValueError, TypeError, AttributeError, ReferenceError):
        return False


def _preview_trees(views, scale, table, warnings):
    # The Scene root is a container without a node handle. Resolve hierarchy
    # solely within each proven tree, with its top-level transforms in world space.
    objects = []
    for index, ref, proof in views:
        materials, notes, rows = {}, set(), []
        try:
            tree = []
            _require_ref(ref.disabled is False and ref.hidden is False and
                         _scene_evidence(ref, tree) == proof)
            slots = ChainMap(materials, table)
            for node, parent in tree:
                _require_ref(not node.isHidden)
                uid = f'max-xref:{index}:{len(rows) + 1}'
                if parent is None:
                    link = (uid, None, node.transform)
                else:
                    owner = tree[parent][0]
                    link = (uid, rows[parent]['id'], node.transform * rt.inverse(owner.transform))
                row = _read_node(node, scale, slots, notes, None, xref=link)
                _require_ref(all(map(math.isfinite, row['matrix'])))
                if row['type'] == 'LIGHT':
                    _require_ref(all(map(math.isfinite, row['light']['color'] + [row['light']['energy']])))
                if row['type'] == 'CAMERA':
                    _require_ref(math.isfinite(row['camera']['lens']))
                rows.append(row)
            for props in materials.values():
                _require_ref(all(map(math.isfinite, props['color'])))
        except _REF_ERRORS + (ArithmeticError, KeyError):
            warnings.add('XRef Scene skipped: incomplete snapshot / 外部场景无法完整读取，已跳过')
            continue
        objects.extend(rows)
        table.update(materials)
        warnings.update(notes)
        warnings.add('XRef Scene: static preview at start frame / 外部场景仅显示起始帧静态预览')
    return objects


def _read(nodes, payload, warnings, *, shared=(), reference_stamp=None, views=()):
    # Establish native ownership before the temporary normal-editing contexts.
    candidates = []
    if shared:
        owners = {int(node.handle): node for node in nodes}
        for group in shared:
            if _plain_instances([owners[h] for h in group]):
                candidates.append([str(h) for h in group])
            else:
                warnings.add(_EXPANDED)
    start = math.floor(rt.animationRange.start.frame)
    end = math.ceil(rt.animationRange.end.frame)
    scale = _scale()
    table = {}
    with attime(start), redraw(False):
        deferred, objects = [], []
        for index, node in enumerate(nodes, 1):
            _progress('OBJECTS', index, len(nodes))
            objects.append(_read_node(node, scale, table, warnings, deferred))
        for index in range(0, len(deferred), _NORM_BATCH):
            batch = deferred[index:index + _NORM_BATCH]
            _progress('NORMALS', index + 1, len(deferred))
            if not _read_normal_batch(batch):
                for current, (node, mesh, offset) in enumerate(batch, index + 1):
                    _progress('NORMALS', current, len(deferred))
                    mesh['normals'] = _normals(node, node.baseObject, True, mesh['faces'], offset, warnings)
        previews = _preview_trees(views, scale, table, warnings)
    animated = [(n, record) for n, record in zip(nodes, objects) if n.isAnimated]
    if animated:
        if (end - start + 1) * len(animated) > 1000000:
            raise ValueError('Too many animation samples / 动画采样量过大')
        for frame in range(start, end + 1):
            _progress('ANIMATION', frame - start + 1, end - start + 1)
            with attime(frame):
                for n, record in animated:
                    record['samples'].append([frame, _matrix(_local(n), scale)])
        for _, record in animated:
            if all(m == record['matrix'] for _, m in record['samples']):
                record['samples'] = []
        warnings.add('Integer frame transforms only / 仅采样整帧变换，网格使用起始帧形状')
    # Warnings travel once in the host report.
    _progress('SETS')
    groups = named_sets.read(rt, nodes, warnings)
    objects.extend(previews)
    scene = dict(version=1, start=start, end=end, fps=rt.frameRate, nodes=objects, materials=table,
                 quickSetsVersion=1, quickSets=groups)
    _progress('TRANSFER')
    if candidates:
        meshes = {row['id']: row['mesh'] for row in objects if row['type'] == 'MESH'}
        instances = []
        for group in candidates:
            mesh = meshes.get(group[0])
            if mesh and mesh.get('normals') and all(meshes.get(uid) == mesh for uid in group[1:]):
                instances.append(group)
            else:
                warnings.add(_EXPANDED)
        if instances:
            scene['meshInstances'] = instances
    if reference_stamp is not None:
        scene['referenceStamp'] = reference_stamp
    # Activating a sub-object set changes the live modifier panel. Only inspect
    # this disposable READ scene, after geometry, animation and object sets.
    import max_subobject_sets
    writable = []
    local = max_subobject_sets.read(rt, nodes, warnings, writable=writable)
    if local:
        scene.update(maxComponentSetsVersion=1, maxComponentSets=local, maxComponentWritable=writable)
    with Path(payload).open('x', encoding='utf8') as stream:
        json.dump(scene, stream, allow_nan=False, ensure_ascii=False, separators=(',', ':'))
    return len(previews), sum(row['type'] == 'MESH' for row in previews)


def _updated_slot(slot, name, old, key, props):
    before = old['color']
    color = props['color']
    tint = any(not math.isclose(a, b, rel_tol=2e-6, abs_tol=1e-7) for a, b in zip(before[:3], color[:3]))
    alpha = not math.isclose(before[3], color[3], abs_tol=1e-7)
    path = props.get('image') or ''
    texture = os.path.normcase(os.path.normpath(path)) != os.path.normcase(os.path.normpath(old['image']))
    if texture and old['image'] and not Path(old['image']).is_file():
        # Missing bitmaps have no image node in Blender. An empty slot is not a deletion.
        if path:
            raise ValueError('Original image missing / 原贴图失联，无法安全替换')
        texture = False
    if texture and path and not Path(path).is_file():
        raise ValueError('Replacement image missing / 新贴图失联，无法安全写入')
    if name == key and not (tint or alpha or texture):
        return slot
    if _kind(slot) not in _STANDARD or getattr(slot, 'isAnimated', False):
        raise ValueError('Complex material change / 复杂材质仅支持面分配，请新建导出')
    bitmap = slot.diffuseMap
    maps = [tex for tex in slot.maps if tex is not None]
    if ((bitmap is not None and (_kind(bitmap) != 'bitmaptexture' or (texture and not old['image']))) or
            maps != ([bitmap] if bitmap is not None else [])):
        raise ValueError('Complex texture change / 复杂贴图仅支持面分配，请新建导出')
    # Copy only the edited leaf. Shared originals and unrepresented native settings survive.
    result = rt.copy(slot)
    result.name = key
    if tint:
        result.diffuse = _max_color(color)
    if alpha:
        result.opacity = color[3] * 100
    if texture:
        if not path:
            result.diffuseMap = None
        elif bitmap is None:
            result.diffuseMap = rt.bitmapTexture(filename=path)
        else:
            new_bitmap = rt.copy(bitmap)
            new_bitmap.filename = path
            result.diffuseMap = new_bitmap
        result.diffuseMapEnable = bool(path)
    return result


def _existing_slots(node, mesh, table):
    material = node.material
    if material is None:
        return [], False
    multi = _kind(material) == 'multimaterial'
    slots = list(material.materialList) if multi else [material]
    source = {}
    names, mapping = _materials(node, source, set())
    keys = mesh['materials']
    if (not slots or len(slots) != len(names) or len(set(names)) != len(names) or
            list(mapping) != list(range(1, len(slots) + 1)) or
            any(rt.polyOp.getFaceMatID(node.baseObject, i) not in mapping
                for i in range(1, len(mesh['faces']) + 1))):
        raise ValueError('Nonstandard material IDs / 材质槽为空、重复或面 ID 非标准，请新建导出')
    if (len(keys) < len(slots) or (multi and len(keys) != len(slots)) or
            any(not key or (key in names and key != name) for name, key in zip(names, keys))):
        raise ValueError('Material slots changed / 原有材质槽被移除或重排，请新建导出')
    updated = [_updated_slot(slot, name, source[name], key, table[key])
               for slot, name, key in zip(slots, names, keys)]
    return updated, len(keys) == len(slots) and all(a is b for a, b in zip(updated, slots))


def _assign(node, mesh, table, cache, *, patch=False):
    keys = mesh['materials']
    if any(i < 0 or i >= max(1, len(keys)) for i in mesh['material_indices']):
        raise ValueError('Invalid material index / 面材质索引超出范围')
    slots, unchanged = _existing_slots(node, mesh, table) if patch else ([], False)
    for key in keys[len(slots):]:
        if key not in cache:
            props = table[key] if key else {}
            color = props.get('color', [0.8, 0.8, 0.8, 1.0])
            mat = rt.standardMaterial(name=key or 'Default', diffuse=_max_color(color), opacity=color[3] * 100)
            if props.get('image'):
                mat.diffuseMap = rt.bitmapTexture(filename=props['image'])
                mat.diffuseMapEnable = True
            cache[key] = mat
        slots.append(cache[key])
    if not unchanged:
        if patch and node.material is not None and _kind(node.material) == 'multimaterial':
            multi = rt.copy(node.material)
        elif len(slots) > 1:
            multi = rt.multiMaterial(numsubs=len(slots))
        else:
            multi = None
        if multi is not None:
            for i, mat in enumerate(slots):
                multi.materialList[i] = mat
            node.material = multi
        else:
            node.material = slots[0] if slots else None
    for face, index in enumerate(mesh['material_indices'], 1):
        if not patch or rt.polyOp.getFaceMatID(node.baseObject, face) != index + 1:
            rt.polyOp.setFaceMatID(node.baseObject, face, index + 1)


def _uv_channels(base, layers):
    op = rt.polyOp
    channels = [i for i in range(1, int(op.getNumMaps(base)))
                if op.getMapSupport(base, i) and op.getNumMapVerts(base, i)]
    if [layer['name'] for layer in layers] != [f'UVMap{i}' for i in channels]:
        raise ValueError('UV channels changed / UV 通道数量、名称或顺序变化，请新建导出')
    return channels


def _patch_uv_layer(base, channel, faces, data):
    op = rt.polyOp
    count = op.getNumMapVerts(base, channel)
    # Group corners by their original shared ID, never by coordinates alone.
    old, variants, rows = {}, {}, []
    cursor = 0
    for index, face in enumerate(faces, 1):
        row = list(map(int, op.getMapFace(base, channel, index)))
        if len(row) != len(face):
            raise ValueError('UV topology mismatch / UV 面角不匹配')
        rows.append(row)
        for uid in row:
            if uid not in old:
                old[uid] = tuple(_point(op.getMapVert(base, channel, uid)))
                variants[uid] = {}
            uv = tuple(data[cursor])
            groups = variants[uid]
            groups[uv] = groups.get(uv, 0) + 1
            cursor += 1
    edits, splits = {}, {}
    for uid, groups in variants.items():
        before, w = old[uid][:2], old[uid][2]
        # Retain the old ID on untouched corners, otherwise on the largest group.
        keep = before if before in groups else max(groups, key=groups.get)
        if keep != before:
            edits[uid] = (*keep, w)
        for uv in groups:
            if uv != keep:
                new_id = count + len(splits) + 1
                splits[uid, uv] = new_id
                edits[new_id] = (*uv, w)
    if splits:
        op.setNumMapVerts(base, channel, count + len(splits), keep=True)
    for uid, point in edits.items():
        op.setMapVert(base, channel, uid, rt.point3(*point))
    if not splits:
        return
    cursor = 0
    for index, row in enumerate(rows, 1):
        result = [splits.get((uid, tuple(data[cursor + i])), uid) for i, uid in enumerate(row)]
        if result != row:
            op.setMapFace(base, channel, index, result)
        cursor += len(row)


def _write_uvs(base, mesh, patch):
    op = rt.polyOp
    layers = mesh['uvs']
    if patch:
        for channel, layer in zip(_uv_channels(base, layers), layers):
            _patch_uv_layer(base, channel, mesh['faces'], layer['data'])
        return
    op.setNumMaps(base, len(layers) + 1)
    for channel, layer in enumerate(layers, 1):
        data = layer['data']
        op.setMapSupport(base, channel, True)
        op.setNumMapVerts(base, channel, len(data))
        op.setNumMapFaces(base, channel, len(mesh['faces']))
        for i, (u, v) in enumerate(data, 1):
            op.setMapVert(base, channel, i, rt.point3(u, v, 0))
        cursor = 1
        for f, face in enumerate(mesh['faces'], 1):
            op.setMapFace(base, channel, f, list(range(cursor, cursor + len(face))))
            cursor += len(face)


_NORM_BATCH = 32
_NORMAL_ERRORS = (RuntimeError, ValueError, TypeError, AttributeError, IndexError)


def _eligible(node):
    try:
        return not (node.isAnimated or node.isHidden or node.isFrozen or rt.isSceneXrefNode(node) or
                    rt.isKindOf(node, rt.XRefObject) or rt.instanceMgr.getInstances(node, byref(None))[0] != 1)
    except _NORMAL_ERRORS:
        return False


def _mesh_normals(values, offset):
    inv = rt.inverse(offset)
    return [_point(rt.normalize(rt.point3(*(rt.dot(v, r) for r in (inv.row1, inv.row2, inv.row3)))))
            for v in values]


def _corner_values(mod, node, faces):
    if mod.getNumFaces(node=node) != len(faces):
        raise ValueError('No normal context')
    return [mod.getNormal(mod.getNormalID(i, j, node=node), node=node)
            for i, f in enumerate(faces, 1) for j in range(1, len(f) + 1)]


def _read_normal_batch(batch):
    """Read-only in a private process. Return False only if single-node retry is safe."""
    nodes = [item[0] for item in batch]
    if len(nodes) < 2 or any(len(node.modifiers) for node in nodes):
        return False
    mod = None
    try:
        rt.clearSelection()
        rt.execute('max create mode')
        mapped = rt.Array(*nodes)
        mod = rt.Edit_Normals()
        rt.addModifier(mapped, mod)
        rt.select(mapped)
        rt.execute('max modify mode')
        # setCurrentObject(mod) collapses this selection to the first node on
        # Max 2026. Keep the shared context, specifying node on every query.
        if (rt.modPanel.getCurrentObject() != mod or
                {node.handle for node in rt.selection} != {node.handle for node in nodes} or
                any(len(n.modifiers) != 1 or n.modifiers[0] != mod for n in nodes)):
            return False
        for node, mesh, offset in batch:
            mesh['normals'] = _mesh_normals(_corner_values(mod, node, mesh['faces']), offset)
        return True
    except _NORMAL_ERRORS:
        return False
    finally:
        if mod is not None:
            rt.clearSelection()
            rt.execute('max create mode')
            failed = False
            for node in nodes:
                try:
                    if len(node.modifiers) == 1 and node.modifiers[0] == mod:
                        rt.deleteModifier(node, mod)
                    if len(node.modifiers):
                        failed = True
                except _NORMAL_ERRORS:
                    failed = True
            if failed:
                raise RuntimeError('Cannot restore temporary normal stack / 无法恢复临时法线修改器栈')


class _NormalStackError(RuntimeError):
    """The host must stop without publishing the current scene."""


def _remove_normal(node, mod, *, optional=False):
    # Never delete by stack index. A native plug-in may have replaced the
    # modifier, and two pymxs wrappers can refer to the same native object.
    try:
        if optional and not len(node.modifiers):
            return
        if len(node.modifiers) == 1 and node.modifiers[0] == mod:
            rt.deleteModifier(node, mod)
            if not len(node.modifiers):
                return
    except _NORMAL_ERRORS as exc:
        raise _NormalStackError('Cannot remove temporary normals / 无法清除临时法线修改器') from exc
    raise _NormalStackError('Unexpected normal stack / 临时法线修改器栈异常')


def _normal_modifier(node):
    # Only called for previously unmodified polygons in a private host.
    if len(node.modifiers):
        raise _NormalStackError('Expected empty normal stack / 原始修改器栈不为空')
    rt.select(node)
    rt.execute('max modify mode')
    mod = rt.Edit_Normals()
    try:
        rt.addModifier(node, mod)
        rt.modPanel.setCurrentObject(mod)
        # Max 2026 may focus a sibling instance here, even with an explicit
        # node argument on each corner query. Re-select the intended owner.
        if [n.handle for n in rt.selection] != [node.handle]:
            rt.select(node)
            if [n.handle for n in rt.selection] != [node.handle]:
                raise RuntimeError('Cannot focus normal owner')
        if len(node.modifiers) != 1 or node.modifiers[0] != mod:
            raise RuntimeError('No normal context')
    except Exception:
        # addModifier itself can raise *after* installing the modifier.
        _remove_normal(node, mod, optional=True)
        raise
    return mod


def _normals(node, source, poly, faces, offset, warnings):
    try:
        if poly:
            mod = _normal_modifier(node)
            try:
                values = _corner_values(mod, node, faces)
            finally:
                _remove_normal(node, mod)
        else:
            values = [v for i in range(1, len(faces) + 1) for v in rt.meshOp.getFaceRNormals(source, i)]
        return _mesh_normals(values, offset)
    except _NormalStackError:
        raise
    except _NORMAL_ERRORS:
        warnings.add('Some normals recalculated / 部分法线需重新计算')
        return []


def _write_normals(node, mesh, warnings):
    normals = mesh.get('normals', [])
    if not normals:
        return
    try:
        mod = _normal_modifier(node)
    except _NormalStackError:
        raise
    except RuntimeError:
        warnings.add('Max normal editor unavailable / Max 法线编辑器不可用')
        return
    try:
        if mod.getNumFaces(node=node) != len(mesh['faces']):
            raise ValueError('No normal context')
        rt.execute('(fn splitNormals m obj = (local ids = #{1..(m.GetNumNormals node:obj)}; '
                   'm.Break selection:ids node:obj))')(mod, node)
        cursor = 0
        for i, face in enumerate(mesh['faces'], 1):
            for j in range(1, len(face) + 1):
                index = mod.getNormalID(i, j, node=node)
                mod.setNormal(index, rt.point3(*normals[cursor]), node=node)
                mod.setNormalExplicit(index, explicit=True, node=node)
                cursor += 1
        rt.collapseStack(node)
    except (RuntimeError, ValueError, TypeError, AttributeError):
        _remove_normal(node, mod)
        warnings.add('Some normals recalculated / 部分法线需重新计算')


def _create(record, scale, table, cache, warnings):
    kind = record['type']
    if kind == 'MESH':
        mesh = record['mesh']
        verts = [rt.point3(*(v / scale for v in xyz)) for xyz in mesh['vertices']]
        node = rt.mesh(vertices=verts, faces=[])
        rt.update(node)
        rt.convertToPoly(node)
        base = node.baseObject
        for i, face in enumerate(mesh['faces'], 1):
            if rt.polyOp.createPolygon(base, [v + 1 for v in face]) != i:
                raise ValueError('Cannot create polygon / 多边形拓扑无法传递')
        _write_uvs(base, mesh, False)
        _assign(node, mesh, table, cache)
        rt.update(node)
        _write_normals(node, mesh, warnings)
    elif kind == 'CAMERA':
        node = rt.freecamera()
    elif kind == 'LIGHT':
        light = record.get('light', {}).get('kind', 'POINT')
        if light == 'AREA':
            warnings.add('Area light represented as point / 区域光近似为点光源')
        node = {'SUN': rt.directionalLight, 'SPOT': rt.freeSpot}.get(light, rt.omniLight)()
    elif kind == 'EMPTY':
        node = rt.dummy()
    else:
        raise ValueError('Unsupported object type')
    node.name = record['name']
    return node


def _check_poly(node, mesh):
    base = node.baseObject
    if len(node.modifiers) or _kind(base) != 'editable_poly' or node.isAnimated:
        raise ValueError('Only unmodified editable poly meshes can be patched / 仅支持无修改器的静态可编辑多边形')
    if rt.polyOp.getNumVerts(base) != len(mesh['vertices']) or rt.polyOp.getNumFaces(base) != len(mesh['faces']):
        raise ValueError('Topology changed / 网格拓扑已变化')
    for i, face in enumerate(mesh['faces'], 1):
        if [int(v) - 1 for v in rt.polyOp.getFaceVerts(base, i)] != list(face):
            raise ValueError('Polygon order changed / 面角顺序已变化')


def _patch_mesh(node, mesh, scale, changes, table, cache):
    _check_poly(node, mesh)
    base = node.baseObject
    if 'vertices' in changes:
        offset = rt.inverse(node.objectTransform * rt.inverse(node.transform))
        for i, xyz in enumerate(mesh['vertices'], 1):
            rt.polyOp.setVert(base, i, rt.point3(*(v / scale for v in xyz)) * offset)
    if 'uvs' in changes:
        _write_uvs(base, mesh, True)
    if 'materials' in changes:
        _assign(node, mesh, table, cache, patch=True)
    rt.update(node)


def _verify_mesh(node, row, scale):
    changes = set(row['changes'])
    mesh = row['mesh']
    base = node.baseObject
    op = rt.polyOp
    if 'vertices' in changes:
        if op.getNumVerts(base) != len(mesh['vertices']):
            raise ValueError('Reopened vertices missing / 重开后顶点数量不符')
        offset = node.objectTransform * rt.inverse(node.transform)
        for index, expected in enumerate(mesh['vertices'], 1):
            actual = _point(op.getVert(base, index) * offset, scale)
            if any(not math.isclose(a, b, rel_tol=2e-6, abs_tol=1e-6) for a, b in zip(actual, expected)):
                raise ValueError(f'{node.name}: vertex {index} mismatch / 重开后顶点不符')
    if 'uvs' in changes:
        for channel, layer in zip(_uv_channels(base, mesh['uvs']), mesh['uvs']):
            cursor = 0
            for index, face in enumerate(mesh['faces'], 1):
                ids = op.getMapFace(base, channel, index)
                if len(ids) != len(face):
                    raise ValueError('Reopened UV corners missing / 重开后 UV 面角数量不符')
                for uid in ids:
                    point = _point(op.getMapVert(base, channel, int(uid)))
                    if any(not math.isclose(a, b, rel_tol=2e-7, abs_tol=1e-7)
                           for a, b in zip(point[:2], layer['data'][cursor])):
                        raise ValueError(f'{node.name}: UV {channel} mismatch / 重开后 UV 不符')
                    cursor += 1


def _set_matrix(node, values, scale):
    local = _max_matrix(values, scale)
    node.transform = local if node.parent is None else local * node.parent.transform
    if any(not math.isclose(a, b, rel_tol=2e-5, abs_tol=1e-5)
           for a, b in zip(_matrix(_local(node), scale), values)):
        raise ValueError(f'{node.name}: Max rejected transform / Max 无法应用变换')


def _position_axes(node):
    # Only native PRS with independent controllers is safe to patch. A static
    # matrix assignment can otherwise move unrelated nodes via a shared axis.
    controls = list(rt.execute(
        '(fn axmPRSControllers n = #(n.transform.controller, n.position.controller, '
        'n.rotation.controller, n.scale.controller, n.position.x_position.controller, '
        'n.position.y_position.controller, n.position.z_position.controller, '
        'n.rotation.x_rotation.controller, n.rotation.y_rotation.controller, '
        'n.rotation.z_rotation.controller))')(node))
    if len(controls) != 10 or any(_kind(c) != 'bezier_float' for c in controls[4:]):
        raise ValueError('Driven PRS / 仅支持独立贝塞尔变换通道')
    if (len({rt.getHandleByAnim(c) for c in controls}) != len(controls) or
            any({int(n.handle) for n in rt.refs.dependentNodes(c)} != {int(node.handle)} for c in controls)):
        raise ValueError('Shared PRS / 变换通道存在其他依赖，请新建导出')
    return controls[4:7]


def _track(controller):
    return [(float(k.time.frame), float(k.value), str(k.inTangentType), str(k.outTangentType))
            for k in controller.keys]


def _motion(node, row, scene, scale, warnings):
    start, end = int(scene['start']), int(scene['end'])
    samples = row.get('samples', [])
    span = rt.animationRange
    if (abs(scene['fps'] - rt.frameRate) > 1e-6 or span.start.frame != start or span.end.frame != end or
            not samples or len(samples) != end - start + 1 or
            any(t != start + i for i, (t, _) in enumerate(samples))):
        raise ValueError('Animation requires the original rate and full range / 动画回写须保留原帧率与完整帧范围')

    axes = _position_axes(node)
    source = []
    for frame, dst in samples:
        with attime(frame):
            src = _matrix(_local(node), scale)
        if any(not math.isclose(src[i], dst[i], rel_tol=2e-6, abs_tol=2e-6) for i in range(12)):
            raise ValueError('Only position animation can be patched / 旋转、缩放动画请新建导出')
        source.append(src)
    snapshots = {}
    for axis, controller in enumerate(axes):
        values = [dst[12 + axis] for _, dst in samples]
        delta = [v - src[12 + axis] for v, src in zip(values, source)]
        keys = _track(controller)
        if max(abs(d) for d in delta) <= 1e-6:
            continue
        if any(t < start or t > end for t, *_ in keys):
            raise ValueError('Keys outside playback range / 位置通道含播放范围外关键点')
        if max(delta) - min(delta) <= 2e-6:
            # Translating all keys equally retains sparse keys and their tangents.
            shift = math.fsum(delta) / len(delta) / scale
            if keys:
                for key in controller.keys:
                    key.value += shift
            else:
                with animate(False):
                    controller.value += shift
        else:
            if any(t != int(t) for t, *_ in keys):
                raise ValueError('Subframe keys cannot be rebaked / 子帧关键点不可重新采样')
            rt.deleteKeys(controller, rt.name('allKeys'))
            for frame, value in enumerate(values, start):
                key = rt.addNewKey(controller, frame)
                key.value = value / scale
                key.inTangentType = rt.name('linear')
                key.outTangentType = rt.name('linear')
            warnings.add('Changed translation tracks sampled every frame / 已逐帧采样改动的位移通道')
        snapshots[axis] = _track(controller)
    if not snapshots:
        raise ValueError('No reliable motion change / 无法区分位移改动，拒绝覆盖')
    return [_track(c) for c in axes]


def _verify_motion(mapping, records, tracks):
    scale = _scale()
    for key, expected in tracks.items():
        node = mapping[key]
        if [_track(c) for c in _position_axes(node)] != expected:
            raise ValueError('Reopened keys differ / 原生重开后关键帧不符')
        for frame, dst in records[key]['samples']:
            with attime(frame):
                src = _matrix(_local(node), scale)
            if any(not math.isclose(x, y, abs_tol=1e-5, rel_tol=2e-5) for x, y in zip(src, dst)):
                raise ValueError(f'{node.name}: frame {frame} mismatch / 重开后逐帧变换不一致')


def _instance_rows(scene, records):
    # Validate the whole plan before creating a node. Group order and record
    # order are independent, and only an explicit row grants shared ownership.
    groups = {}
    for group in scene.get('meshInstances', ()):
        if not isinstance(group, list) or len(group) < 2:
            raise ValueError('Invalid instance group / 网格实例组无效')
        for uid in group:
            if (not isinstance(uid, str) or uid in groups or uid not in records or
                    records[uid]['type'] != 'MESH' or records[uid]['mesh'] != records[group[0]]['mesh']):
                raise ValueError('Inconsistent instance members / 网格实例成员不一致')
            groups[uid] = group[0]
    return groups


def _object_offset(node):
    # Compare native components, not world matrices. Two instances may have
    # different parents and PRS, which do not change the shared object space.
    rot = node.objectOffsetRot
    values = (*_point(node.objectOffsetPos), rot.x, rot.y, rot.z, rot.w, *_point(node.objectOffsetScale))
    if not all(map(math.isfinite, values)) or not all(values[-3:]):
        raise ValueError('Invalid Max object offset / Max 物体偏移无效')
    return values


def _check_mesh_edits(scene, mapping, records, shared):
    # Never accept a subset of a native base, including a Reference on a
    # separate modifier stack. Rebuild this evidence after reopening the copy.
    owners = {frozenset(map(str, group)) for group in shared}
    for group in scene['meshEdits']:
        if frozenset(group) not in owners:
            raise ValueError('Select all original instances / 请选择全部原始实例')
        nodes = [mapping[uid] for uid in group]
        first = nodes[0]
        count, instances = rt.instanceMgr.getInstances(first, byref(None))
        if (count != len(group) or {str(n.handle) for n in instances} != set(group)
                or not _plain_instances(nodes) or any(n.isAnimated for n in nodes)):
            raise ValueError('Cannot edit this shared base / 仅可整组回写普通静态实例')
        offset = _object_offset(first)
        if any(_object_offset(n) != offset for n in nodes[1:]):
            raise ValueError('Incompatible Max object offsets / Max 实例的物体偏移不一致')
        row = records[group[0]]
        _check_poly(first, row['mesh'])
        if 'uvs' in row['changes']:
            _uv_channels(first.baseObject, row['mesh']['uvs'])


def _apply(scene, patch, warnings):
    scale = _scale()
    table = scene.get('materials', {})
    cache = {}
    mapping = {str(n.handle): n for n in rt.objects} if patch else {}
    ratio = 1
    tracks = {}
    records = {r['id']: r for r in scene['nodes']}
    updates = patch and (scene.get('quickSets') or scene.get('maxComponentEdits'))
    if (not records and not updates) or len(records) != len(scene['nodes']):
        raise ValueError('Empty or ambiguous scene')
    approvals = {}
    if 'meshEdits' in scene:
        import mesh_patches
        approvals = mesh_patches.validate(scene, patch=patch)
    if patch:
        if 'meshInstances' in scene:
            raise ValueError('Cannot replace native instances / 回写不支持替换原生实例')
        shared = _shared_nodes() if any(set(r['changes']) - {'matrix', 'name'} for r in records.values()) else []
        if approvals:
            _check_mesh_edits(scene, mapping, records, shared)
        shared_ids = {str(h) for group in shared for h in group}
        # No controller is discarded or replaced when updating a source scene.
        valid_prs = rt.execute('(fn editablePRS n = (classof n.transform.controller == prs and '
                               'classof n.position.controller == Position_XYZ and '
                               'classof n.rotation.controller == Euler_XYZ and '
                               'classof n.scale.controller == bezier_scale))')
        for key, row in records.items():
            n = mapping.get(key)
            if n is None or row.get('parent') != (None if n.parent is None else str(n.parent.handle)):
                raise ValueError('Node or parent no longer matches / 对象或父级身份不符')
            changes = set(row['changes'])
            if not changes or changes - {'matrix', 'samples', 'vertices', 'uvs', 'materials', 'name', 'camera', 'light'}:
                raise ValueError('Unsupported native patch / 无法回写原生属性')
            if rt.isSceneXrefNode(n) or rt.isKindOf(n, rt.XRefObject):
                raise ValueError('Cannot overwrite a reference / 引用对象不可回写')
            if (changes - {'matrix', 'name'} and key not in approvals and
                    (key in shared_ids or rt.instanceMgr.getInstances(n, byref(None))[0] != 1)):
                raise ValueError('Cannot edit shared instances / 不可回写共享实例')
            if (('matrix' in changes and n.isAnimated) or
                    (changes & {'matrix', 'samples'} and (rt.getTransformLockFlags(n).numberSet or not valid_prs(n)))):
                raise ValueError('Animated, locked or driven transform / 变换有动画、被锁定或受驱动')
            if 'matrix' in changes:
                _position_axes(n)
            if changes & {'camera', 'light'} and n.isAnimated:
                raise ValueError('Animated object parameters / 原生对象参数有动画')
    else:
        groups = _instance_rows(scene, records)
        prototypes = {}
        fps = max(1, round(scene['fps']))
        if abs(fps - scene['fps']) > 1e-4:
            warnings.add('Max timeline uses integer fps / Max 采用整数帧率')
        rt.frameRate = fps
        ratio = fps / scene['fps'] if fps != scene['fps'] else 1
        rt.animationRange = rt.interval(math.floor(scene['start'] * ratio), math.ceil(scene['end'] * ratio))
        for index, (key, row) in enumerate(records.items(), 1):
            _progress('OBJECTS', index, len(records))
            group = groups.get(key)
            if group is not None and group in prototypes:
                node = rt.instance(prototypes[group])
                node.name = row['name']
                if node.material != prototypes[group].material:
                    node.material = prototypes[group].material
                mapping[key] = node
            else:
                mapping[key] = _create(row, scale, table, cache, warnings)
                if group is not None:
                    prototypes[group] = mapping[key]
        for key, row in records.items():
            if row.get('parent') is not None:
                mapping[key].parent = mapping[row['parent']]
    # A child's local transform is relative to its evaluated parent at that time.
    pending = dict(records)
    ordered = []
    while pending:
        ready = [key for key, row in pending.items() if row.get('parent') not in pending]
        if not ready:
            raise ValueError('Invalid hierarchy / 无效层级')
        for key in ready:
            ordered.append((key, pending.pop(key)))
    for index, (key, row) in enumerate(ordered, 1):
        _progress('APPLY', index, len(ordered))
        node = mapping[key]
        changes = set(row['changes']) if patch else {'matrix', 'samples', 'camera', 'light'}
        if 'name' in changes:
            node.name = row['name']
            if str(node.name) != row['name']:
                raise ValueError('Invalid name / 无法应用名称')
        if 'camera' in changes and row.get('camera'):
            node.fov = math.degrees(2 * math.atan(18 / row['camera']['lens']))
        if 'light' in changes and row.get('light'):
            light = row['light']
            if patch and _kind(node) != {'POINT': 'omnilight', 'SUN': 'directionallight',
                                         'SPOT': 'freespot'}.get(light['kind']):
                raise ValueError('Cannot change light type / 灯光类型不可回写')
            node.color = _max_color(light['color'])
            node.multiplier = light['energy']
        if changes & {'vertices', 'uvs', 'materials'} and approvals.get(key, key) == key:
            _patch_mesh(node, row['mesh'], scale, changes, table, cache)
        if 'matrix' in changes:
            _set_matrix(node, row['matrix'], scale)
        if patch and 'samples' in changes:
            tracks[key] = _motion(node, row, scene, scale, warnings)
        elif 'samples' in changes and row.get('samples'):
            with animate(True):
                for frame, values in row['samples']:
                    with attime(frame * ratio):
                        _set_matrix(node, values, scale)
    return records, tracks, mapping


def _shared_nodes():
    # A Reference can have a different stack from its source while sharing
    # the same base. Animatable handles are valid only for this single load.
    owners = {}
    for node in rt.objects:
        if str(rt.superClassOf(node)).lower() in {'geometryclass', 'camera', 'light'}:
            base = int(rt.getHandleByAnim(node.baseObject))
            if not base:
                raise ValueError('Missing Max base object / 无法确定 Max 底层对象')
            owners.setdefault(base, []).append(int(node.handle))
    return sorted(tuple(sorted(group)) for group in owners.values() if len(group) > 1)


def _verify_instances(expected):
    # Compare persistent node handles, never the transient base handles.
    if _shared_nodes() != expected:
        raise RuntimeError('Max mesh sharing differs / Max 网格共享关系不符')
    if expected:
        owners = {int(n.handle): n for n in rt.objects}
        if not all(_plain_instances([owners[h] for h in group]) for group in expected):
            raise RuntimeError('Max mesh instance verification failed / Max 网格实例校验失败')


_REF_ERRORS = (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError, IndexError, OverflowError)


def _require_ref(valid):
    if not valid:
        raise ValueError('Unverified XRef')


def _scene_evidence(ref, tree=None):
    # Scene tree handles change even on an immediate reload. Check structure
    # and native ownership under this record, not the global name lookup.
    _require_ref(rt.xrefs.getXRefFileCount(root=ref) == 0)
    pending = [(node, (), None) for node in ref.tree.children]
    paths = {}
    while pending:
        node, parent, owner = pending.pop()
        path = (*parent, str(node.name))
        _require_ref(path not in paths and len(path) <= 256 and rt.isSceneXrefNode(node))
        paths[path] = _kind(node)
        if tree is not None:
            tree.append((node, owner))
        pending.extend((child, path, len(paths) - 1) for child in node.children)
    _require_ref(paths)
    flags = ('hidden', 'autoUpdate', 'boxDisp', 'overlay', 'ignoreLights', 'ignoreCameras',
             'ignoreShapes', 'ignoreHelpers', 'ignoreAnimation')
    return dict(kind='SCENE', tree=sorted(paths.items()), flags=[bool(getattr(ref, k)) for k in flags],
                parent=None if ref.parent is None else int(ref.parent.handle))


def _object_evidence(record, owners):
    # Join each native record item to its actual base object for this load.
    # Only stable node handles and the record/item semantics enter the stamp.
    _require_ref(record.nested is False and record.empty is False and record.uptodate is True)
    options = sorted(str(option).lower().lstrip('#') for option in record.xrefOptions)
    _require_ref('asproxy' not in options)
    kind = rt.name('XRefObjectType')
    rows = []
    for i in range(1, int(record.itemCount(rt.Array(kind))) + 1):
        item = record.getItem(i, kind)
        _require_ref(item.unresolved is False and item.nested is False and item.xrefRecord.recordID == record.recordID
                     and item.srcFileName == record.srcFileName and item.srcItemName)
        source = item.getSrcItem(resolveNested=True)
        nodes = owners.pop(int(rt.getHandleByAnim(item)), None)
        _require_ref(nodes and source is not None)
        for node in nodes:
            binding = rt.objXRefMgr.isNodeXRefed(node)
            _require_ref(binding is not None and binding.xrefRecord.recordID == record.recordID
                         and binding.srcItemName == item.srcItemName and binding.srcFileName == item.srcFileName
                         and binding.unresolved is False and binding.nested is False)
            parent = int(node.parent.handle) if node.parent is not None else None
            mat = node.material
            rows.append((int(node.handle), parent, str(node.name), str(item.srcItemName), _kind(source),
                         None if mat is None else (_kind(mat), str(mat.name))))
    _require_ref(rows)
    return dict(kind='OBJECT', items=sorted(rows), options=options, includeAll=bool(record.includeAll),
                autoUpdate=bool(record.autoUpdate), count=int(record.itemCount(rt.Array(rt.name('XRefAllType')))))


def _references(warnings, views=None):
    # Unknown is distinct from an empty inventory. Never load missing or
    # disabled references, search for files or repair a path while inspecting.
    entries = []
    try:
        scenes = int(rt.xrefs.getXRefFileCount())
        records = int(rt.objXRefMgr.recordCount)
        if scenes:
            if views is None:
                warnings.add('XRef Scene retained in source copy / 副本保留原有 XRef 场景')
            unresolved = len(rt.xrefs.findUnresolvedXRefs())
            for i in range(1, scenes + 1):
                ref = rt.xrefs.getXRefFile(i)
                name = str(ref.filename)
                active = ref.disabled is False and not unresolved
                try:
                    proof = _scene_evidence(ref) if active else None
                except _REF_ERRORS:
                    proof = None
                entries.append((name, active, proof))
                if views is not None:
                    if proof is None:
                        warnings.add('XRef Scene skipped: unverified / 未核实的外部场景已跳过')
                    elif ref.hidden:
                        warnings.add('XRef Scene skipped: hidden / 隐藏的外部场景已跳过')
                    else:
                        views.append((i, ref, proof))
        owners = {}
        for node in rt.objects:
            external = bool(rt.isKindOf(node, rt.XRefObject))
            if records:
                _require_ref(external == (rt.objXRefMgr.isNodeXRefed(node) is not None))
            if external:
                _require_ref(records)
                owners.setdefault(int(rt.getHandleByAnim(node.baseObject)), []).append(node)
        if records:
            for i in range(1, records + 1):
                record = rt.objXRefMgr.getRecord(i)
                name = str(record.srcFileName)
                active = record.enabled is True and record.unresolved is False
                try:
                    proof = _object_evidence(record, owners) if active else None
                except _REF_ERRORS:
                    proof = None
                entries.append((name, active, proof))
            if owners:
                # Not all external nodes were accounted for by the enumerated items.
                entries[scenes:] = [(name, active, None) for name, active, _ in entries[scenes:]]
    except _REF_ERRORS:
        entries.append(('', False, None))
    return entries


def run(job):
    import native_references

    stamp = None
    views = []
    added = meshes = 0
    _progress('START')
    mode = job['mode']
    quiet = rt.name('noPrompt')
    warnings = set()
    rt.resetMaxFile(quiet)
    if mode in {'READ', 'PATCH'}:
        _progress('LOAD')
        if not rt.loadMaxFile(job['source'], useFileUnits=True, quiet=True, allowPrompts=False):
            raise RuntimeError('3ds Max could not open source / Max 无法打开源文件')
        entries = _references(warnings, views if mode == 'READ' else None)
        stamp = native_references.collect('MAX', entries)
        if views and not stamp['verified']:
            # A different, unverified record blocks PATCH but need not hide
            # an independently proven tree. Do not hash again on the common path.
            trusted = [v for v in views if native_references.collect('MAX', [entries[v[0] - 1]])['verified']]
            if len(trusted) != len(views):
                warnings.add('XRef Scene skipped: unverified / 未核实的外部场景已跳过')
            views = trusted
    elif mode == 'CREATE':
        rt.units.SystemType = rt.name('centimeters')
        rt.units.SystemScale = 1.0
    else:
        raise ValueError('Unexpected job mode')
    shared = _shared_nodes() if mode != 'CREATE' else []
    components = None
    if mode == 'READ':
        added, meshes = _read(list(rt.objects), job['payload'], warnings, shared=shared,
                              reference_stamp=stamp, views=views)
    else:
        target = Path(job['target'])
        if os.path.lexists(target):
            raise FileExistsError('Output exists')
        _progress('TRANSFER')
        scene = json.loads(Path(job['payload']).read_text(encoding='utf8'))
        if mode == 'PATCH':
            native_references.verify(scene.get('referenceStamp'), stamp)
        _progress('SETS')
        native = named_sets.snapshot(rt, request=scene)
        if 'maxComponentEdits' in scene or 'maxComponentEditsVersion' in scene:
            import max_subobject_edits
            components = max_subobject_edits.snapshot(rt, scene, patch=mode == 'PATCH')
            if components is None:
                raise ValueError('Empty Max component update / Max 组件集回写内容为空')
        _progress('APPLY')
        records, tracks, mapping = _apply(scene, mode == 'PATCH', warnings)
        _progress('SETS')
        groups = named_sets.apply(rt, scene, mapping, native, patch=mode == 'PATCH')
        if components is not None:
            components = max_subobject_edits.apply(rt, components)
        if mode == 'CREATE':
            expected = sorted(tuple(sorted(int(mapping[k].handle) for k in group))
                              for group in scene.get('meshInstances', ()))
            _verify_instances(expected)
        del mapping
        check = sorted((int(n.handle), str(n.name), _kind(n)) for n in rt.objects)
        _progress('SAVE')
        if not rt.saveMaxFile(str(target), quiet=True, useNewFile=False):
            raise RuntimeError('Max failed to save scene / Max 无法保存场景')
        _progress('REOPEN')
        rt.resetMaxFile(quiet)
        if (not rt.loadMaxFile(str(target), useFileUnits=True, quiet=True, allowPrompts=False) or
                sorted((int(n.handle), str(n.name), _kind(n)) for n in rt.objects) != check):
            raise RuntimeError('Native reopen check failed / Max 重开校验失败')
        named_sets.verify(rt, groups)
        if components is not None:
            max_subobject_edits.verify(rt, components)
        if mode == 'CREATE':
            _verify_instances(expected)
        if mode == 'PATCH':
            stamp = native_references.collect('MAX', _references(warnings))
            native_references.verify(scene.get('referenceStamp'), stamp)
            if _shared_nodes() != shared:
                raise RuntimeError('Max instances changed after reopen / 重开后 Max 实例关系已变')
            mapping = {str(n.handle): n for n in rt.objects}
            if 'meshEdits' in scene:
                _check_mesh_edits(scene, mapping, records, shared)
            _verify_motion(mapping, records, tracks)
            for key, row in records.items():
                if set(row['changes']) & {'vertices', 'uvs'}:
                    _verify_mesh(mapping[key], row, _scale())
    _progress('REPORT')
    report = dict(objects=len(rt.objects) + added, meshes=len(rt.geometry) + meshes, warnings=sorted(warnings))
    if components is not None:
        report['max_component_sets'] = len(components[0])
    if stamp is not None:
        report['referenceStamp'] = stamp
    return report
