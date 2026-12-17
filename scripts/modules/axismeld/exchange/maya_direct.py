# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya native scene I/O in an isolated mayapy process. No interchange plug-in."""

from array import array
from contextlib import nullcontext
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile

import maya_worker as worker
import maya_quick_sets as quick


_LIGHTS = {'pointLight': 'POINT', 'directionalLight': 'SUN', 'spotLight': 'SPOT', 'areaLight': 'AREA'}
_SHAPES = {'mesh': 'MESH', 'camera': 'CAMERA', **dict.fromkeys(_LIGHTS, 'LIGHT')}
_FPS = {15: 'game', 24: 'film', 25: 'pal', 30: 'ntsc', 48: 'show', 50: 'palf', 60: 'ntscf'}
_IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
_Y_TO_Z = [1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1]
_CHANNELS = ('tx', 'ty', 'tz', 'rx', 'ry', 'rz', 'sx', 'sy', 'sz')


def _safe_name(name, default):
    # Never pass a user-supplied path, namespace or wildcard as a Maya node name.
    return name if re.fullmatch(r'[A-Za-z_]\w*', name, re.ASCII) else default


_ORIGINAL = 'axismeldOriginalName'
_HINT = 'axismeldDisplayNameV1'


def _string(cmds, node, attr):
    plug = node + '.' + attr
    if (cmds.attributeQuery(attr, node=node, exists=True) and
            not cmds.attributeQuery(attr, node=node, multi=True) and cmds.getAttr(plug, type=True) == 'string'):
        return cmds.getAttr(plug) or ''
    return ''


def _prefix(original):
    return 'AMNAME1:' + hashlib.sha256(original.encode('utf8')).hexdigest() + ':'


def _name(cmds, node):
    native = node.rsplit('|', 1)[-1]
    original = _string(cmds, node, _ORIGINAL)
    if not cmds.attributeQuery(_HINT, node=node, exists=True):
        return original or native
    hint = _string(cmds, node, _HINT)
    prefix = _prefix(original)
    return (hint[len(prefix):] or native) if hint.startswith(prefix) else (original or native)


def _remember(cmds, node, name):
    native = node.rsplit('|', 1)[-1]
    if _name(cmds, node) == name:
        return
    if not cmds.attributeQuery(_ORIGINAL, node=node, exists=True):
        cmds.addAttr(node, longName=_ORIGINAL, dataType='string')
        cmds.setAttr(node + '.' + _ORIGINAL, name, type='string')
        return
    # Legacy aliases have no ownership marker. Never delete or rewrite an artist's
    # plug, even if its spelling and string value happen to look like an alias.
    if cmds.attributeQuery(_HINT, node=node, exists=True):
        raise ValueError('Protected name attribute / 名称属性冲突，保留用户数据')
    hint = _prefix(_string(cmds, node, _ORIGINAL)) + ('' if name == native else name)
    cmds.addAttr(node, longName=_HINT, dataType='string', hidden=True)
    cmds.setAttr(node + '.' + _HINT, hint, type='string')


def _close(a, b):
    return len(a) == len(b) and all(math.isclose(x, y, rel_tol=1e-6, abs_tol=2e-7) for x, y in zip(a, b))


class _Scene:
    def __init__(self, cmds, om, folder):
        self.c = cmds
        self.om = om
        self.folder = folder
        self.y_up = cmds.upAxis(query=True, axis=True) == 'y'
        self.ident = om.MMatrix(_IDENTITY)
        self.basis = om.MMatrix(_Y_TO_Z) if self.y_up else self.ident
        self.warnings = set()
        self.shaders = {}
        self.mesh_checks = {}
        self.shared_checks = {}
        self.quick_checks = {}
        self.rename_checks = {}
        self.material_checks = {}
        self.instance_materials = {}

    def _dag(self, name):
        selection = self.om.MSelectionList()
        selection.add(name)
        return selection.getDagPath(0)

    def _kind(self, path):
        children = self.c.listRelatives(path, shapes=True, noIntermediate=True, fullPath=True) or []
        if len(children) > 1:
            self.warnings.add('Multiple shapes on one transform. Only the first one is shown.')
        if children:
            shape = children[0]
            kind = _SHAPES.get(self.c.nodeType(shape))
            if kind:
                return kind, shape
            self.warnings.add('Unsupported Maya shapes are represented by transforms.')
        return 'EMPTY', None

    def _objects(self):
        cmds = self.c
        skip = set()
        for shape in cmds.ls(type='camera', long=True):
            if cmds.camera(shape, query=True, startupCamera=True):
                skip.update(cmds.listRelatives(shape, parent=True, fullPath=True) or [])
        nodes = {}
        paths = {}
        for path in sorted(set(cmds.ls(dag=True, type='transform', long=True, allPaths=True)) - skip):
            kind, shape = self._kind(path)
            uid = cmds.ls(path, uuid=True)[0] + ':' + path
            paths[path] = uid
            nodes[uid] = (path, kind, shape)
        if not nodes:
            raise ValueError('Empty Maya scene / Maya 场景没有可传递的对象')
        return paths, nodes

    def _instances(self, nodes):
        # Transform names may change. Distinguish all paths of an indirectly
        # instanced shape by their UUID chains, including the parent groups.
        paths = []
        for path, _, shape in nodes.values():
            dag = self._dag(shape or path)
            if not dag.isInstanced():
                continue
            chain = []
            while dag.length():
                chain.append(self.om.MFnDependencyNode(dag.node()).uuid().asString())
                dag.pop()
            paths.append(tuple(chain))
        return sorted(paths)

    def _shader_assignment(self, dag):
        shaders, indices = self.om.MFnMesh(dag).getConnectedShaders(dag.instanceNumber())
        return ([self.om.MFnDependencyNode(sg).uuid().asString() for sg in shaders], list(indices))

    def _shareable(self, nodes, ids, meshes):
        # A UUID is only a bucket. Require the complete native path family and
        # the same dependency object, not merely equal evaluated mesh values.
        first = self._dag(nodes[ids[0]][2])
        paths = self.om.MDagPath.getAllPathsTo(first.node())
        if (len(ids) < 2 or len(paths) != len(ids) or
                {p.fullPathName() for p in paths} != {nodes[uid][2] for uid in ids}):
            return False
        fn = self.om.MFnMesh(first)
        if (fn.isFromReferencedFile or any(fn.isUVSetPerInstance(name) for name in fn.getUVSetNames()) or
                any(fn.isColorSetPerInstance(name) for name in fn.getColorSetNames())):
            return False
        baseline = None
        for uid in ids:
            path, _, shape = nodes[uid]
            dag = self._dag(shape)
            if (dag.node() != first.node() or self._dag(path).isInstanced() or
                    self.c.referenceQuery(path, isNodeReferenced=True) or
                    self.c.listRelatives(path, shapes=True, noIntermediate=True, fullPath=True) != [shape] or
                    self.c.listConnections(shape + '.inMesh', source=True, destination=False) or
                    meshes[uid] != meshes[ids[0]]):
                return False
            # Shader display names are not identities. Check actual engines and
            # the raw per-face indices, including unassigned faces before normalization.
            signature = self._shader_assignment(dag)
            if baseline is not None and signature != baseline:
                return False
            baseline = signature
        return True

    def _read_instances(self, nodes, objects):
        buckets = {}
        expanded = False
        for uid, (path, kind, shape) in nodes.items():
            dag = self._dag(shape or path)
            if not dag.isInstanced():
                continue
            if kind != 'MESH':
                expanded = True
                continue
            key = self.om.MFnDependencyNode(dag.node()).uuid().asString()
            buckets.setdefault(key, []).append(uid)
        meshes = {row['id']: row['mesh'] for row in objects if row['type'] == 'MESH'}
        linked = []
        for ids in buckets.values():
            try:
                if self._shareable(nodes, ids, meshes):
                    linked.append(sorted(ids))
                    continue
            except (RuntimeError, ValueError, TypeError, AttributeError):
                # The complete per-path data is already available as a safe fallback.
                pass
            expanded = True
        if expanded:
            self.warnings.add('Instances expanded into separate objects / 实例已展开为独立对象')
        return sorted(linked)

    def _axes(self, kind):
        # Maya and Blender cameras/lights both look down their own local -Z.
        return self.ident if kind in {'CAMERA', 'LIGHT'} else self.basis

    def _matrix(self, matrix, kind, parent_kind, to_maya=False):
        local = self._axes(kind)
        parent = self._axes(parent_kind)
        converted = list(local * matrix * parent.inverse() if to_maya else local.inverse() * matrix * parent)
        for i in (12, 13, 14):
            converted[i] *= 100.0 if to_maya else 0.01
        return converted

    def _point(self, p, scale=1, inverse=False):
        x, y, z = p[0] * scale, p[1] * scale, p[2] * scale
        if self.y_up:
            return [x, z, -y] if inverse else [x, -z, y]
        return [x, y, z]

    def _material(self, sg, materials):
        cmds = self.c
        nodes = cmds.listConnections(sg + '.surfaceShader', source=True, destination=False) or []
        if not nodes:
            materials.setdefault(sg, dict(color=[0.5, 0.5, 0.5, 1.0], image=''))
            return sg
        shader = nodes[0]
        name = _name(cmds, shader)
        if name in materials:
            return name
        color = [0.5, 0.5, 0.5, 1.0]
        image = ''
        for attr in ('baseColor', 'color'):
            if not cmds.attributeQuery(attr, node=shader, exists=True):
                continue
            plug = shader + '.' + attr
            sources = cmds.listConnections(plug, source=True, destination=False) or []
            if sources and cmds.nodeType(sources[0]) == 'file':
                image = cmds.getAttr(sources[0] + '.fileTextureName') or ''
                if image and not Path(image).is_absolute():
                    path = worker._local_image(self.folder, image)
                    image = str(path) if path else ''
                    if not image:
                        self.warnings.add('Unresolved relative image path / 相对贴图路径未解析')
            elif sources:
                self.warnings.add('Maya shader networks are preserved only in the source scene.')
            else:
                color[:3] = cmds.getAttr(plug)[0][:3]
            break
        if cmds.attributeQuery('transparency', node=shader, exists=True):
            color[3] = 1.0 - cmds.getAttr(shader + '.transparency')[0][0]
        materials[name] = dict(color=color, image=image)
        return name

    def _geometry(self, shape, materials):
        dag = self._dag(shape)
        fn = self.om.MFnMesh(dag)
        counts, ids = fn.getVertices()
        faces, corner = [], 0
        for n in counts:
            faces.append(list(ids[corner:corner + n]))
            corner += n
        uvs = []
        for uv_set in fn.getUVSetNames():
            u, v = fn.getUVs(uv_set)
            if not u:
                continue
            per_face, indices = fn.getAssignedUVs(uv_set)
            if list(per_face) != list(counts):
                self.warnings.add('Partly mapped Maya UV sets were omitted.')
                continue
            uvs.append(dict(name=uv_set, data=[[u[i], v[i]] for i in indices]))
        groups, slots = fn.getConnectedShaders(dag.instanceNumber())
        names = [self._material(self.om.MFnDependencyNode(sg).name(), materials) for sg in groups]
        normal_values = fn.getNormals()
        _, normal_ids = fn.getNormalIds()
        normals = [self._point(normal_values[i]) for i in normal_ids]
        return dict(vertices=[self._point(p, 0.01) for p in fn.getPoints()], faces=faces, uvs=uvs,
                    normals=normals, materials=names, material_indices=[max(0, idx) for idx in slots])

    def read(self, *, face_bookmarks=False):
        c, om = self.c, self.om
        paths, nodes = self._objects()
        fps = om.MTime(1, om.MTime.kSeconds).asUnits(om.MTime.uiUnit())
        start = math.floor(c.playbackOptions(query=True, minTime=True))
        end = math.ceil(c.playbackOptions(query=True, maxTime=True))
        if end < start or end - start > 100000:
            raise ValueError('Unsupported Maya playback range')
        materials = {}
        objects = []
        dynamic = []
        c.currentTime(start)
        for uid, (path, kind, shape) in nodes.items():
            dag = self._dag(path)
            parent = paths.get(path.rpartition('|')[0])
            parent_kind = nodes[parent][1] if parent else None
            node = dict(id=uid, name=_name(c, path), type=kind, parent=parent)
            if kind == 'MESH':
                node['mesh'] = self._geometry(shape, materials)
                if c.listConnections(shape + '.inMesh', source=True, destination=False):
                    self.warnings.add('Maya construction history and deformers are evaluated at the first frame.')
            elif kind == 'CAMERA':
                node['camera'] = dict(lens=c.getAttr(shape + '.focalLength'))
            elif kind == 'LIGHT':
                node['light'] = dict(kind=_LIGHTS[c.nodeType(shape)], color=list(c.getAttr(shape + '.color')[0]),
                                     energy=c.getAttr(shape + '.intensity'))
            def position(d=dag, k=kind, p=parent, pk=parent_kind):
                matrix = d.inclusiveMatrix()
                if p:
                    matrix *= d.exclusiveMatrixInverse()
                return self._matrix(matrix, k, pk)
            node['matrix'] = position()
            if (c.listConnections(path, source=True, destination=False, skipConversionNodes=True) or
                    not c.getAttr(path + '.inheritsTransform')):
                dynamic.append((node, position))
            objects.append(node)
        quick_data = {}
        quick.read(self, nodes, quick_data, face_bookmarks=face_bookmarks)
        linked = self._read_instances(nodes, objects)
        if linked:
            quick_data['meshInstances'] = linked
        if dynamic and start < end:
            self.warnings.add('Sampled transforms only / 变换按整帧采样，其他动画保留在源场景')
            for frame in range(start, end + 1):
                c.currentTime(frame)
                for node, position in dynamic:
                    node.setdefault('samples', []).append([frame, position()])
            for node, _ in dynamic:
                if all(_close(node['matrix'], m) for _, m in node['samples']):
                    del node['samples']
        return dict(version=1, fps=fps, start=start, end=end, nodes=objects,
                    materials=materials, warnings=sorted(self.warnings), **quick_data)

    def _shader(self, name, materials):
        if name in self.shaders:
            return self.shaders[name]
        c = self.c
        shader = c.shadingNode('lambert', asShader=True, name=_safe_name(name, 'AxisMaterial'))
        _remember(c, shader, name)
        group = c.sets(renderable=True, noSurfaceShader=True, empty=True, name=shader + 'SG')
        c.connectAttr(shader + '.outColor', group + '.surfaceShader', force=True)
        data = materials.get(name, {})
        color = data.get('color', [0.5, 0.5, 0.5, 1.0])
        c.setAttr(shader + '.color', *color[:3], type='double3')
        if len(color) == 4:
            c.setAttr(shader + '.transparency', *([1.0 - color[3]] * 3), type='double3')
        if data.get('image'):
            texture = c.shadingNode('file', asTexture=True)
            c.setAttr(texture + '.fileTextureName', data['image'], type='string')
            c.connectAttr(texture + '.outColor', shader + '.color', force=True)
        self.shaders[name] = group
        return group

    def _assign(self, shape, mesh, materials):
        names = mesh.get('materials') or []
        if not names:
            self.c.sets(shape, edit=True, forceElement='initialShadingGroup')
            return
        groups = [self._shader(name, materials) if name else 'initialShadingGroup' for name in names]
        indices = mesh.get('material_indices') or [0] * len(mesh['faces'])
        if len(indices) != len(mesh['faces']) or any(not 0 <= i < len(names) for i in indices):
            raise ValueError('Invalid face material index')
        faces = [[] for _ in groups]
        for f, index in enumerate(indices):
            faces[index].append(f'{shape}.f[{f}]')
        for group, members in zip(groups, faces):
            if members:
                self.c.sets(shape if len(members) == len(indices) else members, edit=True, forceElement=group)

    def _copy_surface(self, group, name, before, after):
        """Fork a simple shader, keeping all unedited inputs and shared users intact."""
        key = (group, name)
        if key in self.shaders:
            return self.shaders[key]
        c = self.c
        sources = c.listConnections(group + '.surfaceShader', source=True, destination=False, plugs=True) or []
        shader = sources[0].partition('.')[0] if sources else ''
        incoming = c.listConnections(group, source=True, destination=False, plugs=True, connections=True) or []
        if (sources != [shader + '.outColor'] or c.nodeType(shader) not in {'lambert', 'phong', 'phongE', 'blinn'}
                or any(p.partition('.')[2].split('[')[0] not in {'surfaceShader', 'dagSetMembers', 'groupNodes'}
                       for p in incoming[::2])):
            raise ValueError('Complex Maya shading group / 复杂着色组只能调整面分配')
        color = after['color']
        old_color = before['color']
        image = after.get('image', '')
        texture = c.listConnections(shader + '.color', source=True, destination=False, plugs=True) or []
        if texture:
            file_node = texture[0].partition('.')[0]
            if (texture != [file_node + '.outColor'] or c.nodeType(file_node) != 'file'
                    or not before['image'] or not Path(before['image']).is_file()):
                raise ValueError('Unsupported color network or missing file / 复杂基础色或缺失贴图，仅支持面分配')
        if image and (not Path(image).is_absolute() or not Path(image).is_file()):
            raise ValueError('Missing image / 基础色贴图不存在')
        alpha_changed = not _close(color[3:], old_color[3:])
        if alpha_changed:
            alpha = c.getAttr(shader + '.transparency')[0]
            if (not _close(alpha, [alpha[0]] * 3) or
                    c.listConnections(shader + '.transparency', source=True, destination=False)):
                raise ValueError('Cannot replace driven or tinted transparency / 透明度受驱动或含颜色')
        # Do not edit the source shader or its file node, even when they appear unshared.
        new = c.duplicate(shader, inputConnections=True)[0]
        members = c.listConnections(group + '.dagSetMembers', source=True, destination=False, shapes=True) or []
        if len(set(members)) <= 1 and len(c.listConnections(shader + '.outColor', source=False,
                                                           destination=True, plugs=True) or []) == 1:
            _remember(c, new, name)
        else:
            _remember(c, new, new.rsplit('|', 1)[-1])
        if os.path.normcase(before['image']) != os.path.normcase(image):
            if texture:
                c.disconnectAttr(texture[0], new + '.color')
            if image:
                tex = (c.duplicate(file_node, inputConnections=True)[0]
                       if texture else c.shadingNode('file', asTexture=True))
                c.setAttr(tex + '.fileTextureName', image, type='string')
                c.connectAttr(tex + '.outColor', new + '.color')
        if not image:
            c.setAttr(new + '.color', *color[:3], type='double3')
        if alpha_changed:
            c.setAttr(new + '.transparency', *([1.0 - color[3]] * 3), type='double3')
        new_group = c.sets(renderable=True, noSurfaceShader=True, empty=True, name=new + 'SG')
        c.connectAttr(new + '.outColor', new_group + '.surfaceShader')
        self.shaders[key] = new_group
        return new_group

    def _patch_materials(self, shape, mesh, materials):
        dag = self._dag(shape)
        shaders, assigned = self.om.MFnMesh(dag).getConnectedShaders(dag.instanceNumber())
        groups = [self.om.MFnDependencyNode(sg).name() for sg in shaders]
        original = {}
        names = [self._material(sg, original) for sg in groups]
        slots = mesh.get('materials') or []
        indices = mesh.get('material_indices') or []
        if (len(indices) != len(assigned) or any(not 0 <= i < len(slots) for i in indices)
                or any(not 0 <= i < len(groups) for i in assigned)):
            raise ValueError('Invalid or unassigned Maya faces / 面材质无效或未分配')
        if slots != names and (len(set(names)) != len(names) or sorted(slots) != sorted(names)):
            raise ValueError('Ambiguous Maya material slots / 材质槽增删、改名或不明确，请新建导出')
        target = []
        for index, name in enumerate(slots):
            group = groups[index if slots == names else names.index(name)]
            before, after = original[name], materials[name]
            if (not _close(before['color'], after['color']) or
                    os.path.normcase(before['image']) != os.path.normcase(after.get('image', ''))):
                group = self._copy_surface(group, name, before, after)
            target.append(group)
        # Preserve the actual shadingEngine, including displacement, volume and plug-in networks.
        edits = {}
        for face, (old, new) in enumerate(zip(assigned, indices)):
            if groups[old] != target[new]:
                edits.setdefault(target[new], []).append(f'{shape}.f[{face}]')
        for group, members in edits.items():
            self.c.sets(members, edit=True, forceElement=group)
        self.material_checks[self.c.ls(shape, uuid=True)[0]] = (target, indices)

    @staticmethod
    def _patch_uv_set(fn, name, counts, data):
        u, v = fn.getUVs(name)
        sizes, ids = fn.getAssignedUVs(name)
        if list(sizes) != counts or len(ids) != len(data) or any(i < 0 or i >= len(u) for i in ids):
            raise ValueError('Incomplete Maya UV assignments / 源 UV 分配不完整')
        # Prefer the old ID for corners that did not move, even if encountered last.
        # Compare incoming corners to one another before Maya rounds them to float32.
        primary = array('i', [-1]) * len(u)
        changed = False
        for corner, (x, y) in enumerate(data):
            i = ids[corner]
            if u[i] == x and v[i] == y:
                primary[i] = corner
            else:
                changed = True
                if primary[i] == -1:
                    primary[i] = corner
        if not changed:
            return ids
        splits = {}
        for corner, (x, y) in enumerate(data):
            i = ids[corner]
            if primary[i] == corner:
                u[i], v[i] = x, y
                continue
            if data[primary[i]] == data[corner]:
                continue
            key = (i, x, y)
            if key not in splits:
                splits[key] = len(u)
                u.append(x)
                v.append(y)
            ids[corner] = splits[key]
        fn.setUVs(u, v, name)
        if splits:
            fn.assignUVs(counts, ids, name)
        return ids

    def _uv(self, fn, mesh, patch):
        old = list(fn.getUVSetNames())
        sets = mesh.get('uvs') or []
        counts = [len(face) for face in mesh['faces']]
        if patch:
            # Partly mapped and empty native layers were left out by _geometry.
            # They must remain untouched, with their original position in the set list.
            exported = [name for name in old if list(fn.getAssignedUVs(name)[0]) == counts]
            if exported != [layer['name'] for layer in sets]:
                raise ValueError('UV set names or order changed / UV 集名称或顺序已变化，请新建导出')
            return {layer['name']: self._patch_uv_set(fn, layer['name'], counts, layer['data'])
                    for layer in sets}
        for i, layer in enumerate(sets):
            name, data = layer['name'], layer['data']
            if name not in old:
                if i == 0 and old:
                    fn.renameUVSet(old[0], name)
                else:
                    fn.createUVSet(name)
            if len(data) != sum(counts):
                raise ValueError('UV corner count differs')
            fn.clearUVs(name)
            # Share UV IDs only at the same source vertex and coordinates.
            lookup, indices = {}, []
            for vertex, uv in zip((idx for face in mesh['faces'] for idx in face), data):
                indices.append(lookup.setdefault((vertex, *uv), len(lookup)))
            fn.setUVs([k[1] for k in lookup], [k[2] for k in lookup], name)
            fn.assignUVs(counts, indices, name)

    def verify_meshes(self, nodes):
        if not self.mesh_checks and not self.material_checks:
            return
        targets = {}
        for _, kind, shape in nodes.values():
            if kind != 'MESH':
                continue
            uid, = self.c.ls(shape, uuid=True)
            if uid in self.shared_checks:
                # Transform names may have changed. The UUID-chain partition is
                # checked separately, but assignments are specific to each path.
                dag = self._dag(shape)
                if self._shader_assignment(dag) != self.shared_checks[uid]:
                    raise RuntimeError('Maya shared face materials changed / Maya 共享面材质已变化')
            targets[uid] = shape
        for uid, (expected, indices) in self.material_checks.items():
            dag = self._dag(targets[uid])
            shaders, assigned = self.om.MFnMesh(dag).getConnectedShaders(dag.instanceNumber())
            groups = [self.om.MFnDependencyNode(sg).name() for sg in shaders]
            if (len(assigned) != len(indices) or
                    any(i < 0 or groups[i] != expected[j] for i, j in zip(assigned, indices))):
                raise RuntimeError('Maya face assignments changed on reopen / 重开后面材质分配不符')
        for uid, (mesh, expected_ids) in self.mesh_checks.items():
            if uid not in targets:
                raise RuntimeError('Maya mesh identity lost on reopen / 重开后找不到回写的网格')
            fn = self.om.MFnMesh(self._dag(targets[uid]))
            if uid in self.shared_checks:
                self._check_topology(fn, mesh)
            points = fn.getPoints()
            if (len(points) != len(mesh['vertices']) or
                    any(not _close(self._point(p, 0.01), v) for p, v in zip(points, mesh['vertices']))):
                raise RuntimeError('Maya vertices changed on reopen / 重开后顶点偏差超出容差')
            if expected_ids is None:
                continue
            counts = [len(f) for f in mesh['faces']]
            exported = [name for name in fn.getUVSetNames() if list(fn.getAssignedUVs(name)[0]) == counts]
            if exported != list(expected_ids):
                raise RuntimeError('Maya UV sets changed on reopen / 重开后 UV 集名称或顺序变化')
            for layer in mesh['uvs']:
                name = layer['name']
                u, v = fn.getUVs(name)
                _, ids = fn.getAssignedUVs(name)
                if len(ids) != len(layer['data']):
                    raise RuntimeError(f'UV corner count mismatch / UV 面角数量不符 ({name})')
                for corner, (i, expected, uv) in enumerate(zip(ids, expected_ids[name], layer['data'])):
                    if i != expected or not _close((u[i], v[i]), uv):
                        raise RuntimeError(f'Maya UV mismatch / UV 编号或坐标不符 ({name}, corner {corner}, '
                                           f'ID {i} vs {expected}, UV {(u[i], v[i])} vs {uv})')

    def _mesh(self, path, mesh, materials):
        faces = mesh['faces']
        counts = [len(f) for f in faces]
        ids = [i for face in faces for i in face]
        if not faces or min(counts) < 3 or min(ids) < 0 or max(ids) >= len(mesh['vertices']):
            raise ValueError('Maya needs a mesh with valid polygon faces')
        points = [self.om.MPoint(*self._point(p, 100, True)) for p in mesh['vertices']]
        shape_obj = self.om.MFnMesh().create(points, counts, ids, parent=self._dag(path).node())
        dag = self.om.MFnDagNode(shape_obj)
        dag.setName(path.rsplit('|', 1)[-1] + 'Shape')
        shape = dag.fullPathName()
        fn = self.om.MFnMesh(self._dag(shape))
        self._uv(fn, mesh, False)
        if mesh.get('normals'):
            normals = [self.om.MVector(*self._point(n, inverse=True)) for n in mesh['normals']]
            if len(normals) != len(ids):
                raise ValueError('Normal count differs')
            fn.setFaceVertexNormals(normals, [i for i, n in enumerate(counts) for _ in range(n)], ids)
        self._assign(shape, mesh, materials)
        return shape


    def _attributes(self, shape, node, patch):
        c = self.c
        if node['type'] == 'CAMERA':
            attrs = {'focalLength': [node['camera']['lens']]}
        else:
            data = node['light']
            if _LIGHTS.get(c.nodeType(shape)) != data['kind']:
                raise ValueError('Changing light type requires a new scene')
            attrs = {'color': data['color'], 'intensity': [data['energy']]}
        for attr, values in attrs.items():
            plug = shape + '.' + attr
            original = c.getAttr(plug)
            if patch and _close(original[0] if len(values) > 1 else [original], values):
                continue
            if patch and (not c.getAttr(plug, settable=True) or
                          c.listConnections(plug, source=True, destination=False)):
                raise ValueError('Locked or driven Maya shape property / 形状属性被锁定或驱动')
            if len(values) == 3:
                c.setAttr(plug, *values, type='double3')
            else:
                c.setAttr(plug, *values)

    def _values(self, matrix, kind, parent_kind, order, previous):
        om = self.om
        m = om.MMatrix(self._matrix(om.MMatrix(matrix), kind, parent_kind, True))
        trans = om.MTransformationMatrix(m)
        if any(abs(s) > 1e-6 for s in trans.shear(om.MSpace.kTransform)):
            raise ValueError('Sheared transforms require FBX or a simplified copy / 请先处理切变')
        xyz = trans.translation(om.MSpace.kTransform)
        angles = trans.rotation()
        angles.reorderIt(order)
        if previous is not None:
            angles = angles.closestSolution(previous)
        pos = [om.MDistance(xyz[i], om.MDistance.kCentimeters).asUnits(om.MDistance.uiUnit()) for i in range(3)]
        rot = [om.MAngle(angles[i], om.MAngle.kRadians).asUnits(om.MAngle.uiUnit()) for i in range(3)]
        return pos + rot + list(trans.scale(om.MSpace.kTransform)), angles

    def _transform(self, path, node, parent_kind, *, patch=False):
        c = self.c
        samples = node.get('samples') or []
        if patch:
            if 'samples' in node['changes'] and not samples:
                raise ValueError('Cannot remove Maya animation implicitly / 清除动画请新建导出')
            if c.nodeType(path) != 'transform' or not c.getAttr(path + '.inheritsTransform'):
                raise ValueError('Joint or non-standard transform / 不能直接回写关节或特殊变换')
            for attr in ('rotateAxis', 'rotatePivot', 'scalePivot', 'rotatePivotTranslate', 'scalePivotTranslate',
                         'shear'):
                if any(abs(v) > 1e-8 for v in c.getAttr(path + '.' + attr)[0]):
                    raise ValueError('Custom Maya pivot or orientation / 自定义轴心或朝向需新建导出')
            if (not _close(c.getAttr(path + '.offsetParentMatrix'), _IDENTITY) or
                    c.listConnections(path + '.offsetParentMatrix', source=True, destination=False)):
                raise ValueError('Maya offset parent matrix detected')
            if samples and 'samples' not in node['changes']:
                raise ValueError('Animated transform must be edited as samples')
        order = c.getAttr(path + '.rotateOrder')
        rows, original = [], []
        previous = None
        for frame, matrix in samples or [(c.currentTime(query=True), node['matrix'])]:
            if patch:
                old = [c.getAttr(path + '.' + attr, time=frame) for attr in _CHANNELS]
                original.append(old)
                om = self.om
                radians = [om.MAngle(a, om.MAngle.uiUnit()).asRadians() for a in old[3:6]]
                previous = om.MEulerRotation(*radians, order)
            values, previous = self._values(matrix, node['type'], parent_kind, order, previous)
            if patch:
                # Matrix decomposition may choose a different Euler branch or a different
                # negative scale axis. A translation-only edit must never rebake either.
                linear = c.getAttr(path + '.matrix', time=frame)[:12]
                desired = self._matrix(om.MMatrix(matrix), node['type'], parent_kind, True)[:12]
                if _close(linear, desired):
                    values[3:] = old[3:]
                elif min(old[6:]) <= 0:
                    raise ValueError('Ambiguous signed scale / 负缩放或零缩放仅可回写位移')
                else:
                    turn = om.MAngle(math.tau, om.MAngle.kRadians).asUnits(om.MAngle.uiUnit())
                    for i in range(3, 6):
                        values[i] = old[i] + math.remainder(values[i] - old[i], turn)
            rows.append((frame, values))
        for i, attr in enumerate(_CHANNELS):
            plug = path + '.' + attr
            values = [v[i] for _, v in rows]
            if patch:
                baseline = [old[i] for old in original]
                if _close(baseline, values):
                    continue
                incoming = c.listConnections(plug, source=True, destination=False) or []
                if c.getAttr(plug, lock=True) or not c.getAttr(plug, settable=True):
                    raise ValueError('Locked or driven Maya channel / 回写通道已锁定或受驱动')
                if incoming:
                    if (not samples or len(incoming) != 1 or not c.nodeType(incoming[0]).startswith('animCurveT')
                            or len(c.listConnections(incoming[0] + '.output', source=False, destination=True,
                                                     plugs=True) or []) != 1):
                        raise ValueError('Cannot replace this Maya controller safely')
                    curve = incoming[0]
                    if (c.referenceQuery(curve, isNodeReferenced=True) or c.lockNode(curve, query=True, lock=True)[0]
                            or c.listConnections(curve + '.input', source=True, destination=False,
                                                 plugs=True) not in (None, [], ['time1.outTime'])):
                        raise ValueError('Referenced, locked or remapped animation curve / 动画曲线受保护或已重映射')
                    frames = {row[0] for row in rows}
                    times = c.keyframe(curve, query=True, timeChange=True) or []
                    if not times or not all(t in frames for t in times):
                        raise ValueError('Would lose keys outside the edited samples / 有采样范围外或子帧关键帧')
                    delta = values[0] - baseline[0]
                    if _close(values, [x + delta for x in baseline]):
                        c.keyframe(curve, edit=True, relative=True, valueChange=delta)
                        continue
                    c.cutKey(plug, clear=True)
            if samples and any(v != values[0] for v in values[1:]):
                for f, v in rows:
                    c.setKeyframe(plug, time=f, value=v[i], inTangentType='linear', outTangentType='linear')
            else:
                c.setAttr(plug, values[0])

    def _instance_shape(self, source, path, mesh, materials):
        # Create exactly one extra path. Assign its shaders explicitly rather
        # than depending on the implicit instObjGroups connections of parent.
        c = self.c
        c.parent(source, path, add=True, shape=True, relative=True, noConnections=True)
        shape, = c.listRelatives(path, shapes=True, noIntermediate=True, fullPath=True) or []
        if shape.rpartition('|')[0] != path or self._dag(shape).node() != self._dag(source).node():
            raise RuntimeError('Maya shape instance was not created / 未创建 Maya 形状实例')
        self._assign(shape, mesh, materials)

    def _check_created(self, nodes, records, rows, by_id):
        # Check actual memberships against the requested groups before taking
        # the UUID-chain snapshot used to verify the native save and reopen.
        self.instance_checks = self._instances(nodes)
        if len(self.instance_checks) != sum(map(len, rows)):
            raise RuntimeError('Unexpected Maya instance count / Maya 实例数量不符')
        for row in rows:
            expected = {records[uid][0] for uid in row}
            shape = nodes[row[0]][2]
            paths = self.om.MDagPath.getAllPathsTo(self._dag(shape).node())
            if {p.fullPathName().rpartition('|')[0] for p in paths} != expected:
                raise RuntimeError('Maya instance parents differ / Maya 实例父级不符')
            mesh = by_id[row[0]]['mesh']
            names = mesh.get('materials') or ['']
            groups = [self.shaders[n] if n else 'initialShadingGroup' for n in names]
            indices = mesh.get('material_indices') if mesh.get('materials') else None
            faces = [groups[i] for i in (indices or [0] * len(mesh['faces']))]
            for path in expected:
                self.instance_materials[path] = faces
        self.verify_instance_materials(nodes)

    def verify_instance_materials(self, nodes):
        for path, _, shape in nodes.values():
            if path not in self.instance_materials:
                continue
            expected = self.instance_materials[path]
            dag = self._dag(shape)
            shaders, indices = self.om.MFnMesh(dag).getConnectedShaders(dag.instanceNumber())
            groups = [self.om.MFnDependencyNode(sg).name() for sg in shaders]
            if len(indices) != len(expected) or any(
                    not 0 <= i < len(groups) or groups[i] != name for i, name in zip(indices, expected)):
                raise RuntimeError('Maya instance materials differ / Maya 实例面材质不符')

    def create(self, data):
        if 'meshEdits' in data:
            import mesh_patches
            mesh_patches.validate(data, patch=False)
        c = self.c
        fps = float(data['fps'])
        unit = _FPS.get(fps)
        if unit is None:
            for rate in (23.976, 29.97, 47.952, 59.94):
                if abs(fps - rate) < 0.0002:
                    fps = rate
                    break
            unit = f'{fps:g}fps'
        c.currentUnit(linear='cm', time=unit)
        c.playbackOptions(minTime=data['start'], maxTime=data['end'], animationStartTime=data['start'],
                          animationEndTime=data['end'])
        c.currentTime(data['start'])
        pending = list(data['nodes'])
        records = {}
        if not pending or len(set(n['id'] for n in pending)) != len(pending):
            raise ValueError('Missing or duplicate object IDs')
        by_id = {n['id']: n for n in pending}
        rows = data.get('meshInstances', [])
        membership, sources = {}, {}
        for i, row in enumerate(rows):
            if not isinstance(row, list) or len(row) < 2:
                raise ValueError('Invalid Maya instance group')
            for uid in row:
                if (uid in membership or uid not in by_id or by_id[uid]['type'] != 'MESH' or
                        by_id[uid]['mesh'] != by_id[row[0]]['mesh']):
                    raise ValueError('Invalid shared Maya mesh / 无效的共享网格')
                membership[uid] = i
        while pending:
            todo = []
            for node in pending:
                parent = node.get('parent')
                if parent is not None and parent not in records:
                    todo.append(node)
                    continue
                parent_path, parent_kind = records[parent] if parent is not None else (None, None)
                name = _safe_name(node['name'], 'AxisObject')
                opts = {'parent': parent_path} if parent_path else {}
                path = c.createNode('transform', name=name, skipSelect=True, **opts)
                path = c.ls(path, long=True)[0]
                _remember(c, path, node['name'])
                kind = node['type']
                records[node['id']] = path, kind
                if kind == 'MESH':
                    group = membership.get(node['id'])
                    if group is not None and group in sources:
                        self._instance_shape(sources[group], path, node['mesh'], data.get('materials', {}))
                    else:
                        shape = self._mesh(path, node['mesh'], data.get('materials', {}))
                        if group is not None:
                            sources[group] = shape
                elif kind in {'CAMERA', 'LIGHT'}:
                    shape_type = ('camera' if kind == 'CAMERA' else
                                  {v: k for k, v in _LIGHTS.items()}[node['light']['kind']])
                    shape = c.createNode(shape_type, parent=path, skipSelect=True)
                    self._attributes(shape, node, False)
                elif kind != 'EMPTY':
                    raise ValueError('Unsupported Maya scene object')
                self._transform(path, node, parent_kind)
            if len(pending) == len(todo):
                raise ValueError('Missing parent or cyclic hierarchy')
            pending = todo
        if rows or quick.has_groups(data):
            nodes = {uid: (path, kind, self._kind(path)[1]) for uid, (path, kind) in records.items()}
            if quick.has_groups(data):
                self.quick_checks = quick.write(self, nodes, data, patch=False)
            if rows:
                self._check_created(nodes, records, rows, by_id)

    def _editable(self, path):
        c = self.c
        if (self._dag(path).isInstanced() or c.referenceQuery(path, isNodeReferenced=True) or
                c.lockNode(path, query=True, lock=True)[0]):
            raise ValueError('Instanced, referenced or locked object / 实例、引用或锁定对象不支持回写')

    @staticmethod
    def _check_topology(fn, mesh):
        counts, ids = fn.getVertices()
        if (fn.numVertices != len(mesh['vertices']) or list(counts) != [len(f) for f in mesh['faces']] or
                list(ids) != [v for f in mesh['faces'] for v in f]):
            raise ValueError('Maya mesh topology changed / 网格拓扑已变化')

    def _shared_edits(self, data, nodes):
        if 'meshEdits' not in data:
            return {}
        import mesh_patches
        leaders = mesh_patches.validate(data, patch=True)
        c = self.c
        meshes = {row['id']: row['mesh'] for row in data['nodes'] if row['id'] in leaders}
        for group in data['meshEdits']:
            if (any(uid not in nodes or nodes[uid][1] != 'MESH' for uid in group) or
                    not self._shareable(nodes, group, meshes)):
                raise ValueError('Maya shared mesh owners or data differ / Maya 共享网格成员或数据不符')
            # Only an entire proven family may bypass the normal instanced-shape
            # rejection. Each transform still passes _editable independently.
            for uid in group:
                path, _, shape = nodes[uid]
                if (c.nodeType(path) != 'transform' or
                        c.listRelatives(path, shapes=True, fullPath=True) != [shape] or
                        c.referenceQuery(shape, isNodeReferenced=True) or c.lockNode(shape, query=True, lock=True)[0]):
                    raise ValueError('Protected Maya instance / Maya 实例形状受保护')
            shape = nodes[group[0]][2]
            dag = self._dag(shape)
            fn = self.om.MFnMesh(dag)
            if (not dag.isInstanced() or any(c.getAttr(shape + attr, lock=True) or
                    c.listConnections(shape + attr, source=True, destination=False)
                    for attr in ('.inMesh', '.pnts', '.uvSet'))):
                raise ValueError('Locked or driven Maya mesh / Maya 网格已锁定或受驱动')
            self._check_topology(fn, meshes[group[0]])
            key, = c.ls(shape, uuid=True)
            if key in self.shared_checks:
                raise ValueError('Ambiguous Maya shape UUID / Maya 形状身份不明确')
            self.shared_checks[key] = self._shader_assignment(dag)
        return leaders

    def patch(self, data):
        c = self.c
        paths, nodes = self._objects()
        if 'meshInstances' in data:
            raise ValueError('Maya patch cannot change mesh sharing')
        self.instance_checks = self._instances(nodes)
        pending = data['nodes']
        changed = pending or data.get('quickSets') or data.get('isolateSets') or data.get('faceBookmarks')
        if not changed or len({row['id'] for row in pending}) != len(pending):
            raise ValueError('Empty or duplicate Maya patch')
        leaders = self._shared_edits(data, nodes)
        # Validate all identities before any edit. Renames are deferred to the end.
        for node in pending:
            path, kind, shape = nodes[node['id']]
            parent = paths.get(path.rpartition('|')[0])
            if kind != node['type'] or ('parent' in node and node['parent'] != parent):
                raise ValueError('Maya identity or hierarchy changed / 节点身份或层级已变化')
            self._editable(path)
            changes = set(node['changes'])
            allowed = {'matrix', 'samples', 'name'}
            allowed.update({'MESH': {'vertices', 'uvs', 'materials'}, 'CAMERA': {'camera'},
                            'LIGHT': {'light'}}.get(kind, set()))
            if not changes or changes - allowed:
                raise ValueError('Unsupported Maya edit / 不支持此回写操作')
            if shape and changes - {'matrix', 'samples', 'name'}:
                if node['id'] not in leaders:
                    self._editable(shape)
                if len(c.listRelatives(path, shapes=True, noIntermediate=True) or []) > 1:
                    raise ValueError('Ambiguous shape target / 同一物体有多个形状')
        renames = []
        for node in pending:
            path, kind, shape = nodes[node['id']]
            changes = set(node['changes'])
            parent = paths.get(path.rpartition('|')[0])
            if changes.intersection({'matrix', 'samples'}):
                self._transform(path, node, nodes[parent][1] if parent else None, patch=True)
            write_mesh = leaders.get(node['id'], node['id']) == node['id']
            if write_mesh and changes.intersection({'vertices', 'uvs', 'materials'}):
                mesh = node['mesh']
                fn = self.om.MFnMesh(self._dag(shape))
                self._check_topology(fn, mesh)
                if changes.intersection({'vertices', 'uvs'}):
                    if c.getAttr(shape + '.inMesh', lock=True) or c.listConnections(
                            shape + '.inMesh', source=True, destination=False):
                        raise ValueError('Maya input history or deformation detected / 有建模历史或变形器，请新建导出')
                    if 'vertices' in changes:
                        fn.setPoints([self.om.MPoint(*self._point(v, 100.0, True)) for v in mesh['vertices']])
                        # The first point tweak can replace Maya's mesh data underneath this
                        # function set. Rebind before assigning UVs, or new IDs are ignored.
                        fn.syncObject()
                    expected_ids = self._uv(fn, mesh, True) if 'uvs' in changes else None
                    self.mesh_checks[c.ls(shape, uuid=True)[0]] = (mesh, expected_ids)
                if 'materials' in changes:
                    self._patch_materials(shape, mesh, data.get('materials', {}))
            if changes.intersection({'light', 'camera'}):
                self._attributes(shape, node, True)
            if 'name' in changes:
                renames.append((path, node['name']))
        if quick.has_groups(data):
            c.currentTime(math.floor(c.playbackOptions(query=True, minTime=True)))
            self.quick_checks = quick.write(self, nodes, data, patch=True)
        for path, name in sorted(renames, key=lambda pair: pair[0].count('|'), reverse=True):
            if ':' in path.rsplit('|', 1)[-1] or not _safe_name(name, ''):
                raise ValueError('Invalid Maya rename or namespace / 命名空间或名称不支持')
            uid, = c.ls(path, uuid=True)
            new_path = c.rename(path, name, ignoreShape=True)
            if new_path.rsplit('|', 1)[-1] != name:
                raise ValueError('Maya name collision / 名称冲突')
            # Keep the full DAG path when names in another branch match.
            renamed = path.rpartition('|')[0] + '|' + name
            if c.ls(renamed, uuid=True) != [uid]:
                raise ValueError('Maya rename target changed / 改名对象身份变化')
            _remember(c, renamed, name)
            if _name(c, renamed) != name:
                raise ValueError('Maya display name mismatch / 显示名称不符')
            self.rename_checks[uid] = name

    def verify_renames(self):
        for uid, expected in self.rename_checks.items():
            paths = self.c.ls(uid, long=True) or []
            if (len(paths) != 1 or paths[0].rsplit('|', 1)[-1] != expected or
                    _name(self.c, paths[0]) != expected):
                raise RuntimeError('Maya rename changed on reopen / 重开后对象名称不符')


# Native Save As regenerates these nodes from the *batch* session after kBeforeSave.
# Retain only the two standard, local and unconnected records. Never evaluate MEL.
_CONFIG = {'uiConfigurationScriptNode': 3, 'sceneConfigurationScriptNode': 6}


def _configuration(c, om):
    records = {}
    for name, kind in _CONFIG.items():
        if not c.objExists(name):
            continue
        node = om.MSelectionList().add(name).getDependNode(0)
        fn = om.MFnDependencyNode(node)
        if fn.typeName != 'script' or fn.isFromReferencedFile or fn.isLocked:
            raise ValueError('Protected Maya configuration / Maya 配置节点受保护')
        before, after, mode, lang = (fn.findPlug(attr, False)
                                     for attr in ('before', 'after', 'scriptType', 'sourceType'))
        if (any(plug.isConnected or plug.isLocked for plug in (before, after, mode, lang)) or
                mode.asInt() != kind):
            raise ValueError('Custom Maya configuration / Maya 配置已连接、锁定或类型不符')
        records[name] = (fn.uuid().asString(), before.asString(), after.asString(), lang.asInt())
    return records


def _verify_configuration(c, om, expected):
    current = _configuration(c, om)
    if any(current.get(name) != values for name, values in expected.items()):
        raise RuntimeError('Maya panel or timeline changed / Maya 面板或时间线配置不符')


def _write_patch(c, om, path, records):
    # A pre-save hook is too early and exportAll writes the full input path in
    # fileInfo. Observe just the loaded configuration plugs during this one save.
    _verify_configuration(c, om, records)
    handles = []
    restoring = False
    failed = False

    def preserve(message, plug, _other, data):
        nonlocal restoring, failed
        if restoring or failed or not message & om.MNodeMessage.kAttributeSet:
            return
        original, value = data
        try:
            if plug == original and plug.asString() != value:
                if plug.isConnected or plug.isLocked:
                    failed = True
                    return
                restoring = True
                plug.setString(value)
        except Exception:
            # Exceptions in Maya callbacks need not propagate to the file command.
            failed = True
        finally:
            restoring = False

    try:
        for name, (_, value, _, _) in records.items():
            node = om.MSelectionList().add(name).getDependNode(0)
            plug = om.MFnDependencyNode(node).findPlug('before', False)
            handles.append(om.MNodeMessage.addAttributeChangedCallback(node, preserve, (plug, value)))
        worker._write(c, None, path)
    finally:
        for handle in reversed(handles):
            om.MMessage.removeCallback(handle)
    if failed:
        raise RuntimeError('Could not keep Maya configuration / 无法保留 Maya 配置')
    _verify_configuration(c, om, records)


_REFERENCE_ERRORS = (RuntimeError, ValueError, TypeError, AttributeError, LookupError, OSError)


def _reference_entries(c, om):
    """One private record per reference node, even for repeated loads of one file."""
    try:
        nodes = sorted(set(c.ls(type='reference') or ()) - {'sharedReferenceNode'})
    except _REFERENCE_ERRORS:
        return [('', False, None)]
    entries = []
    seen = set()
    for node in nodes:
        active = False
        try:
            state = c.referenceQuery(node, isLoaded=True)
            if type(state) not in (bool, int) or state not in (0, 1):
                raise ValueError
            active = bool(state)
            resolved = c.referenceQuery(node, filename=True, withoutCopyNumber=True)
            raw = c.referenceQuery(node, filename=True, unresolvedName=True, withoutCopyNumber=True)
            # A Maya search result alone does not prove what a Save As in another
            # directory would load. Never expand variables or resolve a relative path.
            if (not isinstance(raw, str) or not isinstance(resolved, str) or not Path(raw).is_absolute()
                    or Path(raw) != Path(resolved) or '..' in Path(raw).parts):
                raise ValueError
            uid, = c.ls(node, uuid=True)
            if not uid or uid in seen:
                raise ValueError
            seen.add(uid)
            ref = om.MFnReference(om.MSelectionList().add(node).getDependNode(0))
            try:
                namespace = c.referenceQuery(node, namespace=True)
            except RuntimeError:
                if active:
                    raise
                # An unloaded reference may only expose its saved namespace via
                # file -q. Keep the copy number and prove the reverse mapping.
                copy = c.referenceQuery(node, filename=True)
                if not copy or c.file(copy, query=True, referenceNode=True) != node:
                    raise ValueError
                namespace = c.file(copy, query=True, namespace=True)
            if not namespace:
                raise ValueError
            parent = ref.parentReference()
            parent_id = None if parent.isNull() else om.MFnDependencyNode(parent).uuid().asString()
            # Query stored edits only. In particular, never load a deferred file
            # to ask which nodes it would introduce or to replay its edits.
            evidence = dict(node=node, uuid=uid, namespace=namespace, parent=parent_id, raw=raw,
                            edits=c.referenceQuery(node, editStrings=True) or [])
            if active:
                if c.referenceQuery(node, editStrings=True, failedEdits=True, successfulEdits=False):
                    raise ValueError
                evidence['members'] = sorted(c.referenceQuery(node, nodes=True, dagPath=True) or [])
                evidence['paths'] = sorted(path.fullPathName() for member in ref.nodes()
                                           if member.hasFn(om.MFn.kDagNode)
                                           for path in om.MDagPath.getAllPathsTo(member))
            entries.append((resolved, active, evidence))
        except _REFERENCE_ERRORS:
            # Keep an unverified record. A query failure must not erase a
            # dependency or start a search for a guessed replacement file.
            entries.append(('', active, None))
    return entries


def run(job):
    import native_references

    mode = job['mode']
    if mode not in {'CREATE', 'READ', 'PATCH'}:
        raise ValueError('Unknown Maya operation')
    source = worker._absolute(job['source']) if mode != 'CREATE' else None
    target = worker._absolute(job['target']) if mode != 'READ' else None
    payload = worker._absolute(job['payload'])
    for path in (source, target):
        if path and path.suffix.lower() not in worker._NATIVE_TYPES:
            raise ValueError('Maya requires .ma or .mb')
    output = target or payload
    if os.path.lexists(output):
        raise FileExistsError('Destination exists')
    if mode != 'READ':
        data = json.loads(payload.read_text(encoding='utf-8'))
        if data.get('version') != 1:
            raise ValueError('Unknown Maya transfer version')
    job_dir = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve().parent
    worker._isolate(Path(tempfile.mkdtemp(dir=job_dir, prefix='maya-')))
    import maya.standalone

    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as cmds
        import maya.api.OpenMaya as om

        if not cmds.about(batch=True) or Path(cmds.internalVar(userAppDir=True)).resolve() != Path(
                os.environ['MAYA_APP_DIR']).resolve():
            raise RuntimeError('Maya did not initialize an isolated batch session')
        with worker._input_path(source, job_dir) if source else nullcontext() as read_path:
            if source:
                worker._read(cmds, None, read_path)
                if mode == 'PATCH':
                    records = _configuration(cmds, om)
                worker._restore_time_range(cmds)
            else:
                cmds.file(new=True, force=True, executeScriptNodes=False)
            scene = _Scene(cmds, om, source.parent if source else payload.parent)
            stamp = native_references.collect('MAYA', _reference_entries(cmds, om)) if source else None
            stamp_fields = {'referenceStamp': stamp} if stamp else {}
            if mode == 'READ':
                version = job.get('faceBookmarksVersion', 0)
                if type(version) is not int or version not in (0, 1):
                    raise ValueError('Unsupported face bookmark version')
                obj = scene.read(face_bookmarks=version == 1)
                obj.update(stamp_fields)
                with payload.open('x', encoding='utf-8') as stream:
                    json.dump(obj, stream, allow_nan=False, ensure_ascii=False, separators=(',', ':'))
                return dict(objects=len(obj['nodes']), meshes=sum(n['type'] == 'MESH' for n in obj['nodes']),
                            warnings=[], **stamp_fields)
            if mode == 'PATCH':
                native_references.verify(data.get('referenceStamp'), stamp)
                if any('samples' in node['changes'] for node in data['nodes']):
                    fps = om.MTime(1, om.MTime.kSeconds).asUnits(om.MTime.uiUnit())
                    if not math.isclose(data['fps'], fps, rel_tol=1e-6):
                        raise ValueError('Animated edits require matching frame rates / 动画回写要求原始帧率')
                bookmarks = quick.component_bookmarks(scene, stage='SOURCE')
                scene.patch(data)
                bookmarks = quick.staged_component_bookmarks(scene, bookmarks, scene.quick_checks)
            else:
                scene.create(data)
            _, nodes = scene._objects()
            expected = {path: kind for path, kind, _ in nodes.values()}
            with worker._staged_path(target) as staged:
                if mode == 'PATCH':
                    _write_patch(cmds, om, staged, records)
                else:
                    worker._write(cmds, None, staged)
                worker._read(cmds, None, staged)
                if mode == 'PATCH':
                    _verify_configuration(cmds, om, records)
                    reopened = native_references.collect('MAYA', _reference_entries(cmds, om))
                    native_references.verify(data.get('referenceStamp'), reopened)
                _, nodes = scene._objects()
                if expected != {path: kind for path, kind, _ in nodes.values()}:
                    raise RuntimeError('Maya scene did not reopen correctly / Maya 场景重开后节点不符')
                if (mode == 'PATCH' or scene.instance_materials) and scene._instances(nodes) != scene.instance_checks:
                    raise RuntimeError('Maya instances changed after reopen / 重开后 Maya 实例关系已变')
                if scene.instance_materials:
                    scene.verify_instance_materials(nodes)
                scene.verify_meshes(nodes)
                scene.verify_renames()
                if scene.quick_checks:
                    cmds.currentTime(math.floor(cmds.playbackOptions(query=True, minTime=True)))
                    quick.verify(scene, nodes, scene.quick_checks)
                if mode == 'PATCH':
                    quick.verify_component_bookmarks(scene, bookmarks)
                cmds.file(new=True, force=True, executeScriptNodes=False)
                if os.path.lexists(target):
                    raise FileExistsError('Destination exists')
                staged.rename(target)
            return dict(objects=len(expected), meshes=list(expected.values()).count('MESH'),
                        warnings=sorted(scene.warnings), **stamp_fields)
    finally:
        maya.standalone.uninitialize()
