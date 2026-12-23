# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Closed polygon solids using Blender's swept mesh profiles."""

from math import atan2, hypot, isfinite, sin, sqrt, tau

import bpy
import bmesh
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, IntVectorProperty
from bpy.types import Operator
from mathutils import Matrix

from . import set_management as sets, ultra_shape


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _spin(bm, angle, steps, rise=0.0):
    bmesh.ops.spin(bm, geom=[*bm.verts, *bm.edges], axis=(0, 0, 1), cent=(0, 0, 0),
                   space=Matrix.Identity(4), dvec=(0, 0, rise / steps), steps=steps,
                   angle=angle, use_duplicate=False, use_merge=not rise)


def _annulus(bm, op):
    gear = op.kind == 'GEAR'
    outer = op.radius
    inner = op.bore if gear else outer - op.wall
    height = op.height / 2
    if not outer * 1e-4 < inner < outer * (1 - 1e-4):
        raise ValueError
    steps = op.teeth * 4 if gear else op.segments
    ring = [bm.verts.new((r, 0, z)) for r, z in
            ((inner, -height), (outer, -height), (outer, height), (inner, height))]
    for i, vert in enumerate(ring):
        bm.edges.new((ring[i - 1], vert))
    _spin(bm, tau, steps)
    if gear:
        # Four angular stations per tooth. Raise the two middle outer stations on both rims.
        if not outer * 1e-4 < op.tooth_height <= outer:
            raise ValueError
        for vert in bm.verts:
            p = vert.co
            if hypot(p.x, p.y) > (outer + inner) / 2 and round(atan2(p.y, p.x) * steps / tau) % 4 in (1, 2):
                factor = (outer + op.tooth_height) / outer
                p.x *= factor
                p.y *= factor
    return 4 * steps, 4 * steps


def _helix(bm, op):
    radius = op.wire
    rise = op.height - 2 * radius
    orbit = op.radius - radius
    if orbit <= radius * 1.001 or rise <= 2 * radius * op.coils * 1.001:
        raise ValueError
    steps = op.coils * op.steps
    matrix = Matrix.Translation((orbit, 0, -rise / 2)) @ Matrix.Rotation(tau / 4, 4, 'X')
    bmesh.ops.create_circle(bm, cap_ends=False, radius=radius, segments=op.segments, matrix=matrix)
    _spin(bm, (-tau if op.reverse else tau) * op.coils, steps, rise)
    border = [edge for edge in bm.edges if edge.is_boundary]
    if len(border) != 2 * op.segments:
        raise ValueError
    bmesh.ops.holes_fill(bm, edges=border, sides=op.segments)
    return (steps + 1) * op.segments, steps * op.segments + 2


# The side-to-circumradius ratio and the expected vertex/face counts.
_SOLIDS = {
    'DODECA': (4 / (sqrt(3) * (1 + sqrt(5))), 20, 12),
    'ICOSA': (4 / sqrt(10 + 2 * sqrt(5)), 12, 20),
    'OCTA': (sqrt(2), 6, 8),
    'TETRA': (sqrt(8 / 3), 4, 4),
}


def _dodecahedron(bm):
    # The native dual of a one-step ico sphere has 12 uninterrupted pentagons.
    # Walk each face fan via BMLoop links so the result needs no angle sorting.
    ico = bmesh.new()
    try:
        bmesh.ops.create_icosphere(ico, subdivisions=1, radius=1.0, matrix=Matrix.Identity(4))
        centers = {face: bm.verts.new(face.calc_center_median()) for face in ico.faces}
        for vertex in ico.verts:
            start = next(iter(vertex.link_loops))
            corner, polygon = start, []
            for _ in range(5):
                polygon.append(centers[corner.face])
                corner = corner.link_loop_radial_next.link_loop_next
            if corner != start or len(set(polygon)) != 5:
                raise ValueError
            bm.faces.new(polygon)
    finally:
        ico.free()


def _platonic(bm, op):
    ratio, vertices, faces = _SOLIDS[op.solid]
    radius = op.side_length / ratio if op.size_by == 'EDGE' else op.radius
    if op.solid == 'DODECA':
        _dodecahedron(bm)
    elif op.solid == 'ICOSA':
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=Matrix.Identity(4))
    elif op.solid == 'OCTA':
        bmesh.ops.create_uvsphere(bm, u_segments=4, v_segments=2, radius=1.0, matrix=Matrix.Identity(4))
    else:
        # The tetrahedron's center is one quarter of its height above its base.
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=3,
                              radius1=sqrt(8) / 3, radius2=0.0, depth=4 / 3,
                              matrix=Matrix.Translation((0, 0, 1 / 3)))
    for vertex in bm.verts:
        vertex.co = vertex.co.normalized() * radius
    if (len(bm.edges) != vertices + faces - 2 or
            any(abs(edge.calc_length() / radius - ratio) > 0.0002 for edge in bm.edges)):
        raise ValueError
    return vertices, faces


def _build(bm, op):
    if op.kind == 'PLATONIC':
        expected = _platonic(bm, op)
    elif op.kind == 'ULTRA_SHAPE':
        expected = ultra_shape.build(bm, op)
    elif op.kind == 'SUPER_ELLIPSE':
        from .parametric_primitives import super_ellipse
        expected = super_ellipse(bm, op)
    elif op.kind == 'SPHERICAL_HARMONICS':
        from .parametric_primitives import spherical_harmonics
        expected = spherical_harmonics(bm, op)
    elif op.kind == 'SOCCER_BALL':
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=Matrix.Identity(4))
        bmesh.ops.bevel(bm, geom=list(bm.verts), affect='VERTICES', offset_type='PERCENT',
                        offset=100.0 / 3.0, segments=1, profile=0.5)
        for vertex in bm.verts:
            vertex.co = vertex.co.normalized() * op.radius
        if (len(bm.edges) != 90 or sum(len(f.verts) == 5 for f in bm.faces) != 12 or
                sum(len(f.verts) == 6 for f in bm.faces) != 20 or
                any(abs(e.calc_length() / op.radius - 0.40355) > 0.0002 for e in bm.edges)):
            raise ValueError
        expected = (60, 32)
    else:
        expected = _helix(bm, op) if op.kind == 'HELIX' else _annulus(bm, op)
    if (len(bm.verts), len(bm.faces)) != expected:
        raise ValueError
    # Moving the tooth tips invalidates spin's face normals. The winding operator
    # requires valid face normals before it chooses a starting face.
    bm.normal_update()
    if any(not face.calc_area() > 0 or not face.normal.length_squared > 0 for face in bm.faces):
        raise ValueError
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    if (any(not edge.is_contiguous for edge in bm.edges) or
            any(not v.is_manifold or not all(map(isfinite, v.co)) for v in bm.verts) or
            not bm.calc_volume(signed=True) > 0):
        raise ValueError


def _link(context, bm, name, *, guide=False, transform=None):
    layer = context.view_layer
    selected, active = tuple(context.selected_objects), layer.objects.active
    mesh = bpy.data.meshes.new(name)
    obj = None
    try:
        bm.to_mesh(mesh)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        if transform is None:
            if not all(map(isfinite, context.scene.cursor.location)):
                raise ValueError
            obj.location = context.scene.cursor.location
        else:
            obj.location, obj.rotation_euler = transform
        if guide:
            from .construction_visibility import GUIDE
            obj[GUIDE] = True
            # Make Live ray casts skip wire-only objects in visible-surface mode.
            obj.hide_render = True
            obj.display_type = 'SOLID'
            obj.show_wire = True
            obj.show_all_edges = True
            obj.show_name = True
        context.collection.objects.link(obj)
        if (tuple(obj.users_scene) != (context.scene,) or
                not obj.visible_get(view_layer=layer, viewport=context.space_data)):
            raise ValueError
        obj.select_set(True, view_layer=layer)
        if not obj.select_get(view_layer=layer):
            raise ValueError
        for previous in selected:
            previous.select_set(False, view_layer=layer)
        layer.objects.active = obj
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        if not mesh.users:
            bpy.data.meshes.remove(mesh)
        for previous in selected:
            previous.select_set(True, view_layer=layer)
        layer.objects.active = active
        raise


class MESH_OT_axismeld_m3_polygon_extra(Operator):
    bl_idname = 'mesh.axismeld_m3_polygon_extra'
    bl_label = 'Create Polygon Primitive'
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=(('PIPE', 'Pipe', ''), ('HELIX', 'Helix', ''), ('GEAR', 'Gear', ''),
                              ('SOCCER_BALL', 'Soccer Ball', ''), ('SPHERE', 'Sphere', ''),
                              ('CUBE', 'Cube', ''), ('PLANE', 'Plane', ''),
                              ('CYLINDER', 'Cylinder', ''), ('CONE', 'Cone', ''),
                              ('TORUS', 'Torus', ''), ('DISC', 'Disc', ''),
                              ('PYRAMID', 'Pyramid', ''), ('PRISM', 'Prism', ''),
                              ('PLATONIC', 'Platonic Solid', ''),
                              ('CONSTRUCTION_PLANE', 'Construction Plane', ''),
                              ('SUPER_ELLIPSE', 'Super Ellipse', ''),
                              ('SPHERICAL_HARMONICS', 'Spherical Harmonics', ''),
                              ('ULTRA_SHAPE', 'Ultra Shape', 'Superformula approximation')),
                       options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    use_placement: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    placement_location: FloatVectorProperty(size=3, subtype='TRANSLATION', options={'HIDDEN', 'SKIP_SAVE'})
    placement_rotation: FloatVectorProperty(size=3, subtype='EULER', options={'HIDDEN', 'SKIP_SAVE'})
    ultra_preset: EnumProperty(items=(('BASE', 'Sphere', ''), ('PETALS', 'Petals', ''),
                                      ('FRUIT', 'Fruit', ''), ('BLEND', 'Blend', '')),
                               update=ultra_shape.set_preset, options={'SKIP_SAVE'})
    ultra_mirror: BoolProperty(options={'SKIP_SAVE'})
    ultra_h_frequency: IntVectorProperty(size=2, default=(0, 0), min=0, max=30, options={'SKIP_SAVE'})
    ultra_v_frequency: IntVectorProperty(size=2, default=(0, 0), min=0, max=30, options={'SKIP_SAVE'})
    ultra_h_powers: FloatVectorProperty(size=4, default=(1, 1, 1, 1), min=0.25, max=4, options={'SKIP_SAVE'})
    ultra_v_powers: FloatVectorProperty(size=4, default=(1, 1, 1, 1), min=0.25, max=4, options={'SKIP_SAVE'})
    ultra_h_blend: FloatProperty(default=0.5, min=0, max=1, options={'SKIP_SAVE'})
    ultra_v_blend: FloatProperty(default=0.5, min=0, max=1, options={'SKIP_SAVE'})
    ultra_h_overall: FloatProperty(default=1, min=0.25, max=4, options={'SKIP_SAVE'})
    ultra_v_overall: FloatProperty(default=1, min=0.25, max=4, options={'SKIP_SAVE'})
    horizontal_divisions: IntProperty(default=16, min=1, max=64, options={'SKIP_SAVE'})
    vertical_divisions: IntProperty(default=16, min=1, max=64, options={'SKIP_SAVE'})
    vertical_exponent: FloatProperty(default=1.0, min=0.1, max=5.0, options={'SKIP_SAVE'})
    horizontal_exponent: FloatProperty(default=1.0, min=0.1, max=5.0, options={'SKIP_SAVE'})
    mirror_exponents: BoolProperty(default=True, options={'SKIP_SAVE'})
    v_multiplier: IntProperty(default=0, min=-20, max=20, options={'SKIP_SAVE'})
    v_multiplier_2: IntProperty(default=6, min=0, max=20, options={'SKIP_SAVE'})
    v_exponent_2: FloatProperty(default=1.0, min=0.1, max=5.0, options={'SKIP_SAVE'})
    h_multiplier: IntProperty(default=5, min=-20, max=20, options={'SKIP_SAVE'})
    h_multiplier_2: IntProperty(default=0, min=0, max=20, options={'SKIP_SAVE'})
    h_exponent_2: FloatProperty(default=1.0, min=0.1, max=5.0, options={'SKIP_SAVE'})
    guide_plane: EnumProperty(items=(('XY', 'XY', ''), ('YZ', 'YZ', ''), ('XZ', 'XZ', '')),
                              default='XY', options={'SKIP_SAVE'})
    guide_size: FloatProperty(default=24.0, min=0.001, max=10000, subtype='DISTANCE', options={'SKIP_SAVE'})
    solid: EnumProperty(items=(
        ('DODECA', 'Dodecahedron', ''), ('ICOSA', 'Icosahedron', ''),
        ('OCTA', 'Octahedron', ''), ('TETRA', 'Tetrahedron', '')), default='DODECA')
    size_by: EnumProperty(items=(
        ('RADIUS', 'Circumradius', ''), ('EDGE', 'Edge Length', '')), default='RADIUS')
    width: FloatProperty(default=1.0, min=0.001, max=10000, subtype='DISTANCE')
    depth: FloatProperty(default=1.0, min=0.001, max=10000, subtype='DISTANCE')
    side_length: FloatProperty(default=1.0, min=0.001, max=10000, subtype='DISTANCE')
    columns: IntProperty(default=10, min=1, max=256)
    rows: IntProperty(default=10, min=1, max=256)
    sides: IntProperty(default=20, min=3, max=256)
    base_sides: IntProperty(default=4, min=3, max=5)
    rings: IntProperty(default=20, min=3, max=64)
    radius: FloatProperty(default=1.0, min=0.001, max=10000, subtype='DISTANCE')
    height: FloatProperty(default=2.0, min=0.001, max=10000, subtype='DISTANCE')
    wall: FloatProperty(default=0.5, min=0.0001, max=10000, subtype='DISTANCE')
    segments: IntProperty(default=20, min=4, max=64)
    wire: FloatProperty(default=0.2, min=0.0001, max=10000, subtype='DISTANCE')
    coils: IntProperty(default=3, min=1, max=16)
    steps: IntProperty(default=50, min=12, max=64)
    reverse: BoolProperty(default=False)
    teeth: IntProperty(default=16, min=6, max=128)
    tooth_height: FloatProperty(default=0.2, min=0.0001, max=10000, subtype='DISTANCE')
    bore: FloatProperty(default=0.3, min=0.0001, max=10000, subtype='DISTANCE')

    @classmethod
    def poll(cls, context):
        view = context.space_data
        col = context.collection
        return bool(context.mode == 'OBJECT' and getattr(view, 'type', '') == 'VIEW_3D' and
                    view.local_view is None and not view.use_local_collections and view.show_object_viewport_mesh and
                    col and sets.writable(context.scene) and sets.writable(col) and
                    view.show_object_select_mesh and not col.hide_select and not col.hide_viewport and
                    (col == context.scene.collection or context.layer_collection.is_visible))

    def invoke(self, context, event):
        if self.use_placement and self.show_options:
            return {'CANCELLED'}
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime
        self._source_token = menubar_runtime.source_token(context)
        self._target = (self.kind, context.collection.session_uid, tuple(context.scene.cursor.location))
        titles = {'ULTRA_SHAPE': ('Ultra Shape', '超级形状'),
                  'SUPER_ELLIPSE': ('Super Ellipse', '超椭圆'),
                  'SPHERICAL_HARMONICS': ('Spherical Harmonics', '球谐波'),
                  'CONSTRUCTION_PLANE': ('Construction Plane', '构建平面'),
                  'PLATONIC': ('Platonic Solid', '柏拉图多面体'),
                  'SOCCER_BALL': ('Soccer Ball', '足球'), 'SPHERE': ('Sphere', '球体'),
                  'GEAR': ('Gear', '齿轮'), 'HELIX': ('Helix', '螺旋体'), 'PIPE': ('Pipe', '管'),
                  'CUBE': ('Cube', '立方体'), 'PLANE': ('Plane', '平面'),
                  'CYLINDER': ('Cylinder', '圆柱体'), 'CONE': ('Cone', '圆锥体'),
                  'TORUS': ('Torus', '圆环'), 'DISC': ('Disc (Single Face)', '圆盘（单面）'),
                  'PRISM': ('Prism', '棱柱'), 'PYRAMID': ('Regular Pyramid', '等棱棱锥')}
        return context.window_manager.invoke_props_dialog(
            self, width=410 if self.kind in {'ULTRA_SHAPE', 'SPHERICAL_HARMONICS'} else 320,
            title=_text(context, *titles[self.kind]),
            confirm_text=_text(context, 'Create', '创建'), translate=False)

    def draw(self, context):
        def field(key, en, zh):
            self.layout.prop(self, key, text=_text(context, en, zh), translate=False)
        if self.kind == 'ULTRA_SHAPE':
            ultra_shape.draw(self, context, _text)
            return
        if self.kind == 'SPHERICAL_HARMONICS':
            field('radius', 'Pole Radius', '极点半径')
            field('horizontal_divisions', 'Horizontal per Quadrant', '每象限水平分段')
            field('vertical_divisions', 'Vertical per Quadrant', '每象限垂直分段')
            for axis, exponent, en, zh in (('v', 'vertical_exponent', 'Vertical', '垂直'),
                                           ('h', 'horizontal_exponent', 'Horizontal', '水平')):
                self.layout.label(text=_text(context, en, zh), translate=False)
                for n, mult, power in ((1, axis + '_multiplier', exponent),
                                       (2, axis + '_multiplier_2', axis + '_exponent_2')):
                    row = self.layout.row(align=True)
                    row.prop(self, mult, text=_text(context, f'Multiplier {n}', f'倍率 {n}'), translate=False)
                    cell = row.row(align=True)
                    cell.enabled = bool(getattr(self, mult))
                    cell.prop(self, power, text=_text(context, f'Exponent {n}', f'指数 {n}'), translate=False)
            self.layout.label(text=_text(context, 'Four-wave approximation · 0 disables a wave',
                                         '四波近似 · 倍率设为 0 关闭该波'), translate=False)
            return
        if self.kind == 'SUPER_ELLIPSE':
            field('radius', 'Radius', '半径')
            field('horizontal_divisions', 'Horizontal per Quadrant', '每象限水平分段')
            field('vertical_divisions', 'Vertical per Quadrant', '每象限垂直分段')
            field('vertical_exponent', 'V Exponent', '垂直指数')
            field('mirror_exponents', 'Mirror Exponents', '水平指数跟随垂直指数')
            if not self.mirror_exponents:
                field('horizontal_exponent', 'H Exponent', '水平指数')
            return
        if self.kind == 'CONSTRUCTION_PLANE':
            field('guide_plane', 'Plane', '平面')
            field('guide_size', 'Size', '边长')
            self.layout.label(text=_text(context, 'Editable mesh, excluded from rendering',
                                         '可编辑辅助网格，默认不参与渲染'), translate=False)
            return
        if self.kind in {'CUBE', 'PLANE'}:
            field('width', 'Width', '宽度')
            if self.kind == 'CUBE':
                field('depth', 'Depth', '深度')
            field('height', 'Height', '高度')
            if self.kind == 'PLANE':
                field('columns', 'Width Divisions', '宽度分段')
                field('rows', 'Height Divisions', '高度分段')
            return
        if self.kind in {'CYLINDER', 'CONE', 'DISC'}:
            field('radius', 'Radius', '半径')
            if self.kind != 'DISC':
                field('height', 'Height', '高度')
            field('sides', 'Sides', '周向边数')
            return
        if self.kind == 'TORUS':
            field('radius', 'Major Radius', '主半径')
            field('wire', 'Section Radius', '截面半径')
            field('sides', 'Major Segments', '主环分段')
            field('rings', 'Section Segments', '截面分段')
            return
        if self.kind in {'PRISM', 'PYRAMID'}:
            field('side_length', 'Side Length', '底边长')
            if self.kind == 'PRISM':
                field('height', 'Length', '长度')
                field('sides', 'Base Sides', '底边数')
            else:
                field('base_sides', 'Base Sides', '底边数')
            return
        if self.kind == 'PLATONIC':
            field('solid', 'Solid Type', '多面体类型')
            field('size_by', 'Size By', '尺寸依据')
            if self.size_by == 'EDGE':
                field('side_length', 'Edge Length', '边长')
            else:
                field('radius', 'Circumradius', '外接球半径')
            return
        if self.kind in {'SOCCER_BALL', 'SPHERE'}:
            field('radius', 'Radius', '半径')
            if self.kind == 'SPHERE':
                field('segments', 'Segments', '经向分段')
                field('rings', 'Rings', '纬向分段')
            return
        if self.kind == 'GEAR':
            field('radius', 'Root Radius', '齿根半径')
            field('bore', 'Bore Radius', '轴孔半径')
            field('teeth', 'Teeth', '齿数')
            field('tooth_height', 'Tooth Height', '齿高')
        else:
            field('radius', 'Outer Radius', '外半径')
            field('segments', 'Section Segments', '截面分段')
            if self.kind == 'PIPE':
                field('wall', 'Thickness', '壁厚')
            else:
                field('wire', 'Wire Radius', '截面半径')
                field('coils', 'Turns', '圈数')
                field('steps', 'Steps per Turn', '每圈分段')
                field('reverse', 'Reverse', '反向')
        field('height', 'Height', '高度')

    def execute(self, context):
        if self.use_placement:
            if (self.show_options or self.kind not in {'SOCCER_BALL', 'PLATONIC', 'PIPE', 'HELIX'} or
                    not all(self.properties.is_property_set(key)
                            for key in ('kind', 'placement_location', 'placement_rotation'))):
                return {'CANCELLED'}
            transform = tuple(self.placement_location), tuple(self.placement_rotation)
            if not all(isfinite(value) for vector in transform for value in vector):
                return {'CANCELLED'}
            return self._create(context, transform=transform)
        # A registered redo may reconstruct the Python operator after closing the dialog.
        # Only the initial confirmation depends on the dialog's transient owner and snapshot.
        if not self.show_options or (self.options.is_repeat and not self.options.is_repeat_last):
            return self._create(context)
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_source_token', ''), True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            current = bpy.context
            if (not self.poll(current) or
                    (self.kind, current.collection.session_uid, tuple(current.scene.cursor.location)) != self._target):
                return {'CANCELLED'}
            return self._create(current)

    def _create(self, context, *, transform=None):
        if self.kind == 'SPHERICAL_HARMONICS' and (
                max(abs(self.h_multiplier), self.h_multiplier_2) > self.horizontal_divisions or
                max(abs(self.v_multiplier), self.v_multiplier_2) > self.vertical_divisions):
            self.report({'WARNING'}, _text(context, 'Divisions per quadrant must cover the largest absolute multiplier',
                                           '各方向每象限分段数须不小于该方向最大倍率的绝对值'))
            return {'CANCELLED'}
        location, rotation = transform or (tuple(context.scene.cursor.location), (0, 0, 0))
        placement = dict(align='WORLD', location=location, rotation=rotation)

        def add(operator, **values):
            return operator('EXEC_DEFAULT', False, **placement, enter_editmode=False, **values)

        mesh = bpy.ops.mesh
        if self.kind == 'SPHERE':
            return add(mesh.primitive_uv_sphere_add, radius=self.radius, segments=self.segments,
                       ring_count=self.rings)
        if self.kind == 'CUBE':
            return add(mesh.primitive_cube_add, size=1.0, scale=(self.width, self.depth, self.height))
        if self.kind == 'CYLINDER':
            return add(mesh.primitive_cylinder_add, vertices=self.sides, radius=self.radius,
                       depth=self.height, end_fill_type='NGON')
        if self.kind == 'CONE':
            return add(mesh.primitive_cone_add, vertices=self.sides, radius1=self.radius,
                       radius2=0.0, depth=self.height, end_fill_type='NGON')
        if self.kind == 'DISC':
            return add(mesh.primitive_circle_add, vertices=self.sides, radius=self.radius, fill_type='NGON')
        if self.kind in {'PRISM', 'PYRAMID'}:
            pyramid = self.kind == 'PYRAMID'
            sides = self.base_sides if pyramid else self.sides
            radius = self.side_length / (2 * sin(tau / (2 * sides)))
            depth = sqrt(self.side_length ** 2 - radius ** 2) if pyramid else self.height
            return add(mesh.primitive_cone_add, vertices=sides, radius1=radius,
                       radius2=0.0 if pyramid else radius, depth=depth, end_fill_type='NGON')
        if self.kind == 'TORUS':
            if self.wire >= self.radius:
                self.report({'WARNING'}, _text(context, 'Section radius must be smaller than the major radius',
                                               '截面半径须小于主半径'))
                return {'CANCELLED'}
            # Torus is an AddObjectHelper operator without enter_editmode.
            return mesh.primitive_torus_add(
                'EXEC_DEFAULT', False, **placement, mode='MAJOR_MINOR', major_radius=self.radius,
                minor_radius=self.wire, major_segments=self.sides, minor_segments=self.rings)
        bm = bmesh.new()
        try:
            if self.kind == 'CONSTRUCTION_PLANE':
                if not isfinite(self.guide_size):
                    raise ValueError
                orientation = {'XY': Matrix.Identity(4),
                               'YZ': Matrix.Rotation(tau / 4, 4, 'Y'),
                               'XZ': Matrix.Rotation(tau / 4, 4, 'X')}[self.guide_plane]
                bmesh.ops.create_grid(bm, x_segments=12, y_segments=12,
                                      size=self.guide_size / 2, matrix=orientation)
                bm.normal_update()
                _link(context, bm, 'Construction Plane', guide=True)
                self.report({'INFO'}, _text(context, 'Construction Plane created. Rendering disabled for this mesh.',
                                           '已创建构建平面，此辅助网格不参与渲染。'))
                return {'FINISHED'}
            if self.kind == 'PLANE':
                # The Grid operator ignores scale. Supply dimensions to its native BMesh operation.
                bmesh.ops.create_grid(bm, x_segments=self.columns, y_segments=self.rows, size=0.5,
                                      matrix=Matrix.Diagonal((self.width, self.height, 1.0, 1.0)))
                bm.normal_update()
            else:
                _build(bm, self)
            name = {'DODECA': 'Dodecahedron', 'ICOSA': 'Icosahedron',
                    'OCTA': 'Octahedron', 'TETRA': 'Tetrahedron'}.get(self.solid)
            _link(context, bm, name if self.kind == 'PLATONIC' else self.kind.replace('_', ' ').title(),
                  transform=transform)
        except (ValueError, RuntimeError, OverflowError):
            if self.kind == 'ULTRA_SHAPE':
                self.report({'WARNING'}, _text(
                    context, 'Use at least 2 divisions per quadrant and as many as each multiplier. Check exponents and collection',
                    '每象限分段须至少为 2 且不小于生效倍率，请同时检查指数和目标集合'))
                return {'CANCELLED'}
            self.report({'WARNING'}, _text(context, 'Check dimensions, turn clearance and the destination collection',
                                          '请检查尺寸、螺距间隙和目标集合'))
            return {'CANCELLED'}
        finally:
            bm.free()
        return {'FINISHED'}
