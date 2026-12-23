# SPDX-License-Identifier: GPL-2.0-or-later
"""A non-rendering follower point constrained outside one evaluated capsule."""

from math import isfinite
from uuid import uuid4

import bmesh
import bpy
from bpy.props import FloatProperty, StringProperty

from . import context_view, layer_cleanup, menubar_runtime, muscle_capsule, set_management
from .cleanup_selection import _text
from .translations import iface


RIG = 'deform.rig_keepout'
CONNECT = 'deform.connect_keepout'
DISCONNECT = 'deform.disconnect_keepout'
_LABELS = {
    RIG: ('Create Keep-Out Follower Empty', '创建跟随空物体（防穿入点）'),
    CONNECT: ('Keep Point Outside One Capsule Proxy', '连接一个胶囊代理（点防穿入）'),
    DISCONNECT: ('Disconnect Capsule and Keep Following', '断开胶囊代理（保留跟随）'),
}
COMMANDS = frozenset(_LABELS)
_TAG = '_axismeld_keepout_v1'
_PICK = 'Select one visible local object to follow'
_PAIR = 'Select an unbound follower and one independent local capsule proxy'
_BOUND = 'Select one bound follower, optionally with its own capsule'
_BAD = 'Use a closed, convex capsule with independent, undriven inputs'
_STALE = 'The follower or capsule changed. Reopen the command.'
_ERRORS = (AttributeError, RuntimeError, ReferenceError, TypeError, KeyError, IndexError,
           ValueError, MemoryError, OverflowError)
_NODES = frozenset({
    'NodeGroupInput', 'NodeGroupOutput', 'ShaderNodeMath', 'ShaderNodeVectorMath',
    'GeometryNodeMeshUVSphere', 'ShaderNodeSeparateXYZ', 'GeometryNodeInputPosition',
    'GeometryNodeObjectInfo', 'ShaderNodeCombineXYZ', 'GeometryNodeSwitch',
    'GeometryNodeExtrudeMesh', 'FunctionNodeAlignRotationToVector', 'GeometryNodeTransform',
})


def _identity(obj):
    if not obj:
        return ()
    matrix = tuple(v for row in obj.matrix_world for v in row)
    if not all(map(isfinite, matrix)):
        raise ValueError(_STALE)
    return obj.session_uid, obj.name, matrix


def _surface(mesh, params):
    # R766 builds a small faceted capsule. Do not accept arbitrary replacement geometry.
    if not 4 <= len(mesh.vertices) <= 1024 or not 4 <= len(mesh.polygons) <= 1024:
        raise ValueError(_BAD)
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.normal_update()
        if (any(not edge.is_contiguous or not edge.is_manifold for edge in bm.edges) or
                any(not vert.is_manifold for vert in bm.verts)):
            raise ValueError(_BAD)
        coords = tuple(v.co.copy() for v in bm.verts)
        if not all(isfinite(x) for co in coords for x in co):
            raise ValueError(_BAD)
        epsilon = min(params.radius * 0.005, max(params.radius, params.length) * 2e-6)
        for face in bm.faces:
            normal = face.normal
            if normal.length_squared < 0.99:
                raise ValueError(_BAD)
            origin = face.verts[0].co
            if any(normal.dot(co - origin) > epsilon for co in coords):
                raise ValueError(_BAD)
        return tuple(map(tuple, coords)), tuple(tuple(p.vertices) for p in mesh.polygons)
    finally:
        bm.free()


def _independent(obj):
    return (set_management.writable(obj) and not obj.parent and not obj.constraints and
            not obj.animation_data and not obj.rigid_body and not obj.rigid_body_constraint and
            not obj.is_instancer and obj.mode == 'OBJECT')


def _proxy(ctx, obj, point, full):
    mod, ids = muscle_capsule.inputs(obj)
    tree = mod.node_group
    if (not _independent(obj) or not mod.show_viewport or not set_management.writable(tree) or
            tree.animation_data or obj.data.animation_data or obj.data.shape_keys or
            len(tree.nodes) > 48 or any(n.bl_idname not in _NODES for n in tree.nodes)):
        raise ValueError(_BAD)
    info = [n for n in tree.nodes if n.bl_idname == 'GeometryNodeObjectInfo']
    if len(info) != 1:
        raise ValueError(_BAD)
    socket = info[0].inputs['Object']
    if (len(socket.links) != 1 or socket.links[0].from_node.bl_idname != 'NodeGroupInput' or
            socket.links[0].from_socket.identifier != ids['endpoint'] or socket.default_value):
        raise ValueError(_BAD)
    params = muscle_capsule.parameters(obj)
    end = params.endpoint
    if end and (end == point or end.type != 'EMPTY' or not _independent(end) or
                ctx.scene.objects.get(end.name) != end):
        raise ValueError(_BAD)
    geometry = ()
    if full:
        evaluated = obj.evaluated_get(ctx.view_layer.depsgraph)
        if not evaluated.is_evaluated or evaluated.original != obj:
            raise ValueError(_STALE)
        geometry = _surface(evaluated.data, params)
    return (mod.as_pointer(), tree.session_uid, obj.data.session_uid, params.radius, params.length,
            _identity(end), geometry)


def _follower(point, bound):
    token = point.get(_TAG)
    reason = _BOUND if bound else _PAIR
    if (point.type != 'EMPTY' or not _independent(point) or not isinstance(token, str) or
            len(token) != 32 or len(point.constraints) != (2 if bound else 1)):
        raise ValueError(reason)
    follow = point.constraints[0]
    if (follow.type != 'COPY_LOCATION' or follow.name != 'Follow ' + token or
            not follow.target or follow.target == point or follow.subtarget or
            follow.owner_space != 'WORLD' or follow.target_space != 'WORLD' or
            follow.mute or follow.influence != 1.0 or follow.use_offset or
            not (follow.use_x and follow.use_y and follow.use_z) or
            follow.invert_x or follow.invert_y or follow.invert_z):
        raise ValueError(reason)
    return token, follow


def _scope(ctx, command, *, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    view = ctx.space_data
    if not view.show_object_viewport_empty or not view.show_object_select_empty:
        raise ValueError('Enable Empty display and selection first')
    chosen = tuple(ctx.selected_objects)
    reason = {RIG: _PICK, CONNECT: _PAIR, DISCONNECT: _BOUND}[command]
    if not 1 <= len(chosen) <= 2 or ctx.active_object not in chosen:
        raise ValueError(reason)
    visible = context_view.selectable(ctx)
    if any(o not in visible or not set_management.writable(o) or o.mode != 'OBJECT' or
           not o.visible_get(view_layer=ctx.view_layer, viewport=view) for o in chosen):
        raise ValueError(reason)
    stamp = (command, ctx.workspace.session_uid, ctx.scene.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final, ctx.active_object.session_uid,
             tuple(map(_identity, chosen)))
    if command == RIG:
        if len(chosen) != 1 or _TAG in chosen[0] or chosen[0].is_instancer:
            raise ValueError(reason)
        return stamp, (None, chosen[0], None)
    points = [o for o in chosen if _TAG in o]
    if len(points) != 1:
        raise ValueError(reason)
    point = points[0]
    token, follow = _follower(point, command == DISCONNECT)
    source = follow.target
    if full and layer_cleanup._shared(ctx, {point}):
        raise ValueError('The follower is shared across scenes or collection instances')
    other = next((o for o in chosen if o != point), None)
    stamp += (token, follow.as_pointer(), _identity(source))
    if command == CONNECT:
        if not other or other == source:
            raise ValueError(reason)
        return stamp + _proxy(ctx, other, point, full), (point, source, other)
    wrap = point.constraints[1]
    if (wrap.type != 'SHRINKWRAP' or wrap.name != 'Outside ' + token or
            wrap.shrinkwrap_type != 'NEAREST_SURFACE' or wrap.wrap_mode != 'OUTSIDE' or
            (other and other != wrap.target)):
        raise ValueError(reason)
    return stamp + (wrap.as_pointer(), _identity(wrap.target), wrap.distance,
                    wrap.influence, wrap.mute, wrap.use_track_normal), (point, source, wrap.target)


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _STALE


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


class _Incomplete(RuntimeError):
    pass


def _apply(ctx, command, items, distance):
    point, source, proxy = items
    if command == DISCONNECT:
        point.constraints.remove(point.constraints[1])
        return
    if command == RIG:
        point = bpy.data.objects.new('Keep-Out Point', None)
        try:
            token = uuid4().hex
            point[_TAG] = token
            point.hide_render = True
            point.show_in_front = True
            point.empty_display_type = 'PLAIN_AXES'
            point.empty_display_size = 0.25
            point.location = source.matrix_world.translation
            follow = point.constraints.new('COPY_LOCATION')
            follow.name = 'Follow ' + token
            follow.target = source
            follow.owner_space = follow.target_space = 'WORLD'
            ctx.scene.collection.objects.link(point)
            ctx.view_layer.update()
            if point not in context_view.selectable(ctx) or not follow.is_valid:
                raise ValueError(_PICK)
        except Exception:
            try:
                bpy.data.objects.remove(point, do_unlink=True)
            except _ERRORS:
                raise _Incomplete
            raise
        return
    wrap = point.constraints.new('SHRINKWRAP')
    try:
        wrap.name = 'Outside ' + point[_TAG]
        wrap.shrinkwrap_type = 'NEAREST_SURFACE'
        wrap.wrap_mode = 'OUTSIDE'
        wrap.distance = distance
        wrap.use_track_normal = False
        wrap.target = proxy
        ctx.view_layer.update()
        if not wrap.is_valid or wrap.target != proxy:
            raise ValueError(_BAD)
    except Exception:
        try:
            point.constraints.remove(wrap)
        except _ERRORS:
            raise _Incomplete
        raise


class OBJECT_OT_axismeld_muscle_keepout(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_keepout'
    bl_label = 'Capsule Keep-Out Point'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    distance: FloatProperty(name='Outside Distance', default=0.0, min=0.0, max=100000.0,
                            subtype='DISTANCE', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, items = _scope(context, self.command, full=True)
            self._names = tuple(o.name if o else '' for o in items)
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=445, title=_text(context, *_LABELS[self.command]), translate=False)

    def draw(self, context):
        layout = self.layout
        point, source, proxy = self._names
        for name, en, zh in ((source, 'Follow', '跟随来源'), (point, 'Point', '防穿入点'),
                             (proxy, 'Capsule', '胶囊代理')):
            if name:
                layout.label(text=_text(context, en, zh) + ' · ' + name, translate=False)
        if self.command == RIG:
            layout.label(text=_text(context, 'New empty follows the origin. Original hierarchy stays intact.',
                                    '新空物体跟随原点，保留原物体层级。'))
            layout.label(text=_text(context, 'Next select the empty and a capsule proxy to connect.',
                                    '随后选择空物体与胶囊代理进行连接。'))
        elif self.command == CONNECT:
            layout.prop(self, 'distance', text=_text(context, 'Gap in Capsule Space', '胶囊局部间距'))
            layout.label(text=_text(context, 'Only the follower point is pushed outside the proxy.',
                                    '仅将跟随点推出代理表面，原物体不移动。'))
            layout.label(text=_text(context, 'Keep the capsule closed and convex. No swept collision.',
                                    '胶囊须保持封闭且凸，不检测跨帧穿越。'), icon='INFO')
        else:
            layout.label(text=_text(context, 'Remove only the outside constraint. The point may jump.',
                                    '仅移除防穿入约束，跟随点可能跳回原点。'), icon='INFO')

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                stamp, items = _scope(bpy.context, self.command, full=True)
                if stamp != self._stamp or not isfinite(self.distance):
                    raise ValueError(_STALE)
                _apply(bpy.context, self.command, items, self.distance)
        except _Incomplete:
            self.report({'WARNING'}, _text(context, 'Cleanup incomplete. Undo this operation.',
                                           '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_keepout('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_keepout,)
