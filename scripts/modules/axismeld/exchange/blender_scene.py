# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Translate between editable Blender data and the native exchange scene.

Only the calling operator manages source identity, transactions and publication.
The wire format uses metres, Z up, and row vectors. Blender uses column vectors.
"""

from array import array
import hashlib
from itertools import chain
import math
import os

import bpy
from mathutils import Matrix


def _unit(scene):
    units = scene.unit_settings
    return 1.0 if units.system == 'NONE' else units.scale_length


def _to_blender(values, unit):
    local = Matrix([values[i:i + 4] for i in range(0, 16, 4)]).transposed()
    local.translation = local.translation / unit
    return local


def _to_wire(matrix, unit):
    values = list(chain.from_iterable(matrix.transposed()))
    for i in range(12, 15):
        values[i] *= unit
    return values


def _timing(scene, source):
    # Merging should not change an existing shot, including an edit with no objects.
    render = scene.render
    fps = source['fps']
    if not (scene.objects or scene.timeline_markers or scene.animation_data or
            (scene.sequence_editor and scene.sequence_editor.strips_all)):
        render.fps = max(1, round(fps))
        render.fps_base = render.fps / fps
        # Negative animation keys are allowed, but the playback start is never
        # negative. Keep the keys at their true times rather than shifting them.
        start, end = max(0, source['start']), max(0, source['end'])
        if source['start'] < 0:
            source.setdefault('warnings', []).append(
                'Negative keys precede playback / 负帧关键点保留在播放范围之前')
        scene.frame_start = start
        scene.frame_end = end
        if (scene.frame_start, scene.frame_end) != (start, end):
            raise ValueError('Scene range outside Blender limits / 帧范围超出 Blender 限制')
    ratio = render.fps / render.fps_base / fps
    return 1.0 if abs(ratio - 1.0) < 1e-7 else ratio


def _material(name, info, warnings):
    mat = bpy.data.materials.new(name)
    color = info.get('color', [0.8, 0.8, 0.8, 1.0])
    if len(color) != 4 or not all(map(math.isfinite, color)):
        raise ValueError('Invalid base color / 基础色无效')
    mat.diffuse_color = color
    tree = mat.node_tree
    shader = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
    shader.inputs['Base Color'].default_value = color
    shader.inputs['Alpha'].default_value = color[3]
    path = info.get('image')
    if path:
        try:
            if not os.path.isabs(path) or not os.path.isfile(path):
                raise FileNotFoundError(path)
            image = bpy.data.images.load(path, check_existing=True)
        except (OSError, RuntimeError):
            warnings.append('Missing base color image / 未能读取基础色贴图 (%s)' % name)
        else:
            texture = tree.nodes.new('ShaderNodeTexImage')
            texture.image = image
            texture.location = (shader.location.x - 340, shader.location.y)
            tree.links.new(texture.outputs['Color'], shader.inputs['Base Color'])
    return mat


def _mesh(node, unit, materials):
    src = node['mesh']
    vertices = [tuple(x / unit for x in co) for co in src['vertices']]
    faces = src['faces']
    normals = src.get('normals')
    # Mesh.from_pydata assumes indices are in bounds even before Mesh.validate runs.
    if any(len(face) < 3 or len(set(face)) != len(face) or
           any(type(i) is not int or not 0 <= i < len(vertices) for i in face) for face in faces):
        raise ValueError('Invalid vertex index or face / 面或顶点序号无效')
    mesh = bpy.data.meshes.new(node['name'])
    mesh.from_pydata(vertices, [], faces, shade_flat=not normals)
    if mesh.validate(clean_customdata=False):
        raise ValueError('Mesh required topology repairs / 网格拓扑需要修复 (%s)' % node['name'])
    for name in src.get('materials', []):
        mesh.materials.append(materials[name] if name else None)
    indices = src.get('material_indices')
    if indices:
        if len(indices) != len(faces) or min(indices) < 0 or max(indices) >= max(1, len(mesh.materials)):
            raise ValueError('Invalid face material slots / 面材质槽无效')
        mesh.polygons.foreach_set('material_index', indices)
    for uv in src.get('uvs', []):
        if (len(uv['data']) != len(mesh.loops) or
                any(len(pair) != 2 or not all(map(math.isfinite, pair)) for pair in uv['data'])):
            raise ValueError('Invalid UV corners / UV 面角数据不正确')
        layer = mesh.uv_layers.new(name=uv['name'], do_init=False)
        if not layer:
            raise ValueError('Too many UV layers / UV 层数超过限制')
        layer.uv.foreach_set('vector', list(chain.from_iterable(uv['data'])))
    if normals:
        if (len(normals) != len(mesh.loops) or
                any(len(n) != 3 or not all(map(math.isfinite, n)) for n in normals)):
            raise ValueError('Invalid corner normals / 面角法线数据无效')
        mesh.normals_split_custom_set(normals)
    mesh.update()
    return mesh


def _data(node, unit, materials):
    name = node['name']
    kind = node['type']
    if kind == 'EMPTY':
        return None
    if kind == 'MESH':
        return _mesh(node, unit, materials)
    if kind == 'CAMERA':
        camera = bpy.data.cameras.new(name)
        camera.lens = node.get('camera', {}).get('lens', 50.0)
        return camera
    if kind == 'LIGHT':
        info = node.get('light', {})
        light = bpy.data.lights.new(name, info.get('kind', 'POINT'))
        light.color = info.get('color', (1, 1, 1))
        light.energy = info.get('energy', 1.0)
        return light
    raise ValueError('Unsupported native node / 不支持此原生节点 (%s)' % name)


def _set_transform(obj, node, unit, ratio, warnings):
    # Assign channels directly and give adjacent quaternions the same hemisphere.
    # Otherwise two equivalent representations can generate a spurious 360° turn.
    obj.rotation_mode = 'QUATERNION'
    rows = []
    previous = None
    shear = False
    samples = node.get('samples') or [(0, node['matrix'])]
    for frame, values in samples:
        matrix = _to_blender(values, unit)
        loc, rot, scale = matrix.decompose()
        if previous is not None and previous.dot(rot) < 0:
            rot.negate()
        previous = rot
        if not shear:
            trs = Matrix.LocRotScale(loc, rot, scale)
            shear = any(not math.isclose(trs[i][j], matrix[i][j], rel_tol=1e-5, abs_tol=1e-6)
                        for i in range(3) for j in range(3))
        if rows and frame * ratio <= rows[-1][0]:
            raise ValueError('Unordered animation samples / 动画采样时间无效')
        rows.append((frame * ratio, loc, rot, scale))
    if shear:
        warnings.append('Sheared transform approximated / 剪切变换已近似处理 (%s)' % obj.name)
    _, obj.location, obj.rotation_quaternion, obj.scale = rows[0]
    if len(rows) == 1:
        return
    action = None
    linear = bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value
    for column, prop in enumerate(('location', 'rotation_quaternion', 'scale'), 1):
        for index, first in enumerate(rows[0][column]):
            if all(row[column][index] == first for row in rows):
                continue
            if action is None:
                action = bpy.data.actions.new(obj.name)
                obj.animation_data_create().action = action
            curve = action.fcurve_ensure_for_datablock(obj, prop, index=index)
            points = curve.keyframe_points
            points.add(len(rows))
            points.foreach_set('co', [v for row in rows for v in (row[0], row[column][index])])
            points.foreach_set('interpolation', [linear] * len(rows))
            curve.update()
    if action is not None:
        obj.update_tag()


def build(context, scene_dict):
    """Build a new hierarchy and return its source ID to Blender object mapping."""
    from .direct import instance_roots

    roots = instance_roots(scene_dict)
    linked = {}
    scene = context.scene
    unit = _unit(scene)
    ratio = _timing(scene, scene_dict)
    warnings = scene_dict.setdefault('warnings', [])
    materials = {key: _material(key, value, warnings) for key, value in scene_dict.get('materials', {}).items()}
    objects = {}
    for node in scene_dict['nodes']:
        if node['id'] in objects:
            raise ValueError('Duplicate object ID / 对象标识重复')
        root = roots.get(node['id'])
        # The first node visited can be any member of the verified group.
        # Never share datablocks between independent imports.
        if root is not None and root in linked:
            block = linked[root]
        else:
            block = _data(node, unit, materials)
            if root is not None:
                linked[root] = block
        obj = bpy.data.objects.new(node['name'], block)
        scene.collection.objects.link(obj)
        objects[node['id']] = obj
    for node in scene_dict['nodes']:
        obj = objects[node['id']]
        if node.get('parent') is not None:
            obj.parent = objects[node['parent']]
        _set_transform(obj, node, unit, ratio, warnings)
    context.view_layer.update()
    return objects


def _surface(mat, warnings):
    color = list(mat.diffuse_color)
    path = ''
    tree = mat.node_tree
    output = tree.get_output_node('ALL') if tree else None
    surface = output.inputs.get('Surface') if output else None
    shader = surface.links[0].from_node if surface and surface.is_linked else None
    if shader is not None and shader.type == 'BSDF_PRINCIPLED':
        base = shader.inputs['Base Color']
        color = [*base.default_value[:3], shader.inputs['Alpha'].default_value]
        if base.is_linked:
            texture = base.links[0].from_node
            if texture.type == 'TEX_IMAGE' and texture.image and texture.image.filepath:
                image = texture.image
                path = os.path.normpath(bpy.path.abspath(image.filepath, library=image.library))
                if not os.path.isabs(path) or not os.path.isfile(path):
                    warnings.append('Missing external image / 未找到外部贴图 (%s)' % mat.name)
                    if not os.path.isabs(path):
                        path = ''
            else:
                warnings.append('Complex base color / 复杂基础色未转换 (%s)' % mat.name)
    else:
        warnings.append('Using viewport color / 仅传递视图颜色 (%s)' % mat.name)
    return dict(color=color, image=path)


def _normal_signature(mesh):
    """Hash authored shading inputs, independent of position-derived corner normals."""
    digest = hashlib.sha256()
    custom = mesh.attributes.get('custom_normal')
    if custom is not None:
        # mesh_set_custom_normals stores a pair of signed shorts relative to each
        # fan's normal space. Moving a vertex rotates that space, not these values.
        if custom.data_type == 'INT16_2D' and custom.domain == 'CORNER':
            values = array('h', [0]) * (2 * len(custom.data))
            custom.data.foreach_get('value', values)
        elif custom.data_type == 'FLOAT_VECTOR' and custom.domain in {'POINT', 'FACE', 'CORNER'}:
            values = array('f', [0]) * (3 * len(custom.data))
            custom.data.foreach_get('vector', values)
        else:
            raise ValueError('Unsupported normal attribute / 不支持的法线属性 (%s)' % mesh.name)
        digest.update(f'{custom.domain}/{custom.data_type}/{len(custom.data)}:'.encode('ascii'))
        digest.update(values)
    elif mesh.has_custom_normals:
        raise ValueError('Cannot read custom normals / 无法读取自定义法线 (%s)' % mesh.name)
    for name in ('sharp_face', 'sharp_edge'):
        layer = mesh.attributes.get(name)
        if layer is None:
            continue
        flags = bytearray(len(layer.data))
        layer.data.foreach_get('value', memoryview(flags).cast('?'))
        if not any(flags):
            continue  # An all-false layer and an absent layer have the same effect.
        digest.update(name.encode('ascii'))
        if name == 'sharp_edge':
            # An edit-mode round trip may reorder edges without changing any faces.
            edges = array('i', [0]) * len(mesh.loops)
            mesh.loops.foreach_get('edge_index', edges)
            digest.update(bytes(flags[index] for index in edges))
        else:
            digest.update(flags)
    return digest.hexdigest()


def _geometry(obj, mesh, unit, materials, warnings):
    if any(edge.is_loose for edge in mesh.edges):
        raise ValueError('Loose edges require FBX / 含孤立边，请选择 FBX (%s)' % obj.name)
    slots = []
    for slot in obj.material_slots:
        mat = slot.material
        if mat is None:
            slots.append('')
            continue
        name = mat.name_full
        slots.append(name)
        if name not in materials:
            materials[name] = _surface(mat, warnings)
    return dict(
        vertices=[[value * unit for value in v.co] for v in mesh.vertices],
        faces=[list(p.vertices) for p in mesh.polygons],
        normals=[list(n.vector) for n in mesh.corner_normals],
        normal_signature=_normal_signature(mesh),
        uvs=[dict(name=layer.name, data=[list(uv.vector) for uv in layer.uv]) for layer in mesh.uv_layers],
        materials=slots,
        material_indices=[p.material_index for p in mesh.polygons],
    )


def _node_data(obj, node, depsgraph, unit, materials, warnings):
    if getattr(obj.data, 'animation_data', None):
        warnings.append('Data animation sampled at current frame / 数据动画仅取当前帧 (%s)' % obj.name)
    if obj.type == 'MESH':
        if obj.modifiers or obj.data.shape_keys:
            # Only the evaluated mesh is transferable. Never apply modifiers to the source.
            warnings.append('Evaluated mesh snapshot / 仅传递当前帧求值网格 (%s)' % obj.name)
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=depsgraph)
            try:
                node['mesh'] = _geometry(evaluated, mesh, unit, materials, warnings)
            finally:
                evaluated.to_mesh_clear()
        else:
            node['mesh'] = _geometry(obj, obj.data, unit, materials, warnings)
    elif obj.type == 'CAMERA':
        if obj.data.type != 'PERSP':
            warnings.append('Only camera lens is transferred / 相机仅传递焦距 (%s)' % obj.name)
        node['camera'] = dict(lens=obj.data.lens)
    elif obj.type == 'LIGHT':
        lamp = obj.data
        node['light'] = dict(kind=lamp.type, color=list(lamp.color), energy=lamp.energy)
    elif obj.type != 'EMPTY' or obj.instance_collection or obj.data:
        raise ValueError('Unsupported object, use FBX / 不支持的对象，请选择 FBX (%s)' % obj.name)


def _moving(obj, parent_in_set):
    # A selected child without its parent is exported in world space. Its parent
    # chain can animate the world matrix even if the child has no keys of its own.
    while obj:
        if obj.animation_data or obj.constraints or obj.rigid_body or obj.parent_type != 'OBJECT':
            return True
        if obj.parent and obj.parent.type == 'CURVE':
            return True
        if parent_in_set:
            return False
        obj = obj.parent
    return False


def _transform(obj, parent_in_set, unit):
    if not parent_in_set:
        return _to_wire(obj.matrix_world, unit)
    if (obj.parent_type == 'OBJECT' and obj.parent.type != 'CURVE' and
            not obj.constraints and not obj.rigid_body):
        # Avoid cancellation from inverting a distant, moving parent's world
        # matrix. This also handles zero scale on that parent.
        local = obj.matrix_parent_inverse @ obj.matrix_basis
    else:
        local = obj.matrix_local
    return _to_wire(local, unit)


def capture(context, objects, ids, *, frame_range=None):
    """Capture only the supplied objects. Leave selection and the current time intact."""
    scene = context.scene
    unit = _unit(scene)
    fps = scene.render.fps / scene.render.fps_base
    first, last = frame_range if frame_range is not None else (scene.frame_start, scene.frame_end)
    first, last = math.floor(first), math.ceil(last)
    objects = list(objects)
    members = set(objects)
    if not objects:
        raise ValueError('No objects to export / 没有可导出的对象')
    if first > last or len({ids[o] for o in objects}) != len(objects):
        raise ValueError('Invalid scene range or duplicate ID / 帧范围无效或对象标识重复')
    nodes, materials, warnings = [], {}, []
    motion = []
    context.view_layer.update()
    depsgraph = context.evaluated_depsgraph_get()
    for obj in objects:
        if obj.instance_type != 'NONE':
            raise ValueError('Instances require FBX / 实例请使用 FBX (%s)' % obj.name)
        parent_in_set = obj.parent in members
        node = dict(id=ids[obj], name=obj.name, type=obj.type,
                    parent=ids[obj.parent] if parent_in_set else None,
                    matrix=_transform(obj, parent_in_set, unit), samples=[])
        _node_data(obj, node, depsgraph, unit, materials, warnings)
        nodes.append(node)
        if _moving(obj, parent_in_set):
            motion.append((obj, node, parent_in_set))
    if motion:
        saved = scene.frame_current, scene.frame_subframe
        try:
            for frame in range(first, last + 1):
                scene.frame_set(frame)
                for obj, node, parent_in_set in motion:
                    node['samples'].append([frame, _transform(obj, parent_in_set, unit)])
        finally:
            scene.frame_set(saved[0], subframe=saved[1])
        for _, node, _ in motion:
            node['matrix'] = node['samples'][0][1]
            if all(m == node['matrix'] for _, m in node['samples']):
                node['samples'] = []
    return dict(version=1, fps=fps, start=first, end=last, nodes=nodes,
                materials=materials, warnings=warnings)
