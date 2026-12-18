# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Closed polygon solids using Blender's swept mesh profiles."""

from math import atan2, hypot, isfinite, tau

import bpy
import bmesh
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from bpy.types import Operator
from mathutils import Matrix

from . import set_management as sets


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


def _build(bm, op):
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


def _link(context, bm, name):
    layer = context.view_layer
    selected, active = tuple(context.selected_objects), layer.objects.active
    mesh = bpy.data.meshes.new(name)
    obj = None
    try:
        bm.to_mesh(mesh)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        if not all(map(isfinite, context.scene.cursor.location)):
            raise ValueError
        obj.location = context.scene.cursor.location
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


class AXISMELD_OT_m3_polygon_extra(Operator):
    bl_idname = 'axismeld.m3_polygon_extra'
    bl_label = 'Create Polygon Primitive'
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=(('PIPE', 'Pipe', ''), ('HELIX', 'Helix', ''), ('GEAR', 'Gear', '')),
                       options={'HIDDEN', 'SKIP_SAVE'})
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

    def draw(self, context):
        def field(key, en, zh):
            self.layout.prop(self, key, text=_text(context, en, zh), translate=False)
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
        bm = bmesh.new()
        try:
            _build(bm, self)
            _link(context, bm, self.kind.title())
        except (ValueError, RuntimeError, OverflowError):
            self.report({'WARNING'}, _text(context, 'Check dimensions, turn clearance and the destination collection',
                                          '请检查尺寸、螺距间隙和目标集合'))
            return {'CANCELLED'}
        finally:
            bm.free()
        return {'FINISHED'}
