# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Sample evaluated distribution positions or realized mesh vertices to a new PC2."""

from array import array
from hashlib import blake2b
from math import isclose, isfinite
import os
import sys

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import distribution_copy as copies, instance_distribution as grid
from . import mesh_cache_create as pc2
from .context_history import _text


KEY = 'mash.cache_network'
COMMANDS = (KEY,)
_SELECT = 'Select one original local instance distribution with stable output in Object Mode'
_REALIZE = 'Use a fully realized mesh within the distribution budget and a point-order-preserving source'
_NODES = {
    'NodeGroupInput', 'NodeGroupOutput', 'ShaderNodeMath', 'ShaderNodeCombineXYZ',
    'GeometryNodeInputIndex', 'GeometryNodePoints', 'GeometryNodePointsToVertices',
    'GeometryNodeObjectInfo', 'GeometryNodeSeparateComponents', 'GeometryNodeInstanceOnPoints',
    'GeometryNodeAttributeDomainSize', 'GeometryNodeRealizeInstances', 'GeometryNodeSwitch',
}


def _state(context, key):
    if key != KEY or sys.byteorder != 'little' or array('f').itemsize != 4:
        raise ValueError(_SELECT)
    state, root, _, _ = copies._state(context, copies.MESH)
    obj = context.active_object
    tree = obj.modifiers[0].node_group
    if (obj.data.vertices or obj.hide_select or pc2.context_view.camera_hidden(context, obj) or
            not grid.set_management.writable(tree) or tree.animation_data or
            any(n.bl_idname not in _NODES or n.mute for n in tree.nodes)):
        raise ValueError(_SELECT)
    mod, ids = grid.inputs(root)
    values = {k: getattr(mod.properties.inputs, uid).value for k, uid in ids.items()}
    rows, cols = values['rows'], values['columns']
    proto = values['source']
    proto = proto.original if proto else None
    if (not proto or proto == obj or proto.type != 'MESH' or proto.mode != 'OBJECT' or
            proto.instance_type != 'NONE' or context.scene.objects.get(proto.name) != proto or
            not all(grid.set_management.writable(i) for i in (proto, proto.data))):
        raise ValueError(_SELECT)
    mode = 'POINTS' if values['points_only'] else 'MESH' if values['realize'] else 'INSTANCES'
    if mode == 'MESH':
        if any(m.type not in pc2._DEFORM for m in proto.modifiers):
            raise ValueError(_REALIZE)
        expected = tuple(n * rows * cols for n in copies._size(proto.data))
        if not expected[0] or sum(expected[:3]) > grid._BUDGET or copies._size(root.data) != expected:
            raise ValueError(_REALIZE)
    elif mode == 'POINTS':
        if copies._size(root.data) != (rows * cols, 0, 0, 0):
            raise ValueError(_SELECT)
    elif root.data.vertices:
        raise ValueError(_SELECT)
    source = pc2._source(context, KEY, obj, None) + (
        context.view_layer.as_pointer(), pc2.layer._id(tree), pc2.layer._id(proto),
        pc2.layer._id(proto.data), tuple((m.persistent_uid, m.type) for m in proto.modifiers),
        rows, cols, mode)
    return source, state, root


def available(context, key=KEY):
    if pc2._ACTIVE is not None:
        return False, 'PC2 sampling is already running'
    try:
        _state(context, key)
        return True, ''
    except grid._ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT


def target(context, key=KEY):
    try:
        return _state(context, key)[:2]
    except grid._ERRORS:
        return None


def _sample(root, mode, coords):
    if mode == 'MESH':
        topology = pc2._topology(root.data)
        if len(coords) != 3 * topology[0]:
            raise ValueError(pc2._STALE)
        root.data.vertices.foreach_get('co', coords)
    else:
        expected = grid.positions(root)
        topology = (len(expected), mode)
        if len(coords) != 3 * len(expected):
            raise ValueError(pc2._STALE)
        if mode == 'POINTS':
            root.data.vertices.foreach_get('co', coords)
        else:
            # Keep the owning GeometrySet alive as long as its instance attributes.
            geometry = root.evaluated_geometry()
            cloud = geometry.instances_pointcloud()
            transforms = cloud.attributes.get('instance_transform') if cloud is not None else None
            if not transforms or len(transforms.data) != len(expected):
                raise ValueError(pc2._STALE)
            for i, entry in enumerate(transforms.data):
                x, y, z = entry.value.translation
                coords[3*i], coords[3*i+1], coords[3*i+2] = x, y, z
        if any(not isclose(coords[3*i+j], value, abs_tol=1e-7, rel_tol=1e-6)
               for i, point in enumerate(expected) for j, value in enumerate(point)):
            raise ValueError(pc2._STALE)
    if not all(map(isfinite, coords)):
        raise ValueError(pc2._STALE)
    return topology


def _capture(context):
    pc2._handlers()
    scene, obj = context.scene, context.active_object
    if (scene.rigidbody_world or any(marker.camera for marker in scene.timeline_markers) or
            any(o.particle_systems or (o != obj and any(m.type in pc2._CACHES for m in o.modifiers)) or
                any(c.type == 'TRANSFORM_CACHE' for c in o.constraints) for o in scene.objects)):
        raise ValueError(pc2._UNSAFE)
    if (obj not in pc2.context_view.selectable(context) or tuple(obj.users_scene) != (scene,) or
            pc2.layer._shared(context, {obj})):
        raise ValueError(pc2._SELECT)
    context.evaluated_depsgraph_get()
    source, state, root = _state(context, KEY)
    rows, cols, mode = source[-3:]
    count = len(root.data.vertices) if mode == 'MESH' else rows * cols
    coords = array('f', [0.0]) * (3 * count)
    topology = _sample(root, mode, coords)
    return source, pc2._time(scene), topology, state, blake2b(coords, digest_size=24).digest()


class OBJECT_OT_axismeld_distribution_file(bpy.types.Operator):
    bl_idname = 'object.axismeld_distribution_file'
    bl_label = 'Choose New Distribution PC2'
    bl_options = {'INTERNAL'}

    filepath: StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default='*.pc2', options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    relative_path: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            if pc2._ACTIVE is not None:
                return {'CANCELLED'}
            self._stamp = _capture(context)
            self.filepath = ''
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            return pc2._fail(self, context, exc)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        if not stamp or pc2._ACTIVE is not None:
            return {'CANCELLED'}
        self._stamp = None
        try:
            source = pc2.menubar_runtime._from_token(context, stamp[0][1], True)
            if not source:
                raise ValueError(pc2._STALE)
            with pc2.menubar_runtime._override(source):
                if _capture(bpy.context) != stamp:
                    raise ValueError(pc2._STALE)
                path = pc2._path(self.filepath, True)
                return pc2._dispatch(bpy.ops.object.axismeld_distribution_review, (stamp, path))
        except Exception as exc:
            return pc2._fail(self, context, exc)


class OBJECT_OT_axismeld_distribution_review(bpy.types.Operator):
    bl_idname = 'object.axismeld_distribution_review'
    bl_label = 'Cache Distribution to PC2'
    bl_options = {'INTERNAL'}
    # Display the existing editable PC2 range, file budget and consent controls.
    _create = True
    _command = pc2.CREATE + '.options'

    start: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'}, update=pc2._unconfirm)
    end: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'}, update=pc2._unconfirm)
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    unsaved_ok: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        payload = pc2._receive()
        if not payload or len(payload) != 2 or payload[0][0][0] != KEY:
            return {'CANCELLED'}
        self._stamp, self._path = payload
        self.start, self.end = pc2._range(context.scene)
        self.confirmed = self.unsaved_ok = False
        self._unsaved = not bpy.data.is_saved or bpy.data.is_dirty
        return context.window_manager.invoke_props_dialog(
            self, width=620, title=_text(context, 'Cache Distribution to PC2', '分布缓存到 PC2'),
            translate=False)

    def draw(self, context):
        if self._stamp[0][-1] == 'MESH':
            line = _text(context, 'Realized mesh vertices. Reuse only with matching vertex order.',
                         '实化网格顶点。仅用于顶点顺序相同的网格。')
        else:
            line = _text(context, 'Point positions only. Reuse on a matching Distribution Points mesh.',
                         '仅分布点位置。可用于对应顺序的“分布点转网格顶点”副本。')
        self.layout.label(text=line, icon='INFO', translate=False)
        self.layout.label(text=_text(context, 'No rotation or scale channels. PC2 cannot rebuild the network.',
                                     '不含旋转、缩放通道。PC2 无法还原原网络。'), translate=False)
        pc2._Review.draw(self, context)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        if (not stamp or not self.confirmed or pc2._ACTIVE is not None or
                ((self._unsaved or not bpy.data.is_saved or bpy.data.is_dirty) and not self.unsaved_ok)):
            return {'CANCELLED'}
        self._stamp = None
        try:
            source = pc2.menubar_runtime._from_token(context, stamp[0][1], True)
            if not source:
                raise ValueError(pc2._STALE)
            with pc2.menubar_runtime._override(source):
                if _capture(bpy.context) != stamp:
                    raise ValueError(pc2._STALE)
                if self.start > self.end or pc2._size(stamp, self.start, self.end) > pc2._LIMIT:
                    raise ValueError
                path = pc2._path(self._path, True)
                return pc2._dispatch(bpy.ops.object.axismeld_distribution_sample,
                                     (stamp, path, self.start, self.end))
        except Exception as exc:
            return pc2._fail(self, context, exc)


class OBJECT_OT_axismeld_distribution_sample(bpy.types.Operator):
    bl_idname = 'object.axismeld_distribution_sample'
    bl_label = 'Write Distribution PC2'
    bl_options = {'INTERNAL', 'BLOCKING'}

    # Share the PC2 writer's single session, timer, progress, frame ownership and cleanup.
    invoke = pc2.OBJECT_OT_axismeld_pc2_sample.invoke
    modal = pc2.OBJECT_OT_axismeld_pc2_sample.modal
    cancel = pc2.OBJECT_OT_axismeld_pc2_sample.cancel
    _restore = pc2.OBJECT_OT_axismeld_pc2_sample._restore

    def _step(self, context):
        source, _, topology = self._stamp[:3]
        scene = context.scene
        pc2._handlers()
        if pc2._time(scene) != self._owned_time or _state(context, KEY)[0] != source:
            raise ValueError(pc2._STALE)
        if self._owned_time != (self._next, 0.0):
            self._owned_time = (self._next, 0.0)
            scene.frame_set(self._next)
        context.evaluated_depsgraph_get()
        current, _, root = _state(context, KEY)
        if (current != source or pc2._time(scene) != self._owned_time or
                _sample(root, source[-1], self._coords) != topology):
            raise ValueError(pc2._STALE)
        del root
        self._stream.write(self._coords)
        self._next += 1
        context.window_manager.progress_update(self._next - self._first)
        if self._next <= self._end:
            return False
        self._restore()
        if _capture(context) != self._stamp:
            raise ValueError(pc2._STALE)
        self._stream.flush()
        os.fsync(self._stream.fileno())
        self._stream.close()
        path = pc2._path(self._path, True)
        info = pc2.shelf_config._plain_stat(self._tmp)
        if (not os.path.samestat(info, self._file_id) or
                info.st_size != pc2._size(self._stamp, self._first, self._end)):
            raise ValueError
        if os.name == 'nt':
            os.rename(self._tmp, path)
            self._tmp = None
        else:
            os.link(self._tmp, path)
        return True


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_distribution_file('INVOKE_DEFAULT', False)


classes = (OBJECT_OT_axismeld_distribution_file, OBJECT_OT_axismeld_distribution_review,
           OBJECT_OT_axismeld_distribution_sample)
