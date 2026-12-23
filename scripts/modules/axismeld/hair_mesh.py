# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Sweep evaluated hair strands on a temporary, independent Geometry Nodes host."""

from array import array
from contextlib import ExitStack
from hashlib import blake2b
from math import isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty
from mathutils import Matrix

from . import context_view, menubar_runtime, set_management
from .context_history import _text


KEY = 'object.hair_to_polygons'
COMMANDS = frozenset((KEY, KEY + '.options'))
_LIMIT = 1_500_000
_REASON = 'Select one visible local Hair Curves object in Object Mode outside isolation'
_TOO_LARGE = 'Reduce the profile resolution or the number of evaluated points'


def _object(context):
    view, obj = context.space_data, context.active_object
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or view.use_local_collections or view.axismeld_isolate_session or
            not view.show_object_viewport_mesh or not view.show_object_select_mesh or
            context.screen.is_animation_playing or context.window_manager.is_interface_locked or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps or
            not obj or obj.type != 'CURVES' or obj.mode != 'OBJECT' or obj.hide_select or
            obj.is_instancer or obj.display_type == 'BOUNDS' or not obj.data or
            obj != context.view_layer.objects.active or tuple(context.selected_objects) != (obj,) or
            not all(set_management.writable(d) for d in (context.scene, obj, obj.data)) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            context_view.camera_hidden(context, obj)):
        raise ValueError
    return obj


def _poll(context):
    try:
        return _object(context) is not None
    except (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError):
        return False


def available(context, command=KEY):
    return (True, '') if command in COMMANDS and _poll(context) else (False, _REASON)


def _values(items, name, code, count):
    values = array(code, [0]) * count
    items.foreach_get(name, values)
    return values


def _capture(context):
    graph = context.evaluated_depsgraph_get()
    obj = _object(context)
    evaluated = obj.evaluated_get(graph)
    data = evaluated.data
    # Curves evaluation supplies an empty Curves ID for an instances-only result.
    n, points = len(data.curves), len(data.position_data)
    if not n or not 2 * n <= points <= _LIMIT // 3:
        raise ValueError(_TOO_LARGE if points > _LIMIT // 3 else '')
    matrix = evaluated.matrix_world.copy()
    transform = tuple(tuple(row) for row in matrix)
    if not all(isfinite(v) for row in transform for v in row) or not abs(matrix.determinant()) > 1e-12:
        raise ValueError

    def attribute(name, default):
        attr = data.attributes.get(name)
        if attr is None:
            return array('i', [default]) * n
        if attr.domain != 'CURVE' or len(attr.data) != n:
            raise ValueError
        return array('i', (v.value for v in attr.data))

    # Defaults from CurvesGeometry. Only reconstruct the supported centerlines.
    types = attribute('curve_type', 0)
    resolutions = attribute('resolution', 12)
    if any(attribute('cyclic', 0)):
        raise ValueError
    offsets = _values(data.curve_offset_data, 'value', 'i', n + 1)
    positions = _values(data.position_data, 'vector', 'f', 3 * points)
    if offsets[0] or offsets[-1] != points or not all(map(isfinite, positions)):
        raise ValueError
    rings = 0
    sizes = array('i')
    for i, kind in enumerate(types):
        begin, end = offsets[i], offsets[i + 1]
        if kind not in (0, 1) or end - begin < 2 or end > points:
            raise ValueError
        if kind == 1:
            resolutions[i] = 1
        if resolutions[i] < 1:
            raise ValueError
        sizes.append(end - begin)
        rings += (end - begin - 1) * resolutions[i] + 1
        if rings > _LIMIT // 3:
            raise ValueError(_TOO_LARGE)
        for j in range(3 * begin, 3 * (end - 1), 3):
            if positions[j:j + 3] == positions[j + 3:j + 6]:
                raise ValueError
    digest = blake2b(digest_size=24)
    for values in (sizes, types, resolutions, positions):
        digest.update(values)
    scene = context.scene
    stamp = (scene.session_uid, context.workspace.session_uid, context.view_layer.as_pointer(),
             context.space_data.as_pointer(), scene.frame_current, scene.frame_subframe,
             obj.session_uid, obj.name, obj.data.session_uid, transform, n, rings, digest.digest())
    return stamp, matrix, (sizes, types, resolutions, positions)


def _counts(n, rings, sides, caps):
    verts = rings * sides
    quads = (rings - n) * sides
    ends = 2 * n if caps else 0
    return verts, quads + ends, quads * 4 + ends * sides


def _geometry(context, arrays, radius, sides, caps, counts, temporary):
    sizes, types, resolutions, positions = arrays
    data = bpy.data.hair_curves.new('Hair Centerlines')
    temporary.callback(bpy.data.hair_curves.remove, data)
    data.add_curves(sizes.tolist())
    data.set_types(type='CATMULL_ROM')
    poly = [i for i, kind in enumerate(types) if kind == 1]
    if poly:
        data.set_types(type='POLY', indices=poly)
    data.position_data.foreach_set('vector', positions)
    resolution = data.attributes.get('resolution') or data.attributes.new('resolution', 'INT', 'CURVE')
    resolution.data.foreach_set('value', resolutions)
    strands = bpy.data.objects.new('Hair Centerlines', data)
    temporary.callback(bpy.data.objects.remove, strands, do_unlink=True)
    # Object Info adds a dependency on the private strands, with no source modifier edits.
    group = bpy.data.node_groups.new('Hair Sweep', 'GeometryNodeTree')
    temporary.callback(bpy.data.node_groups.remove, group)
    group.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    source = group.nodes.new('GeometryNodeObjectInfo')
    source.transform_space = 'ORIGINAL'
    source.inputs['Object'].default_value = strands
    source.inputs['As Instance'].default_value = False
    profile = group.nodes.new('GeometryNodeCurvePrimitiveCircle')
    profile.mode = 'RADIUS'
    profile.inputs['Resolution'].default_value = sides
    profile.inputs['Radius'].default_value = radius
    sweep = group.nodes.new('GeometryNodeCurveToMesh')
    sweep.inputs['Fill Caps'].default_value = caps
    output = group.nodes.new('NodeGroupOutput')
    group.links.new(source.outputs['Geometry'], sweep.inputs['Curve'])
    group.links.new(profile.outputs['Curve'], sweep.inputs['Profile Curve'])
    group.links.new(sweep.outputs['Mesh'], output.inputs[0])
    blank = bpy.data.meshes.new('Hair Sweep')
    temporary.callback(bpy.data.meshes.remove, blank)
    host = bpy.data.objects.new('Hair Sweep', blank)
    temporary.callback(bpy.data.objects.remove, host, do_unlink=True)
    host.hide_render = True
    host.modifiers.new('Hair Sweep', 'NODES').node_group = group
    context.scene.collection.objects.link(host)
    graph = context.evaluated_depsgraph_get()
    evaluated = host.evaluated_get(graph)
    mesh = evaluated.data
    if (len(mesh.vertices), len(mesh.polygons), len(mesh.loops)) != counts:
        raise ValueError
    if not all(map(isfinite, _values(mesh.vertices, 'co', 'f', counts[0] * 3))):
        raise ValueError
    if any(not isfinite(area) or area <= 0 for area in _values(mesh.polygons, 'area', 'f', counts[1])):
        raise ValueError
    return bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=False)


def _create(context, expected, radius, sides, caps):
    stamp, matrix, arrays = _capture(context)
    if stamp != expected or not isfinite(radius) or radius <= 0:
        raise ValueError
    counts = _counts(stamp[-3], stamp[-2], sides, caps)
    if counts[0] > _LIMIT or counts[1] > _LIMIT or counts[2] > 4 * _LIMIT:
        raise ValueError(_TOO_LARGE)
    data = result = None
    linked = False
    try:
        with ExitStack() as temporary:
            data = _geometry(context, arrays, radius, sides, caps, counts, temporary)
        if not data or _capture(context)[0] != stamp:
            raise ValueError
        data.name = context.active_object.name + ' Hair Mesh'
        result = bpy.data.objects.new(data.name, data)
        result.hide_render = True
        result.matrix_world = matrix
        actual = Matrix.LocRotScale(result.location, result.rotation_euler, result.scale)
        if any(not abs(a - b) <= 1e-5 * max(1, abs(b))
               for row, source in zip(actual, matrix) for a, b in zip(row, source)):
            raise ValueError
        context.scene.collection.objects.link(result)
        linked = True
    finally:
        if not linked:
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if data is not None and not data.users:
                bpy.data.meshes.remove(data)


def _fail(op, context, error):
    if str(error) == _TOO_LARGE:
        message = _text(context, _TOO_LARGE, '请减少截面边数或求值后的毛发点数。')
    else:
        message = _text(context, 'Use unchanged, nondegenerate open Poly or Catmull-Rom hair strands.',
                        '请保持来源不变，并使用无退化段的开放折线或 Catmull-Rom 毛发。')
    op.report({'WARNING'}, message)
    return {'CANCELLED'}


class OBJECT_OT_axismeld_hair_mesh(bpy.types.Operator):
    bl_idname = 'object.axismeld_hair_mesh'
    bl_label = 'Hair Curves to Mesh Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    radius: FloatProperty(default=0.005, min=0.000001, max=10000, subtype='DISTANCE',
                          precision=5, options={'SKIP_SAVE'})
    sides: IntProperty(default=6, min=3, max=32, options={'SKIP_SAVE'})
    caps: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _poll(context)

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        if not self.show_options:
            self.radius, self.sides, self.caps = 0.005, 6, False
        try:
            self._stamp = _capture(context)[0]
        except Exception as exc:
            return _fail(self, context, exc)
        return context.window_manager.invoke_props_dialog(
            self, width=445, title=_text(context, self.bl_label, '毛发曲线转网格副本'),
            confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        n, rings = self._stamp[-3:-1]
        layout.label(text=self._stamp[7] + ' · ' + _text(context, f'{n:,} strands', f'{n:,} 束'),
                     translate=False)
        if self.show_options:
            for prop, en, zh in (('radius', 'Local Radius', '局部半径'),
                                 ('sides', 'Profile Sides', '截面边数'), ('caps', 'Fill Caps', '封闭两端')):
                layout.prop(self, prop, text=_text(context, en, zh), translate=False)
        else:
            layout.label(text=_text(context, 'Local radius 0.005 · 6 sides · Open ends',
                                    '局部半径 0.005 · 六边截面 · 两端开放'), translate=False)
        verts, faces, loops = _counts(n, rings, self.sides, self.caps)
        large = verts > _LIMIT or faces > _LIMIT or loops > 4 * _LIMIT
        layout.label(text=_text(context, f'{verts:,} vertices · {faces:,} faces',
                                f'{verts:,} 个顶点 · {faces:,} 个面'),
                     icon='ERROR' if large else 'MESH_DATA', translate=False)
        if large:
            layout.label(text=_text(context, _TOO_LARGE, '请减少截面边数或求值后的毛发点数。'),
                         translate=False)
        layout.label(text=_text(context, 'Current frame, uniform radius. No instances or materials.',
                                '仅当前帧，统一半径，不转换实例和材质。'), translate=False)
        layout.label(text=_text(context, 'Scene root copy. Source retained, copy excluded from renders.',
                                '副本放在场景根集合，不参与渲染。保留原件。'), translate=False)

    def execute(self, context):
        try:
            source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
            self._source = ''
            if not source:
                return {'CANCELLED'}
            with menubar_runtime._override(source):
                _create(bpy.context, self._stamp, self.radius, self.sides, self.caps)
        except Exception as exc:
            return _fail(self, context, exc)
        return {'FINISHED'}


COMMAND_POLLS = dict.fromkeys(COMMANDS, _poll)
classes = (OBJECT_OT_axismeld_hair_mesh,)
