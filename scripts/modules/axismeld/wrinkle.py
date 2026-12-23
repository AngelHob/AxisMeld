# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create an independent mesh with a live, curve-driven fold profile."""

from hashlib import sha256
from math import isfinite, pi

import bpy
from bpy.props import BoolProperty, FloatProperty

from . import context_view, menubar_runtime, set_management, shape_bake, wire_rest
from .cleanup_selection import _text
from .commands import PRESET_NAME

KEY = 'deform.wrinkle'
OPTIONS = KEY + '.options'
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError,
           ValueError, OverflowError, MemoryError)


def _inputs(ctx):
    from bl_ui.space_axismeld_layout import is_maya_panel

    view = ctx.space_data
    prefs = ctx.preferences.edit
    if (ctx.mode != 'OBJECT' or view.type != 'VIEW_3D' or ctx.region.type != 'WINDOW' or
            ctx.area.spaces.active != view or not is_maya_panel(ctx) or
            ctx.window_manager.keyconfigs.active.name != PRESET_NAME or
            ctx.screen.is_animation_playing or ctx.window_manager.is_interface_locked or
            not prefs.use_global_undo or not prefs.undo_steps or not set_management.writable(ctx.scene) or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or not view.show_object_viewport_curve or
            not view.show_object_select_curve):
        return None
    selected = tuple(ctx.selected_objects)
    if (len(selected) != 2 or {ob.type for ob in selected} != {'MESH', 'CURVE'} or
            ctx.active_object not in selected or ctx.active_object != ctx.view_layer.objects.active):
        return None
    for ob in selected:
        if (ob.is_evaluated or ob.hide_select or ob.display_type == 'BOUNDS' or ob.modifiers or
                not wire_rest._static(ob) or ob.data.users != 1 or ob.data.asset_data or
                not ob.visible_get(view_layer=ctx.view_layer, viewport=view) or
                context_view.camera_hidden(ctx, ob) or
                not ob.matrix_world.to_3x3().is_orthogonal_axis_vectors or
                abs(ob.matrix_world.to_3x3().determinant()) < 1e-9 or
                not all(isfinite(x) for row in ob.matrix_world for x in row)):
            return None
    base, guide = selected if selected[0].type == 'MESH' else selected[::-1]
    mesh, curve = base.data, guide.data
    if (not mesh.polygons or mesh.is_editmode or mesh.has_custom_normals or
            len(mesh.vertices) > 500000 or len(mesh.loops) + len(mesh.edges) > 4000000 or
            any(slot.link != 'DATA' for slot in base.material_slots) or
            any(a.name.startswith(('.axm_', '.hide_')) for a in mesh.attributes) or
            any(k.startswith(('_axismeld_', '.axm_')) for k in mesh.keys()) or
            len(curve.splines) != 1 or curve.dimensions != '3D' or curve.bevel_object or
            curve.bevel_depth or curve.extrude or curve.offset or curve.taper_object):
        return None
    spline = curve.splines[0]
    points = spline.bezier_points if spline.type == 'BEZIER' else spline.points
    if (spline.hide or spline.use_cyclic_u or not 2 <= len(points) <= 1024 or
            (spline.type == 'NURBS' and not 2 <= spline.order_u <= len(points))):
        return None
    return base, guide


def _reason(context):
    return _text(context, 'Select one static mesh and one open 3D curve without thickness or modifiers',
                 '请选择一个静态网格和一条无厚度的开放三维曲线，两者均不带修改器')


def available(context, command=KEY):
    try:
        if command in {KEY, OPTIONS} and _inputs(context):
            return True, ''
    except _ERRORS:
        pass
    return False, _reason(context)


def _capture(ctx):
    import numpy as np

    pair = _inputs(ctx)
    if not pair or any(ob.users_scene != (ctx.scene,) for ob in pair):
        raise ValueError
    base, guide = pair
    spline = guide.data.splines[0]
    if spline.type == 'BEZIER':
        points = tuple((*p.co, *p.handle_left, *p.handle_right)
                       for p in spline.bezier_points if not p.hide)
        if len(points) != len(spline.bezier_points):
            raise ValueError
    else:
        points = tuple(tuple(p.co) for p in spline.points if not p.hide)
        if len(points) != len(spline.points) or (spline.type == 'NURBS' and any(p[3] <= 0 for p in points)):
            raise ValueError
    coords = shape_bake._array(base.data.vertices, 'co', 3, 'float32')
    size = float(np.ptp(coords, axis=0).max())
    if (not np.isfinite(coords).all() or not np.isfinite(points).all() or
            not 1e-5 <= size <= 1e6 or not np.ptp(np.asarray(points)[:, :3], axis=0).any()):
        raise ValueError
    stamp = (ctx.scene.session_uid, ctx.view_layer.as_pointer(), ctx.workspace.session_uid,
             ctx.space_data.as_pointer(), ctx.scene.frame_current_final, ctx.active_object.session_uid,
             tuple((ob.session_uid, ob.data.session_uid, ob.name, tuple(map(tuple, ob.matrix_world)))
                   for ob in pair), shape_bake._topology(base.data), sha256(coords).digest(),
             spline.type, spline.order_u, spline.use_endpoint_u, spline.use_bezier_u,
             spline.resolution_u, guide.data.resolution_u, points)
    return stamp, base, guide, size, coords


def _build(tree, guide, size, width, depth):
    tree.is_modifier = True
    socket = tree.interface.new_socket
    for side in ('INPUT', 'OUTPUT'):
        socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    for name, value, minimum, maximum in (('Half Width', width, size * 1e-5, size),
                                           ('Depth', depth, -size, size),
                                           ('Display Offset X', size * 1.2, -size * 10, size * 10)):
        field = socket(name=name, in_out='INPUT', socket_type='NodeSocketFloat')
        field.structure_type = 'SINGLE'
        field.min_value, field.max_value = minimum, maximum
        field.default_value = value

    def node(kind, x, y, **props):
        n = tree.nodes.new(kind)
        n.location = (210 * x, y)
        for key, value in props.items():
            setattr(n, key, value)
        return n

    link = tree.links.new

    def math(op, x, y, a, b=None):
        n = node('ShaderNodeMath', x, y, operation=op)
        link(a, n.inputs[0])
        if isinstance(b, (int, float)):
            n.inputs[1].default_value = b
        elif b is not None:
            link(b, n.inputs[1])
        return n.outputs[0]

    fields = node('NodeGroupInput', 0, 450).outputs
    info = node('GeometryNodeObjectInfo', 0, -40, transform_space='RELATIVE')
    info.inputs['Object'].default_value = guide
    info.inputs['As Instance'].default_value = False
    edges = node('GeometryNodeCurveToMesh', 1, -40)
    link(info.outputs['Geometry'], edges.inputs['Curve'])
    near = node('GeometryNodeProximity', 2, -40, target_element='EDGES')
    link(edges.outputs['Mesh'], near.inputs[0])
    ratio = math('DIVIDE', 3, -40, near.outputs['Distance'], fields['Half Width'])
    angle = math('MULTIPLY', 5, -40, math('MINIMUM', 4, -40, ratio, 1), pi)
    envelope = math('ADD', 7, -40, math('COSINE', 6, -40, angle), 1)
    wave = math('COSINE', 7, -300, math('MULTIPLY', 6, -300, angle, 2))
    shape = math('MULTIPLY', 8, -40, envelope, wave)
    strength = math('MULTIPLY', 8, 220, fields['Depth'], -0.5)
    amount = math('MULTIPLY', 9, -40, shape, strength)
    normal = node('GeometryNodeInputNormal', 9, 210)
    offset = node('ShaderNodeVectorMath', 10, 210, operation='SCALE')
    link(normal.outputs['Normal'], offset.inputs[0])
    link(amount, offset.inputs['Scale'])
    fold = node('GeometryNodeSetPosition', 11, 450)
    link(fields['Geometry'], fold.inputs['Geometry'])
    link(near.outputs['Is Valid'], fold.inputs['Selection'])
    link(offset.outputs[0], fold.inputs['Offset'])
    # Display translation must follow the field evaluation in the unshifted mesh space.
    move = node('ShaderNodeCombineXYZ', 11, 160)
    link(fields['Display Offset X'], move.inputs['X'])
    display = node('GeometryNodeSetPosition', 12, 450)
    link(fold.outputs['Geometry'], display.inputs['Geometry'])
    link(move.outputs[0], display.inputs['Offset'])
    link(display.outputs['Geometry'], node('NodeGroupOutput', 13, 450).inputs['Geometry'])


class _Incomplete(RuntimeError):
    pass


class _NoEffect(RuntimeError):
    pass


def _create(ctx, base, guide, size, coords, width, depth):
    import numpy as np

    name = base.name + ' Wrinkle'
    mesh = result = tree = None
    try:
        tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
        _build(tree, guide, size, width, depth)
        mesh = base.data.copy()
        result = bpy.data.objects.new(name, mesh)
        result.matrix_world = base.matrix_world.copy()
        result.hide_render = True
        mod = result.modifiers.new('Curve Wrinkle', 'NODES')
        mod.node_group = tree
        ctx.scene.collection.objects.link(result)
        result.update_tag()
        ctx.view_layer.update()
        evaluated = result.evaluated_get(ctx.evaluated_depsgraph_get())
        if (not evaluated.is_evaluated or evaluated.original != result or
                not result.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or
                context_view.camera_hidden(ctx, result) or
                shape_bake._topology(mesh) != shape_bake._topology(evaluated.data)):
            raise ValueError
        moved = shape_bake._array(evaluated.data.vertices, 'co', 3, 'float32')
        coords[:, 0] += np.float32(size * 1.2)
        delta = float(np.abs(moved - coords).max())
        if not isfinite(delta) or delta > abs(depth) * 1.01 + size * 1e-6:
            raise ValueError
        if delta <= size * 1e-6:
            raise _NoEffect
    except Exception:
        incomplete = False
        for owner, item in ((bpy.data.objects, result), (bpy.data.meshes, mesh), (bpy.data.node_groups, tree)):
            if item is None:
                continue
            try:
                if item is result:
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


class OBJECT_OT_axismeld_wrinkle(bpy.types.Operator):
    bl_idname = 'object.axismeld_wrinkle'
    bl_label = 'Create Wrinkle Copy Along Curve'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    half_width: FloatProperty(min=0.0, precision=6, options={'SKIP_SAVE'})
    depth: FloatProperty(precision=6, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, base, guide, size, _ = _capture(context)
            self._names = base.name, guide.name
            self.half_width, self.depth = size * 0.1, size * 0.015
        except _ERRORS:
            self.report({'WARNING'}, _reason(context))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=450, title=_text(context, self.bl_label, '沿曲线创建褶皱副本'),
            confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._names[0], icon='MESH_DATA', translate=False)
        layout.label(text=self._names[1], icon='CURVE_DATA', translate=False)
        if self.show_options:
            layout.prop(self, 'half_width', text=_text(context, 'Half Width (local)', '半宽（局部）'),
                        translate=False)
            layout.prop(self, 'depth', text=_text(context, 'Depth (+ groove / − ridge)', '深度（正凹负凸）'),
                        translate=False)
        else:
            layout.label(text=_text(context, f'Local half width {self.half_width:g} · Depth {self.depth:g}',
                                    f'局部半宽 {self.half_width:g} · 深度 {self.depth:g}'), translate=False)
        layout.label(text=_text(context, 'Keep the curve near vertices. Thin shells can fold on both sides.',
                                '引导线应靠近网格顶点，薄壳两侧都可能受影响。'), translate=False)
        layout.label(text=_text(context, 'Live guide · Offset along local X · Copy excluded from rendering',
                                '曲线实时驱动 · 沿局部 X 排开 · 副本不参与渲染'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, base, guide, size, coords = _capture(ctx)
                if stamp != self._stamp:
                    raise ValueError
                if not (size * 1e-5 <= self.half_width <= size and 0 < abs(self.depth) <= self.half_width):
                    self.report({'WARNING'}, _text(context, 'Use nonzero depth up to half width, within mesh size',
                                                 '半宽须在网格尺寸内，深度绝对值须大于零且不超过半宽'))
                    return {'CANCELLED'}
                _create(ctx, base, guide, size, coords, self.half_width, self.depth)
        except _Incomplete:
            self.report({'ERROR'}, _text(context, 'Incomplete cleanup. Undo this operation.',
                                         '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _NoEffect:
            self.report({'WARNING'}, _text(context, 'No fold. Move the curve closer or increase half width.',
                                           '未产生褶皱，请将曲线移近顶点或增大半宽。'))
            return {'CANCELLED'}
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Inputs changed or the wrinkle copy could not be evaluated',
                                           '输入已变化或褶皱副本无法求值'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in (KEY, OPTIONS)}
classes = (OBJECT_OT_axismeld_wrinkle,)
