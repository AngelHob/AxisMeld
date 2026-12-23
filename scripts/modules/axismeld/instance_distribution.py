# SPDX-License-Identifier: GPL-2.0-or-later
"""A live, local-space mesh distribution built from native geometry nodes."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from . import menubar_runtime, set_management
from .cleanup_selection import _text
from .commands import PRESET_NAME
from .translations import iface


KEY = 'mash.create_network'
OPTIONS = KEY + '.options'
_MARK = '_axismeld_distribution'
_MAX = 64
_MIN_STEP, _MAX_STEP = 0.0001, 1000000.0
_BUDGET = 4000000
_SELECT = 'Select one visible local mesh without Geometry Nodes or instancing in Object Mode'
_RANGE = 'Use a nonempty mesh with finite bounds, no shear and nonzero scale'
_STALE = 'The distribution source changed. Reopen the command.'
_LIMIT = 'Reduce rows or columns, or keep instances instead of realizing them'
_FAILED = 'Could not create the instance distribution'
_ERRORS = (AttributeError, IndexError, KeyError, MemoryError, OverflowError, ReferenceError,
           RuntimeError, TypeError, ValueError)
_FIELDS = {
    'source': ('Source', 'NodeSocketObject'),
    'columns': ('Columns', 'NodeSocketInt'),
    'rows': ('Rows', 'NodeSocketInt'),
    'spacing_x': ('Spacing X', 'NodeSocketFloat'),
    'spacing_y': ('Spacing Y', 'NodeSocketFloat'),
    'realize': ('Realize Instances', 'NodeSocketBool'),
    'points_only': ('Points Only', 'NodeSocketBool'),
}


def inputs(obj):
    """Return (modifier, field -> socket identifier). Access via getattr(mod.properties.inputs, id).value."""
    try:
        matches = [m for m in obj.modifiers if m.type == 'NODES' and m.node_group and
                   m.node_group.get(_MARK) == 1]
        if len(matches) == 1:
            mod = matches[0]
            tree = mod.node_group
            sockets = {s.identifier: s.bl_socket_idname for s in tree.interface.items_tree
                       if s.item_type == 'SOCKET' and s.in_out == 'INPUT'}
            ids = {key: tree[_MARK + '_' + key] for key in _FIELDS}
            if len(set(ids.values())) == len(ids) and all(
                    sockets.get(uid) == _FIELDS[key][1] and
                    hasattr(getattr(mod.properties.inputs, uid), 'value') for key, uid in ids.items()):
                return mod, ids
    except _ERRORS:
        pass
    raise ValueError('Expected one compatible instance distribution modifier')


def is_distribution(obj):
    try:
        inputs(obj)
        return True
    except ValueError:
        return False


def _spacing(value):
    if not isfinite(value) or not _MIN_STEP * 0.999999 <= value <= _MAX_STEP:
        raise ValueError(_RANGE)
    return value


def positions(obj):
    """Local layout of this modifier's inputs, before downstream edits. Pass an evaluated object for animation."""
    mod, ids = inputs(obj)
    cols, rows, dx, dy = (getattr(mod.properties.inputs, ids[k]).value for k in
                          ('columns', 'rows', 'spacing_x', 'spacing_y'))
    if not (1 <= cols <= _MAX and 1 <= rows <= _MAX):
        raise ValueError(_LIMIT)
    _spacing(dx)
    _spacing(dy)
    return tuple(((x + 1) * dx, y * dy, 0.0) for y in range(rows) for x in range(cols))


def _capture(ctx, key):
    from bl_ui.space_axismeld_layout import is_maya_panel

    obj, view, scene = ctx.active_object, ctx.space_data, ctx.scene
    prefs = ctx.preferences.edit
    if (key not in {KEY, OPTIONS} or ctx.area.type != 'VIEW_3D' or ctx.region.type != 'WINDOW' or
            ctx.area.spaces.active != view or ctx.window_manager.keyconfigs.active.name != PRESET_NAME or
            not is_maya_panel(ctx) or ctx.mode != 'OBJECT' or ctx.screen.is_animation_playing or
            ctx.window_manager.is_interface_locked or not prefs.use_global_undo or not prefs.undo_steps or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or
            obj != ctx.view_layer.objects.active or tuple(ctx.selected_objects) != (obj,) or
            obj.hide_select or obj.instance_type != 'NONE' or obj.display_type == 'BOUNDS' or
            any(m.type == 'NODES' for m in obj.modifiers) or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=view) or
            not all(set_management.writable(item) for item in (scene, obj, obj.data))):
        raise ValueError(_SELECT)
    graph = ctx.view_layer.depsgraph
    if not graph or graph.mode != 'VIEWPORT' or graph.scene_eval.frame_current_final != scene.frame_current_final:
        raise ValueError(_STALE)
    evaluated = obj.evaluated_get(graph)
    if not evaluated.is_evaluated or evaluated.original != obj or not evaluated.data:
        raise ValueError(_STALE)
    mesh = evaluated.data
    size = len(mesh.vertices) + len(mesh.edges) + len(mesh.loops)
    matrix = evaluated.matrix_world.copy()
    transform = tuple(v for row in matrix for v in row)
    bounds = tuple(tuple(p) for p in evaluated.bound_box)
    if (not mesh.vertices or not all(isfinite(v) for v in transform) or
            not matrix.to_3x3().is_orthogonal_axis_vectors or not matrix.to_3x3().determinant() or
            not all(isfinite(v) for p in bounds for v in p)):
        raise ValueError(_RANGE)
    step = tuple(_spacing(max(0.01, (max(axis) - min(axis)) * 1.2)) for axis in tuple(zip(*bounds))[:2])
    stamp = (key, ctx.workspace.session_uid, ctx.view_layer.as_pointer(), view.as_pointer(),
             scene.session_uid, scene.frame_current_final, obj.session_uid, obj.data.session_uid,
             obj.name, transform, bounds, size)
    return stamp, matrix, step, size


def target(context, key=KEY):
    try:
        return _capture(context, key)[0]
    except _ERRORS:
        return None


def available(context, command=KEY):
    try:
        _capture(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT


def _build(tree):
    interface = tree.interface
    tree.is_modifier = True
    tree[_MARK] = 1
    for side in ('INPUT', 'OUTPUT'):
        interface.new_socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    ids = {}
    for key, (name, socket_type) in _FIELDS.items():
        socket = interface.new_socket(name=name, in_out='INPUT', socket_type=socket_type)
        ids[key] = tree[_MARK + '_' + key] = socket.identifier
        if key != 'source':
            socket.structure_type = 'SINGLE'
        if socket_type == 'NodeSocketInt':
            socket.min_value, socket.max_value = 1, _MAX
            socket.default_value = 5 if key == 'columns' else 1
        elif socket_type == 'NodeSocketFloat':
            socket.min_value, socket.max_value = _MIN_STEP, _MAX_STEP
            socket.default_value = 1.0
        elif key == 'realize':
            socket.description = 'Over the geometry budget, output stays instanced'
        elif key == 'points_only':
            socket.description = 'Output loose mesh vertices instead of instances or realized geometry'

    link = tree.links.new

    def node(kind, x, y):
        n = tree.nodes.new(kind)
        n.location = (x * 215, y)
        return n

    def math(op, a, b, x, y):
        n = node('ShaderNodeMath', x, y)
        n.operation = op
        link(a, n.inputs[0])
        if b is None:
            return n.outputs[0]
        if isinstance(b, (float, int)):
            n.inputs[1].default_value = b
        else:
            link(b, n.inputs[1])
        return n.outputs[0]

    group = node('NodeGroupInput', 0, 150).outputs
    cols = math('MINIMUM', math('MAXIMUM', group['Columns'], 1, 1, 650), _MAX, 2, 650)
    rows = math('MINIMUM', math('MAXIMUM', group['Rows'], 1, 1, 960), _MAX, 2, 960)
    count = math('MULTIPLY', cols, rows, 3, 960)
    index = node('GeometryNodeInputIndex', 2, 320).outputs[0]
    x = math('ADD', math('MODULO', index, cols, 3, 540), 1, 4, 540)
    y = math('FLOOR', math('DIVIDE', index, cols, 3, 220), None, 4, 220)
    position = node('ShaderNodeCombineXYZ', 6, 430)
    link(math('MULTIPLY', x, group['Spacing X'], 5, 540), position.inputs['X'])
    link(math('MULTIPLY', y, group['Spacing Y'], 5, 220), position.inputs['Y'])
    points = node('GeometryNodePoints', 7, 700)
    link(count, points.inputs['Count'])
    link(position.outputs[0], points.inputs['Position'])
    vertices = node('GeometryNodePointsToVertices', 10, 760)
    link(points.outputs[0], vertices.inputs['Points'])

    info = node('GeometryNodeObjectInfo', 1, -230)
    info.transform_space = 'ORIGINAL'
    info.inputs['As Instance'].default_value = False
    link(group['Source'], info.inputs['Object'])
    parts = node('GeometryNodeSeparateComponents', 2, -230)
    link(info.outputs['Geometry'], parts.inputs['Geometry'])
    mesh = parts.outputs['Mesh']
    instances = node('GeometryNodeInstanceOnPoints', 8, 390)
    link(points.outputs[0], instances.inputs['Points'])
    link(mesh, instances.inputs['Instance'])

    # Guard the live realization branch too, including later edits to the source.
    size = node('GeometryNodeAttributeDomainSize', 3, -310)
    size.component = 'MESH'
    link(mesh, size.inputs['Geometry'])
    total = math('ADD', size.outputs['Point Count'], size.outputs['Edge Count'], 4, -310)
    total = math('ADD', total, size.outputs['Face Corner Count'], 5, -310)
    cost = math('MULTIPLY', count, total, 6, -310)
    safe = math('LESS_THAN', cost, _BUDGET + 1, 7, -310)
    realize = node('GeometryNodeRealizeInstances', 9, 380)
    link(instances.outputs['Instances'], realize.inputs['Geometry'])
    link(math('MULTIPLY', safe, group['Realize Instances'], 8, -310), realize.inputs['Selection'])
    output = node('GeometryNodeSwitch', 11, 480)
    output.input_type = 'GEOMETRY'
    link(group['Points Only'], output.inputs['Switch'])
    link(realize.outputs['Geometry'], output.inputs['False'])
    link(vertices.outputs['Mesh'], output.inputs['True'])
    link(output.outputs[0], node('NodeGroupOutput', 12, 480).inputs[0])
    return ids


class _Incomplete(RuntimeError):
    pass


def _create(context, matrix, values):
    mesh = obj = tree = None
    try:
        name = values['source'].name + ' Distribution'
        tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
        ids = _build(tree)
        mesh = bpy.data.meshes.new(name)
        obj = bpy.data.objects.new(name, mesh)
        obj.matrix_world = matrix
        mod = obj.modifiers.new('Instance Distribution', 'NODES')
        mod.node_group = tree
        for key, value in values.items():
            prop = getattr(mod.properties.inputs, ids[key])
            prop.value = value
            if prop.value != value:
                raise ValueError(_FAILED)
        context.scene.collection.objects.link(obj)
        obj.update_tag()
    except _ERRORS:
        incomplete = False
        for owner, item in ((bpy.data.objects, obj), (bpy.data.meshes, mesh), (bpy.data.node_groups, tree)):
            if item is None:
                continue
            try:
                if item is obj:
                    owner.remove(item, do_unlink=True)
                elif item.users == 0:
                    owner.remove(item)
                else:
                    incomplete = True
            except _ERRORS:
                incomplete = True
        if incomplete:
            raise _Incomplete
        raise


class OBJECT_OT_axismeld_instance_distribution(bpy.types.Operator):
    bl_idname = 'object.axismeld_instance_distribution'
    bl_label = 'Create Instance Distribution'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    columns: IntProperty(min=1, max=_MAX, default=5, options={'SKIP_SAVE'})
    rows: IntProperty(min=1, max=_MAX, default=1, options={'SKIP_SAVE'})
    spacing_x: FloatProperty(subtype='DISTANCE', min=_MIN_STEP, max=_MAX_STEP, default=1.0,
                             precision=5, options={'SKIP_SAVE'})
    spacing_y: FloatProperty(subtype='DISTANCE', min=_MIN_STEP, max=_MAX_STEP, default=1.0,
                             precision=5, options={'SKIP_SAVE'})
    output: EnumProperty(items=(('INSTANCES', 'Instances', ''), ('MESH', 'Realized Mesh', ''),
                                ('POINTS', 'Mesh Vertices Only', '')),
                         default='INSTANCES', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, _, step, self._size = _capture(context, OPTIONS if self.show_options else KEY)
            self.spacing_x, self.spacing_y = step
            self.columns, self.rows, self.output = 5, 1, 'INSTANCES'
            self._name = context.active_object.name
        except _ERRORS:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=430, title=_text(context, self.bl_label, '创建实例分布'),
            confirm_text=_text(context, 'Create', '创建'), translate=False)

    def check(self, context):
        return True

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._name, icon='MESH_DATA', translate=False)
        layout.label(text=_text(context, 'Live mesh reference · Independent root · Local XY',
                                '实时引用网格 · 独立根物体 · 局部 XY 平面'), translate=False)
        if self.show_options:
            row = layout.row(align=True)
            row.prop(self, 'columns', text=_text(context, 'Columns', '列数'), translate=False)
            row.prop(self, 'rows', text=_text(context, 'Rows', '行数'), translate=False)
            row = layout.row(align=True)
            row.prop(self, 'spacing_x', text=_text(context, 'Spacing X', 'X 间距'), translate=False)
            row = row.row(align=True)
            row.enabled = self.rows > 1
            row.prop(self, 'spacing_y', text=_text(context, 'Spacing Y', 'Y 间距'), translate=False)
            layout.prop(self, 'output', text=_text(context, 'Output', '输出'), translate=False)
        else:
            layout.label(text=_text(context, f'5 instances along X · Spacing {self.spacing_x:g} BU',
                                    f'沿 X 轴分布 5 个实例 · 间距 {self.spacing_x:g} BU'), translate=False)
        layout.label(text=_text(context, 'First copy starts one X step away. Keep source selected.',
                                '首份沿 X 偏移一个间距，保留原件及其选择。'), translate=False)
        if self.output == 'MESH' and self.columns * self.rows * self._size > _BUDGET:
            layout.label(text=iface(_LIMIT), icon='ERROR', translate=False)
        else:
            layout.label(text=_text(context, 'Edit on the new modifier. Over budget, keep instances.',
                                    '可在新修改器中调整。超过实体化预算后保留实例。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, matrix, _, size = _capture(ctx, OPTIONS if self.show_options else KEY)
                if stamp != self._stamp:
                    raise ValueError(_STALE)
                if self.output == 'MESH' and self.columns * self.rows * size > _BUDGET:
                    raise ValueError(_LIMIT)
                _create(ctx, matrix, dict(source=ctx.active_object, columns=self.columns, rows=self.rows,
                                          spacing_x=_spacing(self.spacing_x), spacing_y=_spacing(self.spacing_y),
                                          realize=self.output == 'MESH', points_only=self.output == 'POINTS'))
        except _Incomplete:
            self.report({'ERROR'}, _text(context, 'Incomplete cleanup. Undo this operation.',
                                         '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILED))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_instance_distribution('INVOKE_DEFAULT', True, show_options=key == OPTIONS)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in (KEY, OPTIONS)}
classes = (OBJECT_OT_axismeld_instance_distribution,)
