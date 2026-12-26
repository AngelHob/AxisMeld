# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single-stroke UV editing on the visible base mesh of the source 3D viewport."""
from math import cos, sin, tau

import bpy
from bpy.props import StringProperty
from bpy.types import Operator, SpaceView3D
from bpy_extras import view3d_utils
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform, intersect_line_plane

from axismeld import menubar_runtime
from . import seams, translate as t
from .drawing import draw, square
from .geometry import apply, groups, maps, viewport_scope

TOOLS = {'surface_cut', 'surface_grab'}
_handles = {}


def clear(*_args):
    while _handles:
        SpaceView3D.draw_handler_remove(_handles.popitem()[1], 'WINDOW')
    if clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(clear)


class _Surface:
    def __init__(self, context):
        self.m, = maps(context)
        self.matrix = self.m.obj.matrix_world.copy()
        visible = set(self.m.faces)
        self.triangles = [tri for tri in self.m.bm.calc_loop_triangles() if tri[0].face in visible]
        if not self.triangles:
            raise ValueError(t(context, 'No visible faces', '没有可见的面'))
        self.m.bm.verts.index_update()
        self.xyz = [self.matrix @ v.co for v in self.m.bm.verts]
        indices = [tuple(l.vert.index for l in tri) for tri in self.triangles]
        self.tree = BVHTree.FromPolygons(self.xyz, indices, all_triangles=True)
        self.edges = set()
        self.lines = []
        self.grab = []
        self.delta = Vector((0, 0))

    def pixel(self, context, vertex):
        return view3d_utils.location_3d_to_region_2d(context.region, context.region_data, self.xyz[vertex.index])

    @staticmethod
    def ray(context, point):
        region, rv = context.region, context.region_data
        return (view3d_utils.region_2d_to_origin_3d(region, rv, point),
                view3d_utils.region_2d_to_vector_3d(region, rv, point))

    def hit(self, context, point):
        origin, direction = self.ray(context, point)
        p, normal, index, depth = self.tree.ray_cast(origin, direction)
        if index is None:
            return None
        # Respect other visible objects in front of the editable surface.
        hit, _, _, _, obj, _ = context.scene.ray_cast(
            context.evaluated_depsgraph_get(), origin, direction, distance=depth)
        if hit and obj != self.m.obj and obj.visible_get(viewport=context.space_data):
            return None
        return self.triangles[index], p, normal

    def trace(self, context, start, end, radius):
        steps = min(128, 1 + int((end - start).length / max(1., radius * .6)))
        for i in range(1, steps + 1):
            point = start.lerp(end, i / steps)
            hit = self.hit(context, point)
            if not hit:
                continue
            face = hit[0][0].face
            nearest, distance = None, radius
            for edge in face.edges:
                if edge.hide:
                    continue
                a, b = (self.pixel(context, v) for v in edge.verts)
                if a is None or b is None or (b - a).length_squared < 1.e-8:
                    continue
                factor = min(1., max(0., (point - a).dot(b - a) / (b - a).length_squared))
                gap = (point - a.lerp(b, factor)).length
                if gap <= distance:
                    nearest, distance = (edge, a, b), gap
            if nearest and nearest[0] not in self.edges:
                self.edges.add(nearest[0])
                self.lines.extend(nearest[1:])

    def grab_start(self, context, point, radius):
        hit = self.hit(context, point)
        if not hit:
            return
        tri, self.start, self.normal = hit
        self.tri = [self.xyz[l.vert.index] for l in tri]
        self.uv = [self.m.co(l).to_3d() for l in tri]
        shell = next(s for s in self.m.shells if tri[0] in s)
        # Weight each distinct UV once. Never split a shared point or a pinned corner.
        for loops in groups(self.m, shell).values():
            if any(l[self.m.layer].pin_uv for l in loops):
                continue
            pos = self.pixel(context, loops[0].vert)
            if pos is None:
                continue
            dist = (pos - point).length
            if dist < radius:
                visible = self.hit(context, pos.lerp(point, .002))
                if not visible:
                    continue
                if not any(l.face == visible[0][0].face for l in loops):
                    continue
                self.grab.append((loops, pos, (1 - dist / radius) ** 2))

    def drag(self, context, point, strength):
        if not self.grab:
            return
        origin, ray = self.ray(context, point)
        end = intersect_line_plane(origin, origin + ray, self.start, self.normal)
        if end is None:
            return
        # Move the sampled texture toward the pointer using Blender's native
        # barycentric transform on the hit triangle, without deforming the mesh.
        def uv(p):
            return barycentric_transform(p, *self.tri, *self.uv).to_2d()
        self.delta = (uv(self.start) - uv(end)) * strength

    def finish(self, context, key, sew):
        if self.m.scope != viewport_scope(context):
            return {'CANCELLED'}
        if key == 'surface_grab':
            if not self.grab or not self.delta.length_squared:
                return {'CANCELLED'}
            return apply(context, ((self.m, l, self.m.co(l) + weight * self.delta)
                                   for loops, _, weight in self.grab for l in loops))
        if not self.edges:
            return {'CANCELLED'}
        command = 'sew' if sew else 'split'
        return seams.COMMANDS[command](context, command, 0, brushed={self.m: self.edges})


class UV_OT_axismeld_uv_surface(Operator):
    bl_idname = 'uv.axismeld_uv_surface'
    bl_label = '3D UV Brush'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL', 'UNDO', 'BLOCKING'}

    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'surface_cut':
            return t(context, 'Drag or X to cut, Ctrl-drag or S to sew. Esc cancels',
                     '拖动或 X 切割，按 Ctrl 拖动或 S 缝合。Esc 取消')
        return t(context, 'Drag the texture on one UV shell. Pinned UVs stay put. Esc cancels',
                 '在单个壳内拖动纹理。固定点不动，Esc 取消')

    def _source(self, context):
        from .viewport import _active, _stamp, ready
        if (self.action in TOOLS and _active(context) and
                ready(context, self.action, surface_owner=self) and
                self.stamp == _stamp(context) and self.source == menubar_runtime.source_token(context)):
            return menubar_runtime.resolve_source(context)
        return None

    def invoke(self, context, event):
        source = self._source(context)
        if not source or bpy.app.background:
            return {'CANCELLED'}
        self.region_id = source.region.as_pointer()
        if self.region_id in _handles:
            return {'CANCELLED'}
        with context.temp_override(window=source.window, area=source.area, region=source.region):
            try:
                self.surface = _Surface(context)
            except ValueError as error:
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
            self.mouse = Vector((-500, -500))
            self.last = None
            self.sew = False
            fields = context.window_manager.axismeld_uv_fields
            self.radius = context.preferences.system.ui_scale * (
                fields.surface_radius if self.action == 'surface_grab' else fields.edge_radius)
            _handles[self.region_id] = SpaceView3D.draw_handler_add(self._draw, (), 'WINDOW', 'POST_PIXEL')
            if clear not in bpy.app.handlers.load_pre:
                bpy.app.handlers.load_pre.append(clear)
            context.window.cursor_modal_set('CROSSHAIR')
            context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _draw(self):
        if bpy.context.region.as_pointer() != self.region_id or self.region_id not in _handles:
            return
        tint = (.25, 1., .73, 1.) if self.sew or self.action == 'surface_grab' else (1., .34, .1, 1.)
        ring = [self.mouse + Vector((cos(i * tau / 48), sin(i * tau / 48))) * self.radius for i in range(49)]
        draw('LINE_STRIP', ring, tint)
        draw('LINES', self.surface.lines, tint)
        draw('TRIS', [p for _, pos, _ in self.surface.grab for p in square(pos, 3)], tint)

    def cancel(self, context):
        handle = _handles.pop(self.region_id, None)
        if handle is not None:
            SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        if not _handles:
            clear()
        if context.window:
            context.window.cursor_modal_restore()
        if context.area:
            context.area.tag_redraw()

    def modal(self, context, event):
        source = self._source(context)
        if (not source or self.region_id not in _handles or source.region.as_pointer() != self.region_id or
                not self.surface.m.bm.is_valid or event.type == 'WINDOW_DEACTIVATE' or
                (event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS')):
            self.cancel(context)
            return {'CANCELLED'}
        if (self.action == 'surface_cut' and self.last is None and event.type in {'X', 'S'} and
                event.value == 'PRESS' and not event.is_repeat and not
                (event.shift or event.alt or event.ctrl or event.oskey or event.hyper)):
            from axismeld.commands import PRESET_NAME
            wm = context.window_manager
            if (wm.keyconfigs.active.name == PRESET_NAME and wm.axismeld_uv_fields.use_shortcuts):
                with context.temp_override(window=source.window, area=source.area, region=source.region):
                    return self._edge_key(context, event)
        if event.type not in {'MOUSEMOVE', 'LEFTMOUSE'}:
            return {'RUNNING_MODAL'}
        with context.temp_override(window=source.window, area=source.area, region=source.region):
            return self._stroke(context, event)

    def _edge_key(self, context, event):
        region = context.region
        point = Vector((event.mouse_x - region.x, event.mouse_y - region.y))
        if not (0 <= point.x < region.width and 0 <= point.y < region.height):
            return {'RUNNING_MODAL'}
        surface = self.surface
        surface.trace(context, point, point, self.radius)
        if not surface.edges and surface.m.mode == 'EDGE':
            surface.edges.update(l.edge for l in surface.m.loops if l.edge.select and not l.edge.hide)
        if not surface.edges:
            return {'RUNNING_MODAL'}
        self.cancel(context)
        try:
            return surface.finish(context, self.action, event.type == 'S')
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}

    def _stroke(self, context, event):
        region = context.region
        self.mouse = Vector((event.mouse_x - region.x, event.mouse_y - region.y))
        context.area.tag_redraw()
        inside = 0 <= self.mouse.x < region.width and 0 <= self.mouse.y < region.height
        if not inside:
            if event.type == 'LEFTMOUSE' or self.last is not None:
                self.cancel(context)
                return {'CANCELLED'}
            return {'RUNNING_MODAL'}
        if self.last is None:
            self.sew = event.ctrl
            if event.type != 'LEFTMOUSE' or event.value != 'PRESS':
                return {'RUNNING_MODAL'}
            if self.action == 'surface_grab':
                self.surface.grab_start(context, self.mouse, self.radius)
            self.last = self.mouse
        if self.action == 'surface_grab':
            self.surface.drag(context, self.mouse, context.window_manager.axismeld_uv_fields.surface_strength)
        else:
            self.surface.trace(context, self.last, self.mouse, self.radius)
        self.last = self.mouse
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self.cancel(context)
            try:
                return self.surface.finish(context, self.action, self.sew)
            except ValueError as error:
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
        return {'RUNNING_MODAL'}
