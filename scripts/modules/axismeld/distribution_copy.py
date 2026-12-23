# SPDX-License-Identifier: GPL-2.0-or-later
"""Static copies of a native AxisMeld instance distribution, at the viewport frame."""

from array import array
from math import isclose, isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty
from mathutils import Matrix

from . import instance_distribution as distribution
from . import menubar_runtime, set_management
from .cleanup_selection import _text
from .commands import PRESET_NAME
from .translations import iface


BAKE = 'mash.bake_instancer'
MESH = 'mash.mesh_from_points'
CLOUD = 'mash.point_cloud_from_points'
COMMANDS = (BAKE, MESH, CLOUD)
_LABELS = {
    BAKE: ('Bake Distribution to Mesh Objects', '分布实例转独立网格物体'),
    MESH: ('Distribution Points to Mesh Vertices', '分布点转网格顶点'),
    CLOUD: ('Distribution Points to Static Point Cloud', '分布点转静态点云'),
}
_SELECT = 'Select one visible local instance distribution in Object Mode'
_INSTANCE = 'Use Instances output with one local mesh source and the original distribution layout'
_BUDGET = 'Reduce the distribution to 128 instances or fewer and simplify the source mesh'
_FRAME = 'The distribution or frame changed. Reopen the command.'
_FAILED = 'Could not create the static distribution copy'
_ERRORS = (AttributeError, IndexError, KeyError, MemoryError, OverflowError, ReferenceError,
           RuntimeError, TypeError, ValueError)


def _size(mesh):
    return len(mesh.vertices), len(mesh.edges), len(mesh.loops), len(mesh.polygons)


def _budget(mesh, count):
    if not 1 <= count <= 128 or not mesh.vertices or sum(_size(mesh)[:3]) * count > 2_000_000:
        raise ValueError(_BUDGET)
    if sum(len(a.data) for a in mesh.attributes) * count > 6_000_000:
        raise ValueError(_BUDGET)


def _basis(matrix):
    return tuple(v for row in matrix for v in row)


def _state(ctx, key):
    from bl_ui.space_axismeld_layout import is_maya_panel

    obj, view, scene = ctx.active_object, ctx.space_data, ctx.scene
    prefs = ctx.preferences.edit
    if (key not in COMMANDS or ctx.area.type != 'VIEW_3D' or ctx.region.type != 'WINDOW' or
            ctx.area.spaces.active != view or ctx.window_manager.keyconfigs.active.name != PRESET_NAME or
            not is_maya_panel(ctx) or ctx.mode != 'OBJECT' or ctx.screen.is_animation_playing or
            ctx.window_manager.is_interface_locked or not prefs.use_global_undo or not prefs.undo_steps or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.instance_type != 'NONE' or
            obj != ctx.view_layer.objects.active or tuple(ctx.selected_objects) != (obj,) or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=view) or
            not all(set_management.writable(x) for x in (scene, obj, obj.data)) or
            len(obj.modifiers) != 1 or not obj.modifiers[0].show_viewport or
            not distribution.is_distribution(obj)):
        raise ValueError(_SELECT)
    if key == CLOUD and not view.show_object_viewport_pointcloud:
        raise ValueError('Enable point clouds in the source viewport')
    graph = ctx.view_layer.depsgraph
    if not graph or graph.mode != 'VIEWPORT' or graph.scene_eval.frame_current_final != scene.frame_current_final:
        raise ValueError(_FRAME)
    root = obj.evaluated_get(graph)
    if not root.is_evaluated or root.original != obj:
        raise ValueError(_FRAME)
    matrix = root.matrix_world.copy()
    if (not all(map(isfinite, _basis(matrix))) or not matrix.to_3x3().is_orthogonal_axis_vectors or
            not matrix.to_3x3().determinant()):
        raise ValueError('The distribution needs a finite transform without shear or zero scale')
    mod, ids = distribution.inputs(root)
    values = {k: getattr(mod.properties.inputs, uid).value for k, uid in ids.items()}
    proto = values.pop('source')
    count = values['rows'] * values['columns']
    if not (1 <= values['rows'] <= 64 and 1 <= values['columns'] <= 64):
        raise ValueError(_SELECT)
    original = proto.original if proto else None
    sample = None
    if key == BAKE:
        if (values['points_only'] or values['realize'] or not original or original == obj or
                original.type != 'MESH' or original.mode != 'OBJECT' or original.instance_type != 'NONE' or
                not set_management.writable(original) or not set_management.writable(original.data) or
                any(m.type == 'NODES' for m in original.modifiers) or
                scene.objects.get(original.name) != original):
            raise ValueError(_INSTANCE)
        sample = original.evaluated_get(graph)
        if not sample.is_evaluated or sample.original != original:
            raise ValueError(_INSTANCE)
        _budget(sample.data, count)
    stamp = (key, ctx.workspace.session_uid, ctx.view_layer.as_pointer(), view.as_pointer(),
             scene.session_uid, scene.frame_current_final, obj.session_uid, obj.name, obj.data.session_uid,
             obj.modifiers[0].as_pointer(), obj.modifiers[0].node_group.session_uid,
             _basis(matrix), tuple(values.items()), original.session_uid if original else 0,
             (original.name, original.data.session_uid, _size(sample.data)) if sample else ())
    return stamp, root, matrix, sample


def available(context, key):
    try:
        _state(context, key)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT


def target(context, key):
    try:
        return _state(context, key)[0]
    except _ERRORS:
        return None


def _geometry(mesh):
    # Read coordinates and topology only at invocation and confirmation, never while drawing menus.
    result = []
    for seq, field, code, width in ((mesh.vertices, 'co', 'f', 3), (mesh.edges, 'vertices', 'i', 2),
                                    (mesh.loops, 'vertex_index', 'i', 1),
                                    (mesh.polygons, 'loop_start', 'i', 1),
                                    (mesh.polygons, 'material_index', 'i', 1)):
        raw = array(code, [0]) * (width * len(seq))
        if raw:
            seq.foreach_get(field, raw)
        if code == 'f' and not all(map(isfinite, raw)):
            raise ValueError(_INSTANCE)
        result.append(raw.tobytes())
    return tuple(result)


def _transforms(root, points, sample):
    geometry = root.evaluated_geometry()
    cloud = geometry.instances_pointcloud()
    if cloud is None or len(cloud.points) != len(points):
        raise ValueError(_INSTANCE)
    references = geometry.instance_references()
    indices = cloud.attributes.get('.reference_index')
    transforms = cloud.attributes.get('instance_transform')
    if not transforms or len(transforms.data) != len(points):
        raise ValueError(_INSTANCE)
    used = {v.value for v in indices.data} if indices else {0} if len(references) == 1 else set()
    if len(used) != 1:
        raise ValueError(_INSTANCE)
    index = used.pop()
    if not 0 <= index < len(references):
        raise ValueError(_INSTANCE)
    ref = references[index]
    if not hasattr(ref, 'instance_references') or ref.instance_references():
        raise ValueError(_INSTANCE)
    mesh = ref.mesh
    if not mesh or _size(mesh) != _size(sample.data):
        raise ValueError(_INSTANCE)
    signature = _geometry(sample.data)
    if _geometry(mesh) != signature:
        raise ValueError(_INSTANCE)
    offsets = []
    for data, point in zip(transforms.data, points):
        transform = data.value.copy()
        expected = Matrix.Translation(point)
        if not all(isclose(a, b, abs_tol=1e-7, rel_tol=1e-6)
                   for a, b in zip(_basis(transform), _basis(expected))):
            raise ValueError(_INSTANCE)
        offsets.append(tuple(transform.translation))
    return tuple(offsets), signature


def _capture(ctx, key):
    stamp, root, matrix, sample = _state(ctx, key)
    points = distribution.positions(root)
    if sample:
        points, signature = _transforms(root, points, sample)
        stamp += (signature, points)
    return stamp, matrix, points, sample


class _Incomplete(RuntimeError):
    pass


def _publish(ctx, key, matrix, points, sample, render):
    objects, data = [], []
    owner = bpy.data.pointclouds if key == CLOUD else bpy.data.meshes
    name = ctx.active_object.name + (' Copy' if key == BAKE else ' Points')
    try:
        if key == BAKE:
            base = owner.new_from_object(sample, depsgraph=ctx.view_layer.depsgraph)
            data.append(base)
            _budget(base, len(points))
            if _size(base) != _size(sample.data) or base.shape_keys or base.animation_data:
                raise ValueError(_INSTANCE)
            for _ in range(1, len(points)):
                data.append(base.copy())
        else:
            item = owner.new(name)
            data.append(item)
            if key == MESH:
                item.from_pydata(points, [], [])
                item.update()
            else:
                item.resize(len(points))
                item.points.foreach_set('co', array('f', (v for point in points for v in point)))
        for i, item in enumerate(data):
            obj = bpy.data.objects.new(name, item)
            objects.append(obj)
            obj.hide_render = not render
            obj.matrix_world = matrix @ Matrix.Translation(points[i]) if key == BAKE else matrix
        for obj in objects:
            ctx.scene.collection.objects.link(obj)
    except _ERRORS:
        incomplete = False
        for obj in reversed(objects):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except _ERRORS:
                incomplete = True
        for item in reversed(data):
            try:
                if item.users == 0:
                    owner.remove(item)
                else:
                    incomplete = True
            except _ERRORS:
                incomplete = True
        if incomplete:
            raise _Incomplete
        raise


class OBJECT_OT_axismeld_distribution_copy(bpy.types.Operator):
    bl_idname = 'object.axismeld_distribution_copy'
    bl_label = 'Copy Distribution'
    bl_options = {'INTERNAL', 'UNDO'}

    command: EnumProperty(items=tuple((key, _LABELS[key][0], '') for key in COMMANDS),
                          options={'HIDDEN', 'SKIP_SAVE'})
    render_copy: BoolProperty(default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, _, points, sample = _capture(context, self.command)
            self._count = len(points)
            self._name = context.active_object.name
            self._prototype = sample.original.name if sample else ''
            self._frame = context.scene.frame_current_final
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILED))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=_text(context, *_LABELS[self.command]),
            confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._name, icon='MOD_NODES', translate=False)
        count, frame = self._count, self._frame
        if self.command == BAKE:
            layout.label(text=self._prototype, icon='MESH_DATA', translate=False)
            layout.label(text=_text(context, f'Frame {frame:g} · {count} separate mesh objects',
                                    f'第 {frame:g} 帧 · {count} 个独立网格物体'), translate=False)
            layout.label(text=_text(context, 'Static geometry. Material data remains shared.',
                                    '静态几何，沿用原材质数据。'), translate=False)
        else:
            layout.label(text=_text(context, f'Frame {frame:g} · {count} layout positions',
                                    f'第 {frame:g} 帧 · {count} 个分布点位'), translate=False)
            layout.label(text=_text(context, 'Layout inputs only. No faces or particle simulation.',
                                    '只取分布输入参数对应的点位，不带面或粒子模拟。'), translate=False)
        layout.label(text=_text(context, 'Keep the distribution. Add copies to the scene root.',
                                '保留分布，在场景根集合新增副本。'), icon='INFO', translate=False)
        layout.prop(self, 'render_copy', text=_text(context, 'Include Copies in Renders',
                                                   '副本参与渲染'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, matrix, points, sample = _capture(ctx, self.command)
                if stamp != self._stamp:
                    raise ValueError(_FRAME)
                _publish(ctx, self.command, matrix, points, sample, self.render_copy)
        except _Incomplete:
            self.report({'ERROR'}, _text(context, 'Incomplete cleanup. Undo this operation.',
                                         '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILED))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_distribution_copy('INVOKE_DEFAULT', True, command=key)


classes = (OBJECT_OT_axismeld_distribution_copy,)
