# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A reversible viewport trim on an independent constrained mesh, never on the input surface."""

from collections import Counter
from math import isfinite
from secrets import token_hex

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty
from mathutils import Vector, geometry

from . import subdiv_copy, subdiv_hole, surface_curve_edit as path
from .make_hole_copy import _text
from .surface_seams import _Issue


_PREFIX = 'AxisMeld.Trim.'


def _twice(a, b, c):
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def _area(loop):
    origin = loop[0]
    return 0.5 * sum(_twice(origin, p, q) for p, q in zip(loop[1:], loop[2:]))


def _tessellate(surface, loop, steps, keep_inside):
    signed = _area(loop)
    if (len(loop) < 3 or not 1e-7 < abs(signed) < 1.0 or
            any(not 1e-5 < component < 1.0 - 1e-5 for point in loop for component in point)):
        raise _Issue('Use one closed trim strictly inside the open patch',
                     '请选择一个严格位于开口曲面内部的闭合轮廓')
    width = steps + 1
    regular, _faces = subdiv_copy._cage(surface, steps)
    lattice = [Vector((i / steps, j / steps)) for j in range(width) for i in range(width)]
    start = len(lattice)
    rim = [0, steps, start - 1, steps * width]
    border = list(range(start, start + len(loop)))
    if signed < 0:
        border.reverse()
    # Full triangulation keeps both sides of the constrained contour. Blender carries the
    # originating region IDs across tessellation, including coincident regular sample points.
    uv, _edges, triangles, origins, _edge_src, face_src = geometry.delaunay_2d_cdt(
        lattice + list(loop), [], [rim, border], 0, 1e-7)
    if (not triangles or len(triangles) != len(face_src) or len(uv) != len(origins) or
            len(uv) > start + len(loop) or any(not ids for ids in origins)):
        raise _Issue('The contour produced ambiguous intersections', '轮廓存在不确定的交点')
    # Regular samples come from one batched RNA call. Only inserted points need extra evaluation.
    spline = surface.data.splines[0]
    verts = []
    for point, ids in zip(uv, origins):
        base = next((index for index in ids if 0 <= index < start), None)
        if base is not None and (point - lattice[base]).length < 1e-8:
            verts.append(regular[base])
            continue
        sample = spline.axismeld_parameter_samples(mode='POINT', u=point.x, v=point.y)
        if len(sample) != 5 or not all(map(isfinite, sample)):
            raise _Issue('Cannot evaluate this contour on the surface', '无法在曲面上求值此轮廓')
        verts.append(Vector(sample[:3]))
    faces, mask = [], []
    area = inside_area = 0.0
    retained = Counter()
    for tri, regions in zip(triangles, face_src):
        if len(tri) != 3 or 0 not in regions:
            raise _Issue('Degenerate subdivision of the trim boundary', '修剪边界产生退化三角面')
        i, j, k = tri
        a = _twice(uv[i], uv[j], uv[k])
        length = (verts[j] - verts[i]).cross(verts[k] - verts[i]).length
        if abs(a) < 1e-13 or not length > 0.0 or not isfinite(length):
            raise _Issue('Trim too close to an existing sample. Change the resolution.',
                         '轮廓过于接近现有采样点，请调整分辨率')
        area += abs(a) * 0.5
        inner = 1 in regions
        if inner:
            inside_area += abs(a) * 0.5
        # Match the V-first winding used by native Blender NURBS surfaces.
        faces.append((i, k, j) if a > 0 else (i, j, k))
        mask.append(inner != keep_inside)
        if inner == keep_inside:
            retained.update(tuple(sorted(pair)) for pair in ((i, j), (j, k), (k, i)))
    if (abs(area - 1.0) > 1e-5 or abs(inside_area - abs(signed)) > max(1e-7, 1e-5 * abs(signed))
            or not any(mask) or all(mask) or any(n > 2 for n in retained.values())):
        raise _Issue('Cannot separate the two trim regions reliably', '无法可靠地区分内外修剪区域')
    degree = Counter(i for pair, n in retained.items() if n == 1 for i in pair)
    if not degree or any(count != 2 for count in degree.values()):
        raise _Issue('Trim would create a pinched boundary', '修剪将产生夹点边界')
    return verts, faces, tuple(mask)


def _owned(context, pause):
    obj = context.active_object
    view = context.space_data
    if (context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or not view or
            view.type != 'VIEW_3D' or tuple(context.selected_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            not subdiv_hole._local(obj) or not subdiv_hole._local(obj.data) or
            len(obj.users_scene) != 1 or obj.data.users != 1 or obj.animation_data or
            obj.data.animation_data or len(obj.modifiers) != 1):
        return None
    mod = obj.modifiers[0]
    if (mod.type != 'NODES' or mod.show_viewport != pause or mod.show_in_editmode or
            mod.is_property_readonly('show_viewport')):
        return None
    name = subdiv_hole.delete_mask_name(mod.node_group, _PREFIX)
    mask = obj.data.attributes.get(name) if name else None
    if not mask or mask.domain != 'FACE' or mask.data_type != 'BOOLEAN':
        return None
    return (obj.session_uid, obj.data.session_uid, mod.node_group.session_uid, mod.persistent_uid,
            name, mod.show_viewport, len(obj.data.polygons))


def _can_trim(context):
    return bool(_owned(context, False) or (hasattr(geometry, 'delaunay_2d_cdt') and
                                           path.pair(context, 'TRIM')))


def _can_pause(context):
    return bool(_owned(context, True))


def _create(operator, context, surface, line, uv):
    verts, faces, mask = _tessellate(surface, uv, operator.steps, operator.keep_inside)
    label = _text(context, 'Trimmed Mesh', '曲面修剪网格')
    key = _PREFIX + token_hex(16)

    def build(name):
        mesh = tree = obj = None
        try:
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(verts, [], faces)
            mesh.update()
            attr = mesh.attributes.new(key, 'BOOLEAN', 'FACE')
            attr.data.foreach_set('value', mask)
            if attr.name != key or tuple(v.value for v in attr.data) != mask:
                raise _Issue('Could not create the trim mask', '无法建立修剪遮罩')
            obj = bpy.data.objects.new(name, mesh)
            transform = surface.matrix_world.copy()
            transform[0][3] += operator.offset
            obj.matrix_world = transform
            tree = bpy.data.node_groups.new(label, 'GeometryNodeTree')
            subdiv_hole._graph(tree, key)
            mod = obj.modifiers.new(label, 'NODES')
            mod.show_in_editmode = False
            mod.node_group = tree
            return mesh, tree, obj
        except Exception:
            path.cleanup(mesh, tree, obj)
            raise

    def finalize(result):
        evaluated = result.evaluated_get(context.evaluated_depsgraph_get())
        if len(evaluated.data.polygons) != len(faces) - sum(mask):
            raise _Issue('The trim mask could not be evaluated', '修剪遮罩求值失败')

    return path.publish(operator, context, surface, line, label, build, finalize)


class CURVE_OT_axismeld_surface_trim(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_trim'
    bl_label = 'Surface Trim Preview'
    bl_options = {'INTERNAL', 'UNDO'}

    pause: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    steps: IntProperty(min=4, max=64, default=24, options={'SKIP_SAVE'})
    keep_inside: BoolProperty(default=False, options={'SKIP_SAVE'})
    offset: FloatProperty(min=0, max=2e7, precision=6, subtype='DISTANCE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _can_trim(context) or _can_pause(context)

    def _read(self, context):
        owned = _owned(context, self.pause)
        if owned:
            return 'SWITCH', owned, None
        if self.pause or not _can_trim(context):
            raise _Issue('Select the trim copy with its original mask', '请选择保留原始遮罩的修剪网格副本')
        surface, line, uv, stamp = path.read_pair(context, 'TRIM')
        if surface.matrix_world.to_3x3().determinant() <= 1e-12:
            raise _Issue('Use a non-mirrored source surface', '请选择无镜像变换的曲面')
        return 'CREATE', stamp, (surface, line, uv)

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._kind, self._stamp, args = self._read(context)
            if args:
                surface, line, uv = args
                self._names = surface.name, line.name
                grid = [surface.matrix_world @ Vector(p.co[:3]) for p in surface.data.splines[0].points]
                size = [max(axis) - min(axis) for axis in zip(*grid)]
                if not 1e-6 <= max(size) <= 1e7 or any(
                        not 1e-5 < value < 1 - 1e-5 for p in uv for value in p):
                    raise _Issue('Check patch size and keep the closed contour away from the edges',
                                 '请检查曲面尺寸，闭合轮廓不能接触边界')
                self._width = size[0]
                self.offset = size[0] + max(size) * 0.1
                title = _text(context, 'Trim a Mesh Copy', '修剪网格副本')
            else:
                self._names = (context.active_object.name,)
                title = (_text(context, 'Pause Viewport Trim', '暂停视区修剪') if self.pause else
                         _text(context, 'Resume Viewport Trim', '恢复视区修剪'))
        except _Issue as exc:
            self.report({'WARNING'}, _text(context, *exc.args))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, title=title, width=408, translate=False)

    def draw(self, context):
        layout = self.layout
        for name in self._names:
            layout.label(text=name, translate=False)
        if self._kind == 'SWITCH':
            layout.label(text=_text(context, 'Change viewport visibility of the trim modifier only.',
                                     '只切换修剪修改器的视区开关，保留遮罩和渲染设置。'), translate=False)
            return
        layout.prop(self, 'keep_inside', text=_text(context, 'Keep Inside', '保留内部'), translate=False)
        layout.label(text=(_text(context, 'Outside will be hidden', '隐藏外部区域') if self.keep_inside else
                           _text(context, 'Inside will be hidden', '隐藏内部区域')), translate=False)
        layout.prop(self, 'steps', text=_text(context, 'Grid Segments', '网格分段'), translate=False)
        layout.prop(self, 'offset', text=_text(context, 'World +X Offset', '世界 +X 偏移'), translate=False)
        if self.offset <= self._width:
            layout.label(text=_text(context, 'Copy may overlap the source', '副本可能与原曲面重叠'),
                         icon='INFO', translate=False)
        layout.label(text=_text(context, 'Static triangle mesh with a mask. Excluded from render.',
                                 '带遮罩的静态三角网格，不参与渲染。'), translate=False)
        layout.label(text=_text(context, 'No source materials or animation are copied.',
                                 '保留原曲面，副本不继承材质或动画。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            try:
                kind, stamp, args = self._read(ctx)
                if kind != getattr(self, '_kind', None) or stamp != self._stamp:
                    raise _Issue('Trim inputs changed. Reopen the command.', '修剪输入已改变，请重新打开命令')
                if kind == 'SWITCH':
                    ctx.active_object.modifiers[0].show_viewport = not self.pause
                    return {'FINISHED'}
                return _create(self, ctx, *args)
            except _Issue as exc:
                self.report({'WARNING'}, _text(ctx, *exc.args))
            except path._ERRORS as exc:
                self.report({'WARNING'}, str(exc))
        return {'CANCELLED'}


classes = (CURVE_OT_axismeld_surface_trim,)
COMMAND_POLLS = {key + suffix: poll for key, poll in (('surface.trim', _can_trim),
                                                       ('surface.untrim', _can_pause))
                 for suffix in ('', '.options')}
