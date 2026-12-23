# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep every cage face. Cut the evaluated copy before Catmull-Clark."""

from math import isfinite
from secrets import token_hex

import bmesh
import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty
from mathutils import Vector

from .make_hole_copy import _text

_PREFIX = 'AxisMeld.Holes.'


class _Issue(ValueError):
    pass


def _local(block):
    return block and block.is_editable and not block.library and not block.override_library


def _usable(context):
    obj = context.edit_object
    view = context.space_data
    return bool(context.mode == 'EDIT_MESH' and obj and obj == context.active_object and
                obj == context.view_layer.objects.active and len(context.objects_in_mode) == 1 and
                tuple(context.tool_settings.mesh_select_mode) == (False, False, True) and
                view and view.type == 'VIEW_3D' and not view.local_view and not view.use_local_collections and
                view.show_object_viewport_mesh and view.show_object_select_mesh and
                _local(context.scene) and _local(context.collection) and _local(obj) and _local(obj.data) and
                not obj.animation_data and not obj.data.animation_data and not obj.data.shape_keys and
                not obj.parent and not obj.constraints and not obj.is_instancer and not obj.hide_select and
                obj.visible_get(view_layer=context.view_layer, viewport=view) and obj.data.total_face_sel and
                (not obj.modifiers or (len(obj.modifiers) == 2 and obj.modifiers[0].type == 'NODES' and
                                       obj.modifiers[1].type == 'SUBSURF' and obj.data.users == 1)))


def _binding(obj):
    if not obj.modifiers:
        return None
    nodes, sub = obj.modifiers
    tree = nodes.node_group
    if (not _local(tree) or tree.users != 1 or tree.animation_data or len(obj.users_scene) != 1 or
            len(tree.nodes) != 4 or len(tree.links) != 3 or not nodes.show_viewport or not sub.show_viewport or
            nodes.show_in_editmode or sub.show_in_editmode or sub.subdivision_type != 'CATMULL_CLARK' or
            not 1 <= sub.levels <= 3 or len(tree.interface.items_tree) != 2):
        return None
    name = delete_mask_name(tree, _PREFIX)
    if not name:
        return None
    return name, tree.session_uid, nodes.persistent_uid, sub.persistent_uid, sub.levels


def delete_mask_name(tree, prefix):
    """Recognize one local, unedited four-node face mask, never by modifier name alone."""
    if (not _local(tree) or tree.users != 1 or tree.animation_data or len(tree.nodes) != 4 or
            len(tree.links) != 3 or len(tree.interface.items_tree) != 2):
        return None
    kinds = {n.bl_idname: n for n in tree.nodes}
    if (set(kinds) != {'NodeGroupInput', 'NodeGroupOutput', 'GeometryNodeInputNamedAttribute',
                       'GeometryNodeDeleteGeometry'} or any(n.mute for n in tree.nodes)):
        return None
    source = kinds['NodeGroupInput']
    output = kinds['NodeGroupOutput']
    attr = kinds['GeometryNodeInputNamedAttribute']
    cut = kinds['GeometryNodeDeleteGeometry']
    name = attr.inputs['Name'].default_value
    token = name.removeprefix(prefix)
    if (not name.startswith(prefix) or len(token) != 32 or set(token) - set('0123456789abcdef') or
            not output.is_active_output or cut.domain != 'FACE' or cut.mode != 'ALL' or
            attr.data_type != 'BOOLEAN' or not all(link.is_valid and not link.is_muted for link in tree.links)):
        return None
    links = {(link.from_socket, link.to_socket) for link in tree.links}
    if links != {(source.outputs[0], cut.inputs['Geometry']),
                 (attr.outputs['Attribute'], cut.inputs['Selection']),
                 (cut.outputs['Geometry'], output.inputs[0])}:
        return None
    return name


def _read(context):
    if not _usable(context):
        raise _Issue('Select faces on one unmodified mesh or a dedicated hole copy',
                     '请在单个无修改器网格或专用开洞副本上选择面')
    obj = context.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    if (len(bm.verts) > 65536 or len(bm.edges) > 131072 or len(bm.faces) > 65536 or
            abs(obj.matrix_world.to_3x3().determinant()) < 1e-12 or
            not all(isfinite(x) for row in obj.matrix_world for x in row)):
        raise _Issue('Invalid transform or oversized control cage', '变换无效或控制笼过大')
    binding = _binding(obj)
    mask = bm.faces.layers.bool.get(binding[0]) if binding else None
    if obj.modifiers and mask is None:
        raise _Issue('Only an intact, single-user hole copy can be updated',
                     '仅可更新结构完整的单用户开洞副本')
    if (any(v.hide or not v.is_manifold or not all(map(isfinite, v.co)) for v in bm.verts) or
            any(e.hide or not (e.is_boundary or e.is_contiguous) for e in bm.edges) or
            any(f.hide or not f.calc_area() > 0 for f in bm.faces)):
        raise _Issue('Use visible manifold geometry without loose or degenerate elements',
                     '需全部可见的流形网格，不能含松散或退化元素')
    indices = {v: i for i, v in enumerate(bm.verts)}
    coords = tuple(tuple(v.co) for v in bm.verts)
    faces = tuple(tuple(indices[v] for v in f.verts) for f in bm.faces)
    selected = tuple(f.select for f in bm.faces)
    old = tuple(bool(f[mask]) for f in bm.faces) if binding else (False,) * len(faces)
    stamp = (context.scene.session_uid, context.view_layer.as_pointer(), context.collection.session_uid,
             obj.session_uid, obj.data.session_uid, tuple(map(tuple, obj.matrix_world)), binding)
    return stamp, coords, faces, selected, old


def _guard(coords, faces, marks, level):
    if all(marks):
        raise _Issue('Keep at least one face', '至少保留一个面')
    if sum(map(len, faces)) * 4 ** (level - 1) > 750000:
        raise _Issue('Reduce the cage size or subdivision level', '请减小控制笼或降低细分级别')
    # Reject pinches where the retained incident faces form disconnected fans.
    kept = bmesh.new()
    try:
        verts = [kept.verts.new(p) for p in coords]
        for loop, hole in zip(faces, marks):
            if not hole:
                kept.faces.new([verts[i] for i in loop])
        if any(v.link_faces and not v.is_manifold for v in verts):
            raise _Issue('The remaining surface would have a pinched boundary',
                         '剩余曲面边界仅在顶点相连，请调整选择')
    finally:
        kept.free()


def _graph(tree, name):
    for direction in ('OUTPUT', 'INPUT'):
        tree.interface.new_socket(name='Geometry', in_out=direction, socket_type='NodeSocketGeometry')
    source = tree.nodes.new('NodeGroupInput')
    source.location = (-380, 100)
    attr = tree.nodes.new('GeometryNodeInputNamedAttribute')
    attr.location = (-380, -50)
    attr.data_type = 'BOOLEAN'
    attr.inputs['Name'].default_value = name
    cut = tree.nodes.new('GeometryNodeDeleteGeometry')
    cut.domain = 'FACE'
    cut.mode = 'ALL'
    out = tree.nodes.new('NodeGroupOutput')
    out.location = (240, 0)
    tree.links.new(source.outputs[0], cut.inputs['Geometry'])
    tree.links.new(attr.outputs['Attribute'], cut.inputs['Selection'])
    tree.links.new(cut.outputs['Geometry'], out.inputs[0])


def _create(context, coords, faces, marks, offset, level):
    label = _text(context, 'Subdivision Hole Copy', '细分开洞副本')
    key = _PREFIX + token_hex(16)
    tree = mesh = copy = None
    try:
        mesh = bpy.data.meshes.new(label)
        mesh.from_pydata(coords, [], faces)
        mesh.update()
        attr = mesh.attributes.new(key, 'BOOLEAN', 'FACE')
        attr.data.foreach_set('value', marks)
        if attr.name != key or tuple(item.value for item in attr.data) != marks:
            raise _Issue('Could not store the hole mask', '无法完整保存开洞面标记')
        copy = bpy.data.objects.new(label, mesh)
        copy.hide_render = True
        copy.matrix_world = context.edit_object.matrix_world.copy()
        copy.location.x += offset
        tree = bpy.data.node_groups.new(label, 'GeometryNodeTree')
        _graph(tree, key)
        nodes = copy.modifiers.new(label, 'NODES')
        nodes.show_in_editmode = False
        nodes.node_group = tree
        context.collection.objects.link(copy)
        context.view_layer.update()
        if (tuple(copy.users_scene) != (context.scene,) or
                not copy.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            raise _Issue('Use a visible collection exclusive to this scene',
                         '请选择仅供当前场景使用的可见集合')
        evaluated = copy.evaluated_get(context.evaluated_depsgraph_get())
        if len(evaluated.data.polygons) != len(faces) - sum(marks):
            raise _Issue('Hole evaluation failed', '开洞求值失败')
        sub = copy.modifiers.new('Catmull-Clark', 'SUBSURF')
        sub.subdivision_type = 'CATMULL_CLARK'
        sub.levels = sub.render_levels = level
        sub.show_in_editmode = False
        context.view_layer.update()
        if not _binding(copy):
            raise _Issue('Could not keep a reversible modifier stack', '无法建立可恢复的修改器结构')
    except Exception:
        if copy is not None:
            bpy.data.objects.remove(copy, do_unlink=True)
        if tree is not None and not tree.users:
            bpy.data.node_groups.remove(tree)
        if mesh is not None and not mesh.users:
            bpy.data.meshes.remove(mesh)
        raise


def _change(mesh, key, old, marks):
    bm = bmesh.from_edit_mesh(mesh)
    layer = bm.faces.layers.bool[key]
    edits = [(face, before, after) for face, before, after in zip(bm.faces, old, marks) if before != after]
    try:
        for face, _, after in edits:
            face[layer] = after
        if any(face[layer] != after for face, _, after in edits):
            raise _Issue('Hole mask update failed', '开洞标记更新失败')
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    except Exception:
        for face, before, _ in edits:
            face[layer] = before
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        raise


class MESH_OT_axismeld_subdiv_hole_copy(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_subdiv_hole_copy'
    bl_label = 'Subdivision Hole Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    remove: BoolProperty(default=False, options={'SKIP_SAVE'})
    level: IntProperty(default=2, min=1, max=3, options={'SKIP_SAVE'})
    offset: FloatProperty(default=0, subtype='DISTANCE', unit='LENGTH', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _usable(context)

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._start = _read(context)
        except _Issue as exc:
            self.report({'WARNING'}, _text(context, *exc.args))
            return {'CANCELLED'}
        stamp, coords, _, selected, old = self._start
        self._update = bool(stamp[-1])
        if self._update:
            self.remove = all(mark for pick, mark in zip(selected, old) if pick)
        else:
            world = context.edit_object.matrix_world
            xs = [(world @ Vector(p)).x for p in coords]
            self.offset = max(0.1, (max(xs) - min(xs)) * 1.1)
        title = (_text(context, 'Edit Subdivision Holes', '编辑细分洞') if self._update else
                 _text(context, 'Subdivision Hole Copy', '细分开洞副本'))
        return context.window_manager.invoke_props_dialog(self, title=title, width=450, translate=False)

    def draw(self, context):
        layout = self.layout
        if self._update:
            layout.prop(self, 'remove', text=_text(context, 'Restore selected faces instead of cutting',
                                                   '恢复所选面（关闭时开洞）'), translate=False)
            layout.label(text=_text(context, 'Return to Object Mode to see the result.',
                                     '回到物体模式查看结果。'), translate=False)
        else:
            layout.prop(self, 'level', text=_text(context, 'Subdivision Level', '细分级别'), translate=False)
            layout.prop(self, 'offset', text=_text(context, 'World X Offset', '世界 X 偏移'), translate=False)
            layout.label(text=_text(context, 'Geometry only. Original kept. Copy excluded from rendering.',
                                     '仅复制几何，保留原件，副本默认不渲染。'), translate=False)
            if not self.offset:
                layout.label(text=_text(context, 'Zero offset overlaps the source.', '零偏移会与原件重叠。'),
                             icon='INFO', translate=False)
            layout.label(text=_text(context, 'Edit faces on the copy and run again to restore.',
                                     '在副本上进入面编辑，再运行本命令可恢复。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            try:
                current = _read(ctx)
                if current != getattr(self, '_start', None) or not isfinite(self.offset):
                    raise _Issue('Inputs changed. Reopen the command', '输入已变化，请重新打开命令')
                stamp, coords, faces, selected, old = current
                binding = stamp[-1]
                marks = tuple(not self.remove if pick else mark for pick, mark in zip(selected, old))
                if marks == old:
                    raise _Issue('No matching faces to change', '没有需要更改的面')
                _guard(coords, faces, marks, binding[-1] if binding else self.level)
                if binding:
                    _change(ctx.edit_object.data, binding[0], old, marks)
                else:
                    _create(ctx, coords, faces, marks, self.offset, self.level)
                return {'FINISHED'}
            except _Issue as exc:
                self.report({'WARNING'}, _text(ctx, *exc.args))
            except (ValueError, TypeError, ArithmeticError, ReferenceError, RuntimeError, KeyError) as exc:
                self.report({'WARNING'}, str(exc))
        return {'CANCELLED'}
